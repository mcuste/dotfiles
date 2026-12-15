---
name: plumbers-review
description: Review open recogni/rock PRs waiting on the user or rock-plumbers. Summarize each PR and approve only those the user selects.
---

# Plumbers review queue

## Fetch the queue

- Use the session scratchpad. Override `--team` or `--repo` only if asked.
- Include direct requests and team requests with no other team member named. Skip PRs the user approved.
- If `prs` is empty, say so and stop.

```bash
python3 -I ~/.claude/skills/plumbers-review/scripts/fetch_prs.py --out-dir <scratchpad>/plumbers-review
```

## Review each PR

- Run one agent per PR in parallel. Give each agent the PR record, checks and report format below.
- Read `gh pr view <n> -R recogni/rock`, `team_owned_diff` and `gh pr diff <n> -R recogni/rock`.
- Check every file in `team_owned_files`, new or existing. Also check every changed `*.josh.hcl` and `*.josh` file.
- If no files belong to rock-plumbers, review the whole PR and say so.
- Compare the base and head revisions. Follow affected callers and dependencies. Use `~/Projects/recogni/rock` only at matching revisions.
- Read only. Do not check out branches, run PR code, build, push, comment or approve during review.

## Checks

- Start with Josh CI. Refer to rock's `td-graph-ci` skill for syntax, filters and caching. No CLI validation is needed.
- Compare stages before and after. Follow shared settings, workspace mappings, images, scripts and artifacts across files.
- **CI speed:** Check `files`, `dirs`, `filter`, rendered steps and `needs_artifacts_from`. Which unrelated edits now force rebuilds or reruns?
- Check for duplicate jobs, extra variants, lost parallelism, large transfers and waits for runners. Distinguish extra work from longer waits. Do not guess timings or cut coverage.
- **CI correctness:** Check inputs, paths, shell variables, stage order and artifact versions. Check branch, tag and parameter rules. Required tests must run. Failures must stop the build. Publish only when intended.
- **Correctness:** Check for wrong results, broken callers and other bugs in every reviewed file.
- **Reliability:** Check for races, flaky tests, timeouts, unsafe retries and partial updates.
- **Security:** Check permissions and untrusted inputs to privileged jobs. Check logs, caches and artifacts for leaks or unsafe reuse. Never show secret values.

## Report

- Show the report before asking for approval, even for one PR. Use one section per PR. Mark drafts `DRAFT`.
- Use plain words and short bullets. Keep exact code names. Do not invent terms.
- Explain the whole PR first. Use one short sentence each for What, How and Why. If the reason is unclear, say so.
- Add a small diagram only if it makes the order of steps clearer.
- Give each issue or nit its own bullet. Add context only when needed to explain the impact.
- Report only problems the PR introduces or makes worse. Skip guesses and style preferences. Omit empty bullets.
- Use the most serious verdict. Sort PRs in this order:
  - **needs a look:** A bug, reliability or security risk, significant CI slowdown or cost increase, or missing evidence for a key check.
  - **minor nits:** Only small, avoidable inefficiencies.
  - **looks good:** All checks complete. No issues found.

```markdown
### [#<number>](<graphite_url>) <short title>
<author> · <direct or team> · +<additions> −<deletions> · **<verdict>**

- **What:** <What changes?>
- **How:** <How does it work?>
- **Why:** <What problem does it solve?>
- **Issue:** `file:line` <When does it fail? What happens?>
- **Nit:** `file:line` <What small change would help?>
- **Review gap:** <What could not be checked and why?>
```

## Approve

- Offer non-draft PRs in a multi-select prompt. Show `#<n> <title>`, verdict and main concern. Allow none. Skip the prompt if all are drafts.
- Approve only explicit selections, one at a time: `gh pr review <n> -R recogni/rock --approve`.
- Report successes and failures. Never merge. Comment or request changes only if asked.
