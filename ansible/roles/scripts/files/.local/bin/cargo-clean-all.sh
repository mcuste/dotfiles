#!/bin/bash
# Run `cargo clean` in every Cargo workspace root of the current repository.
#
# Usage: cargo-clean-all.sh [-n] [-s] [DIR]
#   -n   dry run: show what cargo would remove
#   -s   also clean $CARGO_TARGET_DIR when it lives outside the repository
#   DIR  directory to scan (default: the enclosing git repository, else $PWD)
set -euo pipefail

dry_run=()
clean_outside_shared=false
while getopts 'nsh' opt; do
    case "$opt" in
        n) dry_run=(--dry-run) ;;
        s) clean_outside_shared=true ;;
        h) sed -n '2,7s/^# \{0,1\}//p' "$0"; exit 0 ;;
        *) sed -n '4s/^# //p' "$0" >&2; exit 2 ;;
    esac
done
shift $((OPTIND - 1))

if [[ $# -gt 0 ]]; then
    scan_root="$1"
else
    scan_root="$(git rev-parse --show-toplevel 2>/dev/null || pwd)"
fi
scan_root="$(cd "$scan_root" && pwd -P)"

# Candidates are manifests with a lockfile or a build directory next to them;
# each one is then resolved to its workspace root so members are not cleaned twice.
roots="$(
    find "$scan_root" \
        \( -name target -o -name node_modules -o -name .git -o -name buck-out \) -prune \
        -o -name Cargo.toml -print |
        while IFS= read -r manifest; do
            dir="$(dirname "$manifest")"
            [[ -e "$dir/Cargo.lock" || -e "$dir/target/CACHEDIR.TAG" ]] || continue
            cargo locate-project --workspace --message-format plain \
                --manifest-path "$manifest" 2>/dev/null ||
                echo "skipping $manifest: cargo cannot load it" >&2
        done | sort -u
)"

if [[ -z "$roots" ]]; then
    echo "No Cargo workspace roots found under $scan_root" >&2
    exit 1
fi

clean() {
    # ${dry_run[@]+...} keeps bash 3.2 happy when the array is empty under `set -u`.
    cargo clean --manifest-path "$1" ${dry_run[@]+"${dry_run[@]}"} ||
        echo "cargo clean failed for $1" >&2
}

# Workspace-local build directories. CARGO_TARGET_DIR is unset here, otherwise
# cargo would redirect every one of these runs to the shared directory.
while IFS= read -r manifest; do
    echo "==> ${manifest%/Cargo.toml}"
    (unset CARGO_TARGET_DIR; clean "$manifest")
done <<<"$roots"

# The shared build directory, once.
if [[ -n "${CARGO_TARGET_DIR:-}" && -d "$CARGO_TARGET_DIR" ]]; then
    shared="$(cd "$CARGO_TARGET_DIR" && pwd -P)"
    if [[ "$shared" == "$scan_root"/* ]] || $clean_outside_shared; then
        echo "==> $shared (CARGO_TARGET_DIR)"
        clean "$(head -n 1 <<<"$roots")"
    else
        echo "Skipped CARGO_TARGET_DIR=$shared: outside $scan_root, pass -s to clean it" >&2
    fi
fi
