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
  wt: {
    value: /^(?:-C|--directory)$/,
    flag: /^(?:-[hqvV]|--(?:help|version|quiet|verbose))$/,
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

function localCreation(command, args, i) {
  const worktree = command === "worktree";
  if (worktree && args[i++] !== "add") return false;
  if (args[i] === "--no-track") i++;
  if (worktree && args[i] === "-b") {
    i++;
    if (!args[i] || args[i].startsWith("-")) return false;
    i++;
  }
  if (args[i] === "--") i++;
  if (args.length - i < 1 || args.length - i > 2) return false;
  for (; i < args.length; i++) {
    if (!args[i] || args[i].startsWith("-")) return false;
  }
  return true;
}

function gitAllowed(command, args, i) {
  switch (command) {
    case "branch": return listsRefs(command, args, i) || localCreation(command, args, i);
    case "tag": return listsRefs(command, args, i);
    case "config": return readsConfig(args, i);
    case "symbolic-ref":
      while (/^(?:-q|--(?:quiet|short|(?:no-)?recurse))$/.test(args[i])) i++;
      if (args[i] === "--") i++;
      return i + 1 === args.length && !args[i]?.startsWith("-");
    case "remote":
      while (args[i] === "-v" || args[i] === "--verbose") i++;
      return i === args.length || args[i] === "get-url" || args[i] === "show";
    case "worktree": return args[i] === "list" || localCreation(command, args, i);
    case "stash": return args[i] === "list" || args[i] === "show";
    case "reflog": return i === args.length || /^(?:show|list|exists|HEAD)$|^refs\/|^-/.test(args[i]);
    case "fsck": return !args.some((arg) => arg?.startsWith("--lost"));
    case "grep": return !args.some((arg) => /^--open-files|^-[^-]*O/.test(arg));
    case "difftool": return !args.some((arg) => /^--extcmd|^-[^-]*x/.test(arg));
    case "push": return dryRun("git", args, i);
    default: return gitReads.has(command);
  }
}

function worktrunkReason(command, args, i) {
  if (command === "list" || command === "help") return;
  if (command !== "switch") return `wt ${command}`;
  for (; i < args.length; i++) {
    const arg = args[i];
    if (arg === null || (arg.startsWith("-") && !/^(?:-c|--create|--no-cd|--base=.+|--format=json)$/.test(arg))) {
      return "guarded wt switch options";
    }
  }
}

const graphiteInspection = new Set(["help", "log", "ls", "info", "parent", "children", "trunk"]);

function graphiteReason(command, args, i) {
  if (command === "submit") return dryRun("gt", args, i) ? undefined : "gt submit";
  if (graphiteInspection.has(command)) return;
  if ((command === "config" || command === "stack") && i === args.length) return;
  if (command === "sync" && args[i] === "--no-restack" && i + 1 === args.length) return;
  if (command === "track" && args[i] === "--parent") i++;
  else if (command !== "checkout") return `gt ${command}`;
  if (i + 1 !== args.length || !args[i] || args[i].startsWith("-")) return `gt ${command}`;
}

export function vcsReason(name, args) {
  const index = commandAt(name, args, 0);
  if (index < 0) return "unrecognized VCS options";
  if (index === args.length) return;
  const command = args[index];
  const i = index + 1;
  if (name === "wt") return worktrunkReason(command, args, i);
  if (name === "gt") return graphiteReason(command, args, i);
  if (name === "gh") {
    if (command !== "pr") return;
    const action = commandAt(name, args, i);
    if (action < 0) return "unrecognized gh pr options";
    if (args[action] === "create" && !dryRun(name, args, action + 1)) return "gh pr create";
    if (["edit", "merge", "close", "reopen", "ready", "review", "comment"].includes(args[action])) {
      return `gh pr ${args[action]}`;
    }
    return;
  }
  for (let j = i; j < args.length && args[j] !== "--"; j++) {
    const arg = args[j];
    if (arg === null) return "dynamic VCS arguments";
    if (/^--(?:output(?:=|$)|config(?:-|=|$)|ext-diff|upload-pack|receive-pack|exec(?:=|$))/.test(arg)) {
      return "VCS output or execution override";
    }
  }
  if (!gitAllowed(command, args, i)) return "Git state change";
}
