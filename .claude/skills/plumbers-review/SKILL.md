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

Start one review agent per PR in parallel. Give each agent the PR number, title,
author, `team_owned_files`, `team_owned_diff` and the review criteria below.

Read the owned diff and `gh pr view <n> -R recogni/rock` for intent. Check
`gh pr diff <n> -R recogni/rock --name-only` for other Josh changes. Review all
changed `*.josh.hcl` and `*.josh` files and all plumbers-owned changes. If no
files are team-owned, review the whole PR and say so.

Use the full PR diff and relevant files at the PR's base and head revisions to
trace effects beyond the changed lines. Use `~/Projects/recogni/rock` only at
the matching revisions. Do not check out the branch, push, comment or approve.

### Review criteria

Prioritize Josh CI. Compare the graph before and after the change. Follow shared
locals, workspace mappings, images, scripts, artifact producers and downstream
consumers across files. Use the `td-graph-ci` skill when available for Josh
syntax, filter semantics, cache rules and CLI guidance.

For graph changes, run `josh_ci_cli` when available from the repository root
of a clean checkout matching the PR head. Use the CLI's help to find supported
checks for the affected stages. Check the exit status and diagnostics. Compare
with the base revision when needed to distinguish new failures from existing
ones. Do not run PR scripts or trigger builds. If the CLI or matching checkout
is unavailable, review the diff statically and say which checks you skipped.
A valid graph alone does not prove that coverage or CI speed stayed the same.

- **CI speed:** Check whether unrelated edits now invalidate expensive stages or
  images. Inspect `files`, `dirs`, `filter`, rendered steps and `needs_artifacts_from`
  (the producer's cache key propagates even if its output is identical). Look for
  duplicate jobs, unnecessary matrix expansion, lost parallelism, excess artifact
  transfers and contention for scarce runners. Name the triggering change and the
  extra work. Distinguish extra compute from a longer critical path. Do not guess
  timings or recommend dropping required inputs or coverage.
- **CI correctness:** Verify that each stage and image checks out the inputs it
  uses. Trace branch, tag and parameter conditions through build membership and
  parallel groups. Check that required tests run, failures fail the build, and
  publish steps run only when intended. Check dependency order, artifact paths
  and variants, working directories and HCL versus shell interpolation.
- **Correctness and reliability:** Across the reviewed changes, trace affected
  callers and failure paths. Check for wrong outputs, incompatible interfaces,
  races, flaky ordering, timeouts, unsafe retries and partial updates.
- **Security:** Check whether untrusted PR inputs reach privileged steps, whether
  permissions expand, and whether logs, artifacts or caches expose secrets or
  allow untrusted outputs into trusted builds. Never include secret values.

### Verdict

Have each agent use the report format below, even for one PR. Base the verdict
on the most serious finding. For each distinct issue introduced by the PR, give a changed
`file:line`, the triggering scenario and the concrete impact. Exclude style
preferences, pre-existing problems and speculation.

- `needs a look`: A demonstrated correctness, reliability or security problem,
  or a material CI cost or latency regression. Also use this if missing evidence
  prevents a key check. Label that `Review gap` and state what could not be
  verified, not a suspected bug.
- `minor nits`: Only small, actionable inefficiencies with no material impact.
- `looks good`: Review complete with no actionable findings.

## 3. Report

Show the full report to the user before opening the approval prompt, even for
one PR. Agent completion messages and approval options do not replace it.
Use one Markdown section per PR, `needs a look` first, then `minor nits`, then
`looks good`. Render this format without a code fence:

```markdown
### [#<number>](<graphite_url>) <short title describing the change>
<author> · <direct or team> · +<additions> −<deletions> · **<verdict>**

**What:** <What changes for users, developers or CI?>
**Why:** <What problem does this solve, or what was missing before?>
**How:** <What does the PR change to achieve that?>

**Finding:** `file:line` <When does the problem occur and what happens?>
**Review gap:** <What could not be checked and why?>
```

Mark drafts `DRAFT` beside the title. Explain the PR as a whole before the
review findings. Give just enough context to understand the old behavior.
Use one short sentence per label. Omit unsupported motives, empty fields and
repeated details. List multiple findings as bullets. Mention files only where
they clarify the change or locate a finding.

Use simple, direct language. Name the action and its effect, not the review
process. Use established project terms and exact code names. Explain unfamiliar
terms in plain words when needed. Do not invent labels for components.
If a dependency or execution order is clearer visually, replace the **How**
sentence with a small Mermaid diagram. Skip diagrams for simple changes.

## 4. Approve what the user picks

After showing the report, use the client's multi-select prompt to ask which
PRs to approve. Label each non-draft option `#<n> <short title>` and give its
verdict and main concern in one line. Allow no selection. Skip the prompt if
all PRs are drafts.

Approve only the PRs the user selected, one by one:

```bash
gh pr review <n> -R recogni/rock --approve
```

Never approve without that explicit selection, and never post comments or request
changes unless the user asks. Afterwards, list which approvals succeeded. Merging
goes through the Graphite merge queue and is not part of this skill.
