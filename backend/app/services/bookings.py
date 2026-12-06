"""Booking lifecycle and rules (section 6 of the proposal).

pending  --approve--> approved --complete--> completed
pending  --reject---> rejected
pending  --(hold runs out)--> expired
pending/approved --cancel--> cancelled
Rejected, cancelled and expired bookings stop holding stock immediately.
"""

import hashlib
import json
import re
import secrets
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.errors import Conflict, DomainError, NotFound
from app.core.timeutil import as_utc, now_local, today_local, utcnow
from app.models.admin import Admin
from app.models.booking import Booking, BookingItem, BookingStatus, BookingStatusHistory, Customer
from app.models.misc import BlackoutDate
from app.models.system import IdempotencyKey
from app.schemas.booking import BookingCreate
from app.services import notifications, site_settings
from app.services.availability import booking_demand, ensure_available, set_demand_rows
from app.services.pricing import build_quote

_REF_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"  # no look-alike characters
_REF_LENGTH = 8  # ~1.1 trillion combinations: cannot be guessed (SEC-12)


def normalize_phone(raw: str) -> str:
    """+2547XXXXXXXX for Kenyan numbers, so 0712.., 712.. and +254 712.. all match."""
    digits = re.sub(r"\D", "", raw)
    if digits.startswith("0") and len(digits) == 10:
        digits = "254" + digits[1:]
    elif len(digits) == 9 and digits[0] in "17":
        digits = "254" + digits
    if not 9 <= len(digits) <= 15:
        raise DomainError("Please enter a valid phone number.", 422, "invalid_phone")
    return "+" + digits


def _new_reference() -> str:
    return "PP-" + "".join(secrets.choice(_REF_ALPHABET) for _ in range(_REF_LENGTH))


def _log(booking: Booking, old: str | None, new: str, by: str, note: str | None = None) -> None:
    booking.history.append(BookingStatusHistory(from_status=old, to_status=new, changed_by=by, note=note))


# ---------------------------------------------------------------- rules about dates (BOOK-12)
def validate_dates(db: Session, start: date, end: date) -> None:
    today = today_local()
    if start < today:
        raise DomainError("The start date cannot be in the past.", 422, "past_date")
    lead = site_settings.get_int(db, "min_lead_hours", settings.min_lead_hours)
    if start < (now_local() + timedelta(hours=lead)).date():
        raise DomainError(f"Bookings need at least {lead} hours' notice.", 422, "too_soon")
    horizon = site_settings.get_int(db, "max_advance_days", settings.max_advance_days)
    if end > today + timedelta(days=horizon):
        raise DomainError(f"Bookings can only be made up to {horizon} days ahead.", 422, "too_far_ahead")
    for day in {start, end}:
        stmt = select(BlackoutDate).where(
            BlackoutDate.start_date <= day, BlackoutDate.end_date >= day
        )
        closed = db.execute(stmt).scalars().first()
        if closed:
            why = f" ({closed.reason})" if closed.reason else ""
            raise DomainError(
                f"We are closed on {day.isoformat()}{why}. Please choose a different pick-up/return date.", 422, "closed_date"  # noqa: E501
            )


# ---------------------------------------------------------------- idempotency (BOOK-6)
def request_hash(data: BookingCreate) -> str:
    return hashlib.sha256(json.dumps(data.model_dump(mode="json"), sort_keys=True).encode()).hexdigest()


def _claim_key(db: Session, key: str, h: str) -> Booking | None:
    """Claims the key inside the current transaction. Returns the earlier booking if this is a retry."""
    row = db.get(IdempotencyKey, key)
    if row is None:
        try:
            with db.begin_nested():
                db.add(IdempotencyKey(key=key, request_hash=h))
                db.flush()
            return None  # we own the key now
        except IntegrityError:  # another request claimed it a moment ago
            row = db.get(IdempotencyKey, key)
    if row is None:
        return None
    if row.request_hash != h:
        raise DomainError("This Idempotency-Key was already used with a different request.", 422, "idempotency_mismatch")  # noqa: E501
    if row.booking_id is None:
        raise Conflict(
            "A request with this Idempotency-Key is still being processed. Retry in a moment.", "idempotency_in_progress"  # noqa: E501
        )
    return db.get(Booking, row.booking_id)


