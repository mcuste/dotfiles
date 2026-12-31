import assert from "node:assert/strict";
import test from "node:test";
import { vcsReason } from "../ansible/roles/agents/files/guardrails/vcs.mjs";

function reason(line) {
  const [name, ...args] = line.split(" ");
  return vcsReason(name, args);
}

test("Git inspection does not grant permission to change the same state", () => {
  for (const [read, write] of [
    ["branch", "branch -f topic HEAD"],
    ["branch -avv", "branch -M topic"],
    ["branch --list release/*", "branch -D release/1"],
    ["branch --contains HEAD", "branch --set-upstream-to origin/main"],
    ["branch --show-current", "branch --delete topic"],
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

test("local branch and checkout creation never grants resets or deletion", () => {
  for (const command of [
    "git branch topic", "git branch -- topic", "git branch --no-track topic HEAD",
    "git worktree add ../topic topic", "git worktree add -b topic ../topic",
    "git worktree add --no-track -b topic ../topic HEAD",
    "wt list", "wt switch --no-cd --format=json topic",
    "wt switch --create --no-cd --base=main --format=json topic",
  ]) assert.equal(reason(command), undefined, command);
  for (const command of [
    "git branch topic --force HEAD", "git branch --no-track -D topic",
    "git worktree add -B topic ../topic HEAD", "git worktree add ../topic -f",
    "git worktree add -b topic ../topic --force", "git worktree prune",
    "wt merge", "wt -C repo remove topic", "wt step commit", "wt switch --force topic",
    "wt switch --create --yes topic", "wt switch --execute=cmd topic",
  ]) assert.match(reason(command), /\S/, command);
});

test("Graphite inspection and tracking do not authorize commits, restacks or publication", () => {
  for (const command of [
    "gt log", "gt parent", "gt track --parent main", "gt checkout feature",
    "gt sync --no-restack", "gt submit --branch feature --no-stack --dry-run",
  ]) assert.equal(reason(command), undefined, command);
  for (const command of [
    "gt modify", "gt --cwd repo modify --commit", "gt m -c", "gt create -am note",
    "gt restack", "gt sync --no-restack --force", "gt delete topic", "gt ss",
    "gh pr merge", "gh pr edit 42 --title title", "gh pr ready",
  ]) assert.match(reason(command), /\S/, command);
});

test("only a dry-run switch exempts publishing, not a value or positional argument", () => {
  for (const [command, option, expected] of [
    ["git push", "--push-option", "Git state change"],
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
  ]) assert.match(reason(line), /\S/, line);
  for (const [name, ...args] of [
    ["git", null, "log"], ["git", "branch", null], ["git", "worktree", "add", null],
    ["wt", "switch", null], ["gt", null],
    ["gh", "pr", null], ["gt", "submit", null, "--dry-run"],
  ]) assert.match(vcsReason(name, args), /\S/, name);
  assert.equal(vcsReason("git", ["diff", "--", "--output", null]), undefined);
});
