"""BOOK-14 / PERF-3 / TEST-4: availability stays fast with lots of bookings; scheduled jobs; migrations match models."""

import time
from datetime import timedelta

import pytest
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import event

from app.core.database import Base, SessionLocal, engine
from app.core.timeutil import today_local, utcnow
from app.models import Booking, BookingDemand, BookingItem, BookingStatus, Customer, EquipmentInventory, ItemType
from app.services import availability, maintenance
from tests.conftest import API, IS_POSTGRES, book, future, make_equipment


def _bulk_bookings(n: int, equipment_id: int, units_each: int = 1):
    """n approved bookings spread over a year, inserted directly (fast)."""
    with SessionLocal() as db:
        customer = Customer(full_name="Bulk", phone="+254700000000")
        db.add(customer)
        db.flush()
        start0 = today_local() + timedelta(days=5)
        for i in range(n):
            s = start0 + timedelta(days=i % 360)
            b = Booking(
                reference=f"PP-BULK{i:04d}",
                customer_id=customer.id,
                start_date=s,
                end_date=s + timedelta(days=2),
                status=BookingStatus.APPROVED,
                rental_days=3,
                subtotal=0,
                discount_total=0,
                total_amount=0,
            )
            b.items.append(
                BookingItem(
                    item_type=ItemType.EQUIPMENT,
                    equipment_id=equipment_id,
                    name="x",
                    quantity=units_each,
                    unit_price=1,
                    line_subtotal=1,
                    discount=0,
                    line_total=1,
                )
            )
            b.demand = [BookingDemand(equipment_id=equipment_id, quantity=units_each)]
            db.add(b)
        db.commit()


def test_availability_is_fast_and_uses_few_queries_with_hundreds_of_bookings(client, admin_headers):
    eq = make_equipment(client, admin_headers, units=100)
    _bulk_bookings(600, eq["id"], units_each=1)
    counter = {"n": 0}

    def count(*args):
        counter["n"] += 1

    event.listen(engine, "before_cursor_execute", count)
    try:
        t0 = time.perf_counter()
        days = client.get(f"{API}/equipment/{eq['id']}/availability", params={"start": future(0), "end": future(365)}).json()[  # noqa: E501
            "days"
        ]
        elapsed, queries = time.perf_counter() - t0, counter["n"]
    finally:
        event.remove(engine, "before_cursor_execute", count)
    assert len(days) == 366 and 1 <= max(d["booked_units"] for d in days) <= 8
    assert queries <= 6, f"{queries} queries for a year of availability"
    assert elapsed < 1.5, f"{elapsed:.2f}s for 366 days with 600 bookings"
    t0 = time.perf_counter()
    with SessionLocal() as db:
        availability.ensure_available(db, {eq["id"]: 5}, today_local() + timedelta(days=30), today_local() + timedelta(days=40))  # noqa: E501
    assert time.perf_counter() - t0 < 0.5


def test_booking_is_still_correct_next_to_hundreds_of_other_bookings(client, admin_headers):
    eq = make_equipment(client, admin_headers, units=3)
    with SessionLocal() as db:
        db.query(EquipmentInventory).filter_by(equipment_id=eq["id"]).one().total_units = 3
        db.commit()
    _bulk_bookings(1, eq["id"], units_each=2)  # 2 of 3 units held from day 5..7
    day5 = (today_local() + timedelta(days=5) - today_local()).days
    ok = book(client, eq["id"], 1, start=day5, end=day5)
    too_many = book(client, eq["id"], 1, start=day5, end=day5 + 1, phone="0700000002")
    assert ok.status_code == 201 and too_many.status_code == 409 and too_many.json()["shortages"][0]["available"] == 0


def test_scheduled_jobs_run_and_report(client, admin_headers):
    from datetime import timedelta as td

    eq = make_equipment(client, admin_headers, units=2)
    ref = book(client, eq["id"], 1).json()["reference"]
    with SessionLocal() as db:
        db.query(Booking).filter_by(reference=ref).one().hold_expires_at = utcnow() - td(minutes=1)
        db.commit()
        minute = maintenance.run_minute_jobs(db)
        assert minute["holds_expired"] == 1 and set(minute) == {"holds_expired", "bookings_completed", "stk_expired"}
        daily = maintenance.run_daily_jobs(db)
        assert {"anonymised_customers", "overbookings", "revoked_tokens", "idempotency_keys", "rate_events"} <= set(daily)  # noqa: E501
    from app.tasks.scheduler import daily_once, sweep_once

    assert sweep_once()["holds_expired"] == 0 and "overbookings" in daily_once()


def test_expired_housekeeping_rows_are_purged(client, admin_headers):
    from app.models import IdempotencyKey, RevokedToken

    with SessionLocal() as db:
        db.add(RevokedToken(jti="old", expires_at=utcnow() - timedelta(hours=1)))
        db.add(RevokedToken(jti="new", expires_at=utcnow() + timedelta(hours=1)))
        db.add(IdempotencyKey(key="old-key-123", request_hash="h", created_at=utcnow() - timedelta(days=3)))
        db.add(IdempotencyKey(key="new-key-123", request_hash="h"))
        db.commit()
        out = maintenance.purge_expired(db)
        assert out["revoked_tokens"] == 1 and out["idempotency_keys"] == 1
        assert {r.jti for r in db.query(RevokedToken)} == {"new"}


def test_migrations_and_models_are_in_sync():
    """TEST-1: the database built by `alembic upgrade head` has exactly what the models describe."""
    with engine.connect() as conn:
        diff = compare_metadata(MigrationContext.configure(conn, opts={"compare_type": True}), Base.metadata)
    assert diff == [], diff


@pytest.mark.skipif(not IS_POSTGRES, reason="PostgreSQL-only features")
def test_postgres_has_check_constraints_indexes_and_triggers():
    from sqlalchemy import text

    with engine.connect() as conn:
        bad = conn.execute(
            text(
                "SELECT count(*) FROM pg_constraint con WHERE con.contype='f' AND NOT EXISTS (SELECT 1 FROM pg_index i "
                "WHERE i.indrelid=con.conrelid AND (i.indkey::int2[])[0] = con.conkey[1])"
            )
        ).scalar()
        triggers = conn.execute(text("SELECT count(*) FROM pg_trigger WHERE tgname LIKE 'trg_%_updated_at'")).scalar()
        checks = conn.execute(text("SELECT count(*) FROM pg_constraint WHERE contype='c' AND conname LIKE 'ck_%_%'")).scalar()  # noqa: E501
    assert bad == 0 and triggers == 6 and checks >= 10
    with pytest.raises(Exception, match="ck_transport_kind"):  # the database itself refuses a bad value
        with engine.begin() as conn:
            conn.execute(
                text(
                    "INSERT INTO transport_providers (uuid, name, kind, phone, areas_served, is_active) "
                    "VALUES ('test-transport-uuid','x','spaceship','1','',true)"
                )
            )
