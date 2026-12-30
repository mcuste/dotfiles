---
name: delegate-worktree
description: Use when the user explicitly asks to delegate work to a new agent in a separate Git worktree, or to check, review, merge or clean up that delegation. Uses Worktrunk and Herdr.
---

# Delegate a worktree

Launch only on an explicit request. Do not delegate recursively. For an existing
assignment, go straight to follow-up. Stay in the original checkout and keep
focus there. Never substitute an internal subagent or run the worker in this pane.

## Prepare

1. Identify the task, acceptance criteria and checks. Set `$kind` to `omp`
   unless the user names another Herdr-supported agent. Use `claude` for
   Claude Code. Pick a short, unique agent name matching `[a-z][a-z0-9_-]{0,31}`
   and a new branch based on the task.
2. Record the source branch and `git rev-parse HEAD`. Use the first checkout in
   `git worktree list --porcelain` as `$primary` for Herdr. The worker starts
   from committed files only. If it needs local edits, stop and ask first.
3. Check `wt list`, `herdr pane current --current`, `herdr worktree list --cwd "$primary"`
   and `herdr agent list`. Stop before creating anything if a tool is unavailable,
   the branch or name is taken, or the repo or server is wrong. Respect approval
   prompts for the branch, sibling path and hooks. Never auto-approve them.

## Launch

Run one command at a time. Stop on failure. Use actual returned paths and IDs.

1. Run `wt switch --create --no-cd --base=@ --format=json "$branch"` from the
   source checkout. Take `$path` from `.path`. If creation fails after checkout,
   report any path in the result. Do not retry or remove it automatically.
2. Run `herdr worktree open --cwd "$primary" --path "$path" --no-focus --json`.
   Require `.result.already_open` to be false. Take `$workspace` from
   `.result.workspace.workspace_id` and `$pane` from `.result.root_pane.pane_id`.
   Never send input to a reused workspace or the parent pane.
3. Run `herdr agent start "$name" --kind "$kind" --pane "$pane"`. Wait for
   readiness. If blocked, report the prompt to the user rather than accepting
   it or starting a second agent.
4. Run `herdr agent prompt "$name" "$task"` without `--wait`. Pass one quoted
   argument with the goal, scope, constraints, acceptance criteria and checks.
   Tell the worker to implement and verify in this checkout only, report changes
   and test results, and stop for review. No further delegation, commits, pushes,
   merges or cleanup. Do not include secrets or copy the conversation.
5. Check `herdr agent get "$name"`. Report the branch, path, workspace, pane,
   agent name and observed status. Return control without waiting for completion.
   Prompt submission alone does not prove that work started.

If a step fails, report what exists and where the launch stopped. Inspect the
agent before retrying an uncertain submission. Never send the task twice.

## Follow-up

- Verify the name still identifies the expected pane and checkout. Use
  `herdr agent get "$name"` for status and `herdr agent read "$name" --lines 40`
  for progress. Send requested changes with `herdr agent prompt`. Let the user
  resolve approval prompts. Herdr shows blocked and completed work in the sidebar.
- For review, inspect the worker's changes against the recorded commit, including
  staged, unstaged and untracked files. Do not infer success from idle status.
- Merge only on explicit request. Confirm the target and review both checkouts.
  If work needs a commit, ask first. For a clean fast-forward, run
  `wt merge --branch "$branch" --no-commit --no-rebase --no-remove "$target"`.
  Stop on divergence. A merge does not authorize removal.
- Clean up only on explicit request. Confirm the checkout is clean, the worker
  has finished and the workspace has no unrelated sessions. Close only that
  workspace with `herdr workspace close "$workspace"`. From the parent run
  `wt remove --foreground --no-delete-branch "$branch"`. Never force removal.
