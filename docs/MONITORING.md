# Monitoring and observability

Status: **requirements and stack decided; nothing is built yet.** Monitoring is a requirement of
the CityFix application (backend and UI). The stack and initial thresholds are in
[Stack and thresholds](#stack-and-thresholds-decided-2026-12-13). Layer rules are in
[ARCHITECTURE.md](ARCHITECTURE.md).

## Why
Residents report issues that crews act on, and severe issues escalate automatically. If
escalation silently stops, or reporter data is kept past policy, nobody notices until harm is
done. Monitoring must make those failures visible.

## Requirements

### 1. Logs
- Structured (JSON) logs to stdout, one event per line.
- Every request carries a correlation ID, generated at the edge if the client sends none, returned
  in a response header, and included in every log line for that request.
- Levels: `INFO` for business events (issue reported, issue escalated, purge completed), `WARNING`
  for recoverable problems, `ERROR` for failures needing attention.
- **Never logged**: reporter contact info or identity, passwords (including the standard reset value), JWTs, refresh tokens, signing keys and other credentials, `MAPBOX_API_KEY`, full
  request bodies. Logs follow [data-retention.md](policies/data-retention.md): they must not become
  a second copy of personal data.

### 2. Metrics
| Metric | Why |
|---|---|
| Request rate, latency, error rate per route | Basic service health |
| Issues reported, by issue type | Demand and trends |
| Issues auto-escalated (score of 15 or more) | The emergency path must be visibly alive |
| Emergency queue depth and age of oldest item | Detects escalations nobody handles |
| Priority-score distribution | Spots formula or data drift |
| Mapbox gateway calls and failures | External dependency health |
| Sign-ups, logins, logouts, failed logins, token refreshes, password resets and password changes, accounts still marked must-change near and after the 24-hour limit, accounts locked for missing it, sign-ups by role (counts only), and 401 and 403 responses (counts only, no usernames as labels) | Account activity, abuse detection, and role-enforcement problems |
| Database connection pool use and query latency | Capacity |
| Retention purge: last run time, rows purged, failures | Evidence that the 90-day rules run |

### 3. Traces
- Distributed tracing across UI → API → database and external calls, so one slow or failing report
  can be followed end to end. Propose OpenTelemetry (vendor-neutral, OTLP export).

### 4. Health checks
- **Liveness**: the process is up.
- **Readiness**: the API can reach Postgres + PostGIS. Not ready means traffic is withheld.
- Health endpoints expose no configuration, versions of secrets, or personal data.

### 5. Alerts
| Condition | Severity |
|---|---|
| Error rate or latency above threshold | Page |
| Escalated issue waiting in the emergency queue past its limit | Page |
| No escalation or report events for an unexpectedly long time | Warn (possible silent outage) |
| Retention purge failed or did not run on schedule | Page (policy breach risk) |
| Mapbox failure rate above threshold | Warn |
| Failed-login, sign-up or password-reset rate far above normal | Warn (possible guessing or automated abuse) |
| Any role change to `crew` or `admin`, any password reset, and any rejected sign-up that asked for `crew` or `admin` (audit events with actor and target user ID, not the username) | Warn (privileged actions and probing; see [SECURITY.md](SECURITY.md#roles)) |
| Sudden rise in 403 responses | Warn (possible role misconfiguration or probing) |
| Readiness failing | Page |

Initial thresholds and routing are in
[Stack and thresholds](#stack-and-thresholds-decided-2026-12-13).

### 6. UI monitoring
- Front-end errors and key web-performance measures are reported to the same backend or collector.
- Reports contain no personal data and no keys; URLs and error messages are scrubbed of
  identifiers.
- Each browser request sends the correlation ID so a UI error can be joined to backend logs.
- Planned with the UI features ([UI-REQUIREMENTS.md](UI-REQUIREMENTS.md), PERF-6): route load
  time, map load failures and the step where the report flow is abandoned, all as names and
  numbers only, plus the Core Web Vitals targets (LCP under 2.5 s, INP under 200 ms, CLS under 0.1).

### 7. Deployment (AWS ECS)
- The container writes logs to stdout; ECS ships them to CloudWatch Logs (`awslogs` log driver).
- Telemetry endpoints and any credentials come from the environment, never from the image or task
  definition ([SECURITY.md](SECURITY.md)).

## Where it lives in the code
- `domain` and `application` stay free of observability libraries. The application layer reports
  business events (reported, escalated, purged) through a port, and a fake implements it in tests.
- `infrastructure` implements the port: logger, metrics, tracing, health probes.
- `interface` adds the request-ID and request-metrics middleware and exposes the health endpoints.

## Tests
Unit and integration tests are required like for any other feature
([testing-rules.md](policies/testing-rules.md#monitoring-and-observability)).

## Stack and thresholds (decided 2026-12-13)
Chosen by the assistant on the owner's delegation. The values are a starting point: review them
after 30 days in production and change them here.

### Stack
| Concern | Choice |
|---|---|
| Instrumentation | OpenTelemetry SDKs (Python backend, browser UI), exporting OTLP. Vendor-neutral in code, so the back end can change without touching application code. |
| Collector | AWS Distro for OpenTelemetry (ADOT) collector as an ECS sidecar. |
| Logs | JSON on stdout, shipped by ECS to CloudWatch Logs. |
| Metrics | OTLP to the collector, stored in CloudWatch metrics. |
| Traces | OTLP to the collector, stored in AWS X-Ray. |
| Dashboards and alarms | CloudWatch dashboards and alarms; alarms notify an SNS topic. |
| UI reporting | The browser SDK sends to the same collector endpoint through the API's domain; no third-party hosted service. |
| Definitions | Dashboards, alarms and the SNS topic are infrastructure as code, reviewed like application code. No credentials in them. |

### Service-level objectives (initial)
- Availability of the API: 99.5% per month (readiness-based).
- p95 latency: under 500 ms for reads, under 1 s for reporting an issue.
- Escalation freshness: no auto-escalated issue waits in the emergency queue unattended for more
  than 30 minutes.

### Alert thresholds (initial)
| Condition | Threshold |
|---|---|
| Error rate (5xx) | Above 2% for 5 minutes |
| p95 latency | Above the SLO for 10 minutes |
| Emergency queue | Oldest unattended item older than 30 minutes |
| No reports or escalation events | None for 6 hours during daytime (warn) |
| Retention purge | No successful run in 26 hours, or any failed run |
| Mapbox gateway | Failure rate above 10% for 10 minutes (warn) |
| Readiness | Failing for 2 consecutive minutes |
| Failed logins | More than 10 times the 7-day hourly average (warn) |
| 403 responses | More than 5 times the 7-day hourly average (warn) |
| Must-change accounts | Any account within 2 hours of the 24-hour lock, or locked (warn) |

### Routing and retention
- Page alarms notify the SNS topic that the platform on-call subscribes to; warn alarms notify a
  separate topic read during working hours. The subscriber list and chat or paging integration are
  configured in AWS, not in this repository.
- Log retention in CloudWatch Logs: 30 days. Logs carry no reporter personal data
  ([SECURITY.md](SECURITY.md)), so this is shorter than any rule in
  [data-retention.md](policies/data-retention.md).

### Still open
- Who is on the on-call rotation, and which channel receives pages (organizational, outside this
  repository).

## Local observability stack (docker compose)
When you run CityFix locally with `scripts/start.sh`, metrics and traces are collected locally too,
so you can see the same signals production will have. Start it on its own with
`docker compose --profile observability up -d`; skip it with `scripts/start.sh --no-observability`.

```
API (host) --OTLP/HTTP :4318--> otel-collector --> Prometheus :9090 (metrics, 24h)
                                      \--------> Tempo (traces) ---> Grafana :3000
```

| What | Where | Notes |
|---|---|---|
| Grafana | http://localhost:3000 | No login (anonymous admin, localhost only). Dashboard **CityFix overview** opens first; traces are in Explore > Tempo or the "Recent traces" panel. |
| Prometheus | http://localhost:9090 | Scrapes the collector every 5 seconds; the API exports metrics every 5 seconds locally (`OTEL_METRIC_EXPORT_INTERVAL`). |
| Collector | `localhost:4318` | Config in `deploy/observability/otel-collector.yaml`. Drops header and query attributes from spans as a second defence. |
| Tempo | inside the compose network | Traces are kept in the container only. |

What the dashboard shows (all from the code in `cityfix/infrastructure/observability.py`): request
rate, 5xx ratio and p95 latency per route; issues reported by type; the priority score at report
time; auto-escalations; emergency queue depth and age of the oldest item; retention purge runs and
failures; Mapbox failures; sign-ups, logins, failed logins, password resets and role changes; 401
and 403 counts. Traces cover each HTTP request and its database statements (psycopg spans carry
the SQL text with placeholders, not the values). Log lines in `.run/api.log` carry the same
`correlation_id` and the active `trace_id`, so a log line can be matched to a trace.

Differences from production: production sends the same OTLP to the ADOT sidecar and on to
CloudWatch and X-Ray ([Stack](#stack-and-thresholds-decided-2026-12-13)). The local stack has no
alerts (alarms are infrastructure as code, TASK.md item 30), no log shipping (logs stay in
`.run/api.log`), and its data is lost when the containers are removed. The httpx client is
deliberately not instrumented, because its spans would record the Mapbox URL, which carries a key.
The browser does not talk to the collector; UI reports go through `POST /telemetry/ui` on the API.

Stop it with `scripts/stop.sh --obs` (or `--all` for the database too). The configuration is checked
by `tests/unit/test_observability_config.py` (compose, ports bound to localhost, dashboard queries
match the events and instruments in the code) and the export path by
`tests/integration/test_otlp_export.py`.
