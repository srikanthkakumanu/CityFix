"""Request and response schemas (pydantic lives here, never in domain or application)."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from cityfix.application.issues import IssueView
from cityfix.domain.issue import Status
from cityfix.domain.issue_type import IssueType
from cityfix.domain.user import Role, User

# Length caps only; the 8-character rule lives in the domain so there is one source of truth.
_PASSWORD = Field(max_length=256, repr=False)


class SignUpRequest(BaseModel):
    username: str = Field(max_length=64)
    password: str = _PASSWORD
    # Present only so a probing client can be detected and refused; only "resident" is accepted.
    role: str | None = Field(default=None, max_length=32)


class LoginRequest(BaseModel):
    username: str = Field(max_length=64)
    password: str = _PASSWORD


class ChangePasswordRequest(BaseModel):
    current_password: str = _PASSWORD
    new_password: str = _PASSWORD


class CreateUserRequest(BaseModel):
    username: str = Field(max_length=64)
    password: str = _PASSWORD
    role: Role


class AssignRoleRequest(BaseModel):
    role: Role


class UserOut(BaseModel):
    id: UUID
    username: str
    role: Role
    must_change_password: bool

    @classmethod
    def of(cls, user: User) -> UserOut:
        return cls(
            id=user.id,
            username=user.username.value,
            role=user.role,
            must_change_password=user.must_change_password,
        )


class SessionOut(BaseModel):
    """Tokens travel in cookies only, never in the body."""

    user_id: UUID
    role: Role
    must_change_password: bool


class ReportIssueRequest(BaseModel):
    issue_type: IssueType
    description: str = Field(min_length=1, max_length=2000)
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    reporter_contact: str | None = Field(default=None, max_length=200)


class StatusRequest(BaseModel):
    status: Status


class IssueOut(BaseModel):
    model_config = ConfigDict(use_enum_values=True)

    id: UUID
    issue_type: IssueType
    description: str
    latitude: float
    longitude: float
    address: str | None
    status: Status
    duplicates: int
    reported_at: datetime
    resolved_at: datetime | None
    priority_score: float
    escalated: bool
    reporter_contact: str | None

    @classmethod
    def of(cls, view: IssueView) -> IssueOut:
        i = view.issue
        return cls(
            id=i.id,
            issue_type=i.issue_type,
            description=i.description,
            latitude=i.location.latitude,
            longitude=i.location.longitude,
            address=i.address,
            status=i.status,
            duplicates=i.duplicates,
            reported_at=i.reported_at,
            resolved_at=i.resolved_at,
            priority_score=view.score,
            escalated=view.escalated,
            reporter_contact=i.reporter_contact,
        )


class UiReport(BaseModel):
    """Front-end error or performance report: names and numbers only, no free text."""

    kind: str = Field(pattern=r"^(error|web_vital)$")
    name: str = Field(pattern=r"^[A-Za-z0-9_.-]{1,40}$")
    value: float | None = None
