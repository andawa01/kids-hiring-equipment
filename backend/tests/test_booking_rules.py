"""The scenarios listed in section 15 of the proposal."""

from datetime import UTC, date, datetime

from app.core import timeutil
from app.core.config import settings
from tests.conftest import API, approve, book, booking_id, booking_payload, future, make_equipment


def admin_id(client, headers, reference):
    return booking_id(client, headers, reference)


def test_two_customers_same_dates_cannot_both_be_approved(client, admin_headers):
    """PartyPlay owns 5 castles; one wants 3, another wants 4 for the same dates."""
    eq = make_equipment(client, admin_headers, units=5)
    a = book(client, eq["id"], 3, phone="0711111111")
    assert a.status_code == 201
    # the 2nd request is refused straight away: 3 units are already held by the 1st request
    b = book(client, eq["id"], 4, phone="0722222222")
    assert b.status_code == 409 and b.json()["code"] == "not_available"
    assert b.json()["shortages"][0]["available"] == 2


def test_cannot_book_more_than_stock(client, admin_headers):
    eq = make_equipment(client, admin_headers, units=5)
    r = book(client, eq["id"], 6)
    assert r.status_code == 409
    assert r.json()["shortages"][0] == {**r.json()["shortages"][0], "requested": 6, "available": 5}


def test_rejected_and_cancelled_release_stock(client, admin_headers):
    eq = make_equipment(client, admin_headers, units=2)
    first = book(client, eq["id"], 2).json()
    assert book(client, eq["id"], 1, phone="0700000001").status_code == 409
    bid = admin_id(client, admin_headers, first["reference"])
    assert client.post(f"{API}/admin/bookings/{bid}/reject", headers=admin_headers, json={"note": "Sorry"}).status_code == 200  # noqa: E501
    second = book(client, eq["id"], 2, phone="0700000002")
    assert second.status_code == 201
    bid2 = admin_id(client, admin_headers, second.json()["reference"])
    assert approve(client, admin_headers, bid2).status_code == 200
    assert book(client, eq["id"], 1, phone="0700000003").status_code == 409
    client.post(f"{API}/admin/bookings/{bid2}/cancel", headers=admin_headers, json={})
    assert book(client, eq["id"], 2, phone="0700000004").status_code == 201


def test_back_to_back_and_same_day_edges(client, admin_headers):
    eq = make_equipment(client, admin_headers, units=1)
    assert book(client, eq["id"], 1, start=10, end=12).status_code == 201
    # same last day = still in use
    assert book(client, eq["id"], 1, start=12, end=14, phone="0700000001").status_code == 409
    # the very next day is fine (back to back)
    assert book(client, eq["id"], 1, start=13, end=14, phone="0700000002").status_code == 201
    # the day before is fine too
    assert book(client, eq["id"], 1, start=8, end=9, phone="0700000003").status_code == 201
    # single-day booking overlapping nothing
    assert book(client, eq["id"], 1, start=20, end=20, phone="0700000004").status_code == 201


def test_expired_hold_releases_stock_and_cannot_be_approved(client, admin_headers):
    from datetime import timedelta

    from app.core.database import SessionLocal
    from app.core.timeutil import utcnow
    from app.models import Booking
    from app.services.bookings import expire_stale_holds

    eq = make_equipment(client, admin_headers, units=1)
    ref = book(client, eq["id"], 1).json()["reference"]
    with SessionLocal() as db:  # pretend 3 hours have passed
        b = db.query(Booking).filter_by(reference=ref).one()
        b.hold_expires_at = utcnow() - timedelta(hours=1)
        db.commit()
    # an expired-but-not-yet-swept hold no longer blocks others
    assert book(client, eq["id"], 1, phone="0700000009").status_code == 201
    with SessionLocal() as db:
        assert expire_stale_holds(db) == 1
    bid = admin_id(client, admin_headers, ref)
    r = approve(client, admin_headers, bid)
    assert r.status_code == 409 and r.json()["code"] == "bad_status"


def test_expired_hold_notifies_the_customer(client, admin_headers, monkeypatch):
    from datetime import timedelta

    from app.core.database import SessionLocal
    from app.core.timeutil import utcnow
    from app.models import Booking
    from app.services import notifications
    from app.services.bookings import expire_stale_holds

    eq = make_equipment(client, admin_headers, units=1)
    ref = book(client, eq["id"], 1).json()["reference"]
    sent = []
    monkeypatch.setattr(notifications, "send_email", lambda to, subject, body: sent.append((to, subject, body)))
    with SessionLocal() as db:
        b = db.query(Booking).filter_by(reference=ref).one()
        b.hold_expires_at = utcnow() - timedelta(minutes=5)
        db.commit()
        assert expire_stale_holds(db) == 1
    assert len(sent) == 1 and sent[0][0] == "jane@example.com"
    assert "expired" in sent[0][1].lower() and "hold" in sent[0][2].lower()


