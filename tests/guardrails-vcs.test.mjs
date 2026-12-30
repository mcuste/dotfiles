import assert from "node:assert/strict";
import test from "node:test";
import { vcsReason } from "../ansible/roles/agents/files/guardrails/vcs.mjs";

function reason(line) {
  const [name, ...args] = line.split(" ");
  return vcsReason(name, args);
}

test("Git inspection does not grant permission to change the same state", () => {
  for (const [read, write] of [
    ["branch", "branch topic"],
    ["branch -avv", "branch -M topic"],
    ["branch --list release/*", "branch -D release/1"],
    ["branch --contains HEAD", "branch --set-upstream-to origin/main"],
    ["branch --show-current", "branch -- topic"],
    ["worktree list --porcelain", "worktree remove tmp"],
    ["remote -v", "remote add mirror path"],
    ["remote get-url origin", "remote set-url origin path"],
    ["remote show -n origin", "remote update"],
    ["stash list", "stash"],
    ["stash show -p", "stash pop"],
    ["tag -l v*", "tag v1"],
    ["tag --sort=-creatordate", "tag -a v1 -m note"],
    ["reflog", "reflog expire --all"],
    ["reflog show HEAD", "reflog delete HEAD@{1}"],
    ["config --global user.name", "config --global user.name value"],
    ["config get --local core.editor", "config edit --local"],
    ["config --list --show-origin", "config --file --list key.name value"],
    ["config --get-regexp alias.*", "config --unset alias.test"],
    ["symbolic-ref -q --short HEAD", "symbolic-ref HEAD refs/heads/topic"],
    ["show-ref --verify HEAD", "symbolic-ref --delete HEAD"],
    ["for-each-ref --format=%(refname)", "update-ref refs/heads/topic HEAD"],
    ["fsck --full", "fsck --lost-found"],
    ["-C tree --no-pager log -1", "-C log --no-pager commit -m note"],
    ["--git-dir=tree status", "--git-dir tree unknown"],
  ]) {
    assert.equal(reason(`git ${read}`), undefined, read);
    assert.equal(reason(`git ${write}`), "Git state change", write);
  }
});

test("Jujutsu requires approval for changes, including local and nested commands", () => {
  for (const [read, write] of [
    ["-R tree --no-pager log -r @", "-R log describe -m note"],
    ["--repository=tree status", "--repository tree commit"],
    ["bookmark list -a", "bookmark set topic"],
    ["git --no-pager remote list", "git remote add mirror path"],
    ["op log", "op restore @-"],
    ["operation show", "operation abandon @-"],
    ["config get ui.editor", "config set --user ui.editor value"],
    ["file show src/main", "file untrack src/main"],
    ["workspace list", "workspace add tmp"],
    ["resolve --list", "resolve"],
    ["diff --stat", "unknown"],
  ]) {
    assert.equal(reason(`jj ${read}`), undefined, read);
    assert.equal(reason(`jj ${write}`), "Jujutsu state change", write);
  }
});

test("only a dry-run switch exempts publishing, not a value or positional argument", () => {
  for (const [command, option, expected] of [
    ["git push", "--push-option", "Git state change"],
    ["jj -R tree git push", "--bookmark", "jj git push"],
    ["jj submit", "--branch", "jj submit"],
    ["gt --cwd tree submit", "--title", "gt submit"],
    ["gh -R org/repo pr create", "--body", "gh pr create"],
    ["gh pr --repo=org/repo create", "-t", "gh pr create"],
  ]) {
    assert.equal(reason(command), expected, command);
    assert.equal(reason(`${command} ${option} --dry-run`), expected, command);
    assert.equal(reason(`${command} ${option}=--dry-run`), expected, command);
    assert.equal(reason(`${command} -- --dry-run`), expected, command);
    assert.equal(reason(`${command} ${option} text --dry-run`), undefined, command);
  }
  assert.equal(reason("gh pr create --draft --dry-run"), undefined);
  assert.equal(reason("gt submit --dry-run --no-dry-run"), "gt submit");
  assert.equal(reason("git push --dry-run --no-dry-run"), "Git state change");
  assert.equal(reason("gh pr view --json title"), undefined);
  assert.equal(reason("gt log"), undefined);
});

test("config overrides, redirected output and dynamic control require approval", () => {
  for (const line of [
    "git -c core.pager=custom log", "git --config-env=alias.test=VAR status",
    "git log --output result", "git diff --output=result", "git difftool -x command",
    "jj --config-file file log", "jj log --config=ui.pager=custom", "jj diff --output=result",
  ]) assert.match(reason(line), /\S/, line);
  for (const [name, ...args] of [
    ["git", null, "log"], ["git", "branch", null], ["jj", "git", null],
    ["gh", "pr", null], ["gt", "submit", null, "--dry-run"],
  ]) assert.match(vcsReason(name, args), /\S/, name);
  assert.equal(vcsReason("git", ["diff", "--", "--output", null]), undefined);
});
