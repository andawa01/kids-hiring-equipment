import base64
import hashlib
import hmac
import re
import secrets
import struct
import time
from datetime import datetime, timedelta
from functools import lru_cache
from urllib.parse import quote

import bcrypt
import jwt
from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.config import DEFAULT_ADMIN_PASSWORD, settings
from app.core.database import get_db
from app.core.errors import DomainError, Forbidden, Unauthorized
from app.core.timeutil import utcnow
from app.models.admin import Admin, AdminRole
from app.models.system import RevokedToken

ALGORITHM = "HS256"
bearer = HTTPBearer(auto_error=False)
SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}

# ------------------------------------------------------------------ passwords (SEC-7, SEC-8)
_COMMON = {
    "password",
    "password1",
    "password123",
    "passw0rd",
    "qwerty",
    "qwerty123",
    "123456",
    "12345678",
    "123456789",
    "1234567890",
    "111111",
    "abc123",
    "letmein",
    "welcome",
    "welcome1",
    "admin",
    "admin123",
    "administrator",
    "changeme",
    "changeme123",
    "iloveyou",
    "monkey",
    "dragon",
    "football",
    "master",
    "sunshine",
    "princess",
    "partyplay",
    "partyplay1",
    "partyplay123",
    DEFAULT_ADMIN_PASSWORD.lower(),
}


_BANNED_WORDS = ("password", "passw0rd", "qwerty", "letmein", "partyplay", "changeme", "admin123", "123456789", "iloveyou")  # noqa: E501


def validate_password(password: str, email: str | None = None) -> None:
    """Raises a friendly 422 if the password is weak."""
    problems = []
    if len(password) < 10:
        problems.append("at least 10 characters")
    if len(password) > 128:
        problems.append("no more than 128 characters")
    classes = sum(bool(re.search(p, password)) for p in (r"[a-z]", r"[A-Z]", r"\d", r"[^A-Za-z0-9]"))
    if len(password) < 16 and classes < 3:
        problems.append("a mix of at least 3 of: lower case, UPPER case, numbers, symbols (or 16+ characters)")
    low = password.lower()
    if low in _COMMON or re.sub(r"[^a-z0-9]", "", low) in {re.sub(r"[^a-z0-9]", "", c) for c in _COMMON}:
        problems.append("not a common password")
    if any(word in low for word in _BANNED_WORDS):
        problems.append("must not contain obvious words like 'password', 'qwerty' or 'partyplay'")
    if email:
        local = email.split("@")[0].lower()
        if len(local) >= 4 and local in low:
            problems.append("must not contain your email name")
    if len(set(password)) < 5:
        problems.append("more variety of characters")
    if problems:
        raise DomainError("Password is too weak. It needs: " + "; ".join(problems) + ".", 422, "weak_password")


def hash_password(plain: str) -> str:
    return bcrypt.hashpw(plain.encode()[:72], bcrypt.gensalt()).decode()


