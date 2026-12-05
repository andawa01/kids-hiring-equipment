from datetime import date, datetime

from pydantic import BaseModel, EmailStr, Field, computed_field, model_validator

from app.models.admin import AdminRole
from app.models.misc import TransportKind
from app.schemas.common import Money, ORMModel


# ---------------------------------------------------------------- auth
class LoginIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=200)
    otp: str | None = Field(default=None, max_length=10, description="6-digit code, only if two-factor is switched on")


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"  # noqa: S105
    expires_at: datetime
    csrf_token: str = Field(
        description="send as X-CSRF-Token on writes when you use the session COOKIE instead of the bearer token"
    )


class AdminOut(ORMModel):
    id: int
    email: str
    full_name: str
    role: AdminRole
    is_active: bool
    totp_enabled: bool
    last_login_at: datetime | None = None


class PasswordChangeIn(BaseModel):
    current_password: str
    new_password: str = Field(min_length=10, max_length=128)


class ForgotPasswordIn(BaseModel):
    email: EmailStr


class ResetPasswordIn(BaseModel):
    token: str = Field(min_length=20, max_length=2000)
    new_password: str = Field(min_length=10, max_length=128)


class TotpSetupOut(BaseModel):
    secret: str
    otpauth_uri: str


class TotpCodeIn(BaseModel):
    code: str = Field(min_length=6, max_length=10)


class TotpDisableIn(BaseModel):
    password: str
    code: str = Field(min_length=6, max_length=10)


class AdminCreate(BaseModel):
    email: EmailStr
    full_name: str = Field(default="", max_length=120)
    password: str = Field(min_length=10, max_length=128)
    role: AdminRole = AdminRole.STAFF


class AdminUpdate(BaseModel):
    full_name: str | None = Field(default=None, max_length=120)
    role: AdminRole | None = None
    is_active: bool | None = None
    new_password: str | None = Field(default=None, min_length=10, max_length=128)


# ---------------------------------------------------------------- transport / blackout / dashboard / audit
class TransportBase(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    kind: TransportKind = TransportKind.DRIVER
    phone: str = Field(min_length=7, max_length=32)
    areas_served: str = Field(default="", max_length=1000)
    is_active: bool = True
    sort_order: int = Field(default=0, ge=0, description="lower numbers appear first")


class TransportCreate(TransportBase):
    pass


class TransportUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    kind: TransportKind | None = None
    phone: str | None = Field(default=None, min_length=7, max_length=32)
    areas_served: str | None = Field(default=None, max_length=1000)
    is_active: bool | None = None
    sort_order: int | None = Field(default=None, ge=0)


class TransportOut(TransportBase, ORMModel):
    id: int

    @computed_field  # type: ignore[prop-decorator]
    @property
    def tel_link(self) -> str:
        """Tap-to-call link for the Transport page."""
        return "tel:" + "".join(c for c in self.phone if c.isdigit() or c == "+")


class BlackoutIn(BaseModel):
    start_date: date
    end_date: date
    reason: str = Field(default="", max_length=200)

    @model_validator(mode="after")
    def _dates(self):
        if self.end_date < self.start_date:
            raise ValueError("end_date cannot be before start_date.")
        return self


class BlackoutOut(BlackoutIn, ORMModel):
    id: int


class DashboardOut(BaseModel):
    pending_requests: int
    upcoming_bookings: int  # approved, starting in the next 14 days
    equipment_out_today: list[dict]
    revenue_this_month: Money
    outstanding_balance: Money


class AuditOut(ORMModel):
    id: int
    created_at: datetime
    actor: str
    action: str
    entity: str
    entity_id: str | None
    before: dict | None
    after: dict | None
    ip: str | None
    request_id: str | None


class HealthOut(BaseModel):
    status: str
    database: str | None = None
    version: str | None = None
