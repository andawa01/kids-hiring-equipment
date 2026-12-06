"""BOOK-11 / DB-7: manual payments, idempotency, voiding, and M-Pesa STK push with callbacks."""

import base64
import json
from datetime import timedelta
from decimal import Decimal

import httpx
import pytest

from app.core.config import settings
from app.core.database import SessionLocal
from app.core.errors import DomainError
from app.core.timeutil import utcnow
from app.models import Payment, PaymentStatus
from app.services import mpesa, payments
from tests.conftest import API, approve, book, booking_id, make_equipment

SECRET = "cb-secret-123"


@pytest.fixture
def paid_setup(client, admin_headers):
    """A booking of KES 2,000 (1 unit x 1000 x 2 days), approved."""
    eq = make_equipment(client, admin_headers, price=1000, units=3)
    ref = book(client, eq["id"], 1, start=10, end=11).json()["reference"]
    bid = booking_id(client, admin_headers, ref)
    approve(client, admin_headers, bid)
    return {"ref": ref, "bid": bid, "h": admin_headers, "phone": "0712345678"}


def pay(client, s, **body):
    body.setdefault("method", "mpesa")
    return client.post(f"{API}/admin/bookings/{s['bid']}/payments", headers=s["h"], json=body)


# ------------------------------------------------------------------ manual payments
def test_payment_status_moves_from_unpaid_to_partial_to_paid(client, paid_setup):
    s = paid_setup
    detail = lambda: client.get(f"{API}/admin/bookings/{s['bid']}", headers=s["h"]).json()  # noqa: E731
    assert detail()["payment_status"] == "unpaid" and detail()["balance"] == 2000
    r = pay(client, s, amount=500, reference="abc123")
    assert r.status_code == 201 and r.json()["payment_status"] == "partial" and r.json()["balance"] == 1500
    assert r.json()["payments"][0]["reference"] == "ABC123" and r.json()["payments"][0]["status"] == "confirmed"
    r = pay(client, s, amount=1500, reference="XYZ999")
    assert r.json()["payment_status"] == "paid" and r.json()["balance"] == 0
    assert len(client.get(f"{API}/admin/bookings/{s['bid']}/payments", headers=s["h"]).json()) == 2


def test_the_same_reference_cannot_be_recorded_twice(client, paid_setup):
    s = paid_setup
    assert pay(client, s, amount=500, reference="ABC123").status_code == 201
    dup = pay(client, s, amount=100, reference="abc123")
    assert dup.status_code == 409 and dup.json()["code"] == "duplicate_payment"
    assert (
        pay(client, s, amount=100, reference="ABC123", method="cash").status_code == 201
    )  # different method is a different thing


def test_overpayment_is_refused(client, paid_setup):
    r = pay(client, paid_setup, amount=2000.01)
    assert r.status_code == 422 and r.json()["code"] == "overpayment"


def test_voiding_a_mistake_restores_the_balance(client, paid_setup):
    s = paid_setup
    p = pay(client, s, amount=800, reference="OOPS1").json()["payments"][0]
    r = client.post(
        f"{API}/admin/bookings/{s['bid']}/payments/{p['id']}/void", headers=s["h"], json={"reason": "typed wrong amount"}  # noqa: E501
    )
    assert r.status_code == 200 and r.json()["balance"] == 2000 and r.json()["payments"][0]["status"] == "voided"
    assert "typed wrong amount" in r.json()["payments"][0]["note"]
    again = client.post(f"{API}/admin/bookings/{s['bid']}/payments/{p['id']}/void", headers=s["h"], json={})
    assert again.status_code == 409
    assert client.post(f"{API}/admin/bookings/{s['bid']}/payments/999/void", headers=s["h"], json={}).status_code == 404


def test_payment_retries_with_an_idempotency_key_record_once(client, paid_setup):
    s = paid_setup
    h = {**s["h"], "Idempotency-Key": "pay-key-00001"}
    body = {"amount": 700, "method": "cash"}
    first = client.post(f"{API}/admin/bookings/{s['bid']}/payments", headers=h, json=body)
    again = client.post(f"{API}/admin/bookings/{s['bid']}/payments", headers=h, json=body)
    assert first.status_code == again.status_code == 201 and len(again.json()["payments"]) == 1
    other = client.post(f"{API}/admin/bookings/{s['bid']}/payments", headers=h, json={"amount": 100, "method": "cash"})
    assert other.status_code == 422 and other.json()["code"] == "idempotency_mismatch"


