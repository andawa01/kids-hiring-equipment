"""Payments: manual records, voiding, and M-Pesa STK push with an idempotent callback (BOOK-11, DB-7)."""

import logging
from datetime import timedelta
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.errors import Conflict, DomainError, NotFound
from app.core.timeutil import as_utc, utcnow
from app.models.admin import Admin
from app.models.booking import Booking, BookingStatus, Payment, PaymentMethod, PaymentStatus
from app.schemas.booking import PaymentIn, PayOnDeliveryIn, RefundIn
from app.services import mpesa
from app.services.bookings import _lock_booking

log = logging.getLogger("partyplay.payments")
NO_PAYMENT = (BookingStatus.REJECTED, BookingStatus.EXPIRED)


def _check_payable(booking: Booking) -> None:
    if booking.status in NO_PAYMENT:
        raise DomainError("Payments cannot be recorded against a rejected or expired request.", 409, "bad_status")


def record_manual_payment(
    db: Session,
    booking_id: int,
    data: PaymentIn,
    admin: Admin,
    idempotency_key: str | None = None,
    provider: str = "manual",
) -> Booking:
    booking = _lock_booking(db, booking_id)
    _check_payable(booking)
    if idempotency_key:
        earlier = db.execute(select(Payment).where(Payment.idempotency_key == idempotency_key)).scalars().first()
        if earlier is not None:
            if earlier.booking_id != booking.id or earlier.amount != data.amount:
                key_msg = "This Idempotency-Key was already used for a different payment."
                raise DomainError(key_msg, 422, "idempotency_mismatch")
            return booking  # safe retry: nothing is recorded twice
    if data.amount > booking.balance:
        overpay_msg = f"That is more than the balance due ({booking.currency} {booking.balance:,.2f})."
        raise DomainError(overpay_msg, 422, "overpayment")
    ref = (data.reference or "").strip().upper() or None
    if ref and db.execute(select(Payment.id).where(Payment.method == data.method, Payment.reference == ref)).first():
        raise Conflict("This payment reference has already been recorded.", "duplicate_payment")
    try:
        with db.begin_nested():
            booking.payments.append(
                Payment(
                    amount=data.amount,
                    currency=booking.currency,
                    method=data.method,
                    status=PaymentStatus.CONFIRMED,
                    provider=provider,
                    reference=ref,
                    note=data.note,
                    recorded_by=admin.email,
                    idempotency_key=idempotency_key,
                    received_at=utcnow(),
                )
            )
            db.flush()
    except IntegrityError:
        raise Conflict("This payment reference has already been recorded.", "duplicate_payment") from None
    db.commit()
    return booking


def void_payment(db: Session, booking_id: int, payment_id: int, admin: Admin, reason: str | None) -> Booking:
    booking = _lock_booking(db, booking_id)
    payment = next((p for p in booking.payments if p.id == payment_id), None)
    if payment is None:
        raise NotFound("Payment not found.")
    if payment.refunded_amount > 0:
        raise DomainError(
            "This payment has refunds. Record another refund instead of voiding it.", 409, "has_refunds"
        )
    if payment.status != PaymentStatus.CONFIRMED:
        raise DomainError(f"A {payment.status.value} payment cannot be voided.", 409, "bad_status")
    payment.status = PaymentStatus.VOIDED
    note_suffix = f"Voided by {admin.email}: {reason or 'no reason given'}"
    payment.note = f"{payment.note} | {note_suffix}" if payment.note else note_suffix
    db.commit()
    return booking


def refund_payment(
    db: Session, booking_id: int, payment_id: int, data: RefundIn, admin: Admin
) -> tuple[Booking, Decimal]:
    """Refund all or part of a confirmed payment. The balance opens back up by the refunded amount."""
    booking = _lock_booking(db, booking_id)
    payment = next((p for p in booking.payments if p.id == payment_id), None)
    if payment is None:
        raise NotFound("Payment not found.")
    if payment.status != PaymentStatus.CONFIRMED:
        raise DomainError(f"A {payment.status.value} payment cannot be refunded.", 409, "bad_status")
    refundable = payment.refundable_amount
    if refundable <= 0:
        raise DomainError("This payment is already fully refunded.", 409, "already_refunded")
    amount = refundable if data.amount is None else data.amount
    if amount > refundable:
        raise DomainError(
            f"That is more than the refundable amount ({payment.currency} {refundable:,.2f}).",
            422,
            "over_refund",
        )
    payment.refunded_amount += amount
    payment.refunded_at = utcnow()
    note = f"Refunded {payment.currency} {amount:,.2f} by {admin.email}: {data.reason or 'no reason given'}"
    payment.note = f"{payment.note} | {note}" if payment.note else note
    db.commit()
    return booking, amount


def record_pay_on_delivery(
    db: Session,
    booking_id: int,
    data: PayOnDeliveryIn,
    admin: Admin,
    idempotency_key: str | None = None,
) -> Booking:
    """Simulate collecting a pay-on-delivery payment when the items are handed over.

    Nothing is recorded at booking time, so the booking stays unpaid until the owner/delivery
    person confirms the cash (or other offline method) was received.
    """
    booking = _lock_booking(db, booking_id)
    _check_payable(booking)
    if idempotency_key:
        earlier = db.execute(select(Payment).where(Payment.idempotency_key == idempotency_key)).scalars().first()
        if earlier is not None:
            if earlier.booking_id != booking.id or earlier.provider != "pay_on_delivery" or (
                data.amount is not None and earlier.amount != data.amount
            ):
                raise DomainError(
                    "This Idempotency-Key was already used for a different payment.", 422, "idempotency_mismatch"
                )
            return booking  # safe retry: nothing is recorded twice
    due = booking.balance
    if due <= 0:
        raise DomainError("This booking is already fully paid.", 409, "already_paid")
    amount = due if data.amount is None else data.amount
    if amount > due:
        raise DomainError(
            f"That is more than the balance due ({booking.currency} {due:,.2f}).", 422, "overpayment"
        )
    payment = PaymentIn(
        amount=amount,
        method=data.method,
        reference=data.reference,
        note=data.note or "Collected on delivery/pickup.",
    )
    return record_manual_payment(db, booking_id, payment, admin, idempotency_key, provider="pay_on_delivery")


