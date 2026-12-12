"""Configuration from the environment. The only module that reads MAPBOX_API_KEY or the JWT key."""

import os
from dataclasses import dataclass, field


class SettingsError(RuntimeError):
    pass


@dataclass(frozen=True)
class Settings:
    database_url: str = field(repr=False)
    jwt_signing_key: str = field(repr=False)
    jwt_key_id: str = "k1"
    jwt_previous_key: str | None = field(default=None, repr=False)
    jwt_previous_key_id: str | None = None
    jwt_issuer: str = "cityfix"
    jwt_audience: str = "cityfix-api"
    access_token_minutes: int = 15
    refresh_token_days: int = 7
    mapbox_api_key: str | None = field(default=None, repr=False)
    cookie_secure: bool = True
    cors_origins: tuple[str, ...] = ()
    otlp_endpoint: str | None = None
    service_name: str = "cityfix-api"
    first_admin_username: str | None = None
    first_admin_password: str | None = field(default=None, repr=False)

    @classmethod
    def from_env(cls, env: dict[str, str] | None = None) -> Settings:
        e = os.environ if env is None else env
        for name in ("DATABASE_URL", "JWT_SIGNING_KEY"):
            if not e.get(name):
                raise SettingsError(f"{name} must be set in the environment")
        key = e["JWT_SIGNING_KEY"]
        if len(key.encode()) < 32:
            raise SettingsError("JWT_SIGNING_KEY must be at least 32 bytes")
        return cls(
            database_url=e["DATABASE_URL"],
            jwt_signing_key=key,
            jwt_key_id=e.get("JWT_KEY_ID", "k1"),
            jwt_previous_key=e.get("JWT_PREVIOUS_KEY") or None,
            jwt_previous_key_id=e.get("JWT_PREVIOUS_KEY_ID") or None,
            jwt_issuer=e.get("JWT_ISSUER", "cityfix"),
            jwt_audience=e.get("JWT_AUDIENCE", "cityfix-api"),
            access_token_minutes=int(e.get("ACCESS_TOKEN_MINUTES", "15")),
            refresh_token_days=int(e.get("REFRESH_TOKEN_DAYS", "7")),
            mapbox_api_key=e.get("MAPBOX_API_KEY") or None,
            cookie_secure=e.get("COOKIE_SECURE", "true").lower() != "false",
            cors_origins=tuple(o for o in e.get("CORS_ORIGINS", "").split(",") if o),
            otlp_endpoint=e.get("OTEL_EXPORTER_OTLP_ENDPOINT") or None,
            service_name=e.get("OTEL_SERVICE_NAME", "cityfix-api"),
            first_admin_username=e.get("FIRST_ADMIN_USERNAME") or None,
            first_admin_password=e.get("FIRST_ADMIN_PASSWORD") or None,
        )