def test_approval_rechecks_availability(client, admin_headers):
    """Owner approves a request whose hold lapsed while someone else was approved first."""
    from datetime import timedelta

    from app.core.database import SessionLocal
    from app.core.timeutil import utcnow
    from app.models import Booking

    eq = make_equipment(client, admin_headers, units=1)
    first = book(client, eq["id"], 1).json()["reference"]
    with SessionLocal() as db:
        b = db.query(Booking).filter_by(reference=first).one()
        b.hold_expires_at = utcnow() - timedelta(minutes=5)  # lapsed but not yet swept
        db.commit()
    second = book(client, eq["id"], 1, phone="0700000008").json()["reference"]
    assert approve(client, admin_headers, admin_id(client, admin_headers, second)).status_code == 200
    first_id = admin_id(client, admin_headers, first)
    r = approve(client, admin_headers, first_id)  # lapsed hold: owner must confirm on purpose
    assert r.status_code == 409 and r.json()["code"] == "hold_expired"
    r = approve(client, admin_headers, first_id, override=True)  # ...and availability is STILL re-checked
    assert r.status_code == 409 and r.json()["code"] == "not_available"


def test_package_items_count_against_stock(client, admin_headers):
    castle = make_equipment(client, admin_headers, "Castle", 3500, units=2)
    pit = make_equipment(client, admin_headers, "Ball Pit", 2000, units=5)
    pkg = client.post(
        f"{API}/admin/packages",
        headers=admin_headers,
        json={
            "name": "Mini Bash",
            "age_category": "kids",
            "price": 5000,
            "items": [{"equipment_id": castle["id"], "quantity": 1}, {"equipment_id": pit["id"], "quantity": 1}],
        },
    ).json()
    pay = booking_payload([{"package_id": pkg["id"], "quantity": 2}])
    assert client.post(f"{API}/bookings", json=pay).status_code == 201  # uses both castles
    r = book(client, castle["id"], 1, phone="0700000005")  # none left
    assert r.status_code == 409


def test_prices_and_packages_are_frozen_in_existing_bookings(client, admin_headers):
    eq = make_equipment(client, admin_headers, price=3000, units=5)
    ref = book(client, eq["id"], 1).json()["reference"]
    client.patch(f"{API}/admin/equipment/{eq['id']}", headers=admin_headers, json={"price_per_day": 9999})
    bid = admin_id(client, admin_headers, ref)
    detail = client.get(f"{API}/admin/bookings/{bid}", headers=admin_headers).json()
    assert detail["items"][0]["unit_price"] == 3000
    assert detail["total_amount"] == 9000  # 3 days x 3000


def test_price_calculation_with_offers(client, admin_headers):
    eq = make_equipment(client, admin_headers, price=1000, units=5)
    # 2 units x 3 days x 1000 = 6000
    q = client.post(
        f"{API}/bookings/quote",
        json={"items": [{"equipment_id": eq["id"], "quantity": 2}], "start_date": future(10), "end_date": future(12)},
    ).json()
    assert q["subtotal"] == 6000 and q["total"] == 6000 and q["rental_days"] == 3
    # 20% off this equipment, then KES 500 off the whole booking
    client.post(
        f"{API}/admin/offers",
        headers=admin_headers,
        json={
            "title": "20% of",
            "discount_type": "percent",
            "discount_value": 20,
            "applies_to": "equipment",
            "equipment_id": eq["id"],
        },
    )
    client.post(
        f"{API}/admin/offers",
        headers=admin_headers,
        json={"title": "500 of", "discount_type": "fixed", "discount_value": 500, "applies_to": "all"},
    )
    q = client.post(
        f"{API}/bookings/quote",
        json={"items": [{"equipment_id": eq["id"], "quantity": 2}], "start_date": future(10), "end_date": future(12)},
    ).json()
    assert q["line_discounts"] == 1200 and q["booking_discount"] == 500 and q["total"] == 4300
    # expired offers are ignored
    from datetime import date, timedelta

    client.post(
        f"{API}/admin/offers",
        headers=admin_headers,
        json={
            "title": "old",
            "discount_type": "percent",
            "discount_value": 90,
            "applies_to": "all",
            "starts_on": (date.today() - timedelta(days=30)).isoformat(),
            "ends_on": (date.today() - timedelta(days=1)).isoformat(),
        },
    )
    assert client.get(f"{API}/offers").json()["total"] == 2
    q2 = client.post(
        f"{API}/bookings/quote",
        json={"items": [{"equipment_id": eq["id"], "quantity": 2}], "start_date": future(10), "end_date": future(12)},
    ).json()
    assert q2["total"] == 4300


