"""BOOK-1 ... BOOK-17, DB-9, BOOK-13: idempotency, self-service changes, rules, jobs and integrity checks."""

from datetime import timedelta

from sqlalchemy import select

from app.core.database import SessionLocal
from app.core.timeutil import today_local, utcnow
from app.models import Booking, BookingDemand, BookingStatus, Customer, Equipment, Payment, PaymentMethod, PaymentStatus
from app.services import bookings as svc
from app.services import maintenance
from tests.conftest import API, approve, book, booking_id, booking_payload, future, make_equipment

ITEMS = lambda eq, qty=1: [{"equipment_id": eq["id"], "quantity": qty}]  # noqa: E731


# ------------------------------------------------------------------ BOOK-6 idempotency
def test_retried_request_returns_the_same_booking_not_a_duplicate(client, admin_headers):
    eq = make_equipment(client, admin_headers, units=5)
    payload, h = booking_payload(ITEMS(eq, 2)), {"Idempotency-Key": "retry-key-0001"}
    first = client.post(f"{API}/bookings", json=payload, headers=h)
    again = client.post(f"{API}/bookings", json=payload, headers=h)
    assert first.status_code == 201 and again.status_code == 200
    assert again.headers["Idempotent-Replay"] == "true" and again.json()["reference"] == first.json()["reference"]
    assert client.get(f"{API}/admin/bookings", headers=admin_headers).json()["total"] == 1
    days = client.get(f"{API}/equipment/{eq['id']}/availability", params={"start": future(10), "end": future(10)}).json()["days"]  # noqa: E501
    assert days[0]["available_units"] == 3  # stock used ONCE, not twice
    other = booking_payload(ITEMS(eq, 1), phone="0799999999")
    r = client.post(f"{API}/bookings", json=other, headers=h)
    assert r.status_code == 422 and r.json()["code"] == "idempotency_mismatch"
    assert (
        client.post(f"{API}/bookings", json=payload, headers={"Idempotency-Key": "short"}).json()["code"]
        == "invalid_idempotency_key"
    )


def test_a_failed_attempt_does_not_burn_the_idempotency_key(client, admin_headers):
    eq = make_equipment(client, admin_headers, units=2)
    h = {"Idempotency-Key": "burn-test-0001"}
    assert client.post(f"{API}/bookings", json=booking_payload(ITEMS(eq, 9)), headers=h).status_code == 409
    assert client.post(f"{API}/bookings", json=booking_payload(ITEMS(eq, 1)), headers=h).status_code == 201


# ------------------------------------------------------------------ BOOK-8 customer self-service
def test_customer_can_reschedule_to_dates_of_the_same_length(client, admin_headers):
    eq = make_equipment(client, admin_headers, units=1)
    ref = book(client, eq["id"], 1, start=10, end=12).json()["reference"]
    book(client, eq["id"], 1, start=20, end=22, phone="0700000002")
    who = {"reference": ref, "phone": "0712345678"}
    moved = client.post(f"{API}/bookings/reschedule", json={**who, "start_date": future(30), "end_date": future(32)})
    assert moved.status_code == 200 and moved.json()["start_date"] == future(30) and moved.json()["reschedule_count"] == 1  # noqa: E501
    assert book(client, eq["id"], 1, start=10, end=12, phone="0700000003").status_code == 201  # old dates are free again  # noqa: E501
    r = client.post(f"{API}/bookings/reschedule", json={**who, "start_date": future(40), "end_date": future(41)})
    assert r.status_code == 422 and r.json()["code"] == "length_mismatch"
    r = client.post(f"{API}/bookings/reschedule", json={**who, "start_date": future(20), "end_date": future(22)})
    assert r.status_code == 409 and r.json()["code"] == "not_available"  # someone else has those days
    r = client.post(
        f"{API}/bookings/reschedule",
        json={"reference": ref, "phone": "0799999999", "start_date": future(50), "end_date": future(52)},
    )
    assert r.status_code == 404
    detail = client.get(f"{API}/admin/bookings/{booking_id(client, admin_headers, ref)}", headers=admin_headers).json()
    assert any("Moved from" in (h["note"] or "") for h in detail["history"])


