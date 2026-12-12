"""Composition root: the one place that wires infrastructure into the application."""

import atexit
import logging
from datetime import timedelta

from fastapi import FastAPI

from cityfix.application.auth import AuthService
from cityfix.application.issues import IssueService
from cityfix.application.retention import RetentionService
from cityfix.infrastructure.clock import SystemClock
from cityfix.infrastructure.database import PostgresReadiness, create_pool, migrate
from cityfix.infrastructure.mapbox import MapboxGeocoder
from cityfix.infrastructure.observability import OtelEvents, configure_logging, setup_telemetry
from cityfix.infrastructure.postgres import (
    PostgresIssueRepository,
    PostgresRefreshTokenStore,
    PostgresUserRepository,
)
from cityfix.infrastructure.security import Argon2Hasher, JwtTokenService
from cityfix.infrastructure.settings import Settings
from cityfix.interface.api import AppConfig, Services, create_app


def build(settings: Settings):
    """Returns (services, retention, pool, auth, telemetry). Shared by the API and the jobs."""
    configure_logging()
    telemetry = setup_telemetry(settings.otlp_endpoint, settings.service_name)
    pool = create_pool(settings.database_url)
    migrate(pool)
    clock = SystemClock()
    events = OtelEvents()
    users = PostgresUserRepository(pool)
    issues = PostgresIssueRepository(pool)
    refresh = PostgresRefreshTokenStore(pool, clock, timedelta(days=settings.refresh_token_days))
    auth = AuthService(
        users, Argon2Hasher(), JwtTokenService(settings, clock), refresh, clock, events
    )
    issue_service = IssueService(
        issues, MapboxGeocoder(settings.mapbox_api_key, events), clock, events
    )
    retention = RetentionService(issues, users, refresh, clock, events)
    return (
        Services(auth, issue_service, events, PostgresReadiness(pool)),
        retention,
        pool,
        auth,
        telemetry,
    )


def create() -> FastAPI:
    settings = Settings.from_env()
    services, _retention, _pool, auth, telemetry = build(settings)
    if settings.first_admin_username and settings.first_admin_password:
        auth.create_first_admin(settings.first_admin_username, settings.first_admin_password)
    app = create_app(
        services,
        AppConfig(cookie_secure=settings.cookie_secure, cors_origins=settings.cors_origins),
    )
    atexit.register(telemetry.shutdown)  # flush pending metrics and spans on a clean exit
    if settings.otlp_endpoint:
        from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor

        FastAPIInstrumentor.instrument_app(app)
    logging.getLogger("cityfix").info("started")
    return app
