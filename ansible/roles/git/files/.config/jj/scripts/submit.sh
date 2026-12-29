#!/usr/bin/env bash
# Work repos: tell Graphite the order of the stack, then submit it.
set -euo pipefail

names() {
  jj log --no-pager --no-graph --reversed -r "$1" \
    -T 'local_bookmarks.map(|b| b.name()).join("\n") ++ "\n"'
}

case "$(jj git remote list | awk '$1 == "origin" {print $2}')" in
*recogni* | *tensordyne*) ;;
*)
  echo "Not a work repo. Use: jj git push -b <bookmark>" >&2; exit 1
  ;;
esac

trunk=$(jj config get 'revset-aliases."trunk()"')
if [[ $trunk != *@origin ]]; then
  echo 'Set revset-aliases."trunk()" to <trunk>@origin before submitting.' >&2
  exit 1
fi
trunk=${trunk%@origin}
stack='(trunk()..(@ | @::))'

conflicts=$(jj log --no-pager --no-graph -r "$stack & conflicts()" -T 'commit_id')
if [ -n "$conflicts" ]; then
  echo "Fix these conflicts first:" >&2
  jj log --no-pager --no-graph -r "$stack & conflicts()" >&2
  exit 1
fi

prs=$(names "$stack & bookmarks()")
if [ -z "$prs" ]; then
  echo "No bookmarks in this stack. Use: jj bookmark create <name> -r <commit>" >&2
  exit 1
fi

# Start from trunk, so a reordered stack never points at itself.
for pr in $prs; do
  gt track "$pr" --parent "$trunk" --no-interactive --quiet
done
for pr in $prs; do
  parent=$(names "heads((trunk()..\"$pr\"-) & bookmarks())")
  gt track "$pr" --parent "${parent:-$trunk}" --no-interactive --quiet
  echo "$pr -> ${parent:-$trunk}"
done

for top in $(names "heads($stack & bookmarks())"); do
  gt submit --branch "$top" "$@"
done
