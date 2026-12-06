import hashlib
from datetime import date, timedelta
from typing import Literal

from fastapi import APIRouter, BackgroundTasks, Depends, Query, Request, Response
from sqlalchemy import select

from app.api.deps import AdminDep, DbDep, IdemKey
from app.api.pagination import PageDep, PageParams, paginate
from app.core import ratelimit
from app.core.config import settings as env
from app.core.errors import DomainError, NotFound
from app.core.net import client_ip
from app.core.security import get_current_admin
from app.core.timeutil import today_local
from app.models.booking import Booking, BookingStatus
from app.schemas.booking import (
    AdminMpesaIn,
    BookingAdminOut,
    BookingCreate,
    BookingListItem,
    BookingPublicOut,
    CalendarEvent,
    CancelIn,
    DecisionIn,
    LookupIn,
    MpesaPayIn,
    PaymentIn,
    PaymentOut,
    PaymentStartedOut,
    PayOnDeliveryIn,
    QuoteOut,
    QuoteRequest,
    RefundIn,
    RescheduleIn,
    VoidIn,
)
from app.schemas.common import Page
from app.schemas.misc import DashboardOut
from app.services import audit, notifications, payments, reports, site_settings
from app.services import bookings as svc
from app.services.maintenance import find_overbookings
from app.services.pricing import build_quote

router = APIRouter(prefix="/bookings", tags=["bookings"])
admin_router = APIRouter(prefix="/admin", tags=["admin: bookings"], dependencies=[Depends(get_current_admin)])


def _owner_email(db) -> str:
    return (site_settings.get(db, "owner_notification_email")
            or env.owner_email or site_settings.get(db, "business_email"))


def _phone_bucket(prefix: str, raw_phone: str) -> str | None:
    """A stable bucket for one phone number without storing the number itself in rate_events."""
    try:
        phone = svc.normalize_phone(raw_phone)
    except DomainError:
        return None  # invalid numbers are rejected later; the IP limit still applies
    return f"{prefix}:{hashlib.sha256(phone.encode()).hexdigest()[:16]}"


def _guest(request: Request, phone: str, fn):
    """Guest actions are 'logged in' by reference + phone, so wrong guesses are limited per IP and per phone (SEC-12)."""  # noqa: E501
    limit = env.rate_limit_lookup_failures
    buckets = [f"lookup-fail:{client_ip(request)}"]
    phone_bucket = _phone_bucket("lookup-fail-phone", phone)
    if phone_bucket:
        buckets.append(phone_bucket)
    if limit:
        for bucket in buckets:
            ratelimit.block_if_over(bucket, limit, 900)
    try:
        return fn()
    except NotFound:
        if limit:
            for bucket in buckets:
                ratelimit.record(bucket)
        raise


# ------------------------------------------------------------------ public
@router.post("/quote", response_model=QuoteOut, summary="Price preview with offers and tax applied. Reserves nothing.")
def quote(data: QuoteRequest, db: DbDep):
    q = build_quote(db, data.items, data.start_date, data.end_date, promo_code=data.promo_code)
    return {
        "rental_days": q.rental_days,
        "currency": q.currency,
        "lines": [{**line.__dict__, "line_total": line.line_total} for line in q.lines],
        "subtotal": q.subtotal,
        "line_discounts": q.line_discounts,
        "booking_discount": q.booking_discount,
        "booking_offer_title": q.booking_offer_title,
        "promo_code": q.promo_code,
        "discount_total": q.discount_total,
        "tax_percent": float(q.tax_percent),
        "tax": q.tax,
        "total": q.total,
    }


@router.post(
    "",
    response_model=BookingPublicOut,
    status_code=201,
    summary="Submit a booking request (stock is held until the owner decides)",
)
def create_booking(
    data: BookingCreate,
    request: Request,
    response: Response,
    background: BackgroundTasks,
    db: DbDep,
    idempotency_key: IdemKey = None,
):
    """Send an `Idempotency-Key` header: if your request is retried,
    the SAME booking comes back (200) instead of a duplicate."""
    if env.rate_limit_bookings_per_hour:
        ratelimit.enforce(f"book:{client_ip(request)}", env.rate_limit_bookings_per_hour, 3600)
    phone_bucket = _phone_bucket("book-phone", data.customer.phone)
    if env.rate_limit_bookings_per_phone_per_hour and phone_bucket:
        ratelimit.enforce(phone_bucket, env.rate_limit_bookings_per_phone_per_hour, 3600)
    booking, replayed = svc.create_booking(db, data, idempotency_key)
    if replayed:
        response.status_code = 200
        response.headers["Idempotent-Replay"] = "true"
        return booking
    snap = notifications.snapshot(booking)
    background.add_task(notifications.notify_owner_new_request, snap, _owner_email(db))
    background.add_task(notifications.notify_customer_received, snap)
    return booking


