"""Integration fixtures: the real application wired to in-memory adapters or to real PostGIS."""

import os
from datetime import timedelta

import pytest
from fakes import FakeClock, FakeEvents, FakeGeocoder
from fastapi.testclient import TestClient

from cityfix.application.auth import AuthService
from cityfix.application.issues import IssueService
from cityfix.application.retention import RetentionService
from cityfix.infrastructure.database import PostgresReadiness, create_pool, migrate
from cityfix.infrastructure.memory import (
    AlwaysReady,
    InMemoryIssueRepository,
    InMemoryRefreshTokenStore,
    InMemoryUserRepository,
)
from cityfix.infrastructure.postgres import (
    PostgresIssueRepository,
    PostgresRefreshTokenStore,
    PostgresUserRepository,
)
from cityfix.infrastructure.security import Argon2Hasher, JwtTokenService
from cityfix.infrastructure.settings import Settings
from cityfix.interface.api import AppConfig, Services, create_app

# The compose file in the repo root starts this database (docker compose up -d --wait).
TEST_DB = os.environ.get("TEST_DATABASE_URL", "postgresql://postgres@localhost:5433/cityfix_test")
SETTINGS = Settings.from_env(
    {
        "DATABASE_URL": TEST_DB,
        "JWT_SIGNING_KEY": "test-only-signing-key-0123456789abcdef",
        "COOKIE_SECURE": "false",
    }
)


@pytest.fixture(scope="session")
def pool():
    try:
        p = create_pool(TEST_DB, min_size=1, max_size=4)
    except Exception as exc:
        if os.environ.get("CI"):
            raise
        pytest.skip(f"PostGIS not reachable on {TEST_DB.split('@')[-1]}: {type(exc).__name__}")
    migrate(p)
    yield p
    p.close()


@pytest.fixture
def clean_pool(pool):
    """Each test leaves the database as it found it."""
    with pool.connection() as conn:
        conn.execute("TRUNCATE issues, refresh_tokens, users CASCADE")
    yield pool
    with pool.connection() as conn:
        conn.execute("TRUNCATE issues, refresh_tokens, users CASCADE")


class Stack:
    def __init__(self, backend: str, request) -> None:
        self.clock = FakeClock()
        self.events = FakeEvents()
        self.geocoder = FakeGeocoder("12 Elm St")
        lifetime = timedelta(days=7)
        if backend == "postgres":
            pool = request.getfixturevalue("clean_pool")
            self.pool = pool
            self.issue_repo = PostgresIssueRepository(pool)
            self.user_repo = PostgresUserRepository(pool)
            self.refresh = PostgresRefreshTokenStore(pool, self.clock, lifetime)
            self.readiness = PostgresReadiness(pool)
        else:
            self.pool = None
            self.issue_repo = InMemoryIssueRepository()
            self.user_repo = InMemoryUserRepository()
            self.refresh = InMemoryRefreshTokenStore(self.clock, lifetime)
            self.readiness = AlwaysReady()
        self.auth = AuthService(
            self.user_repo,
            Argon2Hasher(),
            JwtTokenService(SETTINGS, self.clock),
            self.refresh,
            self.clock,
            self.events,
        )
        self.issues = IssueService(self.issue_repo, self.geocoder, self.clock, self.events)
        self.retention = RetentionService(
            self.issue_repo, self.user_repo, self.refresh, self.clock, self.events
        )

    def app(self, **config):
        cfg = AppConfig(cookie_secure=False, auth_rate_limit_per_minute=1000, **config)
        return create_app(Services(self.auth, self.issues, self.events, self.readiness), cfg)


@pytest.fixture(params=["memory", "postgres"])
def stack(request) -> Stack:
    return Stack(request.param, request)


@pytest.fixture
def client(stack) -> TestClient:
    return TestClient(stack.app())
