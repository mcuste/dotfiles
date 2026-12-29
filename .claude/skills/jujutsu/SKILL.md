---
name: jujutsu
description: "**REQUIRED** - Always activate FIRST on any git/VCS operations (commit, status, branch, push, etc.), especially when HEAD is detached. If `.jj/` exists -> this is a Jujutsu (jj) repo - raw git commands can corrupt data. Essential git safety instructions inside. DO NOT IGNORE."
---

# Jujutsu (jj) Version Control System

This skill helps you work with Jujutsu, a Git-compatible VCS with mutable commits and automatic rebasing.

**Tested with jj v0.46.0** - Commands may differ in other versions.

## Rules

- Always use the commit message skill to write or revise both the header and description of every Git or Jujutsu commit. This includes `jj desc` and amendments.
- If the commit message skill is unavailable, stop and tell the user before writing the message or committing.
- Change commits only with jj. Never use `git commit`, `git rebase`, `gt modify`, `gt sync`, `gt restack` or `gt reorder`.
- Never add Claude annotations to commits or PRs. If jj refuses to push a commit because it is private, remove them with `jj desc`.
- Push or submit only when the user asks. Never push or submit with conflicts.
- If a repo has no `.jj`, ask before setting it up.
- Use Graphite only to publish PRs in work repos. A repo is a work repo if a remote URL contains `recogni` or `tensordyne`. Check with `jj git remote list`.
- Use `trunk()` in revsets and `<trunk>` for the trunk bookmark name. Read the name with `jj config get 'revset-aliases."trunk()"'`. For example, `develop@origin` means `<trunk>` is `develop`.

## Important: Automated/Agent Environment

When running as an agent:

1. **Always use `--no-pager`** to prevent commands from opening an interactive pager (like `less`), which will hang the agent:

```bash
# Always use --no-pager on commands that produce output
jj --no-pager log          # NOT: jj log
jj --no-pager diff         # NOT: jj diff
jj --no-pager show <id>    # NOT: jj show <id>
```

2. **Always use `-m` flags** to provide messages inline rather than relying on editor prompts:

```bash
# Always use -m to avoid editor prompts
jj desc -m "message"      # NOT: jj desc
jj squash -m "message"    # NOT: jj squash (which opens editor)
```

Editor-based commands will fail in non-interactive environments.

3. **Verify operations with `jj st`** after mutations (`squash`, `abandon`, `rebase`, `restore`) to confirm the operation succeeded.

## Core Concepts

### The Working Copy is a Commit

In jj, your working directory is always a commit (referenced as `@`). Changes are automatically snapshotted when you run any jj command. There is no staging area.

There is no need to run `jj commit`.

### Commits Are Mutable

**CRITICAL**: Unlike git, jj commits can be freely modified after creation. You can update descriptions, squash changes, rebase, and absorb, all without creating new commits. See "Essential Workflow" below for the recommended working pattern.

### Change IDs vs Commit IDs

- **Change ID**: A stable identifier (like `tqpwlqmp`) that persists when a commit is rewritten. Prefer these when referencing commits
- **Commit ID**: A content hash (like `3ccf7581`) that changes when commit content changes

### Revsets

jj uses a revset language to select commits in commands. Common revsets:

- `@`: the working copy commit
- `@-`: the parent of the working copy
- `::@`: all ancestors of `@`
- `@::`: all descendants of `@`
- `trunk()..@`: commits between trunk and `@` (your branch)
- `bookmarks()`: all commits with bookmarks

Use revsets with `-r` flags: `jj log -r 'trunk()..@'`

## Essential Workflow

### Starting Work: Describe First, Then Code

**Always create your commit message before writing code:**

Validate that you're on a blank revision with `jj st`. If you are not, you should type:

```bash
jj new
```

```bash
# First, describe what you intend to do
jj desc -m "Add user authentication to login endpoint"

# Then make your changes - they automatically become part of this commit
# ... edit files ...

# Check status
jj st
```

### Files that must stay out of commits

- Put temporary notes in `.scratch/`.
- For any other file to exclude, add its path to the file printed by `git rev-parse --git-path info/exclude`, then run `jj file untrack <file>`.

### Creating Atomic Commits

Keep each commit to one logical change. Follow the commit message skill for the header and description.

### Viewing History

