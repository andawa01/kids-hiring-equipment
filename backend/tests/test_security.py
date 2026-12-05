"""SEC-1 ... SEC-12: production guards, rate limiting, token revocation, CSRF, 2FA, password rules, headers."""

import re
import time
from datetime import timedelta

import jwt
import pytest
from fastapi.testclient import TestClient

from app.core import ratelimit, security
from app.core.config import Settings, assert_safe_to_start, settings
from app.core.database import SessionLocal
from app.core.timeutil import utcnow
from app.main import app
from app.models.system import RateEvent
from tests.conftest import API, OWNER_EMAIL, OWNER_PASSWORD, book, login, make_equipment

ORIGIN = settings.cors_origin_list[0]


# ---------------------------------------------------------------- SEC-1 / OPS-2: unsafe production config is refused
def test_production_refuses_default_secret_and_unsafe_settings(monkeypatch):
    problems = Settings(
        environment="prod",
        secret_key="dev-only-change-me",
        first_admin_password="ChangeMe123!",
        cors_origins="http://localhost:5173",
        database_url="sqlite://",
    ).production_problems()
    text = " | ".join(problems)
    assert "SECRET_KEY" in text and "FIRST_ADMIN_PASSWORD" in text and "CORS_ORIGINS" in text and "DATABASE_URL" in text
    monkeypatch.setattr(settings, "environment", "prod")
    with pytest.raises(RuntimeError, match="Refusing to start in production"):
        assert_safe_to_start()


def test_production_defaults_are_safe_by_default():
    prod = Settings(
        _env_file=None,
        environment="prod",
        secret_key="x" * 40,
        first_admin_password="A-Real-Pass-123",
        cors_origins="https://partyplay.co.ke",
        database_url="postgresql+psycopg://u:p@db/x",
        cookie_secure=None,
        enforce_https=None,
    )
    assert prod.production_problems() == []
    assert prod.secure_cookies and prod.https_required and not prod.show_docs  # docs off, HTTPS + secure cookies on
    dev = Settings(_env_file=None, environment="dev", cookie_secure=None)
    assert dev.show_docs and not dev.secure_cookies


# ---------------------------------------------------------------- SEC-3 + SEC-8: throttling and uniform answers
def test_login_is_throttled_after_repeated_failures(client):
    for _ in range(settings.login_max_failures_email):
        assert login(client, password="wrong-password").status_code == 401
    r = login(client, password="wrong-password")
    assert r.status_code == 429 and r.json()["code"] == "rate_limited" and int(r.headers["Retry-After"]) > 0
    assert login(client).status_code == 429  # even the RIGHT password waits out the lockout
    ratelimit.clear(f"login:email:{OWNER_EMAIL}")
    assert login(client).status_code == 200


def test_ip_wide_login_throttle(client):
    for i in range(settings.login_max_failures_ip):
        assert login(client, email=f"nobody{i}@x.com", password="pw").status_code == 401
    assert login(client, email="another@x.com", password="pw").status_code == 429


def test_unknown_email_and_wrong_password_look_identical(client):
    a = login(client, email="ghost@nowhere.com", password="whatever-1")
    b = login(client, password="whatever-1")
    assert a.status_code == b.status_code == 401
    assert a.json()["code"] == b.json()["code"] == "invalid_credentials" and a.json()["detail"] == b.json()["detail"]


# ---------------------------------------------------------------- SEC-4: logout really ends the session
def test_logout_revokes_the_token(client):
    token = login(client).json()["access_token"]
    h = {"Authorization": f"Bearer {token}"}
    client.cookies.clear()
    assert client.get(f"{API}/auth/me", headers=h).status_code == 200
    assert client.post(f"{API}/auth/logout", headers=h).status_code == 204
    assert client.get(f"{API}/auth/me", headers=h).status_code == 401
    token2 = login(client).json()["access_token"]  # a new login still works
    assert client.get(f"{API}/auth/me", headers={"Authorization": f"Bearer {token2}"}).status_code == 200