# ------------------------------------------------------------------ pay-on-delivery (simulated)
def collect(client, s, **body):
    return client.post(f"{API}/admin/bookings/{s['bid']}/payments/pay-on-delivery", headers=s["h"], json=body)


def test_pay_on_delivery_settles_the_balance_when_items_are_handed_over(client, paid_setup):
    s = paid_setup
    r = collect(client, s)
    assert r.status_code == 201
    body = r.json()
    assert body["payment_status"] == "paid" and body["balance"] == 0
    p = body["payments"][0]
    assert p["provider"] == "pay_on_delivery" and p["method"] == "cash"
    assert p["status"] == "confirmed" and p["received_at"] and p["recorded_by"]


def test_pay_on_delivery_supports_partial_payment_and_never_overpays(client, paid_setup):
    s = paid_setup
    r = collect(client, s, amount=500, method="mpesa", reference="POD-1")
    assert r.status_code == 201 and r.json()["payment_status"] == "partial" and r.json()["balance"] == 1500
    over = collect(client, s, amount=2000)
    assert over.status_code == 422 and over.json()["code"] == "overpayment"
    assert collect(client, s, amount=1500).json()["payment_status"] == "paid"
    already = collect(client, s)
    assert already.status_code == 409 and already.json()["code"] == "already_paid"


def test_pay_on_delivery_retries_with_an_idempotency_key_record_once(client, paid_setup):
    s = paid_setup
    headers = {**s["h"], "Idempotency-Key": "pod-key-00001"}
    first = client.post(f"{API}/admin/bookings/{s['bid']}/payments/pay-on-delivery", headers=headers, json={})
    again = client.post(f"{API}/admin/bookings/{s['bid']}/payments/pay-on-delivery", headers=headers, json={})
    assert first.status_code == again.status_code == 201 and len(again.json()["payments"]) == 1
    other = client.post(
        f"{API}/admin/bookings/{s['bid']}/payments/pay-on-delivery",
        headers=headers,
        json={"amount": 100},
    )
    assert other.status_code == 422 and other.json()["code"] == "idempotency_mismatch"


def test_voided_payments_are_not_counted_as_revenue(client, paid_setup):
    s = paid_setup
    p = collect(client, s, amount=500).json()["payments"][0]
    assert client.get(f"{API}/admin/dashboard", headers=s["h"]).json()["revenue_this_month"] == 500
    client.post(f"{API}/admin/bookings/{s['bid']}/payments/{p['id']}/void", headers=s["h"], json={"reason": "refund"})
    assert client.get(f"{API}/admin/dashboard", headers=s["h"]).json()["revenue_this_month"] == 0


def test_voiding_a_payment_keeps_its_original_note(client, paid_setup):
    s = paid_setup
    p = collect(client, s, amount=500, note="cash from Jane").json()["payments"][0]
    r = client.post(
        f"{API}/admin/bookings/{s['bid']}/payments/{p['id']}/void", headers=s["h"], json={"reason": "refunded"}
    )
    note = r.json()["payments"][0]["note"]
    assert "cash from Jane" in note and "Voided by" in note and "refunded" in note


def test_payment_provider_defaults_to_pay_on_delivery_and_is_editable(client, admin_headers):
    assert client.get(f"{API}/settings").json()["payment_provider"] == "pay_on_delivery"
    saved = client.patch(f"{API}/admin/settings", headers=admin_headers, json={"payment_provider": "mpesa"})
    assert saved.status_code == 200 and saved.json()["payment_provider"] == "mpesa"
    assert client.patch(
        f"{API}/admin/settings", headers=admin_headers, json={"payment_provider": "bitcoin"}
    ).json()["code"] == "invalid_setting"


def refund(client, s, payment_id, **body):
    return client.post(
        f"{API}/admin/bookings/{s['bid']}/payments/{payment_id}/refund", headers=s["h"], json=body
    )


