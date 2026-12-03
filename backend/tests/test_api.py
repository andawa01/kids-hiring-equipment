"""Small end-to-end HTTP tests against the current v2 API.

The original project shipped a much larger version of this file that targeted the
retired `/admin/auth/login`, UUID-id and `{"error": ...}` contract. Those endpoints
were replaced by the v2 routers in `app/api/*`, so this file now checks the same
intents (phone normalisation, catalogue, booking flow, idempotency, auth and the
inventory floor) against the endpoints that actually exist.
"""

import pytest

from app.schemas.booking import normalize_ke_phone
from tests.conftest import (
    API,
    OWNER_EMAIL,
    book,
    booking_payload,
    future,
    make_equipment,
)


@pytest.mark.parametrize("raw", ["0712345678", "712345678", "254712345678", "+254 712-345-678"])
def test_phone_normalisation(raw):
    assert normalize_ke_phone(raw) == "+254712345678"


def test_catalogue_and_availability(client, admin_headers):
    castle = make_equipment(client, admin_headers, units=3)

    listing = client.get(f"{API}/equipment").json()
    assert [e["name"] for e in listing["items"]] == ["Bouncing Castle"]

    assert client.get(f"{API}/equipment/{castle['id']}").status_code == 200

    r = client.get(
        f"{API}/equipment/{castle['id']}/availability",
        params={"start": future(10), "end": future(12)},
    )
    assert r.status_code == 200
    assert [d["available_units"] for d in r.json()["days"]] == [3, 3, 3]


def test_booking_flow_over_http(client, admin_headers):
    castle = make_equipment(client, admin_headers, units=1)

    created = book(client, castle["id"], 1)
    assert created.status_code == 201
    body = created.json()
    assert body["status"] == "pending" and body["reference"]

    # the calendar now shows the stock as held
    av = client.get(
        f"{API}/equipment/{castle['id']}/availability",
        params={"start": future(10), "end": future(12)},
    ).json()
    assert [d["available_units"] for d in av["days"]] == [0, 0, 0]

    # a second request for the same dates is refused with a structured error
    second = book(client, castle["id"], 1, phone="0722000111")
    assert second.status_code == 409 and second.json()["code"] == "not_available"

    # customer lookup needs the reference and the matching phone
    ref = body["reference"]
    ok = client.post(f"{API}/bookings/lookup", json={"reference": ref, "phone": "0712345678"})
    assert ok.status_code == 200 and ok.json()["reference"] == ref
    wrong = client.post(f"{API}/bookings/lookup", json={"reference": ref, "phone": "0799999999"})
    assert wrong.status_code == 404


def test_idempotency_key_replays_the_same_booking(client, admin_headers):
    castle = make_equipment(client, admin_headers, units=2)
    payload = booking_payload([{"equipment_id": castle["id"], "quantity": 1}])
    headers = {"Idempotency-Key": "click-7f3c1a9e"}

    first = client.post(f"{API}/bookings", json=payload, headers=headers)
    assert first.status_code == 201

    replay = client.post(f"{API}/bookings", json=payload, headers=headers)
    assert replay.status_code == 200
    assert replay.headers["Idempotent-Replay"] == "true"
    assert replay.json()["reference"] == first.json()["reference"]

    # the replay did not take a second unit of stock
    av = client.get(
        f"{API}/equipment/{castle['id']}/availability",
        params={"start": future(10), "end": future(10)},
    ).json()
    assert av["days"][0]["available_units"] == 1


def test_admin_login_and_listing(client, admin_headers):
    make_equipment(client, admin_headers, units=1)
    book(client, make_equipment(client, admin_headers, units=1)["id"], 1)

    bad = client.post(f"{API}/auth/login", json={"email": OWNER_EMAIL, "password": "nope"})
    assert bad.status_code == 401

    pending = client.get(f"{API}/admin/bookings", headers=admin_headers).json()
    assert pending["total"] == 1
    assert pending["items"][0]["status"] == "pending"


def test_inventory_cannot_be_lowered_below_active_holds(client, admin_headers):
    castle = make_equipment(client, admin_headers, units=3)
    first = book(client, castle["id"], 2)
    assert first.status_code == 201

    r = client.patch(
        f"{API}/admin/equipment/{castle['id']}",
        headers=admin_headers,
        json={"total_units": 1},
    )
    assert r.status_code == 409 and r.json()["code"] == "stock_below_holds"

    # exactly the held amount is allowed
    ok = client.patch(
        f"{API}/admin/equipment/{castle['id']}",
        headers=admin_headers,
        json={"total_units": 2},
    )
    assert ok.status_code == 200


def test_admin_routes_require_login(client):
    assert client.get(f"{API}/admin/bookings").status_code == 401
    assert client.post(f"{API}/admin/bookings/1/approve").status_code == 401
