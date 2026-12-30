const gitReads = new Set([
  "annotate", "blame", "cat-file", "check-attr", "check-ignore", "check-mailmap", "check-ref-format",
  "cherry", "count-objects", "describe", "diff", "diff-files", "diff-index", "diff-tree",
  "for-each-ref", "help", "log", "ls-files", "ls-remote", "ls-tree", "merge-base",
  "name-rev", "range-diff", "rev-list", "rev-parse", "shortlog", "show", "show-branch", "show-ref",
  "status", "verify-commit", "verify-pack", "verify-tag", "version", "whatchanged",
]);

const globals = {
  git: {
    value: /^(?:-C|--(?:git-dir|work-tree|namespace|super-prefix))$/,
    flag: /^(?:-C.+|-[pPvh]|--(?:no-pager|paginate|bare|no-optional-locks|no-replace-objects|no-lazy-fetch|(?:literal|glob|noglob|icase)-pathspecs|version|help|exec-path))$/,
  },
  jj: {
    value: /^(?:-R|--(?:repository|color|at-operation|at-op))$/,
    flag: /^(?:-R.+|-[qvhV]+|--(?:no-pager|quiet|verbose|ignore-working-copy|ignore-immutable|debug|version|help))$/,
  },
  gh: { value: /^(?:-R|--repo)$/, flag: /^(?:-R.+|-h|--help|--version)$/ },
  gt: {
    value: /^(?:-C|--cwd)$/,
    flag: /^(?:-C.+|-[hqv]|--(?:(?:no-)?(?:interactive|verify)|quiet|debug|version|help))$/,
  },
};

function commandAt(name, args, i) {
  const { value, flag } = globals[name];
  for (; i < args.length; i++) {
    const arg = args[i];
    if (arg === null) return -1;
    if (!arg.startsWith("-")) break;
    if (value.test(arg)) {
      if (args[++i] == null) return -1;
    } else if (!flag.test(arg)) {
      const equals = arg.indexOf("=");
      if (equals < 0 || !value.test(arg.slice(0, equals))) return -1;
    }
  }
  return i;
}

// A bare option can consume the next word. Only known switches leave it free.
const switches = {
  git: /^(?:-[qvfnu]+|--(?:all|atomic|delete|follow-tags|force|force-with-lease|mirror|no-verify|porcelain|prune|quiet|set-upstream|tags|verbose))$/,
  jj: /^(?:-[qv]+|--(?:all|allow-empty-description|allow-new|allow-private|allow-push|deleted|ignore-working-copy|no-pager|quiet|tracked|verbose))$/,
  gh: /^(?:-[dfw]+|--(?:draft|editor|fill|fill-first|fill-verbose|no-maintainer-edit|web))$/,
  gt: /^(?:--(?:no-)?(?:draft|edit|interactive|publish|quiet|stack|update-only|verify))$/,
};

function dryRun(name, args, i) {
  let dry = false;
  let mayConsume = false;
  for (; i < args.length; i++) {
    const arg = args[i];
    if (arg === "--") break;
    if (arg === null || /^--(?:no-dry|dry-run=)/.test(arg)) return false;
    if (name === "git" && /^--no-d(?:r)?$/.test(arg)) return false;
    const preview = arg === "--dry-run" || (name === "git" && arg === "-n");
    if (preview && !mayConsume) dry = name !== "gt" || args[i + 1] !== "false";
    mayConsume = arg.startsWith("-") && !arg.includes("=") && !preview && !switches[name].test(arg);
  }
  return dry;
}

function listsRefs(command, args, i) {
  let list = false;
  for (; i < args.length; i++) {
    const arg = args[i];
    if (arg === "--") return list || i + 1 === args.length;
    if (arg === null) return false;
    if (!arg.startsWith("-")) {
      if (!list) return false;
    } else if (arg === "--list" || (command === "tag" && /^(?:-v|--verify)$/.test(arg))) {
      list = true;
    } else if (command === "branch" ? /^-[arlvi]+$/.test(arg) : /^-[li]+$/.test(arg)) {
      if (arg.includes("l")) list = true;
    } else if (/^--(?:sort|format|points-at)$/.test(arg)) {
      i++;
    } else if (/^--(?:no-)?(?:contains|merged)(?:=|$)/.test(arg)) {
      list = true;
    } else if (/^--(?:sort=|format=|points-at=|(?:no-)?(?:color|column|abbrev)(?:=|$)|(?:ignore-case|omit-empty)$)/.test(arg)) {
      continue;
    } else if (command === "branch" ? !/^--(?:all|remotes|verbose|show-current)$/.test(arg) : !/^-n\d*$/.test(arg)) {
      return false;
    }
  }
  return true;
}