def test_customer_cancel_frees_stock_and_respects_the_cutoff(client, admin_headers):
    eq = make_equipment(client, admin_headers, units=1)
    ref = book(client, eq["id"], 1, start=10, end=11).json()["reference"]
    assert book(client, eq["id"], 1, start=10, end=11, phone="0700000002").status_code == 409
    r = client.post(f"{API}/bookings/cancel", json={"reference": ref, "phone": "0712345678", "reason": "plans changed"})
    assert r.status_code == 200 and r.json()["status"] == "cancelled"
    assert book(client, eq["id"], 1, start=10, end=11, phone="0700000002").status_code == 201
    assert (
        client.post(f"{API}/bookings/cancel", json={"reference": ref, "phone": "0712345678"}).status_code == 409
    )  # already cancelled
    # an APPROVED booking that starts today is past the 24h cutoff: the customer must call
    soon = book(client, eq["id"], 1, start=0, end=0, phone="0700000009").json()["reference"]
    assert approve(client, admin_headers, booking_id(client, admin_headers, soon)).status_code == 200
    r = client.post(f"{API}/bookings/cancel", json={"reference": soon, "phone": "0700000009"})
    assert r.status_code == 409 and r.json()["code"] == "cancellation_closed"
    r = client.post(f"{API}/bookings/cancel", json={"reference": soon, "phone": "0711111111"})
    assert r.status_code == 404


# ------------------------------------------------------------------ BOOK-12 rules
def test_closed_dates_block_pickup_and_return_days(client, admin_headers):
    eq = make_equipment(client, admin_headers, units=5)
    r = client.post(
        f"{API}/admin/blackout-dates",
        headers=admin_headers,
        json={"start_date": future(10), "end_date": future(11), "reason": "Public holiday"},
    )
    assert r.status_code == 201 and r.headers["Location"]
    blocked = book(client, eq["id"], 1, start=10, end=12)
    assert blocked.status_code == 422 and blocked.json()["code"] == "closed_date" and "Public holiday" in blocked.json()["detail"]  # noqa: E501
    assert book(client, eq["id"], 1, start=9, end=11, phone="0700000002").status_code == 422  # return day is closed
    assert book(client, eq["id"], 1, start=12, end=13, phone="0700000003").status_code == 201
    assert client.get(f"{API}/closed-dates").json()[0]["reason"] == "Public holiday"
    client.delete(f"{API}/admin/blackout-dates/{r.json()['id']}", headers=admin_headers)
    assert book(client, eq["id"], 1, start=10, end=12, phone="0700000004").status_code == 201


def test_lead_time_and_booking_horizon_are_configurable(client, admin_headers):
    eq = make_equipment(client, admin_headers, units=9)
    client.patch(f"{API}/admin/settings", headers=admin_headers, json={"min_lead_hours": "48", "max_advance_days": "30"})  # noqa: E501
    r = book(client, eq["id"], 1, start=1, end=1)
    assert r.status_code == 422 and r.json()["code"] == "too_soon"
    assert book(client, eq["id"], 1, start=2, end=3, phone="0700000002").status_code == 201
    r = book(client, eq["id"], 1, start=29, end=31, phone="0700000003")
    assert r.status_code == 422 and r.json()["code"] == "too_far_ahead"
    for bad in ({"max_advance_days": "abc"}, {"hold_minutes": "1"}, {"tax_percent": "150"}, {"nonsense": "1"}):
        assert client.patch(f"{API}/admin/settings", headers=admin_headers, json=bad).status_code == 422


# ------------------------------------------------------------------ BOOK-1 inventory guard
def test_stock_cannot_be_lowered_below_what_is_already_promised(client, admin_headers):
    eq = make_equipment(client, admin_headers, units=5)
    book(client, eq["id"], 3, start=10, end=12)
    r = client.patch(f"{API}/admin/equipment/{eq['id']}", headers=admin_headers, json={"total_units": 2})
    assert r.status_code == 409 and r.json()["code"] == "stock_below_holds"
    assert r.json()["peak_held"] == 3 and r.json()["first_day"] == future(10)
    assert client.patch(f"{API}/admin/equipment/{eq['id']}", headers=admin_headers, json={"total_units": 3}).status_code == 200  # noqa: E501
    assert (
        client.patch(f"{API}/admin/equipment/{eq['id']}", headers=admin_headers, json={"total_units": 20}).json()["total_units"]  # noqa: E501
        == 20
    )