@router.post(
    "/lookup", response_model=BookingPublicOut,
    summary="Look up your booking (reference + phone in body)"
)
def lookup(data: LookupIn, request: Request, db: DbDep):
    return _guest(request, data.phone, lambda: svc.lookup_public(db, data.reference, data.phone))


@router.post("/cancel", response_model=BookingPublicOut, summary="Customer cancels their own booking")
def cancel(data: CancelIn, request: Request, background: BackgroundTasks, db: DbDep):
    booking = _guest(request, data.phone, lambda: svc.customer_cancel(db, data.reference, data.phone, data.reason))
    snap = notifications.snapshot(booking)
    background.add_task(notifications.notify_owner_customer_change, snap, "cancelled", _owner_email(db))
    background.add_task(notifications.notify_customer_decision, snap)
    return booking


@router.post(
    "/reschedule", response_model=BookingPublicOut,
    summary="Customer moves booking to other dates of same length"
)
def reschedule(data: RescheduleIn, request: Request, background: BackgroundTasks, db: DbDep):
    booking = _guest(
        request,
        data.phone,
        lambda: svc.customer_reschedule(db, data.reference, data.phone, data.start_date, data.end_date),
    )
    background.add_task(
        notifications.notify_owner_customer_change,
        notifications.snapshot(booking), "moved", _owner_email(db)
    )
    return booking


@router.post(
    "/pay/mpesa",
    response_model=PaymentStartedOut,
    status_code=202,
    summary="Send an M-Pesa payment prompt to the customer's phone",
)
def pay_mpesa(data: MpesaPayIn, request: Request, db: DbDep):
    ratelimit.enforce(f"pay:{client_ip(request)}", 10, 3600)
    booking = _guest(request, data.phone, lambda: svc.lookup_public(db, data.reference, data.phone))
    payment = payments.initiate_mpesa(db, booking, data.amount, data.mpesa_phone, who="customer")
    return PaymentStartedOut(
        payment_id=payment.id, status=payment.status,
        message="Check your phone and enter your M-Pesa PIN to finish paying."
    )


# ------------------------------------------------------------------ admin
@admin_router.get("/dashboard", response_model=DashboardOut)
def dashboard(db: DbDep):
    return reports.dashboard(db)


Sort = Literal["created_desc", "created_asc", "start_asc", "start_desc"]


@admin_router.get("/bookings", response_model=Page[BookingListItem], summary="Search and filter bookings")
def list_bookings(
    db: DbDep,
    page: PageParams = PageDep,
    status: BookingStatus | None = None,
    start: date | None = None,
    end: date | None = None,
    q: str | None = Query(None, max_length=100),
    sort: Sort = "created_desc",
):
    return paginate(db, svc.bookings_query(status, start, end, q, sort), page)


@admin_router.get(
    "/bookings/calendar",
    response_model=list[CalendarEvent],
    summary="Approved and pending bookings in a date range, for the calendar view",
)
def calendar(db: DbDep, start: date | None = None, end: date | None = None):
    start = start or today_local().replace(day=1)
    end = end or start + timedelta(days=42)
    if (end - start).days > 400:
        raise DomainError("Choose a range of up to 400 days.", 422, "bad_range")
    stmt = (
        select(Booking)
        .where(
            Booking.status.in_([BookingStatus.APPROVED, BookingStatus.PENDING]),
            Booking.start_date <= end,
            Booking.end_date >= start,
        )
        .order_by(Booking.start_date)
    )
    return [
        {
            "id": b.id,
            "reference": b.reference,
            "status": b.status,
            "start_date": b.start_date,
            "end_date": b.end_date,
            "customer_name": b.contact_name or b.customer.full_name,
            "summary": ", ".join(f"{i.quantity}x {i.name}" for i in b.items),
        }
        for b in db.execute(stmt).scalars().unique().all()
    ]


@admin_router.get(
    "/bookings/{booking_id}", response_model=BookingAdminOut, summary="One booking with its status history and payments"
)
def get_booking(booking_id: int, db: DbDep):
    return svc.get_booking(db, booking_id)


def _decide(action: str, fn, booking_id: int, body: DecisionIn, admin, background, db, notify: bool):
    before = svc.get_booking(db, booking_id).status.value
    booking = fn()
    audit.add(
        db,
        admin,
        action,
        "booking",
        booking.id,
        before={"status": before},
        after={"status": booking.status.value, "note": body.note},
    )
    db.commit()
    if notify:
        background.add_task(notifications.notify_customer_decision, notifications.snapshot(booking))
    return booking


@admin_router.post("/bookings/{booking_id}/approve", response_model=BookingAdminOut)
def approve(booking_id: int, body: DecisionIn, admin: AdminDep, background: BackgroundTasks, db: DbDep):
    return _decide(
        "approve",
        lambda: svc.approve_booking(db, booking_id, admin, body.note, body.override),
        booking_id,
        body,
        admin,
        background,
        db,
        True,
    )