const configFlags = new Set([
  "-z", "--null", "--global", "--system", "--local", "--worktree", "--show-origin", "--show-scope",
  "--name-only", "--includes", "--no-includes", "--fixed-value", "--bool", "--int", "--bool-or-int",
  "--path", "--expiry-date",
]);

function readsConfig(args, i) {
  for (; i < args.length; i++) {
    const arg = args[i];
    if (arg === "--") return i + 2 === args.length && args[i + 1]?.includes(".");
    if (/^(?:get|list|-[zl]*l[zl]*|--(?:list|get|get-all|get-regexp|get-urlmatch))$/.test(arg)) return true;
    if (/^(?:-f|--(?:file|blob|type|default))$/.test(arg)) i++;
    else if (!configFlags.has(arg) && !/^(?:-f.+|--(?:file|blob|type|default)=)/.test(arg)) {
      return i + 1 === args.length && arg?.includes(".") && !arg.startsWith("-");
    }
  }
  return false;
}

function gitRead(command, args, i) {
  switch (command) {
    case "branch":
    case "tag": return listsRefs(command, args, i);
    case "config": return readsConfig(args, i);
    case "symbolic-ref":
      while (/^(?:-q|--(?:quiet|short|(?:no-)?recurse))$/.test(args[i])) i++;
      if (args[i] === "--") i++;
      return i + 1 === args.length && !args[i]?.startsWith("-");
    case "remote":
      while (args[i] === "-v" || args[i] === "--verbose") i++;
      return i === args.length || args[i] === "get-url" || args[i] === "show";
    case "worktree": return args[i] === "list";
    case "stash": return args[i] === "list" || args[i] === "show";
    case "reflog": return i === args.length || /^(?:show|list|exists|HEAD)$|^refs\/|^-/.test(args[i]);
    case "fsck": return !args.some((arg) => arg?.startsWith("--lost"));
    case "grep": return !args.some((arg) => /^--open-files|^-[^-]*O/.test(arg));
    case "difftool": return !args.some((arg) => /^--extcmd|^-[^-]*x/.test(arg));
    case "push": return dryRun("git", args, i);
    default: return gitReads.has(command);
  }
}

const jjReads = new Set([
  "diff", "evolog", "help", "interdiff", "log", "obslog", "root", "show", "st", "status", "version",
]);

function jjReason(command, args, i) {
  if (jjReads.has(command)) return;
  if (command === "submit") return dryRun("jj", args, i) ? undefined : "jj submit";
  const index = commandAt("jj", args, i);
  const action = args[index];
  switch (command) {
    case "git":
      if (action === "push") return dryRun("jj", args, index + 1) ? undefined : "jj git push";
      if (action === "root" || (action === "remote" && args[commandAt("jj", args, index + 1)] === "list")) return;
      break;
    case "b": case "bookmark": case "branch": case "tag": case "sparse":
      if (action === "list") return;
      break;
    case "op": case "operation":
      if (["log", "show", "diff"].includes(action)) return;
      break;
    case "file":
      if (["annotate", "list", "show", "search"].includes(action)) return;
      break;
    case "config":
      if (["get", "list", "path"].includes(action)) return;
      break;
    case "workspace":
      if (action === "list" || action === "root") return;
      break;
    case "resolve":
      if (args[i] === "--list" || args[i] === "-l") return;
  }
  return "Jujutsu state change";
}

export function vcsReason(name, args) {
  const index = commandAt(name, args, 0);
  if (index < 0) return "unrecognized VCS options";
  if (index === args.length) return;
  const command = args[index];
  const i = index + 1;
  if (name === "gt") {
    if (command === "submit" && !dryRun(name, args, i)) return "gt submit";
    return;
  }
  if (name === "gh") {
    if (command !== "pr") return;
    const action = commandAt(name, args, i);
    if (action < 0) return "unrecognized gh pr options";
    if (args[action] === "create" && !dryRun(name, args, action + 1)) return "gh pr create";
    return;
  }
  for (let j = i; j < args.length && args[j] !== "--"; j++) {
    const arg = args[j];
    if (arg === null) return "dynamic VCS arguments";
    if (/^--(?:output(?:=|$)|config(?:-|=|$)|ext-diff|upload-pack|receive-pack|exec(?:=|$))/.test(arg)) {
      return "VCS output or execution override";
    }
  }
  if (name === "jj") return jjReason(command, args, i);
  if (!gitRead(command, args, i)) return "Git state change";
}