def test_validation_rules(client, admin_headers):
    eq = make_equipment(client, admin_headers)
    past = booking_payload([{"equipment_id": eq["id"], "quantity": 1}], start=-3, end=-1)
    assert client.post(f"{API}/bookings", json=past).status_code == 422
    backwards = booking_payload([{"equipment_id": eq["id"], "quantity": 1}], start=12, end=10)
    assert client.post(f"{API}/bookings", json=backwards).status_code == 422
    too_long = booking_payload([{"equipment_id": eq["id"], "quantity": 1}], start=10, end=40)
    assert client.post(f"{API}/bookings", json=too_long).status_code == 422
    no_addr = booking_payload([{"equipment_id": eq["id"], "quantity": 1}], fulfilment="delivery")
    assert client.post(f"{API}/bookings", json=no_addr).status_code == 422
    inactive = make_equipment(client, admin_headers, "Hidden", is_active=False)
    assert book(client, inactive["id"], 1).status_code == 404


def test_admin_pages_are_protected(client):
    for path in [f"{API}/admin/bookings", f"{API}/admin/equipment", f"{API}/admin/dashboard", f"{API}/admin/settings"]:
        assert client.get(path).status_code == 401
    assert client.get(f"{API}/admin/bookings", headers={"Authorization": "Bearer nonsense"}).status_code == 401
    assert client.post(f"{API}/auth/login", json={"email": "owner@test.com", "password": "wrong"}).status_code == 401


def test_guest_lookup_needs_matching_phone(client, admin_headers):
    eq = make_equipment(client, admin_headers)
    ref = book(client, eq["id"], 1, phone="0712345678").json()["reference"]
    ok = client.post(f"{API}/bookings/lookup", json={"reference": ref, "phone": "+254 712 345 678"})
    assert ok.status_code == 200 and ok.json()["reference"] == ref
    assert client.post(f"{API}/bookings/lookup", json={"reference": ref, "phone": "0799999999"}).status_code == 404


def test_payments_dashboard_and_calendar(client, admin_headers):
    eq = make_equipment(client, admin_headers, price=1000, units=3)
    ref = book(client, eq["id"], 1, start=1, end=2).json()["reference"]
    bid = admin_id(client, admin_headers, ref)
    approve(client, admin_headers, bid)
    r = client.post(
        f"{API}/admin/bookings/{bid}/payments",
        headers=admin_headers,
        json={"amount": 500, "method": "mpesa", "reference": "QWE123"},
    )
    assert r.status_code == 201 and r.json()["balance"] == 1500 and r.json()["amount_paid"] == 500
    dash = client.get(f"{API}/admin/dashboard", headers=admin_headers).json()
    assert dash["upcoming_bookings"] == 1 and dash["revenue_this_month"] == 500 and dash["outstanding_balance"] == 1500
    cal = client.get(
        f"{API}/admin/bookings/calendar", headers=admin_headers, params={"start": future(0), "end": future(30)}
    ).json()
    assert cal[0]["reference"] == ref


def test_availability_calendar_endpoint(client, admin_headers):
    eq = make_equipment(client, admin_headers, units=3)
    book(client, eq["id"], 2, start=5, end=6)
    days = client.get(f"{API}/equipment/{eq['id']}/availability", params={"start": future(4), "end": future(7)}).json()["days"]  # noqa: E501
    assert [d["available_units"] for d in days] == [3, 1, 1, 3]


def test_cannot_delete_equipment_used_in_bookings(client, admin_headers):
    eq = make_equipment(client, admin_headers)
    book(client, eq["id"], 1)
    r = client.delete(f"{API}/admin/equipment/{eq['id']}", headers=admin_headers)
    assert r.status_code == 409 and r.json()["code"] == "in_use"
    spare = make_equipment(client, admin_headers, "Spare")
    assert client.delete(f"{API}/admin/equipment/{spare['id']}", headers=admin_headers).status_code == 204


def test_today_is_decided_in_the_configured_timezone(monkeypatch):
    """BOOK-15: every date decision uses one timezone-aware helper, never UTC or the server clock."""

    class FixedDatetime(datetime):
        @classmethod
        def now(cls, tz=None):
            instant = datetime(2026, 12, 31, 12, 0, tzinfo=UTC)
            return instant.astimezone(tz) if tz else instant

    monkeypatch.setattr(settings, "timezone", "Pacific/Kiritimati")  # UTC+14: already New Year there
    monkeypatch.setattr(timeutil, "datetime", FixedDatetime)
    assert timeutil.today_local() == date(2027, 1, 1)
    monkeypatch.setattr(settings, "timezone", "Africa/Nairobi")  # UTC+3: still the 31st
    assert timeutil.today_local() == date(2026, 12, 31)