@admin_router.post("/bookings/{booking_id}/reject", response_model=BookingAdminOut)
def reject(booking_id: int, body: DecisionIn, admin: AdminDep, background: BackgroundTasks, db: DbDep):
    return _decide(
        "reject", lambda: svc.reject_booking(db, booking_id, admin, body.note),
        booking_id, body, admin, background, db, True
    )


@admin_router.post("/bookings/{booking_id}/cancel", response_model=BookingAdminOut)
def cancel_booking(booking_id: int, body: DecisionIn, admin: AdminDep, background: BackgroundTasks, db: DbDep):
    return _decide(
        "cancel", lambda: svc.cancel_booking(db, booking_id, admin, body.note),
        booking_id, body, admin, background, db, True
    )


@admin_router.post("/bookings/{booking_id}/complete", response_model=BookingAdminOut)
def complete(booking_id: int, body: DecisionIn, admin: AdminDep, background: BackgroundTasks, db: DbDep):
    return _decide(
        "complete", lambda: svc.complete_booking(db, booking_id, admin, body.note),
        booking_id, body, admin, background, db, False
    )


# ---- payments (BOOK-11)
@admin_router.get("/bookings/{booking_id}/payments", response_model=list[PaymentOut])
def list_payments(booking_id: int, db: DbDep):
    return svc.get_booking(db, booking_id).payments


@admin_router.post(
    "/bookings/{booking_id}/payments",
    response_model=BookingAdminOut,
    status_code=201,
    summary="Record money received (M-Pesa code, cash, bank). The same reference cannot be saved twice.",
)
def add_payment(booking_id: int, body: PaymentIn, admin: AdminDep, db: DbDep, idempotency_key: IdemKey = None):
    booking = payments.record_manual_payment(db, booking_id, body, admin, idempotency_key)
    audit.add(
        db,
        admin,
        "payment_recorded",
        "booking",
        booking.id,
        after={"amount": str(body.amount), "method": body.method.value, "reference": body.reference},
    )
    db.commit()
    return booking


@admin_router.post(
    "/bookings/{booking_id}/payments/pay-on-delivery",
    response_model=BookingAdminOut,
    status_code=201,
    summary="Simulate collecting a pay-on-delivery payment (omit amount to settle the balance)",
)
def pay_on_delivery(
    booking_id: int, body: PayOnDeliveryIn, admin: AdminDep, db: DbDep, idempotency_key: IdemKey = None
):
    booking = payments.record_pay_on_delivery(db, booking_id, body, admin, idempotency_key)
    payment = booking.payments[-1]
    audit.add(
        db,
        admin,
        "payment_recorded",
        "booking",
        booking.id,
        after={"amount": str(payment.amount), "method": payment.method.value, "provider": payment.provider},
    )
    db.commit()
    return booking


@admin_router.post(
    "/bookings/{booking_id}/payments/{payment_id}/void",
    response_model=BookingAdminOut,
    summary="Cancel a payment that was recorded by mistake",
)
def void_payment(booking_id: int, payment_id: int, body: VoidIn, admin: AdminDep, db: DbDep):
    booking = payments.void_payment(db, booking_id, payment_id, admin, body.reason)
    audit.add(
        db, admin, "payment_voided", "booking", booking.id,
        after={"payment_id": payment_id, "reason": body.reason}
    )
    db.commit()
    return booking


@admin_router.post(
    "/bookings/{booking_id}/payments/{payment_id}/refund",
    response_model=BookingAdminOut,
    summary="Refund all or part of a confirmed payment",
)
def refund_payment(booking_id: int, payment_id: int, body: RefundIn, admin: AdminDep, db: DbDep):
    booking, amount = payments.refund_payment(db, booking_id, payment_id, body, admin)
    audit.add(
        db,
        admin,
        "payment_refunded",
        "booking",
        booking.id,
        after={"payment_id": payment_id, "amount": str(amount), "reason": body.reason},
    )
    db.commit()
    return booking


@admin_router.post(
    "/bookings/{booking_id}/payments/mpesa",
    response_model=PaymentStartedOut,
    status_code=202,
    summary="Send an M-Pesa prompt to the customer (needs the MPESA_* settings)",
)
def admin_mpesa(booking_id: int, body: AdminMpesaIn, admin: AdminDep, db: DbDep):
    payment = payments.initiate_mpesa(db, svc.get_booking(db, booking_id), body.amount, body.phone, admin.email)
    audit.add(db, admin, "mpesa_prompt_sent", "booking", booking_id, after={"payment_id": payment.id})
    db.commit()
    return PaymentStartedOut(
        payment_id=payment.id, status=payment.status,
        message="Prompt sent to the customer's phone."
    )


@admin_router.get("/system/integrity", summary="Checks that no equipment is booked beyond what the business owns")
def integrity(db: DbDep):
    problems = find_overbookings(db)
    return {"ok": not problems, "overbookings": problems}