# ---------------------------------------------------------------- customers (BOOK-4, BOOK-5)
def get_or_create_customer(db: Session, phone: str, name: str, email: str | None) -> Customer:
    customer = db.execute(select(Customer).where(Customer.phone == phone)).scalars().first()
    if customer is None:
        try:
            with db.begin_nested():
                customer = Customer(full_name=name, phone=phone, email=email)
                db.add(customer)
                db.flush()
        except IntegrityError:  # created by a concurrent request
            customer = db.execute(select(Customer).where(Customer.phone == phone)).scalars().one()
    elif not customer.email and email:  # only fill blanks, never overwrite what we already know
        customer.email = email
    return customer


# ---------------------------------------------------------------- create
def create_booking(db: Session, data: BookingCreate, idempotency_key: str | None = None) -> tuple[Booking, bool]:
    """Returns (booking, replayed). replayed=True means an earlier identical request already created it."""
    if idempotency_key:
        earlier = _claim_key(db, idempotency_key, request_hash(data))
        if earlier is not None:
            return earlier, True

    validate_dates(db, data.start_date, data.end_date)
    quote = build_quote(db, data.items, data.start_date, data.end_date, promo_code=data.promo_code)

    # Locks the stock rows, then checks every day of the period. Raises if not enough stock.
    ensure_available(db, quote.demand(), data.start_date, data.end_date)

    phone = normalize_phone(data.customer.phone)
    name = data.customer.full_name.strip()
    customer = get_or_create_customer(db, phone, name, data.customer.email)

    def make() -> Booking:
        booking = Booking(
            reference=_new_reference(),
            customer_id=customer.id,
            contact_name=name,
            contact_email=data.customer.email,
            start_date=data.start_date,
            end_date=data.end_date,
            status=BookingStatus.PENDING,
            hold_expires_at=utcnow() + timedelta(minutes=site_settings.hold_minutes(db)),
            fulfilment=data.fulfilment,
            delivery_address=(data.delivery_address or None),
            notes=data.notes,
            rental_days=quote.rental_days,
            currency=quote.currency,
            subtotal=quote.subtotal,
            discount_total=quote.discount_total,
            booking_discount=quote.booking_discount,
            booking_offer_id=quote.booking_offer_id,
            booking_offer_title=quote.booking_offer_title,
            promo_code=quote.promo_code,
            tax_amount=quote.tax,
            total_amount=quote.total,
        )
        for line in quote.lines:  # prices and package contents are saved exactly as agreed today
            booking.items.append(
                BookingItem(
                    item_type=line.item_type,
                    equipment_id=line.equipment_id,
                    package_id=line.package_id,
                    name=line.name,
                    quantity=line.quantity,
                    unit_price=line.unit_price,
                    line_subtotal=line.line_subtotal,
                    discount=line.discount,
                    line_total=line.line_total,
                    offer_id=line.offer_id,
                    offer_title=line.offer_title,
                    contents=line.contents,
                )
            )
        set_demand_rows(booking)
        _log(booking, None, BookingStatus.PENDING.value, "customer")
        return booking

    booking = None
    for _ in range(5):  # BOOK-3: a (very unlikely) reference collision just retries
        candidate = make()
        try:
            with db.begin_nested():
                db.add(candidate)
                db.flush()
            booking = candidate
            break
        except IntegrityError as exc:
            if "reference" not in str(exc.orig).lower():
                raise
    if booking is None:
        raise DomainError("Could not create a booking reference. Please try again.", 503, "reference_unavailable")

    if idempotency_key:
        claimed = db.get(IdempotencyKey, idempotency_key)
        assert claimed is not None
        claimed.booking_id = booking.id
    db.commit()
    booking.customer = customer
    return booking, False


# ---------------------------------------------------------------- lookups
def get_booking(db: Session, booking_id: int) -> Booking:
    booking = db.get(Booking, booking_id)
    if booking is None:
        raise NotFound("Booking not found.")
    return booking


def lookup_public(db: Session, reference: str, phone: str) -> Booking:
    try:
        wanted = normalize_phone(phone)
    except DomainError:
        wanted = None
    booking = db.execute(select(Booking).where(Booking.reference == reference.strip().upper())).scalars().first()
    # same message for "no such booking" and "wrong phone" so references cannot be guessed
    if booking is None or wanted is None or booking.customer.phone != wanted:
        raise NotFound("We could not find a booking with that reference and phone number.")
    return booking


SORTS: dict[str, tuple[Any, ...]] = {
    "created_desc": (Booking.created_at.desc(), Booking.id.desc()),
    "created_asc": (Booking.created_at.asc(), Booking.id.asc()),
    "start_asc": (Booking.start_date.asc(), Booking.id.asc()),
    "start_desc": (Booking.start_date.desc(), Booking.id.desc()),
}