def verify_password(plain: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(plain.encode()[:72], hashed.encode())
    except ValueError:
        return False


@lru_cache
def _dummy_hash() -> str:
    return hash_password("dummy-password-used-only-for-timing")


def dummy_verify(plain: str) -> None:
    """Burn the same time as a real check so unknown emails cannot be told apart by speed (SEC-8)."""
    verify_password(plain, _dummy_hash())


# ------------------------------------------------------------------ tokens
def create_access_token(admin: Admin) -> tuple[str, str, datetime]:
    jti, exp = secrets.token_hex(16), utcnow() + timedelta(minutes=settings.access_token_minutes)
    token = jwt.encode(
        {"sub": str(admin.id), "jti": jti, "tv": admin.token_version, "typ": "access", "iat": utcnow(), "exp": exp},
        settings.secret_key,
        algorithm=ALGORITHM,
    )
    return token, jti, exp


def _fingerprint(admin: Admin) -> str:
    return hashlib.sha256(admin.password_hash.encode()).hexdigest()[:16]


def create_reset_token(admin: Admin) -> str:
    return jwt.encode(
        {"sub": str(admin.id), "typ": "reset", "fp": _fingerprint(admin), "exp": utcnow() + timedelta(minutes=30)},
        settings.secret_key,
        algorithm=ALGORITHM,
    )


def admin_from_reset_token(db: Session, token: str) -> Admin:
    bad = DomainError("This reset link is invalid or has expired.", 400, "invalid_reset_token")
    try:
        data = jwt.decode(token, settings.secret_key, algorithms=[ALGORITHM])
        admin = db.get(Admin, int(data["sub"]))
    except (jwt.PyJWTError, KeyError, ValueError):
        raise bad from None
    # the fingerprint changes as soon as the password changes, so each link works only once
    if (
        data.get("typ") != "reset"
        or admin is None
        or not admin.is_active
        or not hmac.compare_digest(data.get("fp", ""), _fingerprint(admin))
    ):
        raise bad
    return admin


def new_csrf_token() -> str:
    return secrets.token_urlsafe(32)


# ------------------------------------------------------------------ TOTP two-factor (RFC 6238) (SEC-7)
def new_totp_secret() -> str:
    return base64.b32encode(secrets.token_bytes(20)).decode().rstrip("=")


def _hotp(secret: str, counter: int) -> str:
    key = base64.b32decode(secret + "=" * (-len(secret) % 8), casefold=True)
    digest = hmac.new(key, struct.pack(">Q", counter), hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    code = (struct.unpack(">I", digest[offset : offset + 4])[0] & 0x7FFFFFFF) % 1_000_000
    return f"{code:06d}"


def verify_totp(secret: str, code: str, now: float | None = None, window: int = 1) -> bool:
    code = re.sub(r"\s", "", code or "")
    if not re.fullmatch(r"\d{6}", code):
        return False
    step = int((now if now is not None else time.time()) // 30)
    return any(hmac.compare_digest(_hotp(secret, step + d), code) for d in range(-window, window + 1))


def totp_uri(secret: str, email: str) -> str:
    return f"otpauth://totp/PartyPlay:{quote(email)}?secret={secret}&issuer=PartyPlay"


# ------------------------------------------------------------------ the request guard
def _enforce_csrf(request: Request) -> None:
    """Cookie-authenticated writes need the CSRF header AND an allowed Origin (SEC-2)."""
    header, cookie = request.headers.get("x-csrf-token", ""), request.cookies.get(settings.csrf_cookie_name, "")
    if not header or not cookie or not hmac.compare_digest(header, cookie):
        raise Forbidden("Missing or invalid CSRF token.", "csrf_failed")
    origin = request.headers.get("origin")
    if not origin and request.headers.get("referer"):
        m = re.match(r"^(https?://[^/]+)", request.headers["referer"])
        origin = m.group(1) if m else None
    if not origin or origin.rstrip("/") not in settings.cors_origin_list:
        raise Forbidden("Request origin is not allowed.", "csrf_failed")


def get_current_admin(
    request: Request, creds: HTTPAuthorizationCredentials | None = Depends(bearer), db: Session = Depends(get_db)
) -> Admin:
    via_cookie = False
    token = creds.credentials if creds else None
    if token is None:
        token = request.cookies.get(settings.session_cookie_name)
        via_cookie = token is not None
    if not token:
        raise Unauthorized()
    try:
        payload = jwt.decode(token, settings.secret_key, algorithms=[ALGORITHM])
        if payload.get("typ") != "access":
            raise ValueError("wrong token type")
        admin = db.get(Admin, int(payload["sub"]))
    except (jwt.PyJWTError, KeyError, ValueError):
        raise Unauthorized() from None
    if admin is None or not admin.is_active or payload.get("tv") != admin.token_version:
        raise Unauthorized()
    if db.get(RevokedToken, payload["jti"]) is not None:
        raise Unauthorized()
    if via_cookie and request.method not in SAFE_METHODS:
        _enforce_csrf(request)
    request.state.admin = admin
    request.state.jti = payload["jti"]
    request.state.token_exp = datetime.fromtimestamp(payload["exp"], tz=utcnow().tzinfo)
    return admin


def require_owner(admin: Admin = Depends(get_current_admin)) -> Admin:
    if admin.role != AdminRole.OWNER:
        raise Forbidden("Only the owner can do this.")
    return admin
COOKIE_NAME = "pp_admin_session"