def test_refunds_can_be_partial_then_full_and_reopen_the_balance(client, paid_setup):
    s = paid_setup
    p = collect(client, s).json()["payments"][0]
    r = refund(client, s, p["id"], amount=500, reason="damaged slide")
    assert r.status_code == 200
    body = r.json()
    assert body["payment_status"] == "partial" and body["balance"] == 500
    assert body["refunded_amount"] == 500 and body["refundable_amount"] == 1500
    paid_row = body["payments"][0]
    assert paid_row["refunded_amount"] == 500 and paid_row["refundable_amount"] == 1500
    assert paid_row["refunded_at"] and "damaged slide" in paid_row["note"]

    body = refund(client, s, p["id"]).json()  # refund whatever is left
    assert body["payment_status"] == "unpaid" and body["balance"] == 2000
    assert body["refunded_amount"] == 2000 and body["refundable_amount"] == 0
    assert body["payments"][0]["refundable_amount"] == 0

    again = refund(client, s, p["id"])
    assert again.status_code == 409 and again.json()["code"] == "already_refunded"


def test_a_refund_cannot_exceed_what_was_paid(client, paid_setup):
    s = paid_setup
    p = collect(client, s, amount=500).json()["payments"][0]
    too_much = refund(client, s, p["id"], amount=500.01)
    assert too_much.status_code == 422 and too_much.json()["code"] == "over_refund"
    assert refund(client, s, p["id"], amount=200).status_code == 200
    assert refund(client, s, p["id"], amount=301).status_code == 422


def test_refunded_money_leaves_revenue_and_cannot_be_voided(client, paid_setup):
    s = paid_setup
    p = collect(client, s).json()["payments"][0]
    assert client.get(f"{API}/admin/dashboard", headers=s["h"]).json()["revenue_this_month"] == 2000
    refund(client, s, p["id"], amount=600)
    assert client.get(f"{API}/admin/dashboard", headers=s["h"]).json()["revenue_this_month"] == 1400
    blocked = client.post(f"{API}/admin/bookings/{s['bid']}/payments/{p['id']}/void", headers=s["h"], json={})
    assert blocked.status_code == 409 and blocked.json()["code"] == "has_refunds"
    assert refund(client, s, p["id"], amount=9999).status_code == 422


def test_no_payments_on_rejected_requests(client, admin_headers):
    eq = make_equipment(client, admin_headers)
    bid = booking_id(client, admin_headers, book(client, eq["id"], 1).json()["reference"])
    client.post(f"{API}/admin/bookings/{bid}/reject", headers=admin_headers, json={})
    r = client.post(f"{API}/admin/bookings/{bid}/payments", headers=admin_headers, json={"amount": 10, "method": "cash"})  # noqa: E501
    assert r.status_code == 409 and r.json()["code"] == "bad_status"


# ------------------------------------------------------------------ M-Pesa
class FakeMpesa:
    def __init__(self):
        self.calls, self.fail = [], None

    def stk_push(self, *, amount, msisdn, reference, description="PartyPlay"):
        self.calls.append({"amount": amount, "msisdn": msisdn, "reference": reference})
        if self.fail:
            raise self.fail
        n = len(self.calls)
        return {"MerchantRequestID": f"mr-{n}", "CheckoutRequestID": f"ws_CO_{n}", "ResponseCode": "0"}


@pytest.fixture
def mpesa_on(monkeypatch):
    for k, v in dict(
        mpesa_consumer_key="ck",
        mpesa_consumer_secret="cs",
        mpesa_shortcode="174379",
        mpesa_passkey="pk",
        mpesa_callback_base_url="https://api.example.com",
        mpesa_callback_secret=SECRET,
    ).items():
        monkeypatch.setattr(settings, k, v)
    fake = FakeMpesa()
    monkeypatch.setattr(mpesa, "get_client", lambda: fake)
    return fake


def callback(client, checkout, code=0, amount=500, receipt="NLJ7RT61SV", secret=SECRET, desc="ok"):
    stk = {"MerchantRequestID": "mr", "CheckoutRequestID": checkout, "ResultCode": code, "ResultDesc": desc}
    if code == 0:
        stk["CallbackMetadata"] = {
            "Item": [
                {"Name": "Amount", "Value": amount},
                {"Name": "MpesaReceiptNumber", "Value": receipt},
                {"Name": "TransactionDate", "Value": 20261130101500},
                {"Name": "PhoneNumber", "Value": 254712345678},
            ]
        }
    return client.post(f"{API}/payments/mpesa/callback/{secret}", json={"Body": {"stkCallback": stk}})


