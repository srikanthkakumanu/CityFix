from dataclasses import dataclass
from uuid import UUID

from cityfix.application.errors import Forbidden, PasswordChangeRequired
from cityfix.application.ports import SCOPE_FULL
from cityfix.domain.user import Permission, Role, has_permission


@dataclass(frozen=True)
class Actor:
    """The authenticated caller, built by the interface from a verified token and a user lookup."""

    user_id: UUID
    role: Role
    scope: str = SCOPE_FULL

    def require(self, permission: Permission) -> None:
        if self.scope != SCOPE_FULL:
            raise PasswordChangeRequired("password change required")
        if not has_permission(self.role, permission):
            raise Forbidden("not allowed")