# ------------------------------------------------------------------ BOOK-4 / BOOK-5 customers
def test_one_customer_per_phone_and_each_booking_keeps_its_own_contact_details(client, admin_headers):
    eq = make_equipment(client, admin_headers, units=9)
    a = client.post(
        f"{API}/bookings", json={**booking_payload(ITEMS(eq)), "customer": {"full_name": "Jane Mwangi", "phone": "0712345678"}}  # noqa: E501
    )
    b = client.post(
        f"{API}/bookings",
        json={
            **booking_payload(ITEMS(eq), start=20, end=21),
            "customer": {"full_name": "Mama Jane", "phone": "+254 712 345 678", "email": "jane@new.com"},
        },
    )
    assert a.status_code == b.status_code == 201
    rows = client.get(f"{API}/admin/bookings", headers=admin_headers).json()["items"]
    assert len({r["customer"]["id"] for r in rows}) == 1  # same phone = same customer
    customer = rows[0]["customer"]
    assert customer["full_name"] == "Jane Mwangi" and customer["email"] == "jane@new.com"  # name kept, blank email filled  # noqa: E501
    assert {r["contact_name"] for r in rows} == {"Jane Mwangi", "Mama Jane"}  # each booking remembers what was typed
    assert (
        client.post(
            f"{API}/bookings", json={**booking_payload(ITEMS(eq)), "customer": {"full_name": "Bad", "phone": "12"}}
        ).status_code
        == 422
    )


def test_reference_collision_is_retried(client, admin_headers, monkeypatch):
    eq = make_equipment(client, admin_headers, units=9)
    monkeypatch.setattr(svc, "_new_reference", lambda: "PP-AAAAAAAA")
    assert book(client, eq["id"], 1).json()["reference"] == "PP-AAAAAAAA"
    refs = iter(["PP-AAAAAAAA", "PP-AAAAAAAA", "PP-BBBBBBBB"])  # two collisions, then a fresh one
    monkeypatch.setattr(svc, "_new_reference", lambda: next(refs))
    r = book(client, eq["id"], 1, phone="0700000002")
    assert r.status_code == 201 and r.json()["reference"] == "PP-BBBBBBBB"


# ------------------------------------------------------------------ BOOK-7 lapsed hold
def test_lapsed_hold_can_still_be_approved_on_purpose(client, admin_headers):
    eq = make_equipment(client, admin_headers, units=1)
    ref = book(client, eq["id"], 1).json()["reference"]
    with SessionLocal() as db:
        b = db.query(Booking).filter_by(reference=ref).one()
        b.hold_expires_at = utcnow() - timedelta(minutes=5)
        db.commit()
    bid = booking_id(client, admin_headers, ref)
    r = approve(client, admin_headers, bid)
    assert r.status_code == 409 and r.json()["code"] == "hold_expired"
    ok = approve(client, admin_headers, bid, override=True)
    assert ok.status_code == 200 and ok.json()["status"] == "approved"


# ------------------------------------------------------------------ BOOK-2 / BOOK-16 packages
def test_packages_must_be_bookable(client, admin_headers):
    castle = make_equipment(client, admin_headers, "Castle", 3500, units=2)
    pit = make_equipment(client, admin_headers, "Pit", 2000, units=3)
    too_big = client.post(
        f"{API}/admin/packages",
        headers=admin_headers,
        json={
            "name": "Impossible",
            "age_category": "kids",
            "price": 100,
            "items": [{"equipment_id": castle["id"], "quantity": 5}],
        },
    )
    assert (
        too_big.status_code == 422 and too_big.json()["code"] == "invalid_package" and "only 2 exist" in too_big.json()["detail"]  # noqa: E501
    )
    assert (
        client.post(
            f"{API}/admin/packages",
            headers=admin_headers,
            json={"name": "Free", "age_category": "kids", "price": 0, "items": [{"equipment_id": castle["id"], "quantity": 1}]},  # noqa: E501
        ).status_code
        == 422
    )
    assert (
        client.post(
            f"{API}/admin/packages",
            headers=admin_headers,
            json={"name": "Ghost", "age_category": "kids", "price": 10, "items": [{"equipment_id": 999, "quantity": 1}]},  # noqa: E501
        ).status_code
        == 422
    )
    pkg = client.post(
        f"{API}/admin/packages",
        headers=admin_headers,
        json={
            "name": "Mini",
            "age_category": "kids",
            "price": 5000,
            "items": [{"equipment_id": castle["id"], "quantity": 1}, {"equipment_id": pit["id"], "quantity": 1}],
        },
    ).json()
    assert client.get(f"{API}/packages").json()["items"][0]["is_bookable"] is True
    client.patch(f"{API}/admin/equipment/{pit['id']}", headers=admin_headers, json={"is_active": False})
    assert client.get(f"{API}/packages").json()["items"][0]["is_bookable"] is False
    r = client.post(f"{API}/bookings", json=booking_payload([{"package_id": pkg["id"], "quantity": 1}]))
    assert r.status_code == 409 and r.json()["code"] == "package_unavailable"
    # editing a package's contents keeps working and bookings keep their own copy
    client.patch(f"{API}/admin/equipment/{pit['id']}", headers=admin_headers, json={"is_active": True})
    ok = client.post(f"{API}/bookings", json=booking_payload([{"package_id": pkg["id"], "quantity": 1}]))
    assert ok.status_code == 201
    client.patch(
        f"{API}/admin/packages/{pkg['id']}",
        headers=admin_headers,
        json={"items": [{"equipment_id": castle["id"], "quantity": 2}]},
    )
    detail = client.get(
        f"{API}/admin/bookings/{booking_id(client, admin_headers, ok.json()['reference'])}", headers=admin_headers
    ).json()
    assert [c["name"] for c in detail["items"][0]["contents"]] == ["Castle", "Pit"]
    with SessionLocal() as db:  # the demand table mirrors the package contents
        rows = {(d.equipment_id, d.quantity) for d in db.query(BookingDemand).all()}
    assert rows == {(castle["id"], 1), (pit["id"], 1)}


