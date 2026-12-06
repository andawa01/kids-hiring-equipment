"""Remaining admin features, uploads, email and logging."""

import hashlib
import json
import logging
from urllib.parse import parse_qs, urlparse

from app.core.config import settings
from app.core.logging import JsonFormatter, request_id_var
from app.services import notifications
from tests.conftest import API, book, booking_id, future, make_equipment


def test_transport_crud_and_tap_to_call(client, admin_headers):
    r = client.post(
        f"{API}/admin/transport",
        headers=admin_headers,
        json={"name": "John Boda", "kind": "boda", "phone": "+254 712 000 111", "areas_served": "CBD"},
    )
    assert r.status_code == 201 and r.json()["tel_link"] == "tel:+254712000111"
    tid = r.json()["id"]
    client.post(
        f"{API}/admin/transport", headers=admin_headers, json={"name": "Driver Dan", "kind": "driver", "phone": "0700111222"}  # noqa: E501
    )
    assert client.get(f"{API}/transport", params={"kind": "boda"}).json()["total"] == 1
    assert client.patch(f"{API}/admin/transport/{tid}", headers=admin_headers, json={"is_active": False}).status_code == 200  # noqa: E501
    assert client.get(f"{API}/transport").json()["total"] == 1  # hidden from the public list
    assert client.get(f"{API}/admin/transport", headers=admin_headers, params={"active": "false"}).json()["total"] == 1
    assert client.get(f"{API}/admin/transport/{tid}", headers=admin_headers).status_code == 200
    assert client.delete(f"{API}/admin/transport/{tid}", headers=admin_headers).status_code == 204
    assert client.delete(f"{API}/admin/transport/{tid}", headers=admin_headers).status_code == 404
    assert client.get(f"{API}/admin/transport/{tid}", headers=admin_headers).status_code == 404


def test_offer_crud_and_validation(client, admin_headers):
    eq = make_equipment(client, admin_headers)
    base = {
        "title": "Weekend deal",
        "discount_type": "percent",
        "discount_value": 10,
        "applies_to": "equipment",
        "equipment_id": eq["id"],
    }
    r = client.post(f"{API}/admin/offers", headers=admin_headers, json=base)
    assert r.status_code == 201
    oid = r.json()["id"]
    for bad in (
        {**base, "discount_value": 150},
        {**base, "equipment_id": 999},
        {**base, "applies_to": "all"},
        {**base, "starts_on": "2030-02-01", "ends_on": "2030-01-01"},
        {**base, "package_id": 5},
    ):
        assert client.post(f"{API}/admin/offers", headers=admin_headers, json=bad).status_code == 422
    assert client.patch(f"{API}/admin/offers/{oid}", headers=admin_headers, json={"applies_to": "all"}).status_code == 422  # noqa: E501
    assert client.patch(f"{API}/admin/offers/{oid}", headers=admin_headers, json={"equipment_id": 12345}).status_code == 422  # noqa: E501
    assert client.patch(f"{API}/admin/offers/{oid}", headers=admin_headers, json={"is_active": False}).status_code == 200  # noqa: E501
    assert client.get(f"{API}/offers").json()["total"] == 0  # switched off
    assert client.get(f"{API}/admin/offers", headers=admin_headers, params={"active": "false"}).json()["total"] == 1
    assert client.get(f"{API}/admin/offers/{oid}", headers=admin_headers).json()["title"] == "Weekend deal"
    assert client.delete(f"{API}/admin/offers/{oid}", headers=admin_headers).status_code == 204
    assert client.get(f"{API}/admin/offers/{oid}", headers=admin_headers).status_code == 404


