"""The API through its test client with real use cases, on in-memory and on PostGIS storage."""

import pytest
from fastapi.testclient import TestClient

from cityfix.interface.api import AppConfig, Services, create_app

PW = "correct-horse-1"


def csrf(client) -> dict[str, str]:
    token = client.cookies.get("csrf_token")
    return {"X-CSRF-Token": token} if token else {}


def post(client, url, json=None):
    return client.post(url, json=json, headers=csrf(client))


def put(client, url, json=None):
    return client.put(url, json=json, headers=csrf(client))


def signup(client, name="alice", password=PW):
    return client.post("/auth/signup", json={"username": name, "password": password})


def login(client, name="alice", password=PW):
    return client.post("/auth/login", json={"username": name, "password": password})


def new_client(stack) -> TestClient:
    return TestClient(stack.app())


def make_admin(stack) -> TestClient:
    stack.auth.create_first_admin("root.admin", "admin-password-1")  # no-op if one exists
    c = new_client(stack)
    assert login(c, "root.admin", "admin-password-1").status_code == 200
    return c


def make_user(stack, name, role="resident") -> TestClient:
    if role == "resident":
        signup(new_client(stack), name)
    else:
        admin = make_admin(stack)
        created = post(admin, "/admin/users", {"username": name, "password": PW, "role": role})
        assert created.status_code == 201
    c = new_client(stack)
    assert login(c, name).status_code == 200
    return c


REPORT = {
    "issue_type": "pothole",
    "description": "deep",
    "latitude": 40.7,
    "longitude": -74.0,
    "reporter_contact": "555-0100",
}


# --- the required end-to-end flows -------------------------------------------------------------


def test_signup_login_protected_route_logout_then_401(client):
    assert signup(client).status_code == 201
    response = login(client)
    assert response.status_code == 200
    assert response.json()["role"] == "resident"
    assert client.get("/issues").status_code == 200
    assert post(client, "/auth/logout").status_code == 204
    assert client.get("/issues").status_code == 401


def test_logout_revokes_the_refresh_token_on_the_server(client):
    signup(client)
    login(client)
    stolen = client.cookies.get("refresh_token", path="/auth")
    post(client, "/auth/logout")
    attacker = TestClient(client.app)
    attacker.cookies.set("refresh_token", stolen, path="/auth")
    attacker.cookies.set("csrf_token", "attacker-chosen-value")  # passes CSRF, not revocation
    assert post(attacker, "/auth/refresh").status_code == 401


def test_tokens_are_only_in_httponly_cookies_never_in_the_body(client):
    signup(client)
    response = login(client)
    body = response.text
    assert "access_token" not in body and "refresh_token" not in body and PW not in body
    cookies = response.headers.get_list("set-cookie")
    access = next(c for c in cookies if c.startswith("access_token="))
    refresh = next(c for c in cookies if c.startswith("refresh_token="))
    csrf_cookie = next(c for c in cookies if c.startswith("csrf_token="))
    assert "HttpOnly" in access and "SameSite=strict" in access
    assert "HttpOnly" in refresh and "Path=/auth" in refresh
    assert "HttpOnly" not in csrf_cookie


def test_wrong_role_gets_403_and_anonymous_gets_401(stack):
    anon = new_client(stack)
    assert anon.get("/issues").status_code == 401
    assert anon.get("/admin/users").status_code == 401
    resident = make_user(stack, "alice")
    assert resident.get("/admin/users").status_code == 403
    assert resident.get("/issues/emergency-queue").status_code == 403
    assert (
        post(
            resident, "/admin/users", {"username": "x.y.z", "password": PW, "role": "crew"}
        ).status_code
        == 403
    )


def test_admin_reset_then_login_with_123_only_change_password_works(stack):
    admin = make_admin(stack)
    alice = make_user(stack, "alice")
    user_id = alice.get("/auth/me").json()["id"]

    assert post(admin, f"/admin/users/{user_id}/reset-password").status_code == 204
    # the old session was revoked by the reset
    assert post(alice, "/auth/refresh").status_code == 401

    fresh = new_client(stack)
    session = login(fresh, "alice", "123")
    assert session.status_code == 200 and session.json()["must_change_password"] is True
    assert "refresh_token" not in session.headers.get("set-cookie", "")

    for method, url in [
        ("get", "/issues"),
        ("post", "/issues"),
        ("get", "/auth/me"),
        ("get", "/admin/users"),
    ]:
        r = getattr(fresh, method)(
            url, **({"json": REPORT, "headers": csrf(fresh)} if method == "post" else {})
        )
        assert r.status_code == 403 and r.json()["detail"] == "password_change_required", url

    assert (
        post(
            fresh, "/auth/change-password", {"current_password": "123", "new_password": "123"}
        ).status_code
        == 422
    )
    assert (
        post(
            fresh, "/auth/change-password", {"current_password": "123", "new_password": "short"}
        ).status_code
        == 422
    )
    done = post(
        fresh,
        "/auth/change-password",
        {"current_password": "123", "new_password": "a-brand-new-pw"},
    )
    assert done.status_code == 200 and done.json()["must_change_password"] is False
    assert fresh.get("/issues").status_code == 200
    assert login(new_client(stack), "alice", "123").status_code == 401