def test_mpesa_is_off_until_configured(client, paid_setup):
    s = paid_setup
    r = client.post(f"{API}/admin/bookings/{s['bid']}/payments/mpesa", headers=s["h"], json={})
    assert r.status_code == 503 and r.json()["code"] == "mpesa_disabled"
    assert client.get(f"{API}/payments/mpesa/status").json() == {"enabled": False}


def test_stk_push_then_successful_callback_confirms_the_payment(client, paid_setup, mpesa_on):
    s = paid_setup
    r = client.post(f"{API}/admin/bookings/{s['bid']}/payments/mpesa", headers=s["h"], json={"amount": 500})
    assert r.status_code == 202 and r.json()["status"] == "pending"
    assert mpesa_on.calls == [{"amount": 500, "msisdn": "254712345678", "reference": s["ref"]}]
    detail = client.get(f"{API}/admin/bookings/{s['bid']}", headers=s["h"]).json()
    assert detail["amount_paid"] == 0 and detail["payments"][0]["status"] == "pending"  # not counted until Safaricom confirms  # noqa: E501
    assert callback(client, "ws_CO_1").json() == {"ResultCode": 0, "ResultDesc": "Accepted"}
    detail = client.get(f"{API}/admin/bookings/{s['bid']}", headers=s["h"]).json()
    p = detail["payments"][0]
    assert p["status"] == "confirmed" and p["reference"] == "NLJ7RT61SV" and p["received_at"] and detail["balance"] == 1500  # noqa: E501
    assert callback(client, "ws_CO_1").status_code == 200  # Safaricom retries: harmless
    detail = client.get(f"{API}/admin/bookings/{s['bid']}", headers=s["h"]).json()
    assert len(detail["payments"]) == 1 and detail["amount_paid"] == 500


def test_declined_prompt_marks_the_payment_failed_and_a_late_success_still_counts(client, paid_setup, mpesa_on):
    s = paid_setup
    client.post(f"{API}/admin/bookings/{s['bid']}/payments/mpesa", headers=s["h"], json={})
    callback(client, "ws_CO_1", code=1032, desc="Request cancelled by user")
    p = client.get(f"{API}/admin/bookings/{s['bid']}", headers=s["h"]).json()["payments"][0]
    assert p["status"] == "failed" and "cancelled" in p["failure_reason"]
    callback(client, "ws_CO_1", code=0, amount=2000, receipt="LATE123456")  # money DID arrive after all
    detail = client.get(f"{API}/admin/bookings/{s['bid']}", headers=s["h"]).json()
    assert detail["payments"][0]["status"] == "confirmed" and detail["payment_status"] == "paid"


def test_callback_security_and_junk_input(client, paid_setup, mpesa_on):
    assert callback(client, "ws_CO_1", secret="wrong-secret").status_code == 404  # strangers get nothing
    assert callback(client, "ws_CO_does_not_exist").json()["ResultCode"] == 0  # unknown id: accepted, ignored
    junk = client.post(
        f"{API}/payments/mpesa/callback/{SECRET}", content=b"not json", headers={"content-type": "application/json"}
    )
    assert junk.status_code == 200
    assert client.post(f"{API}/payments/mpesa/callback/{SECRET}", json={"Body": {}}).status_code == 200


def test_stk_rules(client, paid_setup, mpesa_on):
    s = paid_setup
    url = f"{API}/admin/bookings/{s['bid']}/payments/mpesa"
    assert client.post(url, headers=s["h"], json={"amount": 9999}).json()["code"] == "invalid_amount"
    assert client.post(url, headers=s["h"], json={"phone": "+447911123456"}).json()["code"] == "invalid_mpesa_phone"
    assert client.post(url, headers=s["h"], json={"amount": 100}).status_code == 202
    again = client.post(url, headers=s["h"], json={"amount": 100})
    assert again.status_code == 409 and again.json()["code"] == "payment_in_progress"  # no double prompts
    mpesa_on.calls.clear()


def test_safaricom_errors_are_reported_and_recorded(client, paid_setup, mpesa_on):
    s = paid_setup
    mpesa_on.fail = mpesa.MpesaError("Invalid PhoneNumber")
    r = client.post(f"{API}/admin/bookings/{s['bid']}/payments/mpesa", headers=s["h"], json={})
    assert r.status_code == 502 and r.json()["code"] == "mpesa_error"
    p = client.get(f"{API}/admin/bookings/{s['bid']}", headers=s["h"]).json()["payments"][0]
    assert p["status"] == "failed" and "Invalid PhoneNumber" in p["failure_reason"]