# ------------------------------------------------------------------------------------------ M-Pesa
def initiate_mpesa(db: Session, booking: Booking, amount: Decimal | None, phone: str | None, who: str) -> Payment:
    if not settings.mpesa_enabled:
        raise DomainError("M-Pesa payments are not switched on yet.", 503, "mpesa_disabled")
    if booking.status not in (BookingStatus.PENDING, BookingStatus.APPROVED, BookingStatus.COMPLETED):
        raise DomainError("This booking can no longer be paid for online.", 409, "bad_status")
    due = booking.balance
    if due <= 0:
        raise DomainError("This booking is already fully paid.", 409, "already_paid")
    amount = due if amount is None else Decimal(amount)
    if amount <= 0 or amount > due:
        raise DomainError(f"Amount must be between 1 and {due:,.2f}.", 422, "invalid_amount")
    recent = [
        p
        for p in booking.payments
        if p.status == PaymentStatus.PENDING and (as_utc(p.created_at) or utcnow()) > utcnow() - timedelta(minutes=2)
    ]
    if recent:
        raise Conflict(
            "A payment prompt was just sent. Please finish it on your phone, or wait 2 minutes.", "payment_in_progress"
        )
    msisdn = mpesa.to_msisdn(phone or booking.customer.phone)
    payment = Payment(
        booking_id=booking.id,
        amount=amount,
        currency=booking.currency,
        method=PaymentMethod.MPESA,
        status=PaymentStatus.PENDING,
        provider="mpesa_stk",
        phone=msisdn,
        recorded_by=who,
    )
    db.add(payment)
    db.commit()
    try:
        resp = mpesa.get_client().stk_push(amount=mpesa.whole_shillings(amount), msisdn=msisdn, reference=booking.reference)  # noqa: E501
    except DomainError as exc:
        payment.status, payment.failure_reason = PaymentStatus.FAILED, exc.message[:250]
        db.commit()
        raise
    payment.checkout_request_id = resp.get("CheckoutRequestID")
    payment.merchant_request_id = resp.get("MerchantRequestID")
    db.commit()
    return payment


def handle_mpesa_callback(db: Session, payload: dict) -> str:
    """Safaricom calls this when the customer approves/declines. Safe to receive twice."""
    cb = (payload.get("Body") or {}).get("stkCallback") or {}
    checkout, code = cb.get("CheckoutRequestID"), cb.get("ResultCode")
    if not checkout or code is None:
        return "ignored_malformed"
    payment = db.execute(select(Payment).where(Payment.checkout_request_id == checkout).with_for_update()).scalars().first()  # noqa: E501
    if payment is None:
        log.warning("M-Pesa callback for unknown CheckoutRequestID %s", checkout)
        return "ignored_unknown"
    if payment.status == PaymentStatus.CONFIRMED:
        return "duplicate"  # callback delivered twice
    items = {i.get("Name"): i.get("Value") for i in (cb.get("CallbackMetadata") or {}).get("Item", [])}
    payment.raw_callback = payload
    if int(code) == 0:
        receipt = str(items.get("MpesaReceiptNumber") or "").upper() or None
        if (
            receipt
            and db.execute(
                select(Payment.id).where(
                    Payment.method == PaymentMethod.MPESA, Payment.reference == receipt, Payment.id != payment.id
                )
            ).first()
        ):
            payment.status, payment.failure_reason = PaymentStatus.FAILED, "duplicate M-Pesa receipt"
            db.commit()
            return "duplicate_receipt"
        if payment.status == PaymentStatus.VOIDED:
            log.error("Money received for VOIDED payment %s (receipt %s)", payment.id, receipt)
            db.commit()
            return "ignored_voided"
        paid = items.get("Amount")
        payment.amount = Decimal(str(paid)) if paid else payment.amount
        payment.reference, payment.status, payment.received_at, payment.failure_reason = (
            receipt,
            PaymentStatus.CONFIRMED,
            utcnow(),
            None,
        )
        if items.get("PhoneNumber"):
            payment.phone = str(items["PhoneNumber"])
        db.commit()
        return "confirmed"
    if payment.status == PaymentStatus.PENDING:
        payment.status = PaymentStatus.FAILED
        payment.failure_reason = (cb.get("ResultDesc") or f"M-Pesa result code {code}")[:250]
    db.commit()
    return "failed"


def expire_stale_stk(db: Session, minutes: int = 10) -> int:
    """STK prompts nobody answered. (A late SUCCESS callback still confirms the payment - see handle_mpesa_callback.)"""
    stale = (
        db.execute(
            select(Payment).where(
                Payment.status == PaymentStatus.PENDING,
                Payment.provider == "mpesa_stk",
                Payment.created_at < utcnow() - timedelta(minutes=minutes),
            )
        )
        .scalars()
        .all()
    )
    for p in stale:
        p.status, p.failure_reason = PaymentStatus.FAILED, "No response from the customer's phone."
    db.commit()
    return len(stale)