# ------------------------------------------------------------------ BOOK-10 / BOOK-17 offers, tax, currency
def test_offer_caps_thresholds_tax_and_currency(client, admin_headers):
    eq = make_equipment(client, admin_headers, price=1000, units=9)
    def quote():
        return client.post(
            f"{API}/bookings/quote", json={"items": ITEMS(eq, 2), "start_date": future(10), "end_date": future(12)}
        ).json()  # noqa: E731
    assert quote()["subtotal"] == 6000
    client.post(
        f"{API}/admin/offers",
        headers=admin_headers,
        json={
            "title": "50% up to 300",
            "discount_type": "percent",
            "discount_value": 50,
            "max_discount": 300,
            "applies_to": "all",
        },
    )
    assert quote()["booking_discount"] == 300  # capped
    client.post(
        f"{API}/admin/offers",
        headers=admin_headers,
        json={
            "title": "Big spender",
            "discount_type": "fixed",
            "discount_value": 1000,
            "min_subtotal": 10000,
            "applies_to": "all",
        },
    )
    assert quote()["booking_discount"] == 300  # threshold not met: only the first offer applies
    client.patch(f"{API}/admin/settings", headers=admin_headers, json={"tax_percent": "16"})
    q = quote()
    assert q["currency"] == "KES" and q["tax_percent"] == 16 and q["tax"] == 912 and q["total"] == 6612  # (6000-300) * 1.16  # noqa: E501
    ref = client.post(f"{API}/bookings", json=booking_payload(ITEMS(eq, 2))).json()
    assert ref["total_amount"] == 6612 and ref["tax_amount"] == 912 and ref["booking_offer_title"] == "50% up to 300"
    bad = client.patch(f"{API}/admin/offers/1", headers=admin_headers, json={"discount_value": 500})  # >100% percentage
    assert bad.status_code == 422 and bad.json()["code"] == "invalid_offer"


def test_only_the_best_matching_offer_applies_then_the_booking_offer(client, admin_headers):
    eq = make_equipment(client, admin_headers, price=1000, units=9)  # 2 x 3 days x 1000 = 6000

    def offer(**body):
        return client.post(f"{API}/admin/offers", headers=admin_headers, json=body).json()

    offer(title="10% off", discount_type="percent", discount_value=10, applies_to="equipment", equipment_id=eq["id"])
    best = offer(title="1000 off", discount_type="fixed", discount_value=1000, applies_to="equipment", equipment_id=eq["id"])  # noqa: E501
    five = offer(title="5% all", discount_type="percent", discount_value=5, applies_to="all")
    offer(title="200 all", discount_type="fixed", discount_value=200, applies_to="all")
    q = client.post(
        f"{API}/bookings/quote", json={"items": ITEMS(eq, 2), "start_date": future(10), "end_date": future(12)}
    ).json()
    assert q["line_discounts"] == 1000 and q["booking_discount"] == 250  # best line offer, then (6000-1000) x 5%
    assert q["total"] == 4750 and q["lines"][0]["offer_title"] == "1000 off"
    assert q["booking_offer_title"] == "5% all"
    ref = client.post(f"{API}/bookings", json=booking_payload(ITEMS(eq, 2))).json()
    assert ref["discount_total"] == 1250 and ref["total_amount"] == 4750
    with SessionLocal() as db:
        saved = db.query(Booking).filter_by(reference=ref["reference"]).one()
        assert saved.booking_offer_id == five["id"]  # 250 beats the fixed 200 whole-booking offer
        assert saved.items[0].offer_id == best["id"] and saved.items[0].discount == 1000


