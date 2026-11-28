## Project context
@PROJECT.md

## Architecture
Python 3.15 / FastAPI service. Postgres with PostGIS for issue geolocation.
Domain-Driven Design in four layers under cityfix/ (domain, application, infrastructure, interface),
dependencies pointing inward only. Packaged as a Docker image, deployed on AWS ECS.

## Do not
- Do not commit a real Mapbox/GIS API key — read MAPBOX_API_KEY from the environment, never inline.
- Do not change the issue-priority formula without running tests/test_priority.py first.
- Do not import fastapi, pydantic or psycopg from cityfix/domain/ or cityfix/application/.
- Do not bake a key into a Dockerfile, compose file or ECS task definition: ENV and secret values come from the environment.

## Tooling
- Team's Claude Code setup ships as one plugin: `/plugin install cityfix-toolkit@civic-platform-marketplace`.

## Working files
- PLAN.md maps each incident to a control and its proof. Read it before changing the harness.
- TASK.md is the board of controls. Only the main session ticks a line, and only after its proof command passes.