```bash
# View recent commits
jj --no-pager log

# View with patches
jj --no-pager log -p

# View specific commit
jj --no-pager show <change-id>

# View diff of working copy (use --git for familiar +/- format)
jj --no-pager diff --git
```

**IMPORTANT: `jj diff` output format**: The default `jj diff` output uses a side-by-side line number format (e.g. `26   26:`) that looks very different from git's `+`/`-` prefix format. This is **normal and correct**. It is NOT corrupted or showing stale content. However, to avoid confusion, **always use `jj diff --git`** to get standard unified diff format with `+`/`-` lines.

### Moving Between Commits

```bash
# Create a new empty commit on top of current
jj new

# Create new commit with message
jj new -m "Commit message"

# Edit an existing commit (working copy becomes that commit)
jj edit <change-id>

# Edit the previous commit
jj prev -e

# Edit the next commit
jj next -e
```

## Refining Commits

### Squashing Changes

Move changes from current commit into its parent:

```bash
# Squash all changes into parent
jj squash
```

**Note**: `jj squash -i` opens an interactive UI and will hang in agent environments. Avoid it.

### Splitting Commits

Pass the paths that should move into a new first commit, plus `-m` for its message:

```bash
# src/search.txt moves into a new commit described "Add search";
# everything else stays in the original commit, which keeps its description
jj split -m "Add search" src/search.txt
```

Without paths, `jj split` opens an interactive diff editor, and without `-m` it opens an editor for the description. Neither works in an agent environment.

### Absorbing Changes

Automatically distribute changes to the commits that last modified those lines:

```bash
# Absorb working copy changes into appropriate ancestor commits
jj absorb
```

### Abandoning Commits

Remove a commit entirely (descendants are rebased to its parent):

```bash
jj abandon <change-id>
```

### Reverting Commits

Undo a commit's changes with a new commit, keeping the original in history. `jj backout` no longer exists; use `jj revert`:

```bash
# Insert a commit that reverts <change-id> directly below the working copy
jj revert -r <change-id> -B @
```

### Undoing Operations

Reverse the last jj operation:

```bash
jj undo
```

This reverts the repository to its state before the previous command. Useful for recovering from mistakes like accidental `abandon`, `squash`, or `rebase`.

Run `jj undo` again to step further back, and `jj redo` to step forward. `jj undo` takes no operation ID. To return to a specific operation, find it in the operation log and restore it:

```bash
jj --no-pager op log
jj op restore <operation-id>
```

### Rebasing Commits

Move commits to a different parent:

```bash
# Rebase current branch onto a destination
jj rebase -o <destination>

# Rebase a specific revision (without descendants) onto a destination
jj rebase -r <change-id> -o <destination>

# Rebase a revision and all its descendants
jj rebase -s <change-id> -o <destination>

# Rebase onto trunk
jj rebase -o 'trunk()'
```

`-o` is short for `--onto`. The older `-d`/`--destination` still works but is deprecated.

### Restoring Files

Discard changes to specific files or restore files from another revision:

```bash
# Discard all uncommitted changes in working copy (restore from parent)
jj restore

# Discard changes to specific files
jj restore path/to/file.txt

# Restore files from a specific revision
jj restore --from <change-id> path/to/file.txt
```