def bookings_query(status=None, start=None, end=None, q: str | None = None, sort: str = "created_desc"):
    stmt = select(Booking).join(Customer, Customer.id == Booking.customer_id)
    if status:
        stmt = stmt.where(Booking.status == status)
    if start:
        stmt = stmt.where(Booking.end_date >= start)
    if end:
        stmt = stmt.where(Booking.start_date <= end)
    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                Booking.reference.ilike(like),
                Booking.contact_name.ilike(like),
                Customer.full_name.ilike(like),
                Customer.phone.ilike(like),
            )
        )
    return stmt.order_by(*SORTS.get(sort, SORTS["created_desc"]))


# ---------------------------------------------------------------- status changes
def _lock_booking(db: Session, booking_id: int) -> Booking:
    booking = db.execute(select(Booking).where(Booking.id == booking_id).with_for_update(of=Booking)).scalars().unique().first()  # noqa: E501
    if booking is None:
        raise NotFound("Booking not found.")
    return booking


def approve_booking(db: Session, booking_id: int, admin: Admin, note: str | None = None, override: bool = False) -> Booking:  # noqa: E501
    booking = _lock_booking(db, booking_id)
    if booking.status != BookingStatus.PENDING:
        raise DomainError(f"Only pending requests can be approved (this one is {booking.status.value}).", 409, "bad_status")  # noqa: E501
    # BOOK-7: a request whose hold ran out no longer reserves anything. The owner must confirm on purpose.
    hold_until = as_utc(booking.hold_expires_at)
    if hold_until is not None and hold_until <= utcnow() and not override:
        raise DomainError(
            "The hold on this request has expired, so its stock may have been given to someone else. "
            "If the customer still wants it, approve again with override=true (availability is re-checked).",
            409,
            "hold_expired",
        )
    # Check availability AGAIN, ignoring this booking's own hold.
    ensure_available(db, booking_demand(booking), booking.start_date, booking.end_date, exclude_booking_id=booking.id)
    booking.status = BookingStatus.APPROVED
    booking.hold_expires_at = None
    booking.admin_note = note
    _log(booking, BookingStatus.PENDING.value, BookingStatus.APPROVED.value, admin.email, note)
    db.commit()
    return booking


def _close(
    db: Session, booking_id: int, new: BookingStatus, allowed_from: set[BookingStatus], by: str, note: str | None
) -> Booking:
    booking = _lock_booking(db, booking_id)
    if booking.status not in allowed_from:
        raise DomainError(f"A {booking.status.value} booking cannot be changed to {new.value}.", 409, "bad_status")
    old = booking.status.value
    booking.status = new
    booking.hold_expires_at = None
    if note:
        booking.admin_note = note if by != "customer" else booking.admin_note
    _log(booking, old, new.value, by, note)
    db.commit()
    return booking


def reject_booking(db, booking_id, admin, note=None):
    return _close(db, booking_id, BookingStatus.REJECTED, {BookingStatus.PENDING}, admin.email, note)


def cancel_booking(db, booking_id, admin, note=None):
    return _close(db, booking_id, BookingStatus.CANCELLED, {BookingStatus.PENDING, BookingStatus.APPROVED}, admin.email, note)  # noqa: E501


def complete_booking(db, booking_id, admin, note=None):
    return _close(db, booking_id, BookingStatus.COMPLETED, {BookingStatus.APPROVED}, admin.email, note)


# ---------------------------------------------------------------- customer self-service (BOOK-8)
def _cutoff_passed(db: Session, booking: Booking) -> bool:
    """Approved bookings can only be changed by the customer until N hours before the start day."""
    hours = site_settings.get_int(db, "cancel_cutoff_hours", settings.cancel_cutoff_hours)
    start_dt = datetime.combine(booking.start_date, datetime.min.time(), tzinfo=ZoneInfo(settings.timezone))
    return now_local() > start_dt - timedelta(hours=hours)


def customer_cancel(db: Session, reference: str, phone: str, reason: str | None = None) -> Booking:
    booking = lookup_public(db, reference, phone)
    if booking.status == BookingStatus.APPROVED and _cutoff_passed(db, booking):
        raise DomainError("This booking starts too soon to cancel online. Please call us.", 409, "cancellation_closed")
    return _close(db, booking.id, BookingStatus.CANCELLED, {BookingStatus.PENDING, BookingStatus.APPROVED}, "customer", reason)  # noqa: E501


