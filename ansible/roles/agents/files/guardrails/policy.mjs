import { spawnSync } from "node:child_process";
import { basename } from "node:path";
import { commandReason } from "./commands.mjs";
import { interpreterReason } from "./interpreters.mjs";

// Resolve parsers from the managed toolchain, not a project's PATH.
const PATH = "/opt/homebrew/bin:/usr/local/bin:/home/linuxbrew/.linuxbrew/bin:/usr/bin:/bin";

// null means the shell would have to expand the word. Never guess its value.
function literal(word, quote = "") {
  let value = "";
  for (const part of word.Parts ?? []) {
    if (part.Dollar) return null;
    if (part.Type === "SglQuoted") value += part.Value ?? "";
    else if (part.Type === "DblQuoted") {
      const inner = literal(part, '"');
      if (inner === null) return null;
      value += inner;
    } else if (part.Type === "Lit") {
      const text = part.Value ?? "";
      if (quote === "heredoc") value += text;
      else if (quote === '"') value += text.replace(/\\([$`"\\])/g, "$1");
      else {
        if (/[*?\[]|\{[^}]*?(?:,|\.\.)/.test(text)) return null;
        value += text.replace(/\\(.)/gs, "$1");
      }
    } else return null;
  }
  return value;
}

function inputSource(redir) {
  if (redir.Op === "<<<") return literal(redir.Word);
  if (!redir.Hdoc) return null;
  let text = literal(redir.Hdoc, "heredoc");
  if (text === null) return null;
  if (redir.Op === "<<-") text = text.replace(/^\t+/gm, "");
  const quoted = redir.Word.Parts.some((part) => part.Type !== "Lit" || part.Value.includes("\\"));
  if (!quoted && /\\[\\$`\n]/.test(text)) return null;
  return text;
}

function writesFile(redir) {
  if (!redir.Op.includes(">")) return false;
  const target = literal(redir.Word);
  if (redir.Op === ">&" && /^(?:\d+-?|-)$/.test(target)) return false;
  return !["/dev/null", "/dev/stdout", "/dev/stderr", "/dev/fd/1", "/dev/fd/2"].includes(target);
}

const wrappers = new Set(["env", "command", "builtin", "exec", "nohup", "setsid", "nice", "timeout", "xargs", "time"]);
const wrapperValues = new Set([
  "-u", "--unset", "-C", "--chdir", "-a", "-n", "--adjustment", "-k", "--kill-after", "-s", "--signal",
  "-I", "-J", "-L", "-P", "-E", "-d", "--max-args", "--max-procs", "--arg-file", "-f", "--format",
]);

function executable(words) {
  let i = 0;
  let fromArgs = false;
  while (i < words.length) {
    if (!words[i]) return { name: null };
    const name = basename(words[i++]).toLowerCase();
    if (name === "rtk") {
      if (words[i] === "proxy") i++;
      continue;
    }
    if (["uv", "poetry", "pipenv"].includes(name) && words[i] === "run") {
      i++;
      while (words[i]?.startsWith("-")) {
        if (["--python", "--project", "--with", "--directory"].includes(words[i++])) i++;
      }
      continue;
    }
    if (!wrappers.has(name)) {
      const args = words.slice(i);
      if (fromArgs) args.push(null);
      return { name, args };
    }
    if (name === "xargs") fromArgs = true;
    while (words[i]?.startsWith("-")) {
      const flag = words[i++];
      if (flag === "--") break;
      if (name === "command" && /^-[p]*[vV]/.test(flag)) return;
      if (name === "env" && /^(-[^-]*S|--split-string)/.test(flag)) return { name: null };
      if (wrapperValues.has(flag)) i++;
    }
    if (name === "env") while (/^[A-Za-z_]\w*=/.test(words[i])) i++;
    if (name === "timeout") i++;
  }
}

export function reasonsForApproval(command, { nativeRm = false } = {}) {
  const reasons = new Set();
  const parsers = { inspectShell, parseInput };
  let remaining = 20;

  function parseInput(binary, args, input) {
    if (--remaining < 0) return null;
    const result = spawnSync(binary, args, {
      input, encoding: "utf8", env: { PATH }, timeout: 1500, maxBuffer: 8 * 1024 * 1024,
    });
    return !result.error && result.status === 0 ? result.stdout : null;
  }

  function inspectCommand(words, stdin, direct = false) {
    const call = executable(words);
    if (!call) return;
    const { name, args } = call;
    if (!name) {
      reasons.add("dynamic shell command");
      return;
    }
    const reason = commandReason(name, args);
    // OMP already confirms a direct rm -rf, but not every nested invocation.
    if (reason && !(nativeRm && direct && reason === "recursive force delete" && /^\s*rm\s+-[rR]f\s/.test(command))) {
      reasons.add(reason);
    }
    if (name === "find") {
      for (let i = 0; i < args.length; i++) {
        if (!/^-(exec|ok)(dir)?$/.test(args[i])) continue;
        const start = ++i;
        while (i < args.length && args[i] !== ";" && args[i] !== "+") i++;
        inspectCommand(args.slice(start, i).map((arg) => arg === "{}" ? null : arg));
      }
    }
    const interpreter = interpreterReason(name, args, stdin, parsers);
    if (interpreter) reasons.add(interpreter);
  }

  function inspectShell(source, topLevel = false) {
    if (typeof source !== "string" || source.length > 131072 || source.includes("\0")) {
      reasons.add("unresolved shell input");
      return;
    }
    const output = parseInput("shfmt", ["-ln=bash", "--to-json"], source);
    if (output === null) {
      reasons.add("shell parser failed");
      return;
    }
    const tree = JSON.parse(output);
    if (tree.Type !== "File") throw new Error("Unexpected shfmt syntax tree");
    const direct = topLevel && tree.Stmts?.length === 1 ? tree.Stmts[0] : null;
    // Substitutions can occur anywhere, including assignments and redirection targets.
    const pending = [tree];
    while (pending.length) {
      const node = pending.pop();
      let stdin;
      for (const redir of node.Redirs ?? []) {
        if (writesFile(redir)) reasons.add("file redirection");
        if (redir.Op.startsWith("<") && (!redir.N || redir.N.Value === "0")) stdin = inputSource(redir);
      }
      if (node.Cmd?.Type === "CallExpr" && node.Cmd.Args?.length) {
        inspectCommand(node.Cmd.Args.map((word) => literal(word)), stdin, node === direct);
      }
      for (const child of Object.values(node)) {
        if (child && typeof child === "object" && !("Offset" in child)) pending.push(child);
      }
    }
  }

  inspectShell(command, true);
  return [...reasons];
}
