#!/usr/bin/env bash
# Remove Claude annotations from a commit message.
# With a file: edit it. Without: read stdin, write stdout.
set -euo pipefail

annotations='^[[:space:]]*Co-Authored-By:.*(Claude([^[:alnum:]_]|$)|@anthropic\.com)'
annotations+='|^[[:space:]]*Claude-Session:'
annotations+='|^[^[:alnum:]]*Generated (with|by) \[?Claude([^[:alnum:]_]|$)'

message=$(cat "${1:-/dev/stdin}")
{ grep -viE "$annotations" <<<"$message" || true; } | git stripspace >"${1:-/dev/stdout}"
