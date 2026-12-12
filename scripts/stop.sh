#!/usr/bin/env bash
# Stop what scripts/start.sh started.
#
#   scripts/stop.sh [--db] [--help]
#
# Stops the UI and the API (SIGTERM, then SIGKILL after 10 seconds). With --db it also stops the
# PostGIS container; the container is stopped, not removed. Safe to run when nothing is running.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
RUN_DIR="${RUN_DIR:-$ROOT/.run}"

stop_db=0
for arg in "$@"; do
  case "$arg" in
    --db) stop_db=1 ;;
    -h | --help)
      sed -n '2,7p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'
      exit 0
      ;;
    *)
      echo "unknown option: $arg (try --help)" >&2
      exit 2
      ;;
  esac
done

stop_one() { # stop_one <name>
  local name="$1" pidfile="$RUN_DIR/$1.pid"
  if [ ! -f "$pidfile" ]; then
    echo "$name: not running"
    return 0
  fi
  local pid
  pid="$(cat "$pidfile")"
  if kill -0 "$pid" 2> /dev/null; then
    kill "$pid" 2> /dev/null || true
    local waited=0
    while kill -0 "$pid" 2> /dev/null && [ "$waited" -lt 10 ]; do
      sleep 1
      waited=$((waited + 1))
    done
    if kill -0 "$pid" 2> /dev/null; then
      kill -9 "$pid" 2> /dev/null || true
      echo "$name: did not exit, killed (pid $pid)"
    else
      echo "$name: stopped (pid $pid)"
    fi
  else
    echo "$name: not running (stale pid file removed)"
  fi
  rm -f "$pidfile"
}

stop_one ui
stop_one api

if [ "$stop_db" -eq 1 ]; then
  if command -v docker > /dev/null 2>&1; then
    (cd "$ROOT" && docker compose stop db)
  else
    echo "db: docker not found, nothing to stop"
  fi
fi