def test_offer_windows_include_the_first_and_last_day(client, admin_headers):
    eq = make_equipment(client, admin_headers, price=1000, units=9)
    today = today_local()

    def quote():
        return client.post(
            f"{API}/bookings/quote", json={"items": ITEMS(eq, 1), "start_date": future(10), "end_date": future(12)}
        ).json()  # noqa: E731

    def offer(**body):
        return client.post(f"{API}/admin/offers", headers=admin_headers, json=body)

    assert offer(
        title="today only", discount_type="fixed", discount_value=500, applies_to="all",
        starts_on=today.isoformat(), ends_on=today.isoformat(),
    ).status_code == 201
    assert quote()["booking_discount"] == 500
    assert offer(
        title="starts tomorrow", discount_type="fixed", discount_value=900, applies_to="all",
        starts_on=(today + timedelta(days=1)).isoformat(),
    ).status_code == 201
    assert offer(
        title="ended yesterday", discount_type="fixed", discount_value=900, applies_to="all",
        ends_on=(today - timedelta(days=1)).isoformat(),
    ).status_code == 201
    q = quote()
    assert q["booking_discount"] == 500 and q["booking_offer_title"] == "today only"
    assert client.get(f"{API}/offers").json()["total"] == 1  # only today's offer is running


def test_discounts_are_clamped_and_never_make_a_total_negative(client, admin_headers):
    eq = make_equipment(client, admin_headers, price=1000, units=9)  # 1 x 2 days x 1000 = 2000

    def quote():
        return client.post(
            f"{API}/bookings/quote", json={"items": ITEMS(eq, 1), "start_date": future(10), "end_date": future(11)}
        ).json()  # noqa: E731

    def offer(**body):
        return client.post(f"{API}/admin/offers", headers=admin_headers, json=body).json()

    spend_gate = offer(
        title="only above 5000", discount_type="fixed", discount_value=300, min_subtotal=5000, applies_to="all"
    )
    huge = offer(title="everything off", discount_type="fixed", discount_value=99999, applies_to="all")
    q = quote()
    assert q["booking_discount"] == 2000 and q["total"] == 0 and q["tax"] == 0  # clamped to the subtotal
    assert q["booking_offer_title"] == "everything off"  # the unmet minimum is not recorded as a redemption
    ref = client.post(f"{API}/bookings", json=booking_payload(ITEMS(eq, 1), start=10, end=11)).json()
    assert ref["total_amount"] == 0 and ref["discount_total"] == 2000
    stats = {s["offer_id"]: s for s in client.get(f"{API}/admin/offers/stats", headers=admin_headers).json()["items"]}
    assert stats[huge["id"]]["bookings"] == 1 and stats[huge["id"]]["total_discount"] == 2000
    assert stats[spend_gate["id"]]["bookings"] == 0 and stats[spend_gate["id"]]["total_discount"] == 0


def test_editing_an_offer_leaves_existing_bookings_frozen(client, admin_headers):
    eq = make_equipment(client, admin_headers, price=1000, units=9)
    deal = client.post(
        f"{API}/admin/offers",
        headers=admin_headers,
        json={"title": "Twenty", "discount_type": "percent", "discount_value": 20, "applies_to": "all"},
    ).json()
    ref = client.post(f"{API}/bookings", json=booking_payload(ITEMS(eq, 2))).json()  # 6000 - 20% = 4800
    assert ref["total_amount"] == 4800 and ref["booking_offer_title"] == "Twenty"
    assert client.patch(
        f"{API}/admin/offers/{deal['id']}", headers=admin_headers, json={"title": "Fifty", "discount_value": 50}
    ).status_code == 200
    bid = booking_id(client, admin_headers, ref["reference"])
    detail = client.get(f"{API}/admin/bookings/{bid}", headers=admin_headers).json()
    assert detail["total_amount"] == 4800 and detail["discount_total"] == 1200
    assert detail["booking_offer_title"] == "Twenty"  # the agreed snapshot, not the edited offer
    q = client.post(
        f"{API}/bookings/quote", json={"items": ITEMS(eq, 2), "start_date": future(10), "end_date": future(12)}
    ).json()
    assert q["booking_discount"] == 3000 and q["booking_offer_title"] == "Fifty"  # new quotes use the new value
    stats = client.get(f"{API}/admin/offers/stats", headers=admin_headers).json()["items"]
    assert stats[0]["title"] == "Fifty" and stats[0]["bookings"] == 1 and stats[0]["total_discount"] == 1200


