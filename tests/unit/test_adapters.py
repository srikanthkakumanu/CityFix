import base64
import json
import logging
from datetime import timedelta
from uuid import uuid4

import httpx
import jwt
import pytest
from fakes import FakeClock, FakeEvents

from cityfix.application.context import correlation_id
from cityfix.application.errors import NotAuthenticated
from cityfix.application.ports import SCOPE_CHANGE_PASSWORD, SCOPE_FULL
from cityfix.domain.user import Role
from cityfix.infrastructure.mapbox import MapboxGeocoder
from cityfix.infrastructure.memory import InMemoryRefreshTokenStore
from cityfix.infrastructure.observability import JsonFormatter, OtelEvents, scrub
from cityfix.infrastructure.security import Argon2Hasher, JwtTokenService
from cityfix.infrastructure.settings import Settings, SettingsError
from cityfix.interface.ratelimit import RateLimiter

KEY = "k" * 40
ENV = {"DATABASE_URL": "postgresql://x/y", "JWT_SIGNING_KEY": KEY}


def settings(**over) -> Settings:
    return Settings.from_env({**ENV, **over})


# --- hasher ------------------------------------------------------------------------------------


def test_hasher_stores_no_plaintext_salts_and_verifies_only_the_right_password():
    hasher = Argon2Hasher()
    a, b = hasher.hash("correct-horse-1"), hasher.hash("correct-horse-1")
    assert "correct-horse-1" not in a and a.startswith("$argon2id$")
    assert a != b  # salted
    assert hasher.verify("correct-horse-1", a)
    assert not hasher.verify("wrong-horse-1", a)
    assert not hasher.verify("anything", None)  # unknown user
    assert not hasher.verify("anything", "not-a-hash")


# --- tokens ------------------------------------------------------------------------------------


@pytest.fixture
def tokens():
    clock = FakeClock()
    return JwtTokenService(settings(), clock), clock


def test_token_carries_exp_issuer_audience_role_and_kid(tokens):
    svc, _ = tokens
    uid = uuid4()
    token = svc.issue_access_token(uid, Role.CREW, SCOPE_FULL)
    claims = jwt.decode(
        token, KEY, algorithms=["HS256"], audience="cityfix-api", options={"verify_exp": False}
    )
    assert claims["iss"] == "cityfix" and claims["role"] == "crew" and claims["sub"] == str(uid)
    assert claims["exp"] - claims["iat"] == 15 * 60
    assert jwt.get_unverified_header(token)["kid"] == "k1"
    parsed = svc.verify_access_token(token)
    assert parsed.user_id == uid and parsed.role is Role.CREW and parsed.scope == SCOPE_FULL


def test_limited_scope_round_trips(tokens):
    svc, _ = tokens
    token = svc.issue_access_token(uuid4(), Role.RESIDENT, SCOPE_CHANGE_PASSWORD)
    assert svc.verify_access_token(token).scope == SCOPE_CHANGE_PASSWORD


def test_expired_token_is_rejected(tokens):
    svc, clock = tokens
    token = svc.issue_access_token(uuid4(), Role.RESIDENT, SCOPE_FULL)
    clock.advance(minutes=15, seconds=1)
    with pytest.raises(NotAuthenticated):
        svc.verify_access_token(token)


def test_wrong_signature_audience_issuer_and_garbage_are_rejected(tokens):
    svc, clock = tokens
    good = svc.issue_access_token(uuid4(), Role.RESIDENT, SCOPE_FULL)
    other_key = JwtTokenService(settings(JWT_SIGNING_KEY="z" * 40), clock)
    other_aud = JwtTokenService(settings(JWT_AUDIENCE="someone-else"), clock)
    other_iss = JwtTokenService(settings(JWT_ISSUER="evil"), clock)
    for bad in (
        other_key.issue_access_token(uuid4(), Role.ADMIN, SCOPE_FULL),
        other_aud.issue_access_token(uuid4(), Role.ADMIN, SCOPE_FULL),
        other_iss.issue_access_token(uuid4(), Role.ADMIN, SCOPE_FULL),
        good[:-3] + "abc",
        "not.a.jwt",
        "",
    ):
        with pytest.raises(NotAuthenticated):
            svc.verify_access_token(bad)


def _b64(data: dict) -> str:
    return base64.urlsafe_b64encode(json.dumps(data).encode()).rstrip(b"=").decode()


def test_none_algorithm_is_rejected(tokens):
    svc, clock = tokens
    now = int(clock.now().timestamp())
    payload = {
        "sub": str(uuid4()),
        "role": "admin",
        "scope": "full",
        "iss": "cityfix",
        "aud": "cityfix-api",
        "exp": now + 600,
    }
    forged = f"{_b64({'alg': 'none', 'typ': 'JWT', 'kid': 'k1'})}.{_b64(payload)}."
    with pytest.raises(NotAuthenticated):
        svc.verify_access_token(forged)


def test_token_without_expiry_is_rejected(tokens):
    svc, _ = tokens
    token = jwt.encode(
        {
            "sub": str(uuid4()),
            "role": "admin",
            "scope": "full",
            "iss": "cityfix",
            "aud": "cityfix-api",
        },
        KEY,
        algorithm="HS256",
        headers={"kid": "k1"},
    )
    with pytest.raises(NotAuthenticated):
        svc.verify_access_token(token)


