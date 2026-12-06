from datetime import timedelta
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.timeutil import today_local, utcnow
from app.models.booking import Booking, BookingStatus, Payment, PaymentStatus
from app.models.catalog import Equipment
from app.services.availability import item_demand


def dashboard(db: Session) -> dict:
    today = today_local()
    pending = db.execute(select(func.count()).select_from(Booking).where(Booking.status == BookingStatus.PENDING)).scalar_one()  # noqa: E501
    upcoming = db.execute(
        select(func.count())
        .select_from(Booking)
        .where(
            Booking.status == BookingStatus.APPROVED,
            Booking.start_date >= today,
            Booking.start_date <= today + timedelta(days=14),
        )
    ).scalar_one()

    out_now = (
        db.execute(
            select(Booking).where(
                Booking.status == BookingStatus.APPROVED, Booking.start_date <= today, Booking.end_date >= today
            )
        )
        .scalars()
        .unique()
        .all()
    )
    units: dict[int, int] = {}
    for booking in out_now:
        for item in booking.items:
            for eid, qty in item_demand(item).items():
                units[eid] = units.get(eid, 0) + qty
    names = {e.id: e.name for e in db.execute(select(Equipment).where(Equipment.id.in_(list(units)))).scalars()} if units else {}  # noqa: E501
    equipment_out = [{"equipment_id": eid, "name": names.get(eid, str(eid)), "units": n} for eid, n in sorted(units.items())]  # noqa: E501

    month_start = utcnow().replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    revenue = db.execute(
        select(func.coalesce(func.sum(Payment.amount - Payment.refunded_amount), 0)).where(
            Payment.status == PaymentStatus.CONFIRMED, Payment.received_at >= month_start
        )
    ).scalar_one()

    active = (
        db.execute(select(Booking).where(Booking.status.in_([BookingStatus.APPROVED, BookingStatus.COMPLETED])))
        .scalars()
        .unique()
        .all()
    )
    outstanding = sum((b.balance for b in active if b.balance > 0), Decimal("0.00"))

    return {
        "pending_requests": pending,
        "upcoming_bookings": upcoming,
        "equipment_out_today": equipment_out,
        "revenue_this_month": Decimal(revenue),
        "outstanding_balance": outstanding,
    }