def test_offer_stats_count_only_live_bookings(client, admin_headers):
    eq = make_equipment(client, admin_headers, price=1000, units=9)

    def offer(**body):
        return client.post(f"{API}/admin/offers", headers=admin_headers, json=body)

    assert offer(title="Line 10%", discount_type="percent", discount_value=10, applies_to="equipment", equipment_id=eq["id"]).status_code == 201  # noqa: E501
    assert offer(title="500 off", discount_type="fixed", discount_value=500, applies_to="all").status_code == 201
    assert offer(title="Nobody yet", discount_type="fixed", discount_value=5, applies_to="all", starts_on=future(30)).status_code == 201  # noqa: E501
    for phone in ("0700000101", "0700000102"):
        assert book(client, eq["id"], 2, phone=phone).status_code == 201
    cancelled = book(client, eq["id"], 2, phone="0700000103").json()["reference"]
    cancel = client.post(f"{API}/bookings/cancel", json={"reference": cancelled, "phone": "0700000103"})
    assert cancel.status_code == 200

    stats = {s["title"]: s for s in client.get(f"{API}/admin/offers/stats", headers=admin_headers).json()["items"]}
    assert stats["Line 10%"]["bookings"] == 2 and stats["Line 10%"]["lines"] == 2
    assert stats["Line 10%"]["total_discount"] == 1200  # 10% of 6000 on each of the 2 live bookings
    assert stats["500 off"]["bookings"] == 2 and stats["500 off"]["lines"] == 0
    assert stats["500 off"]["total_discount"] == 1000
    assert stats["Nobody yet"]["bookings"] == 0 and stats["Nobody yet"]["total_discount"] == 0


def test_promo_code_applies_only_when_entered(client, admin_headers):
    eq = make_equipment(client, admin_headers, price=1000, units=5)
    created = client.post(
        f"{API}/admin/offers",
        headers=admin_headers,
        json={
            "title": "Party promo",
            "code": " party20 ",
            "discount_type": "percent",
            "discount_value": 20,
            "applies_to": "all",
        },
    )
    assert created.status_code == 201 and created.json()["code"] == "PARTY20"

    def quote(**body):
        return client.post(
            f"{API}/bookings/quote",
            json={"items": ITEMS(eq, 2), "start_date": future(10), "end_date": future(12), **body},
        )

    plain = quote().json()
    assert plain["subtotal"] == 6000 and plain["total"] == 6000 and plain["promo_code"] is None
    assert client.get(f"{API}/offers").json()["total"] == 0  # a coded offer is not advertised automatically
    priced = quote(promo_code="party20").json()
    assert priced["booking_discount"] == 1200 and priced["total"] == 4800
    assert priced["promo_code"] == "PARTY20" and priced["booking_offer_title"] == "Party promo"
    booked = client.post(f"{API}/bookings", json=booking_payload(ITEMS(eq, 2), promo_code="Party20")).json()
    assert booked["promo_code"] == "PARTY20" and booked["discount_total"] == 1200 and booked["total_amount"] == 4800
    stats = client.get(f"{API}/admin/offers/stats", headers=admin_headers).json()["items"]
    assert stats[0]["code"] == "PARTY20" and stats[0]["bookings"] == 1 and stats[0]["total_discount"] == 1200


def test_promo_codes_are_validated_and_override_automatic_offers(client, admin_headers):
    eq = make_equipment(client, admin_headers, price=1000, units=5)
    other = make_equipment(client, admin_headers, "Other castle", price=500, units=5)

    def offer(**body):
        return client.post(f"{API}/admin/offers", headers=admin_headers, json=body)

    def quote(**body):
        return client.post(
            f"{API}/bookings/quote",
            json={"items": ITEMS(eq, 2), "start_date": future(10), "end_date": future(12), **body},
        )

    assert offer(title="automatic 10%", discount_type="percent", discount_value=10, applies_to="all").status_code == 201
    assert offer(
        title="expired", code="OLD5", discount_type="fixed", discount_value=500, applies_to="all",
        ends_on=(today_local() - timedelta(days=1)).isoformat(),
    ).status_code == 201
    assert offer(
        title="switched off", code="OFF5", discount_type="fixed", discount_value=500, applies_to="all", is_active=False
    ).status_code == 201
    assert offer(
        title="other item", code="ELSE5", discount_type="fixed", discount_value=500,
        applies_to="equipment", equipment_id=other["id"],
    ).status_code == 201
    assert offer(
        title="big spend", code="BIG50", discount_type="fixed", discount_value=500, applies_to="all", min_subtotal=9000
    ).status_code == 201
    takeover = offer(title="takeover", code="TAKE500", discount_type="fixed", discount_value=500, applies_to="all")
    assert takeover.status_code == 201

    for code, expected in {
        "NOPE": "invalid_promo_code",
        "OFF5": "invalid_promo_code",
        "OLD5": "promo_not_running",
        "ELSE5": "promo_not_applicable",
        "BIG50": "promo_minimum_not_met",
    }.items():
        response = quote(promo_code=code)
        assert response.status_code == 422 and response.json()["code"] == expected, code
    taken = quote(promo_code="TAKE500").json()
    assert taken["booking_discount"] == 500 and taken["total"] == 5500  # the automatic 10% is not stacked
    assert client.post(f"{API}/bookings", json=booking_payload(ITEMS(eq, 2), promo_code="NOPE")).status_code == 422


