from fastapi import APIRouter, Request, Response
from sqlalchemy import select

from app.api.deps import AdminDep, DbDep
from app.core import ratelimit
from app.core.config import settings
from app.core.errors import DomainError, Unauthorized
from app.core.net import client_ip
from app.core.security import (
    admin_from_reset_token,
    create_access_token,
    create_reset_token,
    dummy_verify,
    hash_password,
    new_csrf_token,
    new_totp_secret,
    totp_uri,
    validate_password,
    verify_password,
    verify_totp,
)
from app.core.timeutil import utcnow
from app.models.admin import Admin
from app.models.system import RevokedToken
from app.schemas.misc import (
    AdminOut,
    ForgotPasswordIn,
    LoginIn,
    PasswordChangeIn,
    ResetPasswordIn,
    TokenOut,
    TotpCodeIn,
    TotpDisableIn,
    TotpSetupOut,
)
from app.services import audit, notifications

router = APIRouter(prefix="/auth", tags=["auth"])


def _set_cookies(response: Response, token: str, csrf: str) -> None:
    age, secure, samesite = settings.access_token_minutes * 60, settings.secure_cookies, settings.cookie_samesite
    # JavaScript cannot read the session cookie; the site echoes the (readable) csrf cookie in X-CSRF-Token
    response.set_cookie(
        settings.session_cookie_name, token, max_age=age, path="/", secure=secure, httponly=True, samesite=samesite
    )
    response.set_cookie(settings.csrf_cookie_name, csrf, max_age=age, path="/", secure=secure, httponly=False, samesite=samesite)


def _clear_cookies(response: Response) -> None:
    for name in (settings.session_cookie_name, settings.csrf_cookie_name):
        response.delete_cookie(name, path="/", secure=settings.secure_cookies, samesite=settings.cookie_samesite)


@router.post("/login", response_model=TokenOut, summary="Sign in (returns a bearer token AND sets a secure session cookie)")
def login(data: LoginIn, request: Request, response: Response, db: DbDep):
    ip, email = client_ip(request), data.email.lower()
    window = settings.login_window_seconds
    b_email, b_ip = f"login:email:{email}", f"login:ip:{ip}"
    ratelimit.block_if_over(b_email, settings.login_max_failures_email, window)  # SEC-3
    ratelimit.block_if_over(b_ip, settings.login_max_failures_ip, window)

    admin = db.execute(select(Admin).where(Admin.email == email)).scalars().first()
    if admin is None or not admin.is_active:
        dummy_verify(data.password)  # SEC-8: same timing as a real check
        password_ok = False
    else:
        password_ok = verify_password(data.password, admin.password_hash)
    if not password_ok:
        ratelimit.record(b_email)
        ratelimit.record(b_ip)
        audit.log_independent(email, "login_failed", "admin", admin.id if admin else None)
        raise Unauthorized("Incorrect email or password.", "invalid_credentials")
    assert admin is not None

    if admin.totp_enabled:
        if not data.otp:
            raise Unauthorized("Enter the 6-digit code from your authenticator app.", "otp_required")
        if not admin.totp_secret or not verify_totp(admin.totp_secret, data.otp):
            ratelimit.record(b_email)
            ratelimit.record(b_ip)
            audit.log_independent(email, "login_failed_otp", "admin", admin.id)
            raise Unauthorized("That code is not right.", "invalid_otp")

    token, _, exp = create_access_token(admin)
    csrf = new_csrf_token()
    admin.last_login_at = utcnow()
    audit.add(db, admin, "login", "admin", admin.id)
    db.commit()
    ratelimit.clear(b_email)  # after our own commit, so the two transactions never collide
    _set_cookies(response, token, csrf)
    return TokenOut(access_token=token, expires_at=exp, csrf_token=csrf)


@router.post("/logout", status_code=204, summary="Sign out: this token stops working immediately (SEC-4)")
def logout(request: Request, response: Response, admin: AdminDep, db: DbDep):
    db.merge(RevokedToken(jti=request.state.jti, expires_at=request.state.token_exp))
    audit.add(db, admin, "logout", "admin", admin.id)
    db.commit()
    _clear_cookies(response)


