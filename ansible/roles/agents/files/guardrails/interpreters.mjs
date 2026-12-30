import { fileURLToPath } from "node:url";

const pythonReader = fileURLToPath(new URL("python_read.py", import.meta.url));
const shells = new Set(["bash", "dash", "ksh", "sh", "zsh"]);
const otherInterpreters = new Set(["ruby", "perl", "php", "lua", "osascript"]);

function simpleJavaScript(code) {
  const expression = code.trim().replace(/;$/, "");
  const value = /^console\.log\(([\s\S]*)\)$/.exec(expression)?.[1]?.trim() ?? expression;
  if (/^'(?:[^'\\\r\n]|\\.)*'$/.test(value)) return true;
  if (/^[\d\s()+*.%/-]+$/.test(value) && /\d/.test(value)) return true;
  try {
    JSON.parse(value);
    return true;
  } catch (error) {
    if (!(error instanceof SyntaxError)) throw error;
    return false;
  }
}

export function interpreterReason(name, args, stdin, { inspectShell, parseInput }) {
  const shell = shells.has(name);
  const python = /^(?:python(?:[23](?:\.\d+)?)?|pypy3?)$/.test(name);
  const js = ["node", "nodejs", "bun", "deno"].includes(name);
  if (!shell && !python && !js && !otherInterpreters.has(name)) return;

  const uncertain = "unresolved interpreter code";
  let code = stdin;
  let shellStdin = false;
  for (let i = 0; i < args.length; i++) {
    const arg = args[i];
    if (arg === null) return uncertain;
    if (arg === "-") break;
    if (arg === "--") {
      if (!shellStdin && args[i + 1] && args[i + 1] !== "-") return;
      break;
    }
    if (["--help", "--version"].includes(arg) || (python && /^-V{1,2}$/.test(arg)) || (js && arg === "-v")) return;
    if (name === "deno" && arg === "eval") {
      code = args[i + 1];
      break;
    }
    if (!arg.startsWith("-")) {
      if (shellStdin) break;
      return;
    }
    if (shell && (arg === "--command" || /^-[^-]*c/.test(arg))) {
      code = args[i + 1];
      break;
    }
    if (shell && ["--noprofile", "--norc"].includes(arg)) continue;
    if (shell && ["-o", "-O"].includes(arg)) {
      i++;
      continue;
    }
    if (shell && /^-[aefilnsux]+$/.test(arg)) {
      if (arg.includes("s")) shellStdin = true;
      continue;
    }
    if (python) {
      if (/^-[BEIOPqSsuvx]*m/.test(arg)) return;
      const inline = /^-[BEIOPqSsuvx]*c(.*)$/s.exec(arg);
      if (inline) {
        code = inline[1] || args[i + 1];
        break;
      }
      if (/^-[BEIOPqSsuvx]+$/.test(arg)) continue;
    }
    if (js) {
      const inline = /^(?:-[ep](.*)|--(?:print|eval)(?:=(.*))?)$/s.exec(arg);
      if (inline) {
        code = inline[1] || inline[2] || args[i + 1];
        break;
      }
      if (["--test", "--check"].includes(arg)) return;
      if (arg.startsWith("--input-type=")) continue;
    }
    return uncertain;
  }
  if (typeof code !== "string") return uncertain;
  if (shell) return inspectShell(code);
  if (python && !name.startsWith("python2") && parseInput("python3", ["-I", "-S", pythonReader], code) !== null) return;
  if (js && simpleJavaScript(code)) return;
  return "interpreter code outside read-only subset";
}