def test_package_admin_rules(client, admin_headers):
    castle = make_equipment(client, admin_headers, "Castle", units=3)
    body = {"name": "Mini", "age_category": "kids", "price": 5000, "items": [{"equipment_id": castle["id"], "quantity": 1}]}  # noqa: E501
    pkg = client.post(f"{API}/admin/packages", headers=admin_headers, json=body).json()
    assert client.get(f"{API}/packages/{pkg['id']}").status_code == 200
    assert client.get(f"{API}/packages", params={"age_category": "adults"}).json()["total"] == 0
    assert client.get(f"{API}/packages", params={"q": "mini"}).json()["total"] == 1
    assert client.get(f"{API}/admin/packages/{pkg['id']}", headers=admin_headers).json()["is_bookable"] is True
    client.patch(f"{API}/admin/packages/{pkg['id']}", headers=admin_headers, json={"is_active": False})
    assert client.get(f"{API}/packages/{pkg['id']}").status_code == 404
    assert client.get(f"{API}/admin/packages", headers=admin_headers, params={"active": "false"}).json()["total"] == 1
    assert client.delete(f"{API}/admin/packages/{pkg['id']}", headers=admin_headers).status_code == 204
    pkg2 = client.post(f"{API}/admin/packages", headers=admin_headers, json=body).json()
    client.post(
        f"{API}/bookings",
        json={
            "items": [{"package_id": pkg2["id"], "quantity": 1}],
            "start_date": future(10),
            "end_date": future(11),
            "customer": {"full_name": "Jane Doe", "phone": "0712345678"},
        },
    )
    assert client.delete(f"{API}/admin/packages/{pkg2['id']}", headers=admin_headers).json()["code"] == "in_use"
    assert client.delete(f"{API}/admin/packages/999", headers=admin_headers).status_code == 404


def test_equipment_with_history_cannot_be_deleted(client, admin_headers):
    eq = make_equipment(client, admin_headers)
    assert client.get(f"{API}/equipment/categories").json() == ["General"]
    book(client, eq["id"], 1)
    assert client.delete(f"{API}/admin/equipment/{eq['id']}", headers=admin_headers).json()["code"] == "in_use"
    spare = make_equipment(client, admin_headers, "Spare")
    assert client.delete(f"{API}/admin/equipment/{spare['id']}", headers=admin_headers).status_code == 204
    assert client.get(f"{API}/admin/equipment/{spare['id']}", headers=admin_headers).status_code == 404
    assert (
        client.get(f"{API}/equipment/{eq['id']}/availability", params={"start": "2030-02-01", "end": "2030-01-01"}).status_code  # noqa: E501
        == 422
    )


def test_public_settings_expose_only_safe_keys(client, admin_headers):
    client.patch(
        f"{API}/admin/settings",
        headers=admin_headers,
        json={"whatsapp_number": "+254 700 111 222", "owner_notification_email": "secret@owner.com", "hold_minutes": "90"},  # noqa: E501
    )
    public = client.get(f"{API}/settings").json()
    assert (
        public["whatsapp_link"] == "https://wa.me/254700111222"
        and "owner_notification_email" not in public
        and "hold_minutes" not in public
    )
    assert client.get(f"{API}/admin/settings", headers=admin_headers).json()["hold_minutes"] == "90"
    assert client.patch(f"{API}/admin/settings", headers=admin_headers, json={"tagline": "x" * 600}).status_code == 422


def test_whatsapp_link_accepts_local_and_international_numbers(client, admin_headers):
    def link(number):
        saved = client.patch(f"{API}/admin/settings", headers=admin_headers, json={"whatsapp_number": number})
        assert saved.status_code == 200
        return client.get(f"{API}/settings").json()["whatsapp_link"]

    expected = "https://wa.me/254712345678"
    assert link("0712 345 678") == expected  # local format
    assert link("0712-345-678") == expected
    assert link("712345678") == expected  # no leading 0
    assert link("+254 712 345 678") == expected  # already international
    assert link("+254 0712 345 678") == expected  # country code plus trunk 0
    assert link("00254 712 345 678") == expected  # international dialling prefix
    assert link("+44 20 7946 0958") == "https://wa.me/442079460958"  # other countries are left alone
    assert link("") == ""  # nothing configured: no button


def test_whatsapp_number_setting_rejects_unusable_values(client, admin_headers):
    def save(number):
        return client.patch(f"{API}/admin/settings", headers=admin_headers, json={"whatsapp_number": number})

    for number in ("not a number", "0712", "020 7946 0958", "+254"):
        r = save(number)
        assert r.status_code == 422 and r.json()["code"] == "invalid_setting"
    assert client.get(f"{API}/settings").json()["whatsapp_link"] == ""  # nothing invalid was stored


