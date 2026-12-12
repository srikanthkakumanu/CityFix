# CityFix architecture

Status: **implemented** under `cityfix/` and `ui/`. This document fixes the structure that new
features must respect; `tests/unit/test_architecture.py` checks the import rules.

## Style
Domain-Driven Design with four layers under `cityfix/`. Dependencies point **inward only**:

```
interface  →  application  →  domain
infrastructure  →  application  →  domain
```

`interface` and `infrastructure` may both depend on `application` and `domain`. They must not
depend on each other directly; they meet through ports defined in `application`.

## Layers
| Layer | Owns | May import | Must not import |
|---|---|---|---|
| `cityfix/domain` | Entities, value objects, domain services, the priority-score rule, escalation rule, retention rule | Python standard library only | fastapi, pydantic, psycopg, any SDK, other layers |
| `cityfix/application` | Use cases, ports (repository and gateway interfaces), DTOs as plain dataclasses | `domain`, standard library | fastapi, pydantic, psycopg, `infrastructure`, `interface` |
| `cityfix/infrastructure` | Postgres/PostGIS repositories, Mapbox client, clock, config loading from environment | `application`, `domain`, psycopg, HTTP client | `interface` |
| `cityfix/interface` | FastAPI routers, pydantic request/response schemas, dependency wiring | `application`, `domain`, fastapi, pydantic | `infrastructure` internals except in the composition root |

The two forbidden-import rules for `domain` and `application` are in [CLAUDE.md](../CLAUDE.md)
and are checked by the `cityfix-issue-reviewer` subagent after every change in those layers.

## Tree
```
cityfix/
  domain/          issue.py, issue_type.py, priority.py, retention.py, user.py, errors.py
  application/     issues.py, auth.py, retention.py, ports.py, actor.py, context.py, errors.py
  infrastructure/  postgres.py, memory.py, security.py, mapbox.py, observability.py,
                   database.py, settings.py, clock.py, migrations/
  interface/       api.py, schemas.py, ratelimit.py, main.py (composition root), jobs.py
tests/
  test_priority.py, unit/, integration/, harness/
```

## Rules the domain encodes
These come from [docs/policies/](policies/); the policy file wins if anything here disagrees.
- **Priority score**: base + 2 x duplicates - 0.5 x days open, age decay capped at 10
  ([triage-policy.md](policies/triage-policy.md)). Base scores live in one place only.
- **Auto-escalation**: score of 15 or more goes to the emergency response queue.
- **Retention**: reporter contact info purged 90 days after resolution; photos kept 2 years with
  reporter identity stripped after 90 days ([data-retention.md](policies/data-retention.md)).

Weights are never hardcoded in a second place. A hardcoded copy is a reviewer finding.
Any change to the formula runs `tests/test_priority.py` first
([testing-rules.md](policies/testing-rules.md)).

## Geolocation
- Issue location is a PostGIS `geography(Point, 4326)` column, owned by `infrastructure`.
- The domain sees coordinates as a plain value object (latitude, longitude), never a PostGIS type.
- Mapbox is reached only through a gateway port. `MAPBOX_API_KEY` is read from the environment in
  `infrastructure/settings.py` and nowhere else.
- Local development uses Postgres + PostGIS in Docker on port 5433.

## User interface
Status: **implemented** in `ui/`. How it is hosted is still open (TASK.md item 13).

