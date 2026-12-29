#!/usr/bin/env bash
# Fetch, move all my stacks onto trunk, drop merged PRs.
set -euo pipefail

jj git fetch
jj rebase -s 'roots(trunk()..mutable())' -o 'trunk()' --skip-emptied