def test_unknown_kid_is_rejected_and_previous_key_is_still_accepted():
    clock = FakeClock()
    old = JwtTokenService(settings(JWT_KEY_ID="k0", JWT_SIGNING_KEY="o" * 40), clock)
    new = JwtTokenService(
        settings(JWT_KEY_ID="k1", JWT_PREVIOUS_KEY="o" * 40, JWT_PREVIOUS_KEY_ID="k0"), clock
    )
    assert new.verify_access_token(old.issue_access_token(uuid4(), Role.RESIDENT, SCOPE_FULL))
    stranger = JwtTokenService(settings(JWT_KEY_ID="k9"), clock)
    with pytest.raises(NotAuthenticated):
        new.verify_access_token(stranger.issue_access_token(uuid4(), Role.RESIDENT, SCOPE_FULL))


def test_unknown_scope_cannot_be_issued(tokens):
    with pytest.raises(ValueError):
        tokens[0].issue_access_token(uuid4(), Role.RESIDENT, "root")


# --- settings ----------------------------------------------------------------------------------


def test_settings_require_the_environment_and_a_long_enough_key():
    with pytest.raises(SettingsError):
        Settings.from_env({})
    with pytest.raises(SettingsError):
        Settings.from_env({**ENV, "JWT_SIGNING_KEY": "short"})


def test_settings_repr_hides_keys_and_defaults_are_safe():
    s = settings(MAPBOX_API_KEY="sk.live-value-123", FIRST_ADMIN_PASSWORD="zzz-admin-pw-1")
    text = repr(s)
    for hidden in (KEY, "sk.live-value-123", "zzz-admin-pw-1", "postgresql://x/y"):
        assert hidden not in text
    assert s.cookie_secure and s.access_token_minutes == 15 and s.refresh_token_days == 7
    assert not settings(COOKIE_SECURE="false").cookie_secure


# --- observability -----------------------------------------------------------------------------


def test_scrub_drops_personal_data_secrets_and_non_scalars():
    clean = scrub(
        {
            "issue_type": "pothole",
            "depth": 3,
            "ok": True,
            "username": "alice",
            "password": "x",
            "access_token": "t",
            "reporter_contact": "555",
            "mapbox_api_key": "k",
            "email": "a@b.c",
            "payload": {"a": 1},
            "event": "spoof",
            "correlation_id": "spoof",
        }
    )
    assert clean == {"issue_type": "pothole", "depth": 3, "ok": True}


def test_events_become_one_json_line_with_the_correlation_id(caplog):
    events = OtelEvents(logging.getLogger("cityfix.test"))
    handler = logging.Handler()
    lines: list[str] = []
    handler.emit = lambda record: lines.append(JsonFormatter().format(record)) or None
    logging.getLogger("cityfix.test").addHandler(handler)
    logging.getLogger("cityfix.test").setLevel(logging.INFO)
    token = correlation_id.set("abc-12345678")
    try:
        events.emit("issue.reported", issue_type="pothole", reporter_contact="555-0100")
        events.emit("auth.login_failed")
    finally:
        correlation_id.reset(token)
    first, second = (json.loads(line) for line in lines)
    assert first["event"] == "issue.reported" and first["level"] == "INFO"
    assert first["correlation_id"] == "abc-12345678" and first["issue_type"] == "pothole"
    assert "555-0100" not in lines[0]
    assert second["level"] == "WARNING"


def test_events_handle_http_and_queue_events_without_error():
    events = OtelEvents(logging.getLogger("cityfix.test2"))
    events.emit("http.request", route="/issues", method="GET", status=200, duration_ms=12.5)
    events.emit("emergency_queue.snapshot", depth=2, oldest_age_minutes=31.0)


# --- Mapbox gateway ----------------------------------------------------------------------------


def geocoder(handler, key="sk.test-only-value"):
    events = FakeEvents()
    client = httpx.Client(transport=httpx.MockTransport(handler))
    return MapboxGeocoder(key, events, client), events


def test_mapbox_returns_the_first_place_name():
    seen = {}

    def handler(request):
        seen["url"] = str(request.url)
        return httpx.Response(200, json={"features": [{"place_name": "5 Elm St"}]})

    gw, events = geocoder(handler)
    assert gw.reverse(40.0, -74.0).text == "5 Elm St"
    assert "-74.0,40.0.json" in seen["url"]  # longitude first
    assert events.names() == ["mapbox.call"]


@pytest.mark.parametrize(
    "response",
    [httpx.Response(500), httpx.Response(200, text="not json"), httpx.ConnectError("boom")],
)
def test_mapbox_failures_return_none_and_never_leak_the_key(response):
    def handler(request):
        if isinstance(response, Exception):
            raise response
        return response

    gw, events = geocoder(handler)
    assert gw.reverse(1.0, 2.0) is None
    assert events.names() == ["mapbox.failed"]
    assert "sk.test-only-value" not in str(events.items)


def test_mapbox_without_a_key_makes_no_call():
    def handler(request):
        raise AssertionError("must not be called")

    gw, _ = geocoder(handler, key=None)
    assert gw.reverse(1, 2) is None


# --- rate limiter and refresh store ------------------------------------------------------------


def test_rate_limiter_allows_the_limit_then_blocks_then_recovers():
    now = [0.0]
    limiter = RateLimiter(3, 60, clock=lambda: now[0])
    assert [limiter.check("ip") for _ in range(4)] == [True, True, True, False]
    assert limiter.check("other-ip")
    now[0] = 61
    assert limiter.check("ip")


def test_refresh_store_purges_tokens_seven_days_after_expiry_or_revocation():
    clock = FakeClock()
    store = InMemoryRefreshTokenStore(clock, lifetime=timedelta(days=7))
    user = uuid4()
    store.issue(user)
    revoked = store.issue(user)
    store.issue(user)
    store.revoke(revoked)
    clock.advance(days=6)
    assert store.purge_dead(clock.now()) == 0
    clock.advance(days=1)  # revoked 7 days ago; the others expire today
    assert store.purge_dead(clock.now()) == 1
    clock.advance(days=7)
    assert store.purge_dead(clock.now()) == 2
