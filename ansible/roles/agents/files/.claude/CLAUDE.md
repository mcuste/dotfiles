# Version control

- Load the `jujutsu` skill first for all version control.
- Always use the commit message skill to write or revise both the header and description of every Git or Jujutsu commit. This includes `jj desc` and amendments.
- If the commit message skill is unavailable, stop and tell the user before writing the message or committing.

# Temporary documents

- Always put temporary notes, plans, drafts, and reports in `.scratch/` at the root of the current Git or Jujutsu checkout. Create the directory only when needed.
- Keep `.scratch/` out of version control. Do not stage, track, or commit its contents.
