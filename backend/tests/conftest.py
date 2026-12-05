"""Tests build the database with the REAL migrations (alembic upgrade head), so model/migration drift is caught.
Default: SQLite (fast). For the full concurrency tests use PostgreSQL:
    PARTYPLAY_TEST_PGSERVER=1 pytest            (throw-away PostgreSQL via the `pgserver` package)
    TEST_DATABASE_URL=postgresql+psycopg://...  (your own PostgreSQL)"""

import os
import tempfile
from datetime import date, timedelta
from pathlib import Path

_pg = None
if os.environ.get("PARTYPLAY_TEST_PGSERVER") and not os.environ.get("TEST_DATABASE_URL"):
    import pgserver

    _pgdir = tempfile.mkdtemp(prefix="pp_pg_")
    _pg = pgserver.get_server(_pgdir)
    os.environ["TEST_DATABASE_URL"] = _pg.get_uri().replace("postgresql://", "postgresql+psycopg://")

_url = os.environ.get("TEST_DATABASE_URL")
if not _url:
    _url = f"sqlite:///{os.path.join(tempfile.mkdtemp(prefix='pp_sqlite_'), 'test.db')}"
os.environ.update(
    {
        "DATABASE_URL": _url,
        "ENVIRONMENT": "test",
        "RUN_SCHEDULER": "false",
        "SECRET_KEY": "test-secret-key-test-secret-key-1234",
        "LOG_LEVEL": "WARNING",
        "LOG_JSON": "false",
        "RATE_LIMIT_BOOKINGS_PER_HOUR": "0",
        "RATE_LIMIT_LOOKUP_FAILURES": "0",
        "RATE_LIMIT_FORGOT_PER_HOUR": "0",
        "ENABLE_LEGACY_PREFIX": "true",
    }
)

import warnings  # noqa: E402

import pytest  # noqa: E402
from alembic.config import Config  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from alembic import command  # noqa: E402

warnings.filterwarnings("ignore", message=".*Decimal.*")

from app.core.config import settings  # noqa: E402
from app.core.database import Base, SessionLocal, engine  # noqa: E402
from app.core.security import hash_password  # noqa: E402
from app.main import app  # noqa: E402
from app.models import Admin  # noqa: E402

IS_POSTGRES = engine.dialect.name == "postgresql"
API = settings.api_prefix  # /api/v1
OWNER_EMAIL, OWNER_PASSWORD = "owner@test.com", "Sup3r-Secret-Pass!"
BASE = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="session", autouse=True)
def require_postgres():
    """CI sets REQUIRE_POSTGRES=1 so the PostgreSQL-only tests can never be skipped silently."""
    if os.environ.get("REQUIRE_POSTGRES") == "1" and not IS_POSTGRES:
        pytest.exit("REQUIRE_POSTGRES=1 but the test database is not PostgreSQL", returncode=1)


@pytest.fixture(scope="session", autouse=True)
def migrated_db():
    cfg = Config(str(BASE / "alembic.ini"))
    cfg.set_main_option("script_location", str(BASE / "alembic"))
    command.upgrade(cfg, "head")
    yield


@pytest.fixture(autouse=True)
def clean_db(migrated_db):
    names = [t.name for t in Base.metadata.sorted_tables]
    with engine.begin() as conn:
        if IS_POSTGRES:
            conn.execute(text("TRUNCATE TABLE " + ", ".join(names) + " RESTART IDENTITY CASCADE"))
        else:
            for n in reversed(names):
                conn.execute(text(f"DELETE FROM {n}"))
    with SessionLocal() as db:
        db.add(Admin(email=OWNER_EMAIL, full_name="Owner", password_hash=hash_password(OWNER_PASSWORD)))
        db.commit()
    yield


@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c


def login(client, email=OWNER_EMAIL, password=OWNER_PASSWORD, **extra):
    return client.post(f"{API}/auth/login", json={"email": email, "password": password, **extra})


@pytest.fixture
def admin_headers(client):
    r = login(client)
    assert r.status_code == 200, r.text
    client.cookies.clear()  # tests of the bearer token must not accidentally use the cookie
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def make_equipment(client, admin_headers, name="Bouncing Castle", price=3500, units=5, **extra):
    r = client.post(
        f"{API}/admin/equipment",
        headers=admin_headers,
        json={"name": name, "price_per_day": price, "total_units": units, **extra},
    )
    assert r.status_code == 201, r.text
    return r.json()


def future(days: int) -> str:
    return (date.today() + timedelta(days=days)).isoformat()


def booking_payload(items, start=10, end=12, phone="0712345678", name="Jane Mwangi", **extra):
    return {
        "items": items,
        "start_date": future(start),
        "end_date": future(end),
        "customer": {"full_name": name, "phone": phone, "email": "jane@example.com"},
        **extra,
    }


def book(client, eq_id, qty, **kw):
    headers = kw.pop("headers", None)
    return client.post(f"{API}/bookings", json=booking_payload([{"equipment_id": eq_id, "quantity": qty}], **kw), headers=headers)  # noqa: E501


def booking_id(client, headers, reference):
    return client.get(f"{API}/admin/bookings", headers=headers, params={"q": reference}).json()["items"][0]["id"]


def approve(client, headers, bid, **body):
    return client.post(f"{API}/admin/bookings/{bid}/approve", headers=headers, json=body)