@router.post("/logout-all", status_code=204, summary="Sign out of every device")
def logout_all(response: Response, admin: AdminDep, db: DbDep):
    admin.token_version += 1
    audit.add(db, admin, "logout_all", "admin", admin.id)
    db.commit()
    _clear_cookies(response)


@router.get("/me", response_model=AdminOut)
def me(admin: AdminDep):
    return admin


@router.post("/change-password", response_model=TokenOut, summary="Change password (signs out all other devices)")
def change_password(data: PasswordChangeIn, response: Response, admin: AdminDep, db: DbDep):
    if not verify_password(data.current_password, admin.password_hash):
        raise DomainError("Current password is incorrect.", 400, "wrong_password")
    validate_password(data.new_password, admin.email)
    admin.password_hash, admin.password_changed_at = hash_password(data.new_password), utcnow()
    admin.token_version += 1
    audit.add(db, admin, "password_changed", "admin", admin.id)
    db.commit()
    token, _, exp = create_access_token(admin)
    csrf = new_csrf_token()
    _set_cookies(response, token, csrf)
    return TokenOut(access_token=token, expires_at=exp, csrf_token=csrf)


@router.post("/forgot-password", status_code=202, summary="Email a password reset link (always answers the same)")
def forgot_password(data: ForgotPasswordIn, request: Request, db: DbDep):
    ip, email = client_ip(request), data.email.lower()
    if settings.rate_limit_forgot_per_hour:
        ratelimit.enforce(f"forgot:ip:{ip}", settings.rate_limit_forgot_per_hour, 3600)
        ratelimit.enforce(f"forgot:email:{email}", 3, 3600)
    admin = db.execute(select(Admin).where(Admin.email == email)).scalars().first()
    if admin is not None and admin.is_active:
        link = f"{settings.frontend_url.rstrip('/')}/admin/reset-password?token={create_reset_token(admin)}"
        notifications.notify_password_reset(admin.email, link)
        audit.log_independent(email, "password_reset_requested", "admin", admin.id)
    return {"detail": "If that email belongs to an admin, a reset link has been sent."}


@router.post("/reset-password", status_code=204, summary="Set a new password using the emailed link (works once)")
def reset_password(data: ResetPasswordIn, db: DbDep):
    admin = admin_from_reset_token(db, data.token)
    validate_password(data.new_password, admin.email)
    admin.password_hash, admin.password_changed_at = hash_password(data.new_password), utcnow()
    admin.token_version += 1
    audit.add(db, admin, "password_reset", "admin", admin.id)
    db.commit()


# ------------------------------------------------------------------ two-factor (optional)
@router.post("/2fa/setup", response_model=TotpSetupOut, summary="Start two-factor: scan the secret in an authenticator app")
def totp_setup(admin: AdminDep, db: DbDep):
    if admin.totp_enabled:
        raise DomainError("Two-factor is already on.", 409, "already_enabled")
    admin.totp_secret = new_totp_secret()
    db.commit()
    return TotpSetupOut(secret=admin.totp_secret, otpauth_uri=totp_uri(admin.totp_secret, admin.email))


@router.post("/2fa/enable", status_code=204, summary="Finish two-factor by entering a code from the app")
def totp_enable(data: TotpCodeIn, admin: AdminDep, db: DbDep):
    if not admin.totp_secret or not verify_totp(admin.totp_secret, data.code):
        raise DomainError("That code is not right. Check the time on your phone and try again.", 400, "invalid_otp")
    admin.totp_enabled = True
    audit.add(db, admin, "2fa_enabled", "admin", admin.id)
    db.commit()


@router.post("/2fa/disable", status_code=204)
def totp_disable(data: TotpDisableIn, admin: AdminDep, db: DbDep):
    if not verify_password(data.password, admin.password_hash) or not (
        admin.totp_secret and verify_totp(admin.totp_secret, data.code)
    ):
        raise DomainError("Password or code is not right.", 400, "invalid_credentials")
    admin.totp_enabled, admin.totp_secret = False, None
    audit.add(db, admin, "2fa_disabled", "admin", admin.id)
    db.commit()