def test_only_an_admin_can_reset_and_an_admin_cannot_reset_themselves(stack):
    admin = make_admin(stack)
    crew = make_user(stack, "crew.one", "crew")
    alice = make_user(stack, "alice")
    alice_id = alice.get("/auth/me").json()["id"]
    admin_id = admin.get("/auth/me").json()["id"]
    assert post(crew, f"/admin/users/{alice_id}/reset-password").status_code == 403
    assert post(alice, f"/admin/users/{alice_id}/reset-password").status_code == 403
    assert post(new_client(stack), f"/admin/users/{alice_id}/reset-password").status_code == 401
    assert post(admin, f"/admin/users/{admin_id}/reset-password").status_code == 403


def test_must_change_account_is_locked_after_24_hours(stack):
    admin = make_admin(stack)
    make_user(stack, "alice")
    alice_id = stack.user_repo.get_by_username("alice").id
    post(admin, f"/admin/users/{alice_id}/reset-password")
    stack.clock.advance(hours=24, seconds=1)
    assert login(new_client(stack), "alice", "123").status_code == 401


def test_refresh_rotates_and_reuse_kills_the_family(client):
    signup(client)
    login(client)
    first = client.cookies.get("refresh_token", path="/auth")
    assert post(client, "/auth/refresh").status_code == 200
    second = client.cookies.get("refresh_token", path="/auth")
    assert first != second
    replay = TestClient(client.app)
    replay.cookies.set("refresh_token", first, path="/auth")
    replay.cookies.set("csrf_token", "attacker-chosen-value")
    assert post(replay, "/auth/refresh").status_code == 401
    assert post(client, "/auth/refresh").status_code == 401  # the whole family is revoked


# --- sign-up and login rules -------------------------------------------------------------------


@pytest.mark.parametrize("role", ["crew", "admin", "root"])
def test_self_signup_cannot_ask_for_a_privileged_role(client, stack, role):
    r = client.post("/auth/signup", json={"username": "mallory", "password": PW, "role": role})
    assert r.status_code == 403
    assert stack.user_repo.get_by_username("mallory") is None
    assert "auth.signup_rejected_role" in stack.events.names()


def test_signup_validation_and_conflict(client):
    assert (
        client.post("/auth/signup", json={"username": "bob.b", "password": "a" * 7}).status_code
        == 422
    )
    assert (
        client.post("/auth/signup", json={"username": "bob.b", "password": "a" * 8}).status_code
        == 201
    )
    assert (
        client.post("/auth/signup", json={"username": "bob.b", "password": PW}).status_code == 409
    )
    assert client.post("/auth/signup", json={"username": "x", "password": PW}).status_code == 422
    assert (
        client.post("/auth/signup", json={"username": "bob.c", "password": "123"}).status_code
        == 422
    )
    assert client.post("/auth/signup", json={"username": "bob.c"}).status_code == 422


def test_login_failures_are_indistinguishable(client):
    signup(client)
    wrong = login(new_client_from(client), "alice", "wrong-password-9")
    ghost = login(new_client_from(client), "ghost", "wrong-password-9")
    assert wrong.status_code == ghost.status_code == 401 and wrong.json() == ghost.json()


def new_client_from(client) -> TestClient:
    return TestClient(client.app)


def test_admin_assigns_roles_and_the_new_role_applies_immediately(stack):
    admin = make_admin(stack)
    alice = make_user(stack, "alice")
    alice_id = alice.get("/auth/me").json()["id"]
    assert alice.get("/issues/emergency-queue").status_code == 403
    r = put(admin, f"/admin/users/{alice_id}/role", {"role": "crew"})
    assert r.status_code == 200 and r.json()["role"] == "crew"
    assert alice.get("/issues/emergency-queue").status_code == 200  # same access token, new role
    assert put(admin, f"/admin/users/{alice_id}/role", {"role": "emperor"}).status_code == 422
    assert [u["username"] for u in admin.get("/admin/users").json()] == ["alice", "root.admin"]


