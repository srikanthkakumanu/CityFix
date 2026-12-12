# Testing rules

Applies to the whole project: the Python backend, the TypeScript + React UI, and the harness
tooling (hook script, scoring script, policy server). Referenced by the `cityfix-test-writer`
subagent. Status: **target rules**. No tests exist yet.

## The two kinds of test
Every part of the project has both. A change is not done with only one of them.

| | Unit test | Integration test |
|---|---|---|
| Scope | One function, class, component or script in isolation | Several real units working together across one boundary |
| Collaborators | Replaced with test doubles | Real, except external systems we do not own (Mapbox, GitHub, third-party APIs) |
| Needs a database, network or browser | No | Only the pieces the test is about, run locally |
| Speed | Milliseconds; run on every save | Seconds; run before commit and in CI |
| Answers | "Is this piece correct?" | "Do these pieces fit together?" |

If a unit test needs a database, network or framework, the code is in the wrong layer
([ARCHITECTURE.md](../ARCHITECTURE.md)).

## Backend (Python, pytest)
Tooling: pytest run through uv (`uv run pytest`), with parametrized tests
(`@pytest.mark.parametrize`) for rule tables. Mark tests `unit` or `integration` so each set can
be run alone: `uv run pytest -m unit`, `uv run pytest -m integration`. Test dependencies live in
the uv-managed `pyproject.toml` (a dev dependency group), never installed with pip.

### Unit tests
- Target: `cityfix/domain` and `cityfix/application`. No FastAPI, pydantic, psycopg, database or
  network. Ports are replaced with in-memory fakes.
- Cover: priority score, escalation at 15, retention rules, and each use case's success and
  failure paths.

### Integration tests
- **Persistence**: repositories against a real Postgres + PostGIS (Docker, **port 5433**), with
  the real schema and migrations. Cover geolocation storage and queries and the 90-day purge.
- **API**: FastAPI app exercised through its test client with real use cases and the real
  repository. Cover request validation, status codes, error bodies, and the score and
  escalation the API returns.
- **Mapbox and other external services**: replaced at the gateway port with a recorded or fake
  response. Integration tests never call the real service and never need `MAPBOX_API_KEY`.
- Each test leaves the database as it found it (transaction rollback or truncate).

