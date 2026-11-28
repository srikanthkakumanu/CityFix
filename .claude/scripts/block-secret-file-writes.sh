#!/usr/bin/env bash
set -euo pipefail
file_path="$(jq -r '.tool_input.file_path // empty')"
if [[ -z "$file_path" ]]; then
  exit 0
fi
case "$file_path" in
  *.env|*.env.*|*secrets*|*credentials*|*mapbox*key*)
    echo "Blocked: '$file_path' looks like a secrets file. Edit it by hand if this is intentional." 1>&2
    exit 2
    ;;
  *) exit 0 ;;
esac
