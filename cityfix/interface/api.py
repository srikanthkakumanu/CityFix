"""FastAPI application factory. Infrastructure objects are injected from the composition root."""

import re
import secrets
import time
from dataclasses import dataclass
from typing import Protocol
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, FastAPI, HTTPException, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from cityfix.application.actor import Actor
from cityfix.application.auth import AuthService, Session
from cityfix.application.context import correlation_id
from cityfix.application.errors import (
    Conflict,
    Forbidden,
    NotAuthenticated,
    NotFound,
    PasswordChangeRequired,
)
from cityfix.application.issues import IssueService
from cityfix.application.ports import Events
from cityfix.domain.errors import InvalidTransition, ValidationError
from cityfix.interface import schemas as s
from cityfix.interface.ratelimit import RateLimiter

ACCESS_COOKIE = "access_token"
REFRESH_COOKIE = "refresh_token"
CSRF_COOKIE = "csrf_token"
CSRF_HEADER = "X-CSRF-Token"
CORRELATION_HEADER = "X-Correlation-ID"
_SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}
_CORRELATION_OK = re.compile(r"^[A-Za-z0-9-]{8,64}$")


class Readiness(Protocol):
    def ready(self) -> bool: ...


@dataclass(frozen=True)
class AppConfig:
    cookie_secure: bool = True
    cors_origins: tuple[str, ...] = ()
    auth_rate_limit_per_minute: int = 10
    access_cookie_seconds: int = 15 * 60
    refresh_cookie_seconds: int = 7 * 24 * 3600


@dataclass(frozen=True)
class Services:
    auth: AuthService
    issues: IssueService
    events: Events
    readiness: Readiness


