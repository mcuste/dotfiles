#!/usr/bin/env bash
# Create a workspace for a task and show it in Herdr.
set -euo pipefail

task=${1:?Usage: jj task <name> [revision]}
case "$task" in
/* | .. | ../* | */.. | */../*)
  echo "Use a relative task name without .." >&2; exit 1
  ;;
esac
main=$(dirname "$(git rev-parse --path-format=absolute --git-common-dir)")
folder="$HOME/.herdr/worktrees/$(basename "$main")/$task"

mkdir -p "$(dirname "$folder")"
jj workspace add --name "$task" -r "${2:-trunk()}" "$folder"
herdr worktree open --cwd "$main" --path "$folder" --label "$task" --no-focus >/dev/null ||
  echo "Created $folder, but could not open it in Herdr." >&2