def customer_reschedule(db: Session, reference: str, phone: str, new_start: date, new_end: date) -> Booking:
    """Move a booking to other dates of the SAME length (so the price does not change)."""
    booking = lookup_public(db, reference, phone)
    booking = _lock_booking(db, booking.id)
    if booking.status not in (BookingStatus.PENDING, BookingStatus.APPROVED):
        raise DomainError(f"A {booking.status.value} booking cannot be moved.", 409, "bad_status")
    if booking.status == BookingStatus.APPROVED and _cutoff_passed(db, booking):
        raise DomainError("This booking starts too soon to move online. Please call us.", 409, "reschedule_closed")
    if (new_end - new_start).days + 1 != booking.rental_days:
        raise DomainError(
            f"The new dates must also cover {booking.rental_days} day(s). To change the length, please contact us.",
            422,
            "length_mismatch",
        )
    if (new_start, new_end) == (booking.start_date, booking.end_date):
        raise DomainError("These are already the booking's dates.", 422, "same_dates")
    validate_dates(db, new_start, new_end)
    ensure_available(db, booking_demand(booking), new_start, new_end, exclude_booking_id=booking.id)
    note = f"Moved from {booking.start_date} - {booking.end_date} to {new_start} - {new_end}"
    booking.start_date, booking.end_date = new_start, new_end
    booking.reschedule_count += 1
    _log(booking, booking.status.value, booking.status.value, "customer", note)
    db.commit()
    return booking


# ---------------------------------------------------------------- scheduled jobs
def expire_stale_holds(db: Session) -> int:
    """Pending requests whose hold ran out release their stock."""
    now = utcnow()
    stale = (
        db.execute(
            select(Booking)
            .where(Booking.status == BookingStatus.PENDING, Booking.hold_expires_at <= now)
            .with_for_update(of=Booking, skip_locked=True)
        )
        .scalars()
        .unique()
        .all()
    )
    snapshots = []
    for booking in stale:
        booking.status = BookingStatus.EXPIRED
        _log(
            booking,
            BookingStatus.PENDING.value,
            BookingStatus.EXPIRED.value,
            "system",
            "Hold time ran out before the owner responded.",
        )
        snapshots.append(notifications.snapshot(booking))
    db.commit()
    for snap in snapshots:
        notifications.notify_customer_expired(snap)
    return len(stale)


def complete_finished_bookings(db: Session) -> int:
    """BOOK-9: approved bookings whose last day has passed become 'completed'."""
    done = (
        db.execute(
            select(Booking)
            .where(Booking.status == BookingStatus.APPROVED, Booking.end_date < today_local())
            .with_for_update(of=Booking, skip_locked=True)
        )
        .scalars()
        .unique()
        .all()
    )
    for booking in done:
        booking.status = BookingStatus.COMPLETED
        _log(booking, BookingStatus.APPROVED.value, BookingStatus.COMPLETED.value, "system", "Rental period ended.")
    db.commit()
    return len(done)


def anonymise_old_customers(db: Session, older_than_days: int | None = None) -> int:
    """DB-9: remove personal details of customers whose last booking ended long ago and who owe nothing."""
    days = older_than_days if older_than_days is not None else settings.customer_retention_days
    cutoff = today_local() - timedelta(days=days)
    count = 0
    for customer in db.execute(select(Customer).where(Customer.anonymised_at.is_(None))).scalars().all():
        rows = db.execute(select(Booking).where(Booking.customer_id == customer.id)).scalars().unique().all()
        if not rows:
            continue
        if any(
            b.end_date >= cutoff
            or b.status in (BookingStatus.PENDING, BookingStatus.APPROVED)
            or (b.status == BookingStatus.COMPLETED and b.balance > Decimal("0"))
            for b in rows
        ):
            continue
        customer.full_name, customer.phone, customer.email = "Anonymised customer", f"anon-{customer.id}", None
        customer.anonymised_at = utcnow()
        for b in rows:
            b.contact_name, b.contact_email, b.delivery_address, b.notes = "Anonymised", None, None, None
        count += 1
    db.commit()
    return count

def create_booking_idempotent(db: Session, data: BookingCreate, *, key: str | None) -> tuple[Booking, bool]:
    """Stub: idempotent booking creation not fully implemented."""
    if key is None:
        booking, replayed = create_booking(db, data)
        return booking, replayed
    booking, replayed = create_booking(db, data)
    return booking, replayed