def create_app(services: Services, config: AppConfig | None = None) -> FastAPI:
    cfg = config or AppConfig()
    app = FastAPI(title="CityFix API", version="0.1.0")
    limiter = RateLimiter(cfg.auth_rate_limit_per_minute)
    auth_limit = Depends(limiter.dependency("auth"))
    reset_limit = Depends(limiter.dependency("admin-reset"))

    if cfg.cors_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=list(cfg.cors_origins),
            allow_credentials=True,
            allow_methods=["GET", "POST", "PUT"],
            allow_headers=["Content-Type", CSRF_HEADER, CORRELATION_HEADER],
        )

    # --- middleware: correlation ID and request metrics ---------------------------------------

    @app.middleware("http")
    async def request_context(request: Request, call_next):
        incoming = request.headers.get(CORRELATION_HEADER, "")
        cid = incoming if _CORRELATION_OK.match(incoming) else uuid4().hex
        token = correlation_id.set(cid)
        started = time.perf_counter()
        status = 500
        try:
            response = await call_next(request)
            status = response.status_code
        except Exception:
            services.events.emit("http.error")
            response = JSONResponse({"detail": "internal error"}, status_code=500)
        finally:
            route = request.scope.get("route")
            services.events.emit(
                "http.request",
                route=getattr(route, "path", "unmatched"),
                method=request.method,
                status=status,
                duration_ms=round((time.perf_counter() - started) * 1000, 1),
            )
            if status in (401, 403):
                services.events.emit("http.denied", status=status)
            correlation_id.reset(token)
        response.headers[CORRELATION_HEADER] = cid
        return response

    # --- error mapping --------------------------------------------------------------------------

    def error(status: int, detail: str):
        async def handler(_: Request, exc: Exception) -> JSONResponse:
            return JSONResponse({"detail": detail or str(exc)}, status_code=status)

        return handler

    app.add_exception_handler(NotAuthenticated, error(401, "not authenticated"))
    app.add_exception_handler(PasswordChangeRequired, error(403, "password_change_required"))
    app.add_exception_handler(Forbidden, error(403, "forbidden"))
    app.add_exception_handler(NotFound, error(404, "not found"))
    app.add_exception_handler(Conflict, error(409, "conflict"))
    app.add_exception_handler(InvalidTransition, error(409, "invalid transition"))

    async def validation(_: Request, exc: Exception) -> JSONResponse:
        return JSONResponse({"detail": str(exc)}, status_code=422)

    app.add_exception_handler(ValidationError, validation)

    # --- cookies and dependencies ------------------------------------------------------------------

    def set_session_cookies(response: Response, session: Session) -> None:
        common = {"httponly": True, "secure": cfg.cookie_secure, "samesite": "strict"}
        response.set_cookie(
            ACCESS_COOKIE, session.access_token, max_age=cfg.access_cookie_seconds, **common
        )
        if session.refresh_token:
            response.set_cookie(
                REFRESH_COOKIE,
                session.refresh_token,
                max_age=cfg.refresh_cookie_seconds,
                path="/auth",
                **common,
            )
        response.set_cookie(
            CSRF_COOKIE,
            secrets.token_urlsafe(24),
            max_age=cfg.refresh_cookie_seconds,
            httponly=False,
            secure=cfg.cookie_secure,
            samesite="strict",
        )

    def clear_session_cookies(response: Response) -> None:
        response.delete_cookie(ACCESS_COOKIE)
        response.delete_cookie(REFRESH_COOKIE, path="/auth")
        response.delete_cookie(CSRF_COOKIE)

    def check_csrf(request: Request) -> None:
        """Double-submit check for state-changing requests that rely on cookies."""
        if request.method in _SAFE_METHODS or request.headers.get("Authorization"):
            return
        if not (request.cookies.get(ACCESS_COOKIE) or request.cookies.get(REFRESH_COOKIE)):
            return
        cookie, header = request.cookies.get(CSRF_COOKIE), request.headers.get(CSRF_HEADER)
        if not cookie or not header or not secrets.compare_digest(cookie, header):
            raise HTTPException(status_code=403, detail="csrf check failed")

    def bearer_or_cookie(request: Request) -> str:
        header = request.headers.get("Authorization", "")
        if header.lower().startswith("bearer "):
            return header[7:].strip()
        token = request.cookies.get(ACCESS_COOKIE)
        if not token:
            raise NotAuthenticated("missing token")
        return token

    def any_actor(request: Request) -> Actor:
        """Authenticated caller, including a limited must-change session."""
        check_csrf(request)
        return services.auth.authenticate(bearer_or_cookie(request))

    def full_actor(actor: Actor = Depends(any_actor)) -> Actor:
        if actor.scope != "full":
            raise PasswordChangeRequired("password change required")
        return actor

    def admin_actor(actor: Actor = Depends(full_actor)) -> Actor:
        # Role is also checked inside every use case; this gives a 403 before any work happens.
        from cityfix.domain.user import Permission

        actor.require(Permission.MANAGE_USERS)
        return actor

    # --- auth routes --------------------------------------------------------------------------------

    auth = APIRouter(prefix="/auth", tags=["auth"])

    def session_out(session: Session) -> s.SessionOut:
        return s.SessionOut(
            user_id=session.user_id,
            role=session.role,
            must_change_password=session.must_change_password,
        )

    @auth.post("/signup", status_code=201, dependencies=[auth_limit])
    def signup(body: s.SignUpRequest) -> s.UserOut:
        return s.UserOut.of(services.auth.register(body.username, body.password, body.role))

    @auth.post("/login", dependencies=[auth_limit])
    def login(body: s.LoginRequest, response: Response) -> s.SessionOut:
        session = services.auth.login(body.username, body.password)
        set_session_cookies(response, session)
        return session_out(session)

    @auth.post("/logout", status_code=204)
    def logout(request: Request, response: Response) -> None:
        check_csrf(request)
        services.auth.logout(request.cookies.get(REFRESH_COOKIE))
        clear_session_cookies(response)

    @auth.post("/refresh", dependencies=[auth_limit])
    def refresh(request: Request, response: Response) -> s.SessionOut:
        check_csrf(request)
        raw = request.cookies.get(REFRESH_COOKIE)
        if not raw:
            raise NotAuthenticated("missing token")
        session = services.auth.refresh(raw)
        set_session_cookies(response, session)
        return session_out(session)

    @auth.post("/change-password", dependencies=[auth_limit])
    def change_password(
        body: s.ChangePasswordRequest, response: Response, actor: Actor = Depends(any_actor)
    ) -> s.SessionOut:
        session = services.auth.change_password(actor, body.current_password, body.new_password)
        set_session_cookies(response, session)
        return session_out(session)

    @auth.get("/me")
    def me(actor: Actor = Depends(full_actor)) -> s.UserOut:
        return s.UserOut.of(services.auth.current_user(actor))

    # --- admin routes ------------------------------------------------------------------------------

    admin = APIRouter(prefix="/admin", tags=["admin"])

    @admin.get("/users")
    def list_users(actor: Actor = Depends(admin_actor)) -> list[s.UserOut]:
        return [s.UserOut.of(u) for u in services.auth.list_users(actor)]

    @admin.post("/users", status_code=201)
    def create_user(body: s.CreateUserRequest, actor: Actor = Depends(admin_actor)) -> s.UserOut:
        return s.UserOut.of(
            services.auth.create_user(actor, body.username, body.password, body.role)
        )

    @admin.put("/users/{user_id}/role")
    def assign_role(
        user_id: UUID, body: s.AssignRoleRequest, actor: Actor = Depends(admin_actor)
    ) -> s.UserOut:
        return s.UserOut.of(services.auth.assign_role(actor, user_id, body.role))

    @admin.post("/users/{user_id}/reset-password", status_code=204, dependencies=[reset_limit])
    def reset_password(user_id: UUID, actor: Actor = Depends(admin_actor)) -> None:
        services.auth.reset_password(actor, user_id)

    # --- issue routes --------------------------------------------------------------------------------

    issues = APIRouter(prefix="/issues", tags=["issues"])

    @issues.post("", status_code=201)
    def report(body: s.ReportIssueRequest, actor: Actor = Depends(full_actor)) -> s.IssueOut:
        view = services.issues.report(
            actor,
            body.issue_type,
            body.description,
            body.latitude,
            body.longitude,
            body.reporter_contact,
        )
        return s.IssueOut.of(view)

    @issues.get("")
    def list_issues(actor: Actor = Depends(full_actor)) -> list[s.IssueOut]:
        return [s.IssueOut.of(v) for v in services.issues.list_issues(actor)]

    @issues.get("/emergency-queue")
    def emergency_queue(actor: Actor = Depends(full_actor)) -> list[s.IssueOut]:
        return [s.IssueOut.of(v) for v in services.issues.emergency_queue(actor)]

    @issues.get("/{issue_id}")
    def get_issue(issue_id: UUID, actor: Actor = Depends(full_actor)) -> s.IssueOut:
        return s.IssueOut.of(services.issues.get(actor, issue_id))

    @issues.post("/{issue_id}/duplicates")
    def add_duplicate(issue_id: UUID, actor: Actor = Depends(full_actor)) -> s.IssueOut:
        return s.IssueOut.of(services.issues.add_duplicate(actor, issue_id))

    @issues.put("/{issue_id}/status")
    def change_status(
        issue_id: UUID, body: s.StatusRequest, actor: Actor = Depends(full_actor)
    ) -> s.IssueOut:
        return s.IssueOut.of(services.issues.change_status(actor, issue_id, body.status))

    # --- health and UI telemetry ------------------------------------------------------------------

    health = APIRouter(prefix="/health", tags=["health"])

    @health.get("/live")
    def live() -> dict[str, str]:
        return {"status": "ok"}

    @health.get("/ready")
    def ready() -> JSONResponse:
        ok = services.readiness.ready()
        return JSONResponse(
            {"status": "ok" if ok else "unavailable"}, status_code=200 if ok else 503
        )

    telemetry = APIRouter(prefix="/telemetry", tags=["telemetry"])

    @telemetry.post("/ui", status_code=202, dependencies=[Depends(limiter.dependency("ui"))])
    def ui_report(body: s.UiReport) -> None:
        attrs: dict[str, str | float] = {"kind": body.kind, "measure": body.name}
        if body.value is not None:
            attrs["value"] = body.value
        services.events.emit("ui.report", **attrs)

    for r in (auth, admin, issues, health, telemetry):
        app.include_router(r)
    return app
