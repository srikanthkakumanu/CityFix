#!/usr/bin/env bash
# PostToolUse hook: format an edited UI source file with the UI project's own Prettier.
# No-op until ui/ exists and its dependencies are installed, so it is safe to register now.
# Never blocks: formatting problems are reported on stderr and the hook exits 0.
set -uo pipefail

command -v jq >/dev/null 2>&1 || exit 0
file_path="$(jq -r '.tool_input.file_path // empty')"
[[ -z "$file_path" ]] && exit 0

case "$file_path" in
  */ui/*.ts|*/ui/*.tsx|*/ui/*.css|*/ui/*.json) ;;
  ui/*.ts|ui/*.tsx|ui/*.css|ui/*.json) ;;
  *) exit 0 ;;
esac
case "$file_path" in
  */node_modules/*|*/dist/*|*/package-lock.json) exit 0 ;;
esac

root="${CLAUDE_PROJECT_DIR:-$(pwd)}"
[[ -d "$root/ui/node_modules/.bin" ]] || exit 0

(cd "$root/ui" && npx --no-install prettier --write "$file_path") >/dev/null 2>&1 \
  || echo "format-ui: prettier could not format $file_path" 1>&2
exit 0