def test_last_admin_cannot_be_demoted(stack):
    admin = make_admin(stack)
    admin_id = admin.get("/auth/me").json()["id"]
    assert put(admin, f"/admin/users/{admin_id}/role", {"role": "resident"}).status_code == 409


# --- issues ------------------------------------------------------------------------------------


def test_reporting_requires_login(client):
    assert post(client, "/issues", REPORT).status_code == 401


def test_report_returns_the_backend_score_and_geocoded_address(stack):
    alice = make_user(stack, "alice")
    r = post(alice, "/issues", REPORT)
    assert r.status_code == 201
    body = r.json()
    assert body["priority_score"] == 5.0 and body["escalated"] is False
    assert body["address"] == "12 Elm St" and body["status"] == "open"
    assert (body["latitude"], body["longitude"]) == (40.7, -74.0)
    assert body["reporter_contact"] == "555-0100"  # the owner sees their own contact info


def test_escalation_at_fifteen_reaches_the_emergency_queue(stack):
    alice = make_user(stack, "alice")
    bob = make_user(stack, "bob.b")
    crew = make_user(stack, "crew.one", "crew")
    issue = post(alice, "/issues", REPORT).json()
    for _ in range(5):
        r = post(bob, f"/issues/{issue['id']}/duplicates")
    assert r.json()["priority_score"] == 15.0 and r.json()["escalated"] is True
    queue = crew.get("/issues/emergency-queue").json()
    assert [q["id"] for q in queue] == [issue["id"]]
    assert "issue.escalated" in stack.events.names()


def test_fourteen_does_not_escalate(stack):
    alice = make_user(stack, "alice")
    issue = post(alice, "/issues", REPORT).json()
    stack.clock.advance(days=2)
    assert alice.get("/issues").status_code == 401  # the 15-minute access token has expired
    alice = new_client(stack)
    login(alice, "alice")
    for _ in range(5):
        r = post(alice, f"/issues/{issue['id']}/duplicates")
    assert r.json()["priority_score"] == 14.0 and r.json()["escalated"] is False


def test_residents_see_only_their_own_and_crew_sees_all_in_priority_order(stack):
    alice = make_user(stack, "alice")
    bob = make_user(stack, "bob.b")
    crew = make_user(stack, "crew.one", "crew")
    mine = post(alice, "/issues", {**REPORT, "issue_type": "graffiti"}).json()
    theirs = post(bob, "/issues", {**REPORT, "issue_type": "downed_tree"}).json()
    assert [i["id"] for i in alice.get("/issues").json()] == [mine["id"]]
    assert alice.get(f"/issues/{theirs['id']}").status_code == 404
    assert [i["id"] for i in crew.get("/issues").json()] == [theirs["id"], mine["id"]]
    assert crew.get(f"/issues/{mine['id']}").json()["reporter_contact"] == "555-0100"
    assert post(bob, f"/issues/{mine['id']}/duplicates").json()["reporter_contact"] is None


def test_status_changes_are_for_crew_and_resolving_leaves_the_queue(stack):
    alice = make_user(stack, "alice")
    crew = make_user(stack, "crew.one", "crew")
    issue = post(alice, "/issues", {**REPORT, "issue_type": "water_main_leak"}).json()
    assert put(alice, f"/issues/{issue['id']}/status", {"status": "resolved"}).status_code == 403
    assert (
        put(crew, f"/issues/{issue['id']}/status", {"status": "in_progress"}).json()["status"]
        == "in_progress"
    )
    done = put(crew, f"/issues/{issue['id']}/status", {"status": "resolved"})
    assert done.json()["status"] == "resolved" and done.json()["resolved_at"]
    assert put(crew, f"/issues/{issue['id']}/status", {"status": "open"}).status_code == 409
    assert post(alice, f"/issues/{issue['id']}/duplicates").status_code == 409


@pytest.mark.parametrize(
    "patch",
    [
        {"latitude": 91},
        {"longitude": -181},
        {"description": ""},
        {"issue_type": "ufo"},
        {"description": "x" * 2001},
    ],
)
def test_report_validation(stack, patch):
    alice = make_user(stack, "alice")
    assert post(alice, "/issues", {**REPORT, **patch}).status_code == 422


def test_unknown_issue_is_404_and_bad_id_is_422(stack):
    crew = make_user(stack, "crew.one", "crew")
    assert crew.get("/issues/00000000-0000-0000-0000-000000000000").status_code == 404
    assert crew.get("/issues/not-a-uuid").status_code == 422


