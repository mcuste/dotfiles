---
name: plumbers-review
description: Use when the user asks which PRs wait on their review, to go through their review queue, or to review the PRs requested from them or from rock-plumbers in recogni/rock. Fetches the queue with a script, reviews the rock-plumbers-owned files of each PR, gives a very short summary per PR with Graphite links, and approves only the PRs the user picks.
---

# Plumbers review queue

Review the open `recogni/rock` PRs that wait on the user: those requesting them by
name, and those requesting `rock-plumbers` without naming another team member.
PRs the user already approved are left out.

## 1. Fetch the queue

```bash
python3 -I ~/.claude/skills/plumbers-review/scripts/fetch_prs.py --out-dir <scratchpad>/plumbers-review
```

Use the session scratchpad for `--out-dir`. Pass `--team` or `--repo` only if the
user names another team or repo. Stdout is JSON: `prs[]`, each with `number`, `title`, `author`,
`draft`, `reason` (`direct` or `team`), `github_url`, `graphite_url`, `size`,
`team_owned_files` and `team_owned_diff`, the path to a file holding the patches of
those files only. Ownership follows `.github/CODEOWNERS` on the PR's base branch,
where the last matching rule wins.

If `prs` is empty, say so and stop.

## 2. Review each PR

Use one `Agent` per PR (subagent_type `general-purpose`), and start them all in a
single message so they run in parallel. Give each agent:

- the PR number, title, author, and the path to its `team_owned_diff`;
- what to do: read that diff, plus `gh pr view <n> -R recogni/rock` for the PR
  description. To see the context around a change, run `gh pr diff <n> -R recogni/rock`
  or read the files at master in `~/Projects/recogni/rock`. Do not check
  out the branch, push, comment or approve;
- what to look at: the plumbers-owned files, meaning CI (`*.josh.hcl`, `/ci/`), the
  build (CMake, Make, `pyproject.toml`), `.github/` and `.devcontainer/`. Look for
  broken or missing CI dependencies, jobs that no longer run or run twice, cache or
  image misuse, overly broad triggers, timeouts, and secrets or credentials in config;
- if `team_owned_files` is empty (possible for `direct` requests), review the
  whole PR instead and say that it has no plumbers-owned files;
- what to return: `summary`, at most 2 sentences on what the PR does to the plumbers-owned files;
  `concerns`, a list where each item gives file:line and the problem, empty if there
  are none; and `verdict`, one of `looks good`, `minor nits` or `needs a look`.

Have the agent report only concerns it confirmed in the diff, not guesses.

## 3. Report

Show one compact block per PR, sorted by verdict (`needs a look` first):

```
#33400 [musym] Move the publication audit into a script…  (mcaccin · direct · +231 −35)
Graphite: https://app.graphite.dev/github/pr/recogni/rock/33400
Plumbers files: ci/cpp.josh.hcl, ci/workspaces/musym/workspace.josh
Summary: <1–2 sentences>
Verdict: looks good | minor nits | needs a look
- <concern, file:line>   (only if any)
```

Mark drafts with `DRAFT`. Keep it short: no preamble, and no restating of the
process.

## 4. Approve what the user picks

Then ask with `AskUserQuestion` (`multiSelect: true`) which PRs to approve. List
each PR that is not a draft as an option labeled `#<n>`, with its verdict in the
description. The user can pick none and check the PRs manually through the
Graphite links.

Approve only the PRs the user selected, one by one:

```bash
gh pr review <n> -R recogni/rock --approve
```

Never approve without that explicit selection, and never post comments or request
changes unless the user asks. Afterwards, list which approvals succeeded. Merging
goes through the Graphite merge queue and is not part of this skill.
