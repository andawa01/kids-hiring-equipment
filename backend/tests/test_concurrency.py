"""Real simultaneous requests. Needs PostgreSQL (row locks, unique constraints under contention); skipped on SQLite."""

import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

import pytest
from sqlalchemy import func, select

from app.core.database import SessionLocal
from app.core.errors import AvailabilityError, Conflict, DomainError
from app.core.timeutil import utcnow
from app.models import Admin, Booking, Customer, Payment
from app.schemas.booking import BookingCreate, PaymentIn
from app.services import bookings as svc
from app.services import maintenance, payments
from tests.conftest import IS_POSTGRES, booking_payload, make_equipment

pytestmark = pytest.mark.skipif(not IS_POSTGRES, reason="needs PostgreSQL")


def race(n, fn):
    """Run fn(i) in n threads released at the same instant; returns each result (or the exception)."""
    barrier = threading.Barrier(n)

    def run(i):
        barrier.wait()
        try:
            return fn(i)
        except Exception as exc:  # noqa: BLE001
            return exc

    with ThreadPoolExecutor(max_workers=n) as pool:
        return list(pool.map(run, range(n)))


def new_booking(eq, i=0, qty=1, phone=None, start=10, end=12, key=None):
    data = BookingCreate(
        **booking_payload([{"equipment_id": eq["id"], "quantity": qty}], start=start, end=end, phone=phone or f"07000000{i:02d}")  # noqa: E501
    )
    with SessionLocal() as db:
        return svc.create_booking(db, data, key)


def test_simultaneous_requests_never_overbook(client, admin_headers):
    eq = make_equipment(client, admin_headers, units=5)
    results = race(12, lambda i: new_booking(eq, i))
    ok = [r for r in results if isinstance(r, tuple)]
    assert len(ok) == 5 and sum(isinstance(r, AvailabilityError) for r in results) == 7, results


def test_the_same_idempotency_key_creates_exactly_one_booking(client, admin_headers):
    eq = make_equipment(client, admin_headers, units=50)
    results = race(10, lambda i: new_booking(eq, 0, key="same-key-123456"))
    created = [r for r in results if isinstance(r, tuple) and not r[1]]
    replays = [r for r in results if isinstance(r, tuple) and r[1]]
    in_progress = [r for r in results if isinstance(r, Conflict) and r.code == "idempotency_in_progress"]
    assert len(created) == 1 and len(created) + len(replays) + len(in_progress) == 10, results
    assert {r[0].reference for r in created + replays} == {created[0][0].reference}
    with SessionLocal() as db:
        assert db.scalar(select(func.count()).select_from(Booking)) == 1


def test_the_same_new_phone_number_creates_exactly_one_customer(client, admin_headers):
    eq = make_equipment(client, admin_headers, units=50)
    results = race(12, lambda i: new_booking(eq, i, phone="0712345678", start=10 + i, end=10 + i))
    assert all(isinstance(r, tuple) for r in results), results
    with SessionLocal() as db:
        assert db.scalar(select(func.count()).select_from(Customer)) == 1
        assert db.scalar(select(func.count()).select_from(Booking)) == 12


def test_approving_and_booking_at_the_same_moment_never_double_sells(client, admin_headers):
    eq = make_equipment(client, admin_headers, units=1)
    first, _ = new_booking(eq, 0)
    with SessionLocal() as db:
        db.query(Booking).filter_by(id=first.id).one().hold_expires_at = utcnow() - timedelta(minutes=1)
        db.commit()

    def act(i):
        with SessionLocal() as db:
            if i == 0:
                admin = db.query(Admin).one()
                return svc.approve_booking(db, first.id, admin, override=True)
        return new_booking(eq, 1, phone="0799999999")

    results = race(2, act)
    winners = [r for r in results if not isinstance(r, Exception)]
    assert len(winners) == 1 and any(isinstance(r, AvailabilityError) for r in results), results
    with SessionLocal() as db:
        assert maintenance.find_overbookings(db) == []


def test_two_customers_rescheduling_into_the_same_slot_only_one_wins(client, admin_headers):
    eq = make_equipment(client, admin_headers, units=1)
    a, _ = new_booking(eq, 1, start=10, end=11)
    b, _ = new_booking(eq, 2, start=20, end=21)

    def move(i):
        ref, phone = (a.reference, "+254700000001") if i == 0 else (b.reference, "+254700000002")
        with SessionLocal() as db:
            from datetime import date

            from tests.conftest import future

            return svc.customer_reschedule(db, ref, phone, date.fromisoformat(future(30)), date.fromisoformat(future(31)))  # noqa: E501

    results = race(2, move)
    assert sum(isinstance(r, Booking) for r in results) == 1 and sum(isinstance(r, AvailabilityError) for r in results) == 1, (  # noqa: E501
        results
    )
    with SessionLocal() as db:
        assert maintenance.find_overbookings(db) == []


def test_the_same_payment_reference_is_recorded_once(client, admin_headers):
    eq = make_equipment(client, admin_headers, price=1000, units=3)
    booking, _ = new_booking(eq, 0)

    def pay(i):
        with SessionLocal() as db:
            admin = db.query(Admin).one()
            return payments.record_manual_payment(
                db, booking.id, PaymentIn(amount=100, method="mpesa", reference="SAME123"), admin
            )

    results = race(8, pay)
    assert sum(isinstance(r, Booking) for r in results) == 1, results
    assert all(isinstance(r, (Booking, Conflict, DomainError)) for r in results)
    with SessionLocal() as db:
        assert db.scalar(select(func.count()).select_from(Payment)) == 1