# --- CSRF, rate limits, headers, health, telemetry ------------------------------------------------


def test_cookie_requests_without_the_csrf_header_are_refused(stack):
    alice = make_user(stack, "alice")
    assert alice.post("/issues", json=REPORT).status_code == 403
    assert alice.post("/auth/logout").status_code == 403
    assert alice.get("/issues").status_code == 200  # reads are safe
    assert post(alice, "/issues", REPORT).status_code == 201


def test_bearer_token_clients_need_no_csrf_header(stack):
    make_user(stack, "alice")
    token = stack.auth.login("alice", PW).access_token
    c = new_client(stack)
    r = c.post("/issues", json=REPORT, headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 201


def test_login_is_rate_limited(stack):
    services = Services(stack.auth, stack.issues, stack.events, stack.readiness)
    app = TestClient(
        create_app(services, AppConfig(cookie_secure=False, auth_rate_limit_per_minute=3))
    )
    codes = [login(app, "ghost", "whatever-1").status_code for _ in range(5)]
    assert codes == [401, 401, 401, 429, 429]


def test_correlation_id_is_echoed_generated_and_sanitised(client):
    assert (
        client.get("/health/live", headers={"X-Correlation-ID": "req-12345678"}).headers[
            "X-Correlation-ID"
        ]
        == "req-12345678"
    )
    assert len(client.get("/health/live").headers["X-Correlation-ID"]) == 32
    hostile = client.get("/health/live", headers={"X-Correlation-ID": "a b\tc;drop"})
    assert hostile.headers["X-Correlation-ID"] != "a b\tc;drop"


def test_requests_emit_metrics_events_with_the_route_template_not_the_id(stack):
    crew = make_user(stack, "crew.one", "crew")
    crew.get("/issues/00000000-0000-0000-0000-000000000000")
    routes = {a.get("route") for n, a in stack.events.items if n == "http.request"}
    assert "/issues/{issue_id}" in routes
    assert not any("0000" in str(r) for r in routes)
    assert any(n == "http.denied" for n, _ in stack.events.items) is False


def test_denied_requests_are_counted(client, stack):
    client.get("/issues")
    assert ("http.denied", {"status": 401}) in stack.events.items


def test_events_never_contain_passwords_tokens_or_contact_info(stack):
    alice = make_user(stack, "alice")
    post(alice, "/issues", REPORT)
    login(new_client(stack), "alice", "wrong-password-9")
    dump = str(stack.events.items)
    for forbidden in (PW, "wrong-password-9", "555-0100", "access_token", "alice"):
        assert forbidden not in dump


def test_health_endpoints_and_readiness_failure(stack):
    app = TestClient(stack.app())
    assert app.get("/health/live").json() == {"status": "ok"}
    assert app.get("/health/ready").status_code == 200

    class Down:
        def ready(self):
            return False

    down = TestClient(
        create_app(Services(stack.auth, stack.issues, stack.events, Down()), AppConfig())
    )
    r = down.get("/health/ready")
    assert r.status_code == 503 and r.json() == {"status": "unavailable"}
    assert down.get("/health/live").status_code == 200


def test_ui_reports_are_accepted_without_free_text(client, stack):
    assert (
        client.post(
            "/telemetry/ui", json={"kind": "web_vital", "name": "LCP", "value": 1800}
        ).status_code
        == 202
    )
    assert (
        client.post("/telemetry/ui", json={"kind": "error", "name": "TypeError"}).status_code == 202
    )
    bad = {"kind": "error", "name": "user alice@example.com failed"}
    assert client.post("/telemetry/ui", json=bad).status_code == 422
    assert "alice" not in str(stack.events.items)
    assert (
        "ui.report",
        {"kind": "web_vital", "measure": "LCP", "value": 1800.0},
    ) in stack.events.items


def test_unhandled_errors_return_a_generic_500(stack):
    class Boom:
        def ready(self):
            raise RuntimeError("secret detail")

    app = TestClient(
        create_app(Services(stack.auth, stack.issues, stack.events, Boom()), AppConfig()),
        raise_server_exceptions=False,
    )
    r = app.get("/health/ready")
    assert r.status_code == 500 and "secret detail" not in r.text
    assert "http.error" in stack.events.names()


def test_openapi_schema_is_published_for_the_ui_client(client):
    paths = client.get("/openapi.json").json()["paths"]
    for p in ("/auth/login", "/auth/signup", "/issues", "/issues/emergency-queue", "/admin/users"):
        assert p in paths
