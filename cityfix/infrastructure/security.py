"""Password hasher (Argon2id) and JWT service. No homemade cryptography: argon2-cffi and PyJWT."""

from datetime import UTC, datetime, timedelta
from uuid import UUID

import jwt
from argon2 import PasswordHasher as _Argon2
from argon2.exceptions import InvalidHashError, VerificationError

from cityfix.application.errors import NotAuthenticated
from cityfix.application.ports import SCOPE_CHANGE_PASSWORD, SCOPE_FULL, Clock, TokenClaims
from cityfix.domain.user import Role
from cityfix.infrastructure.settings import Settings

_ALGORITHM = "HS256"  # fixed in code; the algorithm is never taken from the token header


class Argon2Hasher:
    def __init__(self) -> None:
        self._argon = _Argon2()
        self._dummy = self._argon.hash("not-a-real-password")

    def hash(self, password: str) -> str:
        return self._argon.hash(password)

    def verify(self, password: str, password_hash: str | None) -> bool:
        try:
            if password_hash is None:
                self._argon.verify(self._dummy, password)  # same work as a real check
                return False
            return self._argon.verify(password_hash, password)
        except VerificationError, InvalidHashError:
            return False


class JwtTokenService:
    def __init__(self, settings: Settings, clock: Clock) -> None:
        self._s = settings
        self._clock = clock
        self._keys = {settings.jwt_key_id: settings.jwt_signing_key}
        if settings.jwt_previous_key and settings.jwt_previous_key_id:
            self._keys[settings.jwt_previous_key_id] = settings.jwt_previous_key

    def issue_access_token(self, user_id: UUID, role: Role, scope: str) -> str:
        if scope not in (SCOPE_FULL, SCOPE_CHANGE_PASSWORD):
            raise ValueError("unknown token scope")
        now = self._clock.now()
        payload = {
            "sub": str(user_id),
            "role": role.value,
            "scope": scope,
            "iss": self._s.jwt_issuer,
            "aud": self._s.jwt_audience,
            "iat": int(now.timestamp()),
            "exp": int((now + timedelta(minutes=self._s.access_token_minutes)).timestamp()),
        }
        return jwt.encode(
            payload,
            self._s.jwt_signing_key,
            algorithm=_ALGORITHM,
            headers={"kid": self._s.jwt_key_id},
        )

    def verify_access_token(self, token: str) -> TokenClaims:
        try:
            header = jwt.get_unverified_header(token)
            key = self._keys.get(header.get("kid", ""))
            if key is None:
                raise NotAuthenticated("invalid token")
            payload = jwt.decode(
                token,
                key,
                algorithms=[_ALGORITHM],
                audience=self._s.jwt_audience,
                issuer=self._s.jwt_issuer,
                options={"require": ["exp", "iss", "aud", "sub"], "verify_exp": False},
            )
            expires = datetime.fromtimestamp(payload["exp"], UTC)
            if expires <= self._clock.now():  # expiry checked against the injected clock
                raise NotAuthenticated("invalid token")
            return TokenClaims(
                user_id=UUID(payload["sub"]),
                role=Role(payload["role"]),
                scope=payload["scope"],
                expires_at=expires,
            )
        except NotAuthenticated:
            raise
        except (jwt.PyJWTError, KeyError, ValueError) as exc:
            raise NotAuthenticated("invalid token") from exc