def test_promo_codes_are_unique_and_editable(client, admin_headers):
    base = {"title": "Code offer", "discount_type": "fixed", "discount_value": 100, "applies_to": "all"}
    first = client.post(f"{API}/admin/offers", headers=admin_headers, json={**base, "code": "SUMMER"})
    assert first.status_code == 201 and first.json()["code"] == "SUMMER"
    offer_id = first.json()["id"]
    duplicate = client.post(f"{API}/admin/offers", headers=admin_headers, json={**base, "code": " summer "})
    assert duplicate.status_code == 409 and duplicate.json()["code"] == "duplicate_promo_code"
    for bad in ("xy", "bad code", "has!"):
        assert client.post(f"{API}/admin/offers", headers=admin_headers, json={**base, "code": bad}).status_code == 422
    renamed = client.patch(f"{API}/admin/offers/{offer_id}", headers=admin_headers, json={"code": "winter"})
    assert renamed.json()["code"] == "WINTER"
    assert client.post(f"{API}/admin/offers", headers=admin_headers, json={**base, "code": "SUMMER"}).status_code == 201
    cleared = client.patch(f"{API}/admin/offers/{offer_id}", headers=admin_headers, json={"code": None})
    assert cleared.status_code == 200 and cleared.json()["code"] is None
    assert client.get(f"{API}/offers").json()["total"] == 1  # without a code it applies automatically again


# ------------------------------------------------------------------ BOOK-9 / DB-9 jobs
def test_finished_bookings_are_completed_automatically(client, admin_headers):
    eq = make_equipment(client, admin_headers, units=2)
    ref = book(client, eq["id"], 1).json()["reference"]
    approve(client, admin_headers, booking_id(client, admin_headers, ref))
    with SessionLocal() as db:
        b = db.query(Booking).filter_by(reference=ref).one()
        b.start_date, b.end_date = today_local() - timedelta(days=5), today_local() - timedelta(days=3)
        db.commit()
        assert svc.complete_finished_bookings(db) == 1
        assert svc.complete_finished_bookings(db) == 0
        b = db.query(Booking).filter_by(reference=ref).one()
        assert b.status == BookingStatus.COMPLETED and b.history[-1].changed_by == "system"


def test_old_customers_are_anonymised_but_active_or_owing_ones_are_not(client, admin_headers):
    eq = make_equipment(client, admin_headers, units=9)
    old = book(client, eq["id"], 1, phone="0700000001", name="Old Customer", notes="n").json()["reference"]
    owing = book(client, eq["id"], 1, phone="0700000002", name="Owes Money").json()["reference"]
    book(client, eq["id"], 1, phone="0700000003", name="Active Person")
    for ref in (old, owing):
        approve(client, admin_headers, booking_id(client, admin_headers, ref))
    with SessionLocal() as db:
        long_ago = today_local() - timedelta(days=1200)
        for ref, paid in ((old, True), (owing, False)):
            b = db.query(Booking).filter_by(reference=ref).one()
            b.start_date, b.end_date, b.status = long_ago, long_ago + timedelta(days=2), BookingStatus.COMPLETED
            if paid:
                b.payments.append(
                    Payment(
                        amount=b.total_amount,
                        method=PaymentMethod.CASH,
                        status=PaymentStatus.CONFIRMED,
                        provider="manual",
                        recorded_by="t",
                        received_at=utcnow(),
                    )
                )
        db.commit()
        assert svc.anonymise_old_customers(db, 730) == 1
        names = {c.phone: c.full_name for c in db.query(Customer).all()}
        assert any(n == "Anonymised customer" for n in names.values())
        assert names["+254700000002"] == "Owes Money" and names["+254700000003"] == "Active Person"
        b = db.query(Booking).filter_by(reference=old).one()
        assert b.contact_name == "Anonymised" and b.notes is None and b.customer.email is None
        assert svc.anonymise_old_customers(db, 730) == 0


