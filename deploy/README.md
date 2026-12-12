# Deployment (AWS ECS)

`ecs-task-definition.json` is a **template**: `ACCOUNT_ID`, `REGION` and `IMAGE_TAG` are filled in by
the deploy pipeline. It holds **names only**. Every value under `secrets` is a Secrets Manager
reference that ECS resolves at start-up; no key, token or password is in this file or in the image
([docs/SECURITY.md](../docs/SECURITY.md)).

## Services and tasks
| What | How |
|---|---|
| API | The task definition above, behind a load balancer; target-group health check on `/health/ready` (liveness is `/health/live`). Set the task's own container health check to the same readiness path. |
| Retention purge | Same image, scheduled (EventBridge) daily: command `python -m cityfix.interface.jobs purge`. Alarm: no `purge.completed` in 26 hours, or any `purge.failed` ([docs/MONITORING.md](../docs/MONITORING.md)). |
| Emergency rescore | Same image, scheduled every 5 minutes: `python -m cityfix.interface.jobs rescore`. It publishes the emergency queue depth and the age of its oldest item. |
| Migrations | Applied at API start-up under a database advisory lock, so only one task migrates at a time. |
| First admin | Set `FIRST_ADMIN_USERNAME` and `FIRST_ADMIN_PASSWORD` for the first deploy only; the step does nothing once an admin exists. Remove both secrets afterwards. |

## Before the first deploy
- Database: RDS Postgres with the PostGIS extension available (the first migration runs
  `CREATE EXTENSION IF NOT EXISTS postgis`, which needs `rds_superuser` once).
- Rate limiting is in-process (per task). Put a WAF rate rule in front of `/auth/*` as well.
- CloudWatch alarms, dashboards and the SNS topics are infrastructure as code and are not in this
  repository yet (TASK.md item 30).

## Client IP and rate limits (required setting)
The API's rate limiter keys on the client IP. Behind the load balancer, uvicorn only trusts the
`X-Forwarded-For` header from addresses listed in `FORWARDED_ALLOW_IPS` (default: 127.0.0.1 only).
Until you set it to the load balancer's subnet (for example the VPC CIDR), every client looks like
the load balancer and all users share one bucket. Set it as a plain `environment` value in the task
definition (it is a network range, not a secret). Do not use `*` unless the tasks are reachable only
through the load balancer.