def test_equipment_whatsapp_link_prefills_the_item_name(client, admin_headers):
    client.patch(f"{API}/admin/settings", headers=admin_headers, json={"whatsapp_number": "0712 345 678"})
    eq = make_equipment(client, admin_headers, "Bouncing Castle")
    body = client.get(f"{API}/equipment/{eq['id']}/whatsapp-link").json()
    parsed = urlparse(body["whatsapp_link"])
    assert parsed.scheme == "https" and parsed.netloc == "wa.me" and parsed.path == "/254712345678"
    assert parse_qs(parsed.query)["text"] == ["Hi PartyPlay, I would like to ask about Bouncing Castle."]
    assert body["equipment_id"] == eq["id"] and body["name"] == "Bouncing Castle"

    client.patch(f"{API}/admin/settings", headers=admin_headers, json={"whatsapp_number": ""})
    assert client.get(f"{API}/equipment/{eq['id']}/whatsapp-link").json()["whatsapp_link"] == ""

    client.patch(f"{API}/admin/equipment/{eq['id']}", headers=admin_headers, json={"is_active": False})
    assert client.get(f"{API}/equipment/{eq['id']}/whatsapp-link").status_code == 404
    assert client.get(f"{API}/equipment/99999/whatsapp-link").status_code == 404


def test_cloudinary_upload_signature(client, admin_headers, monkeypatch):
    r = client.post(f"{API}/admin/uploads/sign", headers=admin_headers)
    assert r.status_code == 503 and r.json()["code"] == "uploads_disabled"
    for k, v in {"cloudinary_cloud_name": "demo", "cloudinary_api_key": "key1", "cloudinary_api_secret": "s3cret"}.items():  # noqa: E501
        monkeypatch.setattr(settings, k, v)
    sig = client.post(f"{API}/admin/uploads/sign", headers=admin_headers).json()
    expected = hashlib.sha1(f"folder=partyplay&timestamp={sig['timestamp']}s3cret".encode()).hexdigest()  # noqa: S324
    assert sig["signature"] == expected and "s3cret" not in json.dumps(sig) and sig["upload_url"].endswith("/demo/image/upload")  # noqa: E501


def test_emails_go_through_smtp_and_never_break_a_booking(client, admin_headers, monkeypatch):
    sent = []

    class FakeSMTP:
        def __init__(self, host, port, timeout=0):
            sent.append(("connect", host, port))  # noqa: E704

        def __enter__(self):
            return self  # noqa: E704

        def __exit__(self, *a):
            return False  # noqa: E704

        def starttls(self):
            sent.append(("tls",))  # noqa: E704

        def login(self, u, p):
            sent.append(("login", u))  # noqa: E704

        def send_message(self, msg):
            sent.append(("msg", msg["To"], msg["Subject"]))  # noqa: E704

    monkeypatch.setattr("app.services.notifications.smtplib.SMTP", FakeSMTP)
    for k, v in {"smtp_host": "smtp.test", "smtp_user": "u", "smtp_password": "p", "owner_email": "owner@partyplay.test"}.items():  # noqa: E501
        monkeypatch.setattr(settings, k, v)
    eq = make_equipment(client, admin_headers)
    ref = book(client, eq["id"], 1).json()["reference"]
    msgs = [m for m in sent if m[0] == "msg"]
    assert {m[1] for m in msgs} == {"owner@partyplay.test", "jane@example.com"} and any(ref in m[2] for m in msgs)
    sent.clear()
    client.post(f"{API}/admin/bookings/{booking_id(client, admin_headers, ref)}/approve", headers=admin_headers, json={})  # noqa: E501
    assert any("confirmed" in m[2] for m in sent if m[0] == "msg")
    monkeypatch.setattr("app.services.notifications.smtplib.SMTP", lambda *a, **k: (_ for _ in ()).throw(OSError("smtp down")))  # noqa: E501
    assert book(client, eq["id"], 1, phone="0700000002").status_code == 201  # a broken mail server never blocks a booking  # noqa: E501
    notifications.send_email(None, "x", "y")  # no address: silently skipped


def test_json_log_lines_carry_the_request_id():
    request_id_var.set("req-123456789")
    record = logging.LogRecord("t", logging.INFO, __file__, 1, "hello %s", ("world",), None)
    record.status = 200
    line = json.loads(JsonFormatter().format(record))
    assert (
        line["msg"] == "hello world"
        and line["request_id"] == "req-123456789"
        and line["status"] == 200
        and line["level"] == "INFO"
    )


def test_dashboard_is_available_to_every_admin(client, admin_headers):
    eq = make_equipment(client, admin_headers)
    book(client, eq["id"], 1, start=1, end=2)
    d = client.get(f"{API}/admin/dashboard", headers=admin_headers).json()
    assert d["pending_requests"] == 1 and d["upcoming_bookings"] == 0