# ------------------------------------------------------------------ BOOK-13 integrity check
def test_integrity_check_detects_overbooking_even_if_someone_bypasses_the_service(client, admin_headers):
    eq = make_equipment(client, admin_headers, units=3)
    book(client, eq["id"], 3)
    assert client.get(f"{API}/admin/system/integrity", headers=admin_headers).json() == {"ok": True, "overbookings": []}
    with SessionLocal() as db:  # simulate a raw-SQL change that breaks the invariant
        db.execute(select(Equipment))
        db.query(Equipment).filter_by(id=eq["id"]).one().inventory.total_units = 1
        db.commit()
    res = client.get(f"{API}/admin/system/integrity", headers=admin_headers).json()
    assert res["ok"] is False and res["overbookings"][0]["owned"] == 1 and res["overbookings"][0]["peak_held"] == 3
    with SessionLocal() as db:
        assert len(maintenance.find_overbookings(db)) == 1


# ------------------------------------------------------------------ Phase 2: batch and package availability
def test_batch_availability_matches_the_single_item_endpoint(client, admin_headers):
    castle = make_equipment(client, admin_headers, "Castle", units=3)
    slide = make_equipment(client, admin_headers, "Slide", units=2)
    book(client, castle["id"], 2, start=5, end=6)
    book(client, slide["id"], 1, start=6, end=7, phone="0700000002")
    window = {"start": future(4), "end": future(8)}
    body = client.get(
        f"{API}/equipment/availability",
        params={**window, "equipment_ids": f"{castle['id']},{slide['id']},{castle['id']}"},
    ).json()
    assert [item["equipment_id"] for item in body["items"]] == [castle["id"], slide["id"]]  # deduped, request order
    for item in body["items"]:
        single = client.get(f"{API}/equipment/{item['equipment_id']}/availability", params=window).json()
        assert item["days"] == single["days"] and item["min_available"] == single["min_available"]
    assert [d["available_units"] for d in body["items"][0]["days"]] == [3, 1, 1, 3, 3]


def test_package_availability_is_limited_by_its_scarcest_item(client, admin_headers):
    castle = make_equipment(client, admin_headers, "Castle", units=3)
    slide = make_equipment(client, admin_headers, "Slide", units=3)
    pkg = client.post(
        f"{API}/admin/packages",
        headers=admin_headers,
        json={
            "name": "Combo",
            "age_category": "kids",
            "price": 5000,
            "items": [
                {"equipment_id": castle["id"], "quantity": 1},
                {"equipment_id": slide["id"], "quantity": 2},
            ],
        },
    ).json()
    window = {"start": future(10), "end": future(10)}
    day = client.get(f"{API}/packages/{pkg['id']}/availability", params=window).json()
    assert day["days"] == [{"date": future(10), "available_units": 1}] and day["min_available"] == 1  # 3 slides / 2
    book(client, slide["id"], 2, start=10, end=10)
    after = client.get(f"{API}/packages/{pkg['id']}/availability", params=window).json()
    assert after["days"][0]["available_units"] == 0 and after["min_available"] == 0
    client.patch(f"{API}/admin/equipment/{castle['id']}", headers=admin_headers, json={"is_active": False})
    assert client.get(f"{API}/packages/{pkg['id']}/availability", params=window).json()["days"][0]["available_units"] == 0  # noqa: E501


def test_availability_rejects_bad_ranges_ids_and_caps(client, admin_headers):
    eq = make_equipment(client, admin_headers)
    url = f"{API}/equipment/availability"
    bad_range = lambda **p: client.get(url, params={"equipment_ids": str(eq["id"]), **p}).json()["code"]  # noqa: E731
    assert bad_range(start=future(10), end=future(0)) == "bad_range"
    assert bad_range(start=future(0), end=future(400)) == "bad_range"
    assert client.get(url, params={"equipment_ids": "1,two"}).json()["code"] == "bad_equipment_ids"
    assert client.get(url, params={"equipment_ids": " "}).json()["code"] == "bad_equipment_ids"
    too_many = ",".join(str(i) for i in range(1, 52))
    assert client.get(url, params={"equipment_ids": too_many}).json()["code"] == "bad_equipment_ids"
    default = client.get(url, params={"equipment_ids": str(eq["id"])}).json()
    assert default["start_date"] == str(today_local()) and len(default["items"][0]["days"]) == 61
    assert client.get(url, params={"equipment_ids": "999"}).status_code == 404
    assert client.get(f"{API}/packages/999/availability").status_code == 404
