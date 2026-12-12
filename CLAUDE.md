## Project context
@PROJECT.md

## Architecture
Python 3.15.x / FastAPI service. Postgres with PostGIS for issue geolocation.
Domain-Driven Design in four layers under cityfix/ (domain, application, infrastructure, interface),
dependencies pointing inward only. Packaged as a Docker image, deployed on AWS ECS.
Layer rules and planned tree: docs/ARCHITECTURE.md. The cityfix/ package and ui/ exist; commands to run them are in README.md.
Auth: JWT; sign up with username and a password of at least 8 characters, login, logout; self sign-up creates residents
only, and an admin assigns crew and admin; only an admin can reset a password, to the standard value 123, which forces a
change; reporting requires login. Details and remaining risk: docs/SECURITY.md (Roles, Password reset).
UI: TypeScript + React app under ui/ (Vite, strict TS, npm, Vitest + React Testing Library + MSW, Mapbox GL JS), talking to the FastAPI service over HTTP only. Draft requirements for its look and advanced features: docs/UI-REQUIREMENTS.md.
Monitoring: the app must be observable (logs, metrics, traces, health checks, alerts); docs/MONITORING.md.
Testing: the whole project (backend, UI and harness tooling) needs unit tests and integration tests;
rules, layout and definition of done in docs/policies/testing-rules.md.

## Do not
- Do not commit a real Mapbox/GIS API key — read MAPBOX_API_KEY from the environment, never inline.
- Do not change the issue-priority formula without running tests/test_priority.py first.
- Do not import fastapi, pydantic or psycopg from cityfix/domain/ or cityfix/application/.
- Do not bake a key into a Dockerfile, compose file or ECS task definition: ENV and secret values come from the environment.
- Do not put a secret in UI code or in a build-time variable: anything bundled into ui/ is public. Only the restricted public map token (VITE_MAPBOX_PUBLIC_TOKEN, never committed) may reach the browser, and ui/ must never reference MAPBOX_API_KEY.
- Do not compute priority scores or escalation in the UI: display what the API returns.
- Do not use `any`, `@ts-ignore` or `@ts-nocheck` in ui/ without a comment explaining why.
- Do not store, log, return or commit a plaintext password. Hash passwords in infrastructure behind a port, and never write your own crypto.
- Do not let self sign-up create a crew or admin account, let a non-admin reset a password, or commit a default admin account.
- Do not accept the standard reset value (123) as a user-chosen password, define it in more than one place, or let a must-change account reach any route except change-password.
- Do not commit or log the JWT signing key; read it from the environment. Do not import a JWT library in cityfix/domain/ or cityfix/application/.
- Do not rely on the UI for authorization: enforce roles on the server for every protected route.
- Do not log reporter contact info, credentials or MAPBOX_API_KEY, or put them in metric labels or trace attributes.
- Do not import a logging, metrics or tracing library in cityfix/domain/ or cityfix/application/: emit events through a port.
- Do not call a change done without unit tests and, where it crosses a boundary, integration tests, in any part of the project.
- Do not call real external services (Mapbox, GitHub) or use a real key in a test.

## Tooling
- Team's Claude Code setup ships as one plugin: `/plugin install cityfix-toolkit@civic-platform-marketplace`.
- Priority scores: use the issue-priority-scorer skill, never hand arithmetic.
- Policy questions: use the cityfix-docs-rag MCP server or read docs/policies/.
- After changing cityfix/domain/ or cityfix/application/: run the cityfix-issue-reviewer subagent.
- After changing scoring logic: cityfix-test-writer, then `uv run pytest tests/test_priority.py`.
- Run the whole stack locally with `scripts/start.sh` and stop it with `scripts/stop.sh` (`--db` also stops PostGIS); logs are in `.run/`. It also starts Grafana (http://localhost:3000), Prometheus, Tempo and a collector in Docker; `--no-observability` skips them.
- Python packages are managed with uv: `uv add` / `uv sync` / `uv run`. Do not use pip or hand-edit a venv.
- If the hook blocks a secrets-looking file, stop and tell the user; do not work around it.

## Working files
- PLAN.md maps each incident to a control and its proof. Read it before changing the harness.
- TASK.md is the board of controls. Only the main session ticks a line, and only after its proof command passes.
- docs/HARNESS.md explains each control and its known gaps; docs/SECURITY.md covers secrets.