def test_changing_password_signs_out_other_sessions(client):
    old = {"Authorization": f"Bearer {login(client).json()['access_token']}"}
    r = client.post(
        f"{API}/auth/change-password", headers=old, json={"current_password": OWNER_PASSWORD, "new_password": "Brand-New-Pass-77"}  # noqa: E501
    )
    assert r.status_code == 200
    client.cookies.clear()
    assert client.get(f"{API}/auth/me", headers=old).status_code == 401  # old token dead
    new = {"Authorization": f"Bearer {r.json()['access_token']}"}
    assert client.get(f"{API}/auth/me", headers=new).status_code == 200  # the fresh one lives
    assert login(client, password="Brand-New-Pass-77").status_code == 200


def test_logout_all_devices(client):
    t1 = login(client).json()["access_token"]
    t2 = login(client).json()["access_token"]
    client.cookies.clear()
    assert client.post(f"{API}/auth/logout-all", headers={"Authorization": f"Bearer {t1}"}).status_code == 204
    assert client.get(f"{API}/auth/me", headers={"Authorization": f"Bearer {t2}"}).status_code == 401


# ---------------------------------------------------------------- bad / forged tokens
def test_forged_expired_and_wrong_type_tokens_are_rejected(client):
    from app.core.database import SessionLocal
    from app.models import Admin

    with SessionLocal() as db:
        admin = db.query(Admin).one()
        good, _, _ = security.create_access_token(admin)
        reset = security.create_reset_token(admin)
    claims = jwt.decode(good, settings.secret_key, algorithms=["HS256"])
    forged = jwt.encode(claims, "some-other-secret-some-other-secret-12", algorithm="HS256")
    expired = jwt.encode({**claims, "exp": utcnow() - timedelta(minutes=1)}, settings.secret_key, algorithm="HS256")
    for token in (forged, expired, reset, "garbage", good + "x"):
        r = client.get(f"{API}/auth/me", headers={"Authorization": f"Bearer {token}"})
        assert r.status_code == 401, token[:20]
        assert r.json()["code"] == "unauthorized"


# ---------------------------------------------------------------- SEC-2: cookie sessions need CSRF protection
def test_cookie_session_is_httponly_and_writes_need_csrf():
    with TestClient(app) as c:
        r = login(c)
        set_cookie = " ".join(r.headers.get_list("set-cookie")).lower()
        assert "pp_session" in set_cookie and "httponly" in set_cookie.split("pp_session")[1].split("pp_csrf")[0]
        assert "samesite=lax" in set_cookie
        csrf = r.json()["csrf_token"]
        assert c.get(f"{API}/auth/me").status_code == 200  # cookie alone is fine for reads
        url, body = f"{API}/admin/settings", {"tagline": "Hello"}
        no_csrf = c.patch(url, json=body, headers={"Origin": ORIGIN})
        assert no_csrf.status_code == 403 and no_csrf.json()["code"] == "csrf_failed"
        bad = c.patch(url, json=body, headers={"Origin": ORIGIN, "X-CSRF-Token": "wrong"})
        assert bad.status_code == 403
        evil = c.patch(url, json=body, headers={"Origin": "https://evil.example", "X-CSRF-Token": csrf})
        assert evil.status_code == 403 and evil.json()["code"] == "csrf_failed"
        no_origin = c.patch(url, json=body, headers={"X-CSRF-Token": csrf})
        assert no_origin.status_code == 403
        ok = c.patch(url, json=body, headers={"Origin": ORIGIN, "X-CSRF-Token": csrf})
        assert ok.status_code == 200 and ok.json()["tagline"] == "Hello"


def test_bearer_requests_do_not_need_csrf(client, admin_headers):
    assert client.patch(f"{API}/admin/settings", json={"tagline": "x"}, headers=admin_headers).status_code == 200


def test_logout_clears_the_cookie_session():
    with TestClient(app) as c:
        csrf = login(c).json()["csrf_token"]
        assert c.post(f"{API}/auth/logout", headers={"Origin": ORIGIN, "X-CSRF-Token": csrf}).status_code == 204
        assert c.get(f"{API}/auth/me").status_code == 401