- **Language and framework**: TypeScript (strict mode) and React.
- **Tooling (decided 2026-12-13, on the owner's delegation)**:

  | Concern | Choice |
  |---|---|
  | Build and dev server | Vite |
  | Language | TypeScript with `strict` on; no `any` without a comment |
  | Package manager | npm, with `package-lock.json` committed and `npm ci` in CI |
  | Lint and format | ESLint (with the React and TypeScript rules) and Prettier |
  | Unit and integration tests | Vitest, React Testing Library, Mock Service Worker |
  | Typed API client | Generated from the backend's OpenAPI schema (openapi-typescript) |
  | Map | Mapbox GL JS with a restricted public token ([SECURITY.md](SECURITY.md#map-token-decided-2026-12-13)) |
  | Browser end to end | Playwright, added after the unit and integration suites exist |
  | npm scripts | `typecheck`, `lint`, `test:unit`, `test:integration`, `build` (CI calls these) |
  | Node version | Declared in `ui/package.json` `engines`; CI reads it from there |
- **Boundary**: the UI is a separate client of the FastAPI service. It talks to it over HTTP
  only and never imports backend code. The OpenAPI schema the backend publishes is the contract.
- **No business rules in the UI**: priority score, escalation and retention are computed by the
  backend. The UI displays what the API returns; a score shown on screen came from the API.
- **Shape**:
  ```
  ui/
    src/
      api/          typed client for the FastAPI endpoints (the only code that does HTTP)
      components/   presentational components
      features/     report-issue, issue-list, issue-map, crew-queue
      hooks/        data and state hooks
      types/        types generated from or checked against the OpenAPI schema
    tests/          shared test setup, API mocks, fixtures
  ```
- **Map and geolocation**: the map is rendered in the browser, so it can only use a restricted
  public map token (`VITE_MAPBOX_PUBLIC_TOKEN`, one per environment, not committed). The
  server-side `MAPBOX_API_KEY` never reaches the UI. See
  [SECURITY.md](SECURITY.md#map-token-decided-2026-12-13).
- **Testing**: every UI feature has unit tests and integration tests. Definitions and gates are in
  [testing-rules.md](policies/testing-rules.md).
- **Packaging**: how the UI is built and served (static assets on ECS, a CDN, or behind the API)
  is an open decision for the UI plan.
- **Look, feel and advanced features**: the current UI is functional but unstyled. The target
  design system, the features for residents, crew and admins, accessibility, performance and the
  backend changes they need are drafted in [UI-REQUIREMENTS.md](UI-REQUIREMENTS.md) (draft, not
  approved). Those features add endpoints to the API (filters, pagination, nearby issues, history,
  photos, notifications, audit log, overview) and keep the rule that the UI displays what the API
  returns.

## Authentication
Standard account-based access with **JWT**: user registration (sign up) with a username and a
password of at least 8 characters, login, logout, **roles**, and **password reset**. Rules and
open questions are in [SECURITY.md](SECURITY.md#authentication-and-passwords).

| Layer | Owns |
|---|---|
| `domain` | `User` entity (with a must-change-password flag), `Role` (chosen at creation), `Username` and `Password` rules as value objects (minimum 8 characters, allowed characters), and the permission rules per role. No hashing, JWT or framework library. |
| `application` | Use cases `register_user`, `login`, `logout`, `refresh_token`, `reset_password` (admin only; sets the standard value `123` and the must-change flag), `assign_role` (admin only), `change_password`, plus role checks. Ports: `UserRepository`, `PasswordHasher`, `TokenService` (issues and verifies JWTs), `RefreshTokenStore` (revocation). Emits auth events through the observability port. |
| `infrastructure` | Users and roles tables, the password hasher, the JWT implementation (signing key read from the environment), and refresh token storage (hashed). |
| `interface` | Routes for sign up (with role), login, logout, refresh, password reset and change-password; the token cookie or header handling; the limited-scope token for accounts that must change their password; the dependency that returns 401 when unauthenticated and 403 when the role is not allowed. |
| `ui/` | Sign-up (including role selection), login, logout, change-password and reset screens, guarded routes, and role-aware navigation. The UI never stores or logs the password, never hashes it, and never treats a hidden button as authorization. |

- Passwords are hashed in `infrastructure` behind the `PasswordHasher` port. Plaintext passwords
  exist only in the request and in memory long enough to hash or verify.
- JWT creation and verification happen in `infrastructure` behind `TokenService`. `domain` and
  `application` never import a JWT library.
- Logout and password reset revoke refresh tokens on the server, not only in the browser.
- Authorization is enforced on the server for every protected route; the UI only reflects it.
- Reporting an issue requires login; there is no anonymous reporting (see SECURITY.md).
- Self sign-up creates `resident` accounts only. `crew` and `admin` are assigned by an admin, and
  only an admin can reset a password to the standard value (see [SECURITY.md](SECURITY.md#roles)).
- The first admin comes from a one-off setup step using environment credentials, not a committed
  account.

## Monitoring and observability
Required for the backend and the UI; full requirements in [MONITORING.md](MONITORING.md).
- Structured logs with a correlation ID, metrics, traces, liveness and readiness checks, and
  alerts on the emergency path and on retention purges.
- Stack: OpenTelemetry SDKs exporting OTLP to an ADOT collector sidecar on ECS, with CloudWatch
  (logs, metrics, alarms) and X-Ray (traces). Thresholds are in [MONITORING.md](MONITORING.md).
- `domain` and `application` import no logging, metrics or tracing library. The application layer
  emits business events (reported, escalated, purged) through a port defined in `application`.
- `infrastructure` implements that port (logger, metrics, tracing, health probes).
- `interface` owns the request-ID and request-metrics middleware and the health endpoints.
- No personal data, credentials or `MAPBOX_API_KEY` in any log, metric label or trace attribute.

## Testing across the architecture
Every layer has unit tests, and every boundary has an integration test
([testing-rules.md](policies/testing-rules.md)):

| Part | Unit tests | Integration tests |
|---|---|---|
| `domain`, `application` | In-memory, no framework, no I/O | Exercised through the API tests |
| `infrastructure` | Mapping and config code with fakes | Real Postgres + PostGIS (port 5433), real migrations; Mapbox faked at its port |
| `interface` (FastAPI) | Schemas and route helpers | App through its test client with real use cases and repository |
| `ui/` | Components, hooks, helpers | Screens with the typed API client and the HTTP boundary mocked |
| Harness tooling | Hook script, scoring script, policy server internals | Real session, plugin install, MCP client against the server |

## Packaging and deployment
- One Docker image, deployed on AWS ECS.
- No key is baked into a Dockerfile, compose file or ECS task definition: no `ENV` or `ARG` with a
  secret value. ECS injects secrets at runtime from the environment (for example from a secrets
  manager reference in the task definition, which holds a name, never a value).
- See [SECURITY.md](SECURITY.md).

## Where each rule is enforced
| Rule | Enforcement |
|---|---|
| Inward-only imports | `cityfix-issue-reviewer` subagent (and, later, an import-linter step in CI) |
| No hardcoded weights | `cityfix-issue-reviewer`, `issue-priority-scorer` skill |
| No secrets in images | `cityfix-issue-reviewer`, [SECURITY.md](SECURITY.md) rules |
| Formula change gate | CLAUDE.md "Do not" list and `tests/test_priority.py` |
| No PII or secrets in logs, metrics or traces | CLAUDE.md "Do not" list; `cityfix-issue-reviewer` does not check this yet (see [HARNESS.md](HARNESS.md)) |
| No secrets or business rules in the UI | CLAUDE.md "Do not" list; no automated check yet (see [HARNESS.md](HARNESS.md) gaps) |