**Quote paths that contain fileset syntax.** jj reads file arguments as [fileset expressions](https://docs.jj-vcs.dev/latest/filesets/). A path with parentheses fails to parse, and a leading `~` means "everything except": `jj restore ~scratch.txt` discards the changes to every file *other than* `scratch.txt`. Wrap such paths as `file:"..."`, in single quotes for the shell:

```bash
jj restore 'file:"docs/notes (draft).md"' 'file:"~scratch.txt"'
```

## Working with Bookmarks (Branches)

Bookmarks are jj's equivalent to git branches:

```bash
# Create a bookmark at current commit
jj bookmark create my-feature -r@

# Move bookmark to a different commit
jj bookmark move my-feature --to <change-id>

# List bookmarks
jj --no-pager bookmark list

# Delete a bookmark
jj bookmark delete my-feature
```

## PRs and stacks

Use one bookmark per PR, normally one commit per PR.

| Task | Command |
|---|---|
| First PR in a new workspace | `jj desc -m "Title"`, then `jj bookmark create <pr> -r @` |
| New PR | `jj new 'trunk()' -m "Title"`, then `jj bookmark create <pr> -r @` |
| Stack on a PR | `jj new <pr> -m "Title"`, then `jj bookmark create <new-pr> -r @` |
| Change a PR's commit | `jj edit <pr>` |
| Add a fix commit | `jj new --insert-after <pr> -m "Fix"`, edit, then `jj bookmark move <pr> --to @` |
| Fetch and restack all | `jj sync` |
| Reorder | `jj rebase -r <pr> --before <other-pr>` |
| Reorder a PR with several commits | `jj rebase -r '<first-commit>::<pr>' --before <other-pr>` |

## Workspaces

A **workspace** is a working copy plus its associated repo. One repo can have multiple workspaces, each with its own working directory and working-copy commit (`@`), all sharing the same commits, operations, and bookmarks. This is jj's equivalent of `git worktree`.

Useful for running a long build or test in one workspace while editing in another. Consult the [official docs](https://docs.jj-vcs.dev/latest/working-copy/#workspaces) for anything beyond the basics below.

### Parallel work

1. Run `jj --no-pager workspace list` first and tell the user about leftover workspaces. Never delete a workspace you didn't create without asking.
2. Create one workspace per task with `jj task <name>`, or `jj task <name> <pr>` to start from a PR. The workspace goes in `~/.herdr/worktrees/<repo>/<name>` and appears in Herdr. Never use `git worktree` or Herdr's own "new worktree".

- **JavaScript:** Install with pnpm or Bun, never npm or Yarn. pnpm and Bun share packages between folders.
- **Rust:** Keep the kache wrapper on. Never share a `target` folder between workspaces. If a `target` folder we keep exceeds 30 GB, ask the user before cleaning it. After approval, run `cargo clean --profile dev` only when no build or test is running.
- **Sync:** `jj sync` also moves commits in other workspaces. Run `jj workspace update-stale` in each affected workspace.
- **Testing PRs together:** Use `jj new <pr-a> <pr-b>`. Never publish that commit. Move a fix into its PR with `jj squash --into <pr-a> <file>`.

When the task ends:

1. Run `jj st` in the workspace so jj saves the last edits.
2. Tell the user about ignored files worth keeping before deleting them.
3. From the main repo, run `jj workspace forget <name>`.
4. Find the Herdr workspace ID with `herdr workspace list`.
5. Close it with `herdr workspace close <id>`.
6. Delete `~/.herdr/worktrees/<repo>/<name>`.

### Common commands

```bash
# Inspect
jj --no-pager workspace list
jj workspace root [--name <ws>]

# Rename current workspace
jj workspace rename <new-name>
```

In `jj log`, each workspace's `@` appears as `<workspace-name>@`.

### Key semantics

- **Isolation by default.** `jj task` gives the new workspace its own fresh empty commit; workspaces don't start out sharing `@`, and on-disk files are never live-mirrored between them.
- **Propagation at command boundaries.** Each jj command snapshots the current workspace's files and reads the op log, so it sees commits/bookmarks made by other workspaces. There is no filesystem watcher.
- **Stale working copy.** If another workspace rewrites this workspace's `@` (e.g. via `jj squash`, `rebase`, `abandon`), jj refuses commands here until you run `jj workspace update-stale`. Same recovery path if a command was interrupted mid-update.
- **Shared `@` is sharp-edged.** `jj edit <id>` lets two workspaces point at the same change without warning. When one mutates it, the other goes stale; if the stale one had un-snapshotted edits, `update-stale` preserves them as a **divergent commit** (same change ID, shown as `xyz??` in `jj log`) that you must resolve. Avoid sharing `@` unless both workspaces are read-only.

### Agent guidance

- Always pass `--no-pager` to `jj workspace list`.
- Don't `jj edit` a change another workspace already has as its `@`. This is the main cause of accidental divergence.
- Don't `rm -rf` a workspace directory without also running `jj workspace forget <name>`.

## Git Integration

### Working with Existing Git Repos

```bash
# Clone a git repository
jj git clone <url>
```

### Setup, once per repo

1. After the user agrees to set up an existing Git repo without `.jj`, run `jj git init --colocate`.
2. If the trunk is wrong, run `jj config set --repo 'revset-aliases."trunk()"' <trunk>@origin`.
3. Run `jj bookmark track <trunk> --remote=origin`.
4. In work repos only, run `gt init --trunk <trunk>`.

### Fetching Remote Changes

```bash
# Fetch all branches from the default remote
jj git fetch

# Fetch from a specific remote
jj git fetch --remote <remote-name>

# Fetch specific branches
jj git fetch -b <branch-name>
```

Use `jj sync` to fetch and restack all work onto `trunk()`.

### Publish

**Before pushing or submitting, ensure:**

1. Your bookmark points to the correct commit. Bookmarks don't auto-advance like git branches.
2. The commits are refined and atomic.
3. The user has explicitly requested the push or submission.
4. The changes you intend to publish have no conflicts.

If no bookmark exists for your changes, create one with `jj bookmark create <pr> -r @`. To update an existing bookmark, use `jj bookmark move <pr> --to @`. In a stack, advancing the nearest bookmark can move the lower PR's bookmark onto the new commit.

If `@` is an empty working-copy commit, as it is after `jj commit` or `jj new`, your work ends at `@-`. Target `@-` instead of `@` when creating or moving the bookmark. jj refuses to push a commit without a description.

**Work repos:**

1. Preview the submission with `jj submit --no-interactive --dry-run`.
2. Submit with `jj submit --no-interactive`. It updates the PR parents, so never run `gt track` by hand.

**Personal repos:** Ask the user which option to use if they didn't specify.

- **Trunk:** `jj bookmark move <trunk> --to @`, then `jj git push -b <trunk>`.
- **Branch:** `jj git push -b <pr>`.
- **PR:** Push the branch, then run `gh pr create --head <pr> --base <trunk>`.

## Handling Conflicts

jj allows committing conflicts. You can resolve them later:

```bash
# View conflicts
jj st
```

**Agent conflict resolution**: Do not use `jj resolve` (interactive). Instead, edit the conflicted files directly to remove conflict markers, then run `jj st` to verify resolution.

## Preserving Commit Quality

**IMPORTANT**: Because commits are mutable, always refine them before considering work done:

1. **Review your commit**: `jj --no-pager show @` or `jj --no-pager diff --git`
2. **Is it atomic?** One logical change per commit
3. **Does the message follow the commit message skill?** Check both the header and description against the final changes.
4. **Are there unrelated changes?** Use `jj split -m "message" <paths>` to move them into their own commit
5. **Should changes be elsewhere?** Use `jj squash` or `jj absorb`

## Quick Reference

| Action | Command |
|--------|---------|
| Describe commit | `jj desc -m "message"` |
| View status | `jj st` |
| View log | `jj --no-pager log` |
| View diff | `jj --no-pager diff --git` |
| New commit | `jj new -m "message"` (use `jj st` first; skip if `@` is empty) |
| Edit commit | `jj edit <id>` |
| Squash to parent | `jj squash` |
| Split by path | `jj split -m "message" <paths>` |
| Auto-distribute | `jj absorb` |
| Rebase | `jj rebase -o <destination>` |
| Abandon commit | `jj abandon <id>` |
| Revert commit | `jj revert -r <id> -B @` |
| Undo last operation | `jj undo` |
| Return to an operation | `jj op restore <operation-id>` |
| Restore files | `jj restore [paths]` |
| Create bookmark | `jj bookmark create <name>` |
| Fetch remote | `jj git fetch` |
| Fetch and restack all | `jj sync` |
| Move PR bookmark before pushing | `jj bookmark move <pr> --to @` (`--to @-` if `@` is empty) |
| Push personal bookmark | `jj git push -b <name>` |
| Submit work PRs | `jj submit --no-interactive --dry-run`, then `jj submit --no-interactive` |
| Add task workspace | `jj task <name>` or `jj task <name> <pr>` |
| List workspaces | `jj --no-pager workspace list` |
| Remove task workspace | Follow [Parallel work](#parallel-work) |
| Fix stale working copy | `jj workspace update-stale` |

## Best Practices Summary

1. **Describe first**: Set the commit message before coding
2. **One change per commit**: Keep commits atomic and focused
3. **Use change IDs**: They're stable across rewrites
4. **Refine commits**: Leverage mutability for clean history
5. **Embrace the workflow**: No staging area, no stashing - just commits