# ---------------------------------------------------------------- SEC-7: password rules, reset flow, two-factor
def test_weak_passwords_are_rejected(client, admin_headers):
    for weak in ("abcdefgh12", "passwordpassword", "ChangeMe123!", "aaaaaaaaaaaaaaaa", "owner@test.com1"):
        r = client.post(
            f"{API}/auth/change-password", headers=admin_headers, json={"current_password": OWNER_PASSWORD, "new_password": weak}  # noqa: E501
        )
        assert r.status_code == 422 and r.json()["code"] == "weak_password", weak
    r = client.post(
        f"{API}/admin/admins", headers=admin_headers, json={"email": "new@x.com", "password": "password123456", "role": "staff"}  # noqa: E501
    )
    assert r.status_code == 422 and r.json()["code"] == "weak_password"


def test_forgot_and_reset_password_flow(client, monkeypatch):
    sent = []
    monkeypatch.setattr("app.services.notifications.send_email", lambda to, subject, body: sent.append((to, body)))
    unknown = client.post(f"{API}/auth/forgot-password", json={"email": "ghost@nowhere.com"})
    known = client.post(f"{API}/auth/forgot-password", json={"email": OWNER_EMAIL})
    assert unknown.status_code == known.status_code == 202 and unknown.json() == known.json()  # no account enumeration
    assert len(sent) == 1 and sent[0][0] == OWNER_EMAIL
    token = re.search(r"token=([\w\-\.]+)", sent[0][1]).group(1)
    weak = client.post(f"{API}/auth/reset-password", json={"token": token, "new_password": "password123456"})
    assert weak.status_code == 422
    assert client.post(f"{API}/auth/reset-password", json={"token": token, "new_password": "Fresh-Pass-4567"}).status_code == 204  # noqa: E501
    assert login(client, password="Fresh-Pass-4567").status_code == 200
    again = client.post(f"{API}/auth/reset-password", json={"token": token, "new_password": "Another-Pass-9999"})
    assert again.status_code == 400 and again.json()["code"] == "invalid_reset_token"  # link works only once
    assert (
        client.post(f"{API}/auth/reset-password", json={"token": "x" * 40, "new_password": "Another-Pass-9999"}).status_code  # noqa: E501
        == 400
    )


