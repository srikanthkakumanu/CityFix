#!/usr/bin/env bash
# Start CityFix for local development: PostGIS and the observability stack (Docker), the API
# (uvicorn) and the UI (Vite). The API sends metrics and traces to the local collector, so
# Grafana shows them right away.
#
#   scripts/start.sh [--no-db] [--no-ui] [--no-observability] [--help]
#
# Processes run in the background; their pids and logs are in .run/ (override with RUN_DIR).
# Stop them with scripts/stop.sh. Nothing here is read from a file: configuration comes from
# the environment, and the only value generated for you is a throwaway signing key for this run.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
RUN_DIR="${RUN_DIR:-$ROOT/.run}"
API_HOST="${API_HOST:-127.0.0.1}"
API_PORT="${API_PORT:-8000}"
UI_PORT="${UI_PORT:-5173}"
WAIT_SECONDS="${WAIT_SECONDS:-60}"

start_db=1
start_ui=1
start_obs=1
for arg in "$@"; do
  case "$arg" in
    --no-db) start_db=0 ;;
    --no-ui) start_ui=0 ;;
    --no-observability | --no-obs) start_obs=0 ;;
    -h | --help)
      sed -n '2,11p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'
      echo
      echo "Environment (all optional):"
      echo "  DATABASE_URL     default postgresql://postgres@localhost:5433/cityfix_test (local PostGIS)"
      echo "  JWT_SIGNING_KEY  at least 32 bytes; a random one is generated for this run if unset"
      echo "                   (sessions then end when you restart)"
      echo "  COOKIE_SECURE    default false for local http; the API default is true"
      echo "  MAPBOX_API_KEY, FIRST_ADMIN_USERNAME, FIRST_ADMIN_PASSWORD, OTEL_EXPORTER_OTLP_ENDPOINT"
      echo "  OTEL_EXPORTER_OTLP_ENDPOINT  default http://localhost:4318 (the local collector)"
      echo "  API_HOST, API_PORT (8000), UI_PORT (5173), RUN_DIR, WAIT_SECONDS (60)"
      echo "  VITE_MAPBOX_PUBLIC_TOKEN  public map token for the UI (never the server-side key)"
      exit 0
      ;;
    *)
      echo "unknown option: $arg (try --help)" >&2
      exit 2
      ;;
  esac
done

need() {
  command -v "$1" > /dev/null 2>&1 || {
    echo "missing required command: $1" >&2
    exit 1
  }
}

alive() { [ -f "$1" ] && kill -0 "$(cat "$1")" 2> /dev/null; }

wait_for() { # wait_for <description> <pid-file> <command...>
  local what="$1" pidfile="$2"
  shift 2
  local waited=0
  until "$@" > /dev/null 2>&1; do
    if ! alive "$pidfile"; then
      echo "$what exited during start-up; last log lines:" >&2
      tail -n 20 "$RUN_DIR/$(basename "$pidfile" .pid).log" >&2 || true
      return 1
    fi
    if [ "$waited" -ge "$WAIT_SECONDS" ]; then
      echo "$what did not become ready within ${WAIT_SECONDS}s" >&2
      return 1
    fi
    sleep 1
    waited=$((waited + 1))
  done
}

mkdir -p "$RUN_DIR"
cd "$ROOT"
need curl
need uv
{ [ "$start_db" -eq 1 ] || [ "$start_obs" -eq 1 ]; } && need docker
[ "$start_ui" -eq 1 ] && need npm

# --- database ---------------------------------------------------------------------------------
if [ "$start_db" -eq 1 ]; then
  echo "Starting PostGIS on localhost:5433 ..."
  docker compose up -d --wait db
fi

# --- observability stack ------------------------------------------------------------------------
wait_http() { # wait_http <description> <url>
  local waited=0
  until curl -fs "$2" > /dev/null 2>&1; do
    if [ "$waited" -ge "$WAIT_SECONDS" ]; then
      echo "$1 did not become ready within ${WAIT_SECONDS}s ($2)" >&2
      exit 1
    fi
    sleep 1
    waited=$((waited + 1))
  done
}