def test_customer_can_pay_with_reference_and_phone(client, paid_setup, mpesa_on):
    s = paid_setup
    r = client.post(f"{API}/bookings/pay/mpesa", json={"reference": s["ref"], "phone": s["phone"]})
    assert r.status_code == 202 and "PIN" in r.json()["message"]
    assert mpesa_on.calls[0]["amount"] == 2000  # whole balance by default
    assert client.post(f"{API}/bookings/pay/mpesa", json={"reference": s["ref"], "phone": "0799999999"}).status_code == 404  # noqa: E501


def test_unanswered_prompts_expire(client, paid_setup, mpesa_on):
    s = paid_setup
    client.post(f"{API}/admin/bookings/{s['bid']}/payments/mpesa", headers=s["h"], json={})
    with SessionLocal() as db:
        p = db.query(Payment).one()
        p.created_at = utcnow() - timedelta(minutes=30)
        db.commit()
        assert payments.expire_stale_stk(db) == 1
        assert db.query(Payment).one().status == PaymentStatus.FAILED


def test_amounts_are_whole_shillings():
    assert mpesa.whole_shillings(Decimal("1500.50")) == 1501 and mpesa.whole_shillings(Decimal("0.20")) == 1
    assert mpesa.to_msisdn("+254712345678") == "254712345678"
    with pytest.raises(DomainError):
        mpesa.to_msisdn("0712345678")


def test_daraja_request_matches_the_documented_format(monkeypatch):
    """Runs the REAL client against a fake Safaricom to check what we would send."""
    for k, v in dict(
        mpesa_consumer_key="ck",
        mpesa_consumer_secret="cs",
        mpesa_shortcode="174379",
        mpesa_passkey="the-passkey",
        mpesa_callback_base_url="https://api.example.com/",
        mpesa_callback_secret=SECRET,
        mpesa_env="sandbox",
    ).items():
        monkeypatch.setattr(settings, k, v)
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/oauth/v1/generate":
            seen["oauth_auth"], seen["grant"] = request.headers["authorization"], request.url.params["grant_type"]
            return httpx.Response(200, json={"access_token": "tok123", "expires_in": "3599"})
        seen["stk_url"], seen["auth"], seen["body"] = (
            str(request.url),
            request.headers["authorization"],
            json.loads(request.content),
        )
        return httpx.Response(200, json={"MerchantRequestID": "m", "CheckoutRequestID": "c", "ResponseCode": "0"})

    client = mpesa.MpesaClient(httpx.Client(transport=httpx.MockTransport(handler)))
    out = client.stk_push(amount=1501, msisdn="254712345678", reference="PP-ABCDEFGH")
    assert out["CheckoutRequestID"] == "c" and seen["grant"] == "client_credentials"
    assert seen["oauth_auth"] == "Basic " + base64.b64encode(b"ck:cs").decode() and seen["auth"] == "Bearer tok123"
    assert seen["stk_url"] == "https://sandbox.safaricom.co.ke/mpesa/stkpush/v1/processrequest"
    b = seen["body"]
    assert b["BusinessShortCode"] == b["PartyB"] == "174379" and b["PartyA"] == b["PhoneNumber"] == "254712345678"
    assert b["Amount"] == 1501 and b["TransactionType"] == "CustomerPayBillOnline" and b["AccountReference"] == "PP-ABCDEFGH"  # noqa: E501
    assert base64.b64decode(b["Password"]).decode() == "174379the-passkey" + b["Timestamp"] and len(b["Timestamp"]) == 14  # noqa: E501
    assert b["CallBackURL"] == f"https://api.example.com/api/v1/payments/mpesa/callback/{SECRET}"
    # Safaricom refusing the request becomes a clean error
    bad = mpesa.MpesaClient(
        httpx.Client(
            transport=httpx.MockTransport(
                lambda r: (
                    httpx.Response(200, json={"access_token": "t", "expires_in": "3599"})
                    if "oauth" in r.url.path
                    else httpx.Response(400, json={"errorMessage": "Bad Request - Invalid Amount"})
                )
            )
        )
    )
    with pytest.raises(mpesa.MpesaError, match="Invalid Amount"):
        bad.stk_push(amount=0, msisdn="254712345678", reference="x")