## UI (TypeScript + React)
See [ARCHITECTURE.md](../ARCHITECTURE.md#user-interface). Both kinds run without a real backend,
database or Mapbox account.

### Unit tests
- One component, hook or pure function in isolation, no network.
- Cover: rendering for each state (loading, empty, error, populated), user events, form
  validation, formatting helpers, and mapping from API responses to view models.
- Query by role and label, not by CSS class or test id, so accessibility is exercised.

### Integration tests
- A feature screen with its hooks and the typed API client, with only the HTTP boundary mocked
  using realistic responses, including 4xx, 5xx and timeout. Nothing inside `ui/` is mocked.
- Cover: a resident reporting an issue through the form, the issue list and map rendering what
  the API returns, and an escalated issue shown as escalated.
- Fixtures mirror the backend's OpenAPI schema and change in the same change as the schema.

### UI rules
- The UI never recomputes a priority score. Tests use API fixtures such as
  `{ score: 15.0, escalated: true }` and assert that the screen shows them. The 14 vs 15 boundary
  is tested in the backend.
- Tooling (decided, see [ARCHITECTURE.md](../ARCHITECTURE.md#user-interface)): Vitest, React
  Testing Library and Mock Service Worker. They run as the npm scripts `test:unit` and
  `test:integration`, next to `typecheck` and `lint`. Browser end-to-end tests with Playwright are
  a later addition, not a substitute for the two kinds above.

### UI quality gates (target rules)
Apply when the requirements in [UI-REQUIREMENTS.md](../UI-REQUIREMENTS.md) are built. They are
additions to, never replacements for, the unit and integration tests above.
- **Accessibility**: an automated axe check of every screen in light and dark mode fails on any
  violation (WCAG 2.2 AA), and keyboard-only end-to-end flows cover sign up, reporting an issue,
  triage and status update, and a password reset.
- **End to end**: Playwright runs the main journeys against the real API and database in CI.
- **Visual regression**: screenshots of each screen at 360, 768 and 1280 px in both themes; a change
  needs an explicit approval, so restyling cannot silently break a layout.
- **Performance budgets** in CI: initial JavaScript at most 250 KB gzipped and the web vitals in
  the requirements; exceeding a budget fails the build.
- **Responsive and states**: each screen is tested in loading, empty, error, offline and populated
  states, and a phone-width layout has no horizontal scroll.
- **Features that depend on new API endpoints** (filters, pagination, nearby issues, history,
  photos, notifications, audit log, overview) are tested in the backend first (unit and
  integration), and `ui/openapi.json` is regenerated in the same change.

## Authentication (JWT, roles, password reset)
Requirements: [SECURITY.md](../SECURITY.md#authentication-and-passwords). Both kinds of test apply.

### Unit tests
- Domain: username and password rules, with boundary cases: a 7-character password is rejected
  and an 8-character one is accepted. Permission rules per role (resident, crew).
- Use cases with in-memory fakes for the repository, hasher, token service and token stores: sign up succeeds,
  duplicate username is rejected, login succeeds with the right password and fails with a wrong
  one or an unknown user with the same error, logout revokes the refresh token. A user without the
  needed role is refused. Self sign-up creates a `resident`; a sign-up asking for `crew`, `admin`
  or an undefined role is rejected. Only an admin can assign `crew` or `admin`.
- Password reset: only an admin can trigger it (others get 403, anonymous gets 401), and it sets
  the password to the standard value `123` and the must-change flag, revokes
  existing refresh tokens, and the value `123` is rejected as a user-chosen password (sign-up and
  change-password). A must-change account can only reach change-password, and a new password of
  at least 8 characters clears the flag.
- Refresh-token rotation: a used refresh token cannot be used again, and reuse revokes the family.
- Token service: a token carries `exp`, issuer, audience and role. Expired tokens, a wrong
  signature, a wrong audience, and the `none` algorithm are all rejected.
- The hasher adapter: the stored value is not the plaintext, the same password gives different
  hashes, and verification accepts only the right password.
- UI: sign-up, login and logout forms show validation and error states, and never display or
  keep the password after submit.

### Integration tests
- Through the API against the real database: sign up, log in, access a protected route, log out,
  and get rejected on the same route afterwards.
- The users table holds a hash, never the plaintext password.
- Duplicate sign-up returns the documented error; repeated failed logins hit the rate limit.
- Protected routes return 401 without a valid token, and 403 for a valid token with the wrong
  role (for example a resident calling a crew-only route). A self sign-up yields a token with the
  `resident` role, and an admin can create or promote a `crew` user whose token carries that role.
  Reporting an issue without a token returns 401.
- Refresh works until logout or password reset, and fails afterwards.
- Password reset end to end: an admin resets a user, the user logs in with `123`, get a limited token, be refused on
  every route except change-password, set a new password of at least 8 characters, then use the
  rest of the API; the old password and `123` no longer work.
- Captured logs for these flows contain no password (including `123`), token or hash.
- A must-change account that is not changed within 24 hours of the reset is locked (logins refused,
  including with `123`) until an admin resets it again. Test with an injected clock at 23:59 (still
  allowed) and 24:00 (locked); never sleep in a test.
- Role changes and resets each write an audit event with actor and target user ID and no password.
- UI: the sign-up (with role selection), login, logout, change-password and reset flows with the HTTP boundary mocked, including
  4xx (401, 403) and 5xx, and role-aware navigation that is also enforced by the server.
- Test accounts are created inside the test with throwaway values; no real credentials.

## Monitoring and observability
Requirements: [MONITORING.md](../MONITORING.md). Both kinds of test apply.

### Unit tests
- Use cases emit the right business event (reported, escalated at 15 or more, purged) through the
  observability port, checked with an in-memory fake.
- Log and trace helpers redact or drop personal data and secrets.
- Correlation-ID helper: generates one when absent, keeps one when present.

### Integration tests
- A request through the FastAPI app returns a correlation-ID header and every log line for it
  carries that ID, with no reporter contact info in the output.
- Readiness returns not-ready when Postgres + PostGIS is unreachable, and ready when it is up.
- Reporting an issue that scores 15 or more increments the escalation metric.
- A failed retention purge raises the failure metric and an `ERROR` log.
- UI: an error in a component is reported once with the correlation ID and without personal data
  (HTTP boundary mocked).
- Tests assert on captured logs and metrics in memory; they never need a real log store or
  telemetry vendor.

## Harness tooling
The controls in [HARNESS.md](../HARNESS.md) are code and are tested like code.

| Tool | Unit tests | Integration tests |
|---|---|---|
| `.claude/scripts/block-secret-file-writes.sh` | Table of JSON inputs → expected exit code (2 block, 0 allow), for `file_path` and Bash `command` cases | Run through a real Claude Code session or the plugin install and confirm `/hooks` and a blocked write |
| `priority_score.py` | Arguments → printed score and AUTO-ESCALATE line; unknown issue type exits non-zero | Base scores in the script equal the base scores in [triage-policy.md](triage-policy.md) |
| `cityfix-docs-rag` server | Tokenizing, scoring, snippet building on small fixture files | Start the server and call `rag_query` and `get_stats` through an MCP client against `docs/policies/` |
| `scripts/start.sh`, `scripts/stop.sh` | Valid bash, `--help`, unknown option refused, stop is safe with nothing running and removes a stale pid file, stop ends a real process | Start the API against the local PostGIS, `/health/ready` answers 200, starting twice is harmless, stop frees the port and removes the pid file (skipped when the database is not up) |
| Local observability stack (`docker-compose.yml`, `deploy/observability/`) | Compose and config files parse, ports bound to localhost, images pinned, no key in the file, collector, Prometheus, Tempo and Grafana agree with each other, every event and instrument the dashboard charts exists in the code | The real exporters send traces and metrics over OTLP/HTTP to a fake collector with no personal data in the payloads |
| Plugin `cityfix-toolkit` | `claude plugin validate .` passes | Clean clone, install, `/agents`, `/hooks`, `/mcp` |

Hook test inputs that mention a secret path next to a write operator are kept in a script or
fixture file, not typed as a Bash command, because the hook blocks such commands.

## Required cases for any new or changed scoring rule
1. **Escalation boundary**: one case at score 14 (not escalated) and one at 15 (escalated).
2. **Clearly low priority**: for example graffiti, no duplicates, many days open.
3. **Clearly high priority**: for example water main leak with several duplicates.
4. **Decay cap**: a case where days open is large enough that the age decay hits its cap of 10.

### Reference values
Taken from [triage-policy.md](triage-policy.md). Tests assert against the formula, never against
a copy of the base scores typed into the test.

| Issue type | Duplicates | Days open | Expected score | Escalates |
|---|---|---|---|---|
| pothole | 6 | 4 | 15.0 | yes |
| pothole | 5 | 2 | 14.0 | no |
| graffiti | 0 | 30 | -8.0 | no |
| water_main_leak | 4 | 0 | 17.0 | yes |

## Planned layout (proposal)
```
tests/
  test_priority.py      fast formula gate (named in CLAUDE.md)
  unit/                 backend unit tests, mirrors cityfix/
  integration/          persistence and API tests
  harness/              hook script, scoring script, policy server, start and stop scripts
ui/
  src/**/*.test.tsx     unit tests next to the code
  tests/integration/    screen-level integration tests, API mocks, fixtures
```

## Definition of done
A change is done when:
1. It has unit tests and, if it crosses a boundary (database, HTTP, a script and its caller), an
   integration test.
2. Those tests, the existing suite, the formatter and linter pass. For the UI this includes the
   TypeScript type check.
3. New behavior that can fail in production emits the log, metric or health signal that
   [MONITORING.md](../MONITORING.md) requires, and a test checks it.
4. It adds no real credential or call to a real external service to any test.
5. Bug fixes start with a test that fails for the bug.

## Gates
- Do not change the priority formula without running `tests/test_priority.py` first and keeping it
  green afterwards. A formula change also updates `triage-policy.md` in the same change.
- Fast loop while editing scoring logic: `uv run pytest tests/test_priority.py`.
- Before commit: unit and integration suites for every part touched.
- CI runs both suites on every pull request and push to `main`: `.github/workflows/ci.yml`
  (Python lint and unit tests, Python integration tests against Postgres + PostGIS on port 5433,
  the UI job, the secret scan, and the image build). Jobs for the backend, UI and image switch on
  when `cityfix/`, `ui/package.json` or a `Dockerfile` exists. A failing job blocks the merge once
  branch protection requires these checks (a GitHub setting, outside this repository).

## Scope of the test-writer subagent
Today it writes parametrized tests only, and only in `tests/test_priority.py`, and runs pytest
before reporting done. Agents for the other suites do not exist yet; see [TASK.md](../../TASK.md).
