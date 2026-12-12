# CityFix

CityFix lets residents report potholes, broken streetlights and other city issues, and routes
them to repair crews by priority.

**Status: implemented, not yet deployed.** The backend (`cityfix/`), the React UI (`ui/`), the
Dockerfile and the test suites exist and pass locally. The repo also holds the Claude Code harness
(rules, hook, skill, subagents, MCP server, plugin) and the policy documents the service implements.
What is still open (CI first run, branch protection, alerts as code, approvals) is tracked in
[TASK.md](TASK.md).

## Run it locally
```
scripts/start.sh     # PostGIS, Grafana + Prometheus + Tempo + collector, the API (:8000), the UI (:5173)
scripts/stop.sh      # stop the UI and the API; add --db, --obs or --all to stop the containers as well
```
Metrics and traces are collected locally: open **Grafana at http://localhost:3000** (dashboard
"CityFix overview", traces under Explore > Tempo). Details in
[docs/MONITORING.md](docs/MONITORING.md#local-observability-stack-docker-compose).

`start.sh` needs Docker, uv, npm, curl and openssl. Options: `--no-db` (use a database you already
run), `--no-ui`, `--no-observability` (skip Grafana and the rest). It waits until `/health/ready` answers, then prints the URLs. Pids and logs go to
`.run/` (git-ignored): `.run/api.log` and `.run/ui.log`. If `JWT_SIGNING_KEY` is not set, it
generates a random key for that run, so sessions end when you restart; set your own key to keep
them. Create the first administrator by setting `FIRST_ADMIN_USERNAME` and `FIRST_ADMIN_PASSWORD`
before starting (it does nothing once an admin exists). Run `scripts/start.sh --help` for every
environment variable.

The same steps by hand, and the test commands:
```
docker compose up -d --wait        # PostGIS on localhost:5433
uv sync
uv run uvicorn cityfix.interface.main:create --factory --reload   # API on :8000
cd ui && npm ci && npm run dev     # UI on :5173, proxies the API
uv run pytest                      # backend and harness tests (integration needs the database above)
cd ui && npm run typecheck && npm run lint && npm run test:unit && npm run test:integration
```
The API needs `DATABASE_URL` and `JWT_SIGNING_KEY` (at least 32 random bytes) in the environment.
Jobs: `uv run python -m cityfix.interface.jobs purge|rescore`. The UI's API types come from
`ui/openapi.json`; after changing a route run `uv run python tools/export_openapi.py`, then
`npm run gen:api` in `ui/`.

## Stack (target)
- Backend: Python 3.15.x, FastAPI, packages managed with [uv](https://docs.astral.sh/uv/)
- UI: TypeScript + React (see [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md))
- Testing: unit tests and integration tests for the whole project (backend, UI and harness tooling), pytest on the Python side; rules in [docs/policies/testing-rules.md](docs/policies/testing-rules.md)
- Auth: JWT, user sign up with username and a password of at least 8 characters, login, logout, roles and password reset ([docs/SECURITY.md](docs/SECURITY.md#authentication-and-passwords))
- Monitoring: structured logs, metrics, traces, health checks and alerts for backend and UI ([docs/MONITORING.md](docs/MONITORING.md))
- Postgres + PostGIS for issue geolocation
- Domain-Driven Design, four layers, dependencies pointing inward only
- Docker image, deployed on AWS ECS

## License
MIT. See [LICENSE](LICENSE).

## Repository map
| Path | What it is |
|---|---|
| [CLAUDE.md](CLAUDE.md) | Rules every Claude Code session loads: architecture, "do not" list, working files |
| [PROJECT.md](PROJECT.md) | Harness charter: purpose, guarantees, non-goals, glossary |
| [PLAN.md](PLAN.md) | Incident → control → proof map. Read before changing the harness |
| [TASK.md](TASK.md) | Board of controls. Ticked only after the proof command passes |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | The four layers, import rules, planned package tree |
| [docs/HARNESS.md](docs/HARNESS.md) | Each control: mechanism, proof, known gaps, troubleshooting |
| [docs/UI-REQUIREMENTS.md](docs/UI-REQUIREMENTS.md) | Draft requirements for a polished UI and advanced features for visitors, residents, crew and admins |
| [docs/MONITORING.md](docs/MONITORING.md) | Application monitoring requirements: logs, metrics, traces, health, alerts |
| [docs/SECURITY.md](docs/SECURITY.md) | Secret handling and what the harness does and does not cover |
| [docs/policies/](docs/policies/) | Triage, data-retention and testing rules (the source of truth) |
| `cityfix/` | The backend: `domain`, `application`, `infrastructure`, `interface` (FastAPI) |
| `ui/` | TypeScript + React front end for residents and repair crews |
| `deploy/`, `Dockerfile`, `docker-compose.yml` | ECS task definition template, image, local database |
| `scripts/` | `start.sh` and `stop.sh` to run the whole stack locally |
| `deploy/observability/` | Local collector, Prometheus, Tempo and Grafana configuration and dashboard |
| `.claude/` | Project settings, hooks and the secret-blocking script |
| `.claude-plugin/` | `cityfix-toolkit` plugin manifest and marketplace |
| `agents/`, `skills/`, `hooks/`, `mcp/` | The plugin's reviewer and test-writer agents, priority-scoring skill, hook and MCP config |
| `.mcp.json` | Project-scoped MCP servers: `github`, `cityfix-docs-rag` |
| `tools/cityfix-docs-rag/` | Policy search MCP server (term-frequency keyword search, MCP Python SDK 2.0) |
| `pyproject.toml`, `uv.lock` | The uv project: Python 3.15, `mcp` 2.x, pytest, ruff |
| `tests/` | Pytest suites; `tests/harness/` tests the harness itself |
| `.github/workflows/ci.yml` | CI: secret scan, lint, unit and integration tests, UI and image jobs when those exist |

## Getting started
1. Copy `.env.example` to `.env` and fill in **sandbox** values. `.env` is gitignored and the
   project does not load it automatically: export the variables in your shell
   (`MAPBOX_API_KEY`, `GITHUB_TOKEN`, `DOCS_DIR`).
2. Install [uv](https://docs.astral.sh/uv/) (`brew install uv`), then run `uv sync`. It manages
   Python 3.15.x, the virtual environment and dependencies, including the policy server's
   `mcp>=2,<3` (MCP Python SDK 2.0).
3. Run the harness tests: `uv run pytest` (or `-m unit` / `-m integration`), and lint with
   `uv run ruff check .` and `uv run ruff format --check .`.
4. Install the team setup: `/plugin install cityfix-toolkit@civic-platform-marketplace`.
5. Check the harness in Claude Code: `/hooks` (PreToolUse on Edit|Write|Bash), `/agents` (two
   CityFix agents), `/mcp` (`cityfix-docs-rag` connected, `get_stats` reports 3 documents).
6. Local database: Postgres + PostGIS in Docker on **port 5433** (not 5432).

## Working rules in one paragraph
Never inline a credential. Never hand-compute a priority score: use the `issue-priority-scorer`
skill. Look up triage and retention rules through `cityfix-docs-rag` or read `docs/policies/`.
Keep `cityfix/domain` and `cityfix/application` free of fastapi, pydantic and psycopg. After any
change under those two layers, run the `cityfix-issue-reviewer` subagent.

See [docs/HARNESS.md](docs/HARNESS.md) for how each of those is enforced.