def test_two_factor_login(client, admin_headers):
    setup = client.post(f"{API}/auth/2fa/setup", headers=admin_headers).json()
    secret = setup["secret"]
    assert setup["otpauth_uri"].startswith("otpauth://totp/") and secret in setup["otpauth_uri"]
    assert client.post(f"{API}/auth/2fa/enable", headers=admin_headers, json={"code": "000000"}).status_code == 400
    code = security._hotp(secret, int(time.time() // 30))
    assert client.post(f"{API}/auth/2fa/enable", headers=admin_headers, json={"code": code}).status_code == 204
    r = login(client)
    assert r.status_code == 401 and r.json()["code"] == "otp_required"
    assert login(client, otp="123456").json()["code"] == "invalid_otp"
    ok = login(client, otp=security._hotp(secret, int(time.time() // 30)))
    assert ok.status_code == 200
    client.cookies.clear()
    h = {"Authorization": f"Bearer {ok.json()['access_token']}"}
    r = client.post(
        f"{API}/auth/2fa/disable",
        headers=h,
        json={"password": OWNER_PASSWORD, "code": security._hotp(secret, int(time.time() // 30))},
    )
    assert r.status_code == 204 and login(client).status_code == 200


def test_totp_matches_rfc6238_test_vector():
    import base64

    secret = base64.b32encode(b"12345678901234567890").decode().rstrip("=")
    assert security.verify_totp(secret, "287082", now=59)  # RFC 6238 appendix B, T=59 (last 6 digits of 94287082)
    assert not security.verify_totp(secret, "287082", now=59 + 300)


# ---------------------------------------------------------------- SEC-11: team management
def test_owner_manages_team_and_staff_cannot(client, admin_headers):
    r = client.post(
        f"{API}/admin/admins",
        headers=admin_headers,
        json={"email": "Staff@Test.com", "full_name": "Sam", "password": "Crew-Secret-12345", "role": "staff"},
    )
    assert (
        r.status_code == 201
        and r.json()["email"] == "staff@test.com"
        and r.headers["Location"].endswith(f"/admin/admins/{r.json()['id']}")
    )
    staff_id = r.json()["id"]
    assert (
        client.post(
            f"{API}/admin/admins", headers=admin_headers, json={"email": "staff@test.com", "password": "Crew-Secret-12345"}  # noqa: E501
        ).status_code
        == 409
    )
    client.cookies.clear()
    staff = {"Authorization": "Bearer " + login(client, "staff@test.com", "Crew-Secret-12345").json()["access_token"]}
    client.cookies.clear()
    assert client.get(f"{API}/admin/admins", headers=staff).status_code == 403  # staff cannot see the team
    assert client.get(f"{API}/admin/dashboard", headers=staff).status_code == 200  # but can run the business
    assert client.get(f"{API}/admin/admins", headers=admin_headers).json()["total"] == 2
    # deactivating signs the person out at once
    assert client.patch(f"{API}/admin/admins/{staff_id}", headers=admin_headers, json={"is_active": False}).status_code == 200  # noqa: E501
    assert client.get(f"{API}/admin/dashboard", headers=staff).status_code == 401
    assert login(client, "staff@test.com", "Crew-Secret-12345").status_code == 401


def test_cannot_remove_the_last_owner_or_deactivate_yourself(client, admin_headers):
    me = client.get(f"{API}/auth/me", headers=admin_headers).json()
    r = client.patch(f"{API}/admin/admins/{me['id']}", headers=admin_headers, json={"role": "staff"})
    assert r.status_code == 409 and r.json()["code"] == "last_owner"
    client.post(
        f"{API}/admin/admins",
        headers=admin_headers,
        json={"email": "o2@test.com", "password": "Owner2-Pass-12345", "role": "owner"},
    )
    r = client.patch(f"{API}/admin/admins/{me['id']}", headers=admin_headers, json={"is_active": False})
    assert r.status_code == 409 and r.json()["code"] == "self_deactivate"


# ---------------------------------------------------------------- SEC-5 / SEC-12: guests
def test_phone_numbers_never_travel_in_the_url(client, admin_headers):
    eq = make_equipment(client, admin_headers)
    ref = book(client, eq["id"], 1).json()["reference"]
    assert client.get(f"{API}/bookings/lookup", params={"reference": ref, "phone": "0712345678"}).status_code in (404, 405, 422)  # noqa: E501
    assert client.post(f"{API}/bookings/lookup", json={"reference": ref, "phone": "0712345678"}).status_code == 200


def test_guessing_booking_references_is_throttled(client, monkeypatch):
    monkeypatch.setattr(settings, "rate_limit_lookup_failures", 3)
    for _ in range(3):
        assert client.post(f"{API}/bookings/lookup", json={"reference": "PP-NOPE1234", "phone": "0711111111"}).status_code == 404  # noqa: E501
    r = client.post(f"{API}/bookings/lookup", json={"reference": "PP-NOPE1234", "phone": "0711111111"})
    assert r.status_code == 429 and r.json()["code"] == "rate_limited"


def test_booking_creation_is_rate_limited_per_ip(client, admin_headers, monkeypatch):
    eq = make_equipment(client, admin_headers, units=50)
    monkeypatch.setattr(settings, "rate_limit_bookings_per_hour", 2)
    assert book(client, eq["id"], 1, phone="0700000001").status_code == 201
    assert book(client, eq["id"], 1, phone="0700000002").status_code == 201
    assert book(client, eq["id"], 1, phone="0700000003").status_code == 429


def test_booking_creation_is_rate_limited_per_phone(client, admin_headers, monkeypatch):
    eq = make_equipment(client, admin_headers, units=50)
    monkeypatch.setattr(settings, "rate_limit_bookings_per_hour", 0)  # isolate the per-phone limit
    monkeypatch.setattr(settings, "rate_limit_bookings_per_phone_per_hour", 2)
    assert book(client, eq["id"], 1, phone="0700000011").status_code == 201
    assert book(client, eq["id"], 1, phone="+254 700 000 011").status_code == 201  # same number, different format
    assert book(client, eq["id"], 1, phone="0700000011").status_code == 429
    assert book(client, eq["id"], 1, phone="0700000012").status_code == 201  # another phone is unaffected


def test_lookup_failures_are_also_counted_per_phone(client, monkeypatch):
    monkeypatch.setattr(settings, "rate_limit_lookup_failures", 2)
    bad = {"reference": "PP-NOPE1234", "phone": "0711111111"}
    for _ in range(2):
        assert client.post(f"{API}/bookings/lookup", json=bad).status_code == 404
    with SessionLocal() as db:
        buckets = [e.bucket for e in db.query(RateEvent).all()]
    phone_buckets = [b for b in buckets if b.startswith("lookup-fail-phone:")]
    assert len(phone_buckets) == 2 and all("711111111" not in b for b in buckets)  # hashed, no raw phone
    assert client.post(f"{API}/bookings/lookup", json=bad).status_code == 429


def test_references_are_long_enough_to_be_unguessable(client, admin_headers):
    eq = make_equipment(client, admin_headers)
    ref = book(client, eq["id"], 1).json()["reference"]
    assert re.fullmatch(r"PP-[A-HJKMNP-Z2-9]{8}", ref)


# ---------------------------------------------------------------- SEC-6 / SEC-9 / SEC-10 / API-12: headers, CORS, limits  # noqa: E501
def test_security_headers_and_request_id(client):
    r = client.get("/health")
    h = r.headers
    assert h["x-content-type-options"] == "nosniff" and h["x-frame-options"] == "DENY"
    assert h["referrer-policy"] == "no-referrer" and "default-src 'none'" in h["content-security-policy"]
    assert re.fullmatch(r"[0-9a-f]{32}", h["x-request-id"])
    mine = client.get("/health", headers={"X-Request-ID": "my-trace-id-12345"})
    assert mine.headers["x-request-id"] == "my-trace-id-12345"
    assert client.get("/health", headers={"X-Request-ID": "bad id with spaces!"}).headers["x-request-id"] != "bad id with spaces!"  # noqa: E501
    assert client.get(f"{API}/admin/bookings").headers["cache-control"] == "no-store"  # private data is never cached


def test_cors_allows_only_listed_origins_and_methods(client):
    ok = client.options(f"{API}/bookings", headers={"Origin": ORIGIN, "Access-Control-Request-Method": "POST"})
    assert (
        ok.headers.get("access-control-allow-origin") == ORIGIN and ok.headers.get("access-control-allow-credentials") == "true"  # noqa: E501
    )
    evil = client.options(f"{API}/bookings", headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "POST"})  # noqa: E501
    assert "access-control-allow-origin" not in evil.headers
    bad = client.options(f"{API}/bookings", headers={"Origin": ORIGIN, "Access-Control-Request-Method": "TRACE"})
    assert bad.status_code == 400


def test_oversized_bodies_are_rejected(client, monkeypatch):
    monkeypatch.setattr(settings, "max_body_bytes", 200)
    r = client.post(
        f"{API}/bookings/quote",
        json={
            "items": [{"equipment_id": 1, "quantity": 1}],
            "start_date": "2030-01-01",
            "end_date": "2030-01-02",
            "pad": "x" * 500,
        },
    )
    assert r.status_code == 413 and r.json()["code"] == "payload_too_large"


def test_list_sizes_are_capped(client, admin_headers):
    too_many = [{"equipment_id": 1, "quantity": 1}] * 31
    r = client.post(f"{API}/bookings/quote", json={"items": too_many, "start_date": "2030-01-01", "end_date": "2030-01-02"})  # noqa: E501
    assert r.status_code == 422 and r.json()["code"] == "validation_error"
    r = client.post(
        f"{API}/admin/equipment", headers=admin_headers, json={"name": "x", "price_per_day": 1, "gallery": ["u"] * 13}
    )
    assert r.status_code == 422


def test_audit_trail_records_failed_logins_and_changes(client, admin_headers):
    login(client, password="nope-nope-1")
    client.cookies.clear()
    make_equipment(client, admin_headers, "Audited Item")
    log = client.get(f"{API}/admin/audit-log", headers=admin_headers).json()
    actions = {(a["action"], a["entity"]) for a in log["items"]}
    assert ("login_failed", "admin") in actions and ("create", "equipment") in actions
    assert all("password_hash" not in str(a["after"]) for a in log["items"])
    only = client.get(f"{API}/admin/audit-log", headers=admin_headers, params={"entity": "equipment"}).json()
    assert only["total"] == 1 and only["items"][0]["actor"] == OWNER_EMAIL and only["items"][0]["request_id"]
