#!/usr/bin/env bash
# PreToolUse hook: block Claude from writing secret-looking files.
# Covers Edit/Write (tool_input.file_path) and Bash (tool_input.command).
# Exit 2 = block (message goes to Claude); exit 0 = allow.
# Fails closed: if jq is missing the hook blocks instead of silently allowing.
set -euo pipefail

if ! command -v jq >/dev/null 2>&1; then
  echo "Blocked: jq is required by the secret-file hook but was not found on PATH." 1>&2
  exit 2
fi

input="$(cat)"
file_path="$(printf '%s' "$input" | jq -r '.tool_input.file_path // empty')"
command_text="$(printf '%s' "$input" | jq -r '.tool_input.command // empty')"

# Returns 0 when the path looks like a file that holds secrets.
is_secret_path() {
  case "$1" in
    # Placeholder templates are meant to be committed.
    *.env.example|*.env.sample|*.env.template) return 1 ;;
    *.env|*.env.*|*secrets*|*credentials*|*mapbox*key*|*.pem|*.key) return 0 ;;
    *) return 1 ;;
  esac
}

block() {
  echo "Blocked: '$1' looks like a secrets file. Edit it by hand if this is intentional." 1>&2
  exit 2
}

# Edit / Write
if [[ -n "$file_path" ]]; then
  if is_secret_path "$file_path"; then
    block "$file_path"
  fi
  exit 0
fi

# Bash: only inspect commands that can write, so reads such as `cat .env.example` pass.
if [[ -n "$command_text" ]]; then
  # Drop fd redirects like 2>&1 so they are not mistaken for file redirects.
  cleaned="$(printf '%s' "$command_text" | sed -E 's/[0-9]*>&[0-9-]+//g')"
  write_pattern='>|(^|[[:space:];|&])(tee|cp|mv|install|ln|dd|truncate|touch)([[:space:]]|$)|sed[[:space:]]+(-[A-Za-z-]*[[:space:]]+)*-[A-Za-z]*i|perl[[:space:]]+-[A-Za-z]*i'
  if printf '%s' "$cleaned" | grep -Eq "$write_pattern"; then
    set -f # no glob expansion while splitting tokens
    tokens="$(printf '%s' "$cleaned" | tr ';|&<>()"`=' ' ' | tr "'" ' ')"
    for token in $tokens; do
      if is_secret_path "$token"; then
        set +f
        block "$token"
      fi
    done
    set +f
  fi
fi

exit 0