if [ "$start_obs" -eq 1 ]; then
  echo "Starting Grafana, Prometheus, Tempo and the collector ..."
  docker compose --profile observability up -d
  wait_http "the collector" "http://localhost:13133/"
  wait_http "Prometheus" "http://localhost:9090/-/ready"
  wait_http "Grafana" "http://localhost:3000/api/health"
  # Send telemetry to the local collector, and export often enough to watch it live.
  export OTEL_EXPORTER_OTLP_ENDPOINT="${OTEL_EXPORTER_OTLP_ENDPOINT:-http://localhost:4318}"
  export OTEL_METRIC_EXPORT_INTERVAL="${OTEL_METRIC_EXPORT_INTERVAL:-5000}"
fi

# --- configuration ----------------------------------------------------------------------------
export DATABASE_URL="${DATABASE_URL:-postgresql://postgres@localhost:5433/cityfix_test}"
export COOKIE_SECURE="${COOKIE_SECURE:-false}"
if [ -z "${JWT_SIGNING_KEY:-}" ]; then
  need openssl
  JWT_SIGNING_KEY="$(openssl rand -base64 48)"
  export JWT_SIGNING_KEY
  echo "JWT_SIGNING_KEY not set: using a random key for this run (sessions end on restart)."
fi

# --- API --------------------------------------------------------------------------------------
if alive "$RUN_DIR/api.pid"; then
  echo "API already running (pid $(cat "$RUN_DIR/api.pid"))."
else
  echo "Installing Python dependencies ..."
  uv sync --quiet
  echo "Starting the API on http://$API_HOST:$API_PORT ..."
  nohup "$ROOT/.venv/bin/uvicorn" cityfix.interface.main:create --factory \
    --host "$API_HOST" --port "$API_PORT" > "$RUN_DIR/api.log" 2>&1 &
  echo $! > "$RUN_DIR/api.pid"
  wait_for "the API" "$RUN_DIR/api.pid" curl -fs "http://$API_HOST:$API_PORT/health/ready" || {
    "$ROOT/scripts/stop.sh" > /dev/null 2>&1 || true
    exit 1
  }
fi

# --- UI ---------------------------------------------------------------------------------------
if [ "$start_ui" -eq 1 ]; then
  if alive "$RUN_DIR/ui.pid"; then
    echo "UI already running (pid $(cat "$RUN_DIR/ui.pid"))."
  else
    if [ ! -d "$ROOT/ui/node_modules" ]; then
      echo "Installing UI dependencies ..."
      (cd "$ROOT/ui" && npm ci --silent)
    fi
    echo "Starting the UI on http://localhost:$UI_PORT ..."
    (
      cd "$ROOT/ui"
      export VITE_DEV_API_TARGET="http://$API_HOST:$API_PORT"
      nohup ./node_modules/.bin/vite --port "$UI_PORT" --strictPort > "$RUN_DIR/ui.log" 2>&1 &
      echo $! > "$RUN_DIR/ui.pid"
    )
    wait_for "the UI" "$RUN_DIR/ui.pid" curl -fs "http://localhost:$UI_PORT/" || {
      "$ROOT/scripts/stop.sh" > /dev/null 2>&1 || true
      exit 1
    }
  fi
fi

echo
echo "CityFix is running."
echo "  API   http://$API_HOST:$API_PORT   (docs: /docs, readiness: /health/ready)"
[ "$start_ui" -eq 1 ] && echo "  UI    http://localhost:$UI_PORT"
[ "$start_obs" -eq 1 ] && echo "  Grafana     http://localhost:3000   (dashboard: CityFix overview; traces: Explore > Tempo)"
[ "$start_obs" -eq 1 ] && echo "  Prometheus  http://localhost:9090"
echo "  logs  $RUN_DIR/api.log, $RUN_DIR/ui.log"
echo "  stop  scripts/stop.sh   (add --db, --obs or --all to stop the containers too)"
