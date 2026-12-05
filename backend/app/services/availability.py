"""Stock availability: the rule that prevents double booking.

A booking holds stock when it is APPROVED, or PENDING with an un-expired hold.
Dates are inclusive (a booking 10-12 Nov holds stock on the 10th, 11th and 12th),
so a booking ending 12 Nov and another starting 13 Nov are back-to-back and fine.

How it stays safe under pressure
  1. every check LOCKS the inventory rows of the equipment involved (SELECT ... FOR UPDATE, in id order, so no
     deadlocks). Two customers booking the same equipment at the same moment queue up - the second sees the first.
  2. usage comes from the small `booking_demand` table with ONE indexed query and a difference-array sweep,
     not from loading and expanding every overlapping booking (BOOK-14 / PERF-3).
  3. the invariant "used <= owned on every day" is also verified on a schedule (`maintenance.find_overbookings`),
     so a writer that bypassed this service would be noticed (BOOK-13).
"""

from collections import defaultdict
from datetime import date, datetime, timedelta

from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.errors import AvailabilityError, DomainError
from app.core.timeutil import today_local, utcnow
from app.models.booking import Booking, BookingDemand, BookingItem, BookingStatus, ItemType
from app.models.catalog import Equipment, EquipmentInventory, Package


def days_between(start: date, end: date) -> list[date]:
    return [start + timedelta(days=i) for i in range((end - start).days + 1)]


def item_demand(item: BookingItem) -> dict[int, int]:
    """Units of each piece of equipment this booking line needs."""
    if item.item_type == ItemType.EQUIPMENT:
        return {item.equipment_id: item.quantity} if item.equipment_id else {}
    demand: dict[int, int] = defaultdict(int)
    for part in item.contents or []:
        demand[int(part["equipment_id"])] += int(part["quantity"]) * item.quantity
    return dict(demand)


def booking_demand(booking: Booking) -> dict[int, int]:
    total: dict[int, int] = defaultdict(int)
    for item in booking.items:
        for eid, qty in item_demand(item).items():
            total[eid] += qty
    return dict(total)


def set_demand_rows(booking: Booking) -> None:
    """(Re)build the booking_demand rows from the booking's items."""
    booking.demand = [BookingDemand(equipment_id=eid, quantity=qty) for eid, qty in sorted(booking_demand(booking).items())]  # noqa: E501


def holding_clause(now: datetime | None = None):
    now = now or utcnow()
    return or_(
        Booking.status == BookingStatus.APPROVED, and_(Booking.status == BookingStatus.PENDING, Booking.hold_expires_at > now)  # noqa: E501
    )


def lock_inventory(db: Session, equipment_ids: list[int]) -> dict[int, int]:
    """Lock inventory rows (in id order) and return {equipment_id: total_units}."""
    if not equipment_ids:
        return {}
    rows = (
        db.execute(
            select(EquipmentInventory)
            .where(EquipmentInventory.equipment_id.in_(sorted(set(equipment_ids))))
            .order_by(EquipmentInventory.equipment_id)
            .with_for_update()
        )
        .scalars()
        .all()
    )
    return {r.equipment_id: r.total_units for r in rows}


def _rows(db: Session, equipment_ids: list[int], start: date, end: date, exclude_booking_id: int | None, now: datetime | None):  # noqa: E501
    stmt = (
        select(BookingDemand.equipment_id, BookingDemand.quantity, Booking.start_date, Booking.end_date)
        .join(Booking, Booking.id == BookingDemand.booking_id)
        .where(
            BookingDemand.equipment_id.in_(equipment_ids),
            Booking.start_date <= end,
            Booking.end_date >= start,
            holding_clause(now),
        )
    )
    if exclude_booking_id is not None:
        stmt = stmt.where(Booking.id != exclude_booking_id)
    return db.execute(stmt).all()


def usage_by_day(
    db: Session,
    equipment_ids: list[int],
    start: date,
    end: date,
    exclude_booking_id: int | None = None,
    now: datetime | None = None,
) -> dict[tuple[int, date], int]:
    if not equipment_ids:
        return {}
    n = (end - start).days + 1
    diff: dict[int, list[int]] = {eid: [0] * (n + 1) for eid in equipment_ids}
    for eid, qty, b_start, b_end in _rows(db, equipment_ids, start, end, exclude_booking_id, now):
        diff[eid][(max(b_start, start) - start).days] += qty
        diff[eid][(min(b_end, end) - start).days + 1] -= qty
    usage: dict[tuple[int, date], int] = {}
    for eid, d in diff.items():
        running = 0
        for i in range(n):
            running += d[i]
            if running:
                usage[(eid, start + timedelta(days=i))] = running
    return usage


def ensure_available(db: Session, demand: dict[int, int], start: date, end: date, exclude_booking_id: int | None = None) -> None:  # noqa: E501
    """Raise AvailabilityError unless every requested unit is free on every day.
    MUST be called inside the transaction that will save the booking."""
    ids = list(demand)
    totals = lock_inventory(db, ids)  # locks first, then reads usage
    usage = usage_by_day(db, ids, start, end, exclude_booking_id)
    names = {e.id: e.name for e in db.execute(select(Equipment).where(Equipment.id.in_(ids))).scalars().unique()}

    shortages = []
    for eid, wanted in sorted(demand.items()):
        total = totals.get(eid, 0)
        worst_free, worst_day = total, None
        for day in days_between(start, end):
            free = total - usage.get((eid, day), 0)
            if free < worst_free:
                worst_free, worst_day = free, day
        if wanted > worst_free:
            shortages.append(
                {
                    "equipment_id": eid,
                    "name": names.get(eid, str(eid)),
                    "requested": wanted,
                    "available": max(worst_free, 0),
                    "first_problem_date": worst_day.isoformat() if worst_day else None,
                }
            )
    if shortages:
        raise AvailabilityError(shortages)


def resolve_window(start: date | None, end: date | None) -> tuple[date, date]:
    """The date range for a calendar request: today..+60 days by default, inclusive, capped by settings."""
    start = start or today_local()
    end = end or start + timedelta(days=60)
    if end < start:
        raise DomainError("'end' must be on or after 'start'.", 422, "bad_range")
    if (end - start).days + 1 > settings.availability_max_days:
        raise DomainError(
            f"Choose a date range of at most {settings.availability_max_days} days.", 422, "bad_range"
        )
    return start, end


def calendars_for_equipment(
    db: Session, equipment_ids: list[int], start: date, end: date
) -> dict[int, list[dict]]:
    """Free units per day for several items, using two queries in total (totals + usage).

    The usage read is one indexed query against `booking_demand`, swept with difference arrays,
    so the cost does not grow with the number of overlapping bookings (BOOK-14 / PERF-3).
    Dates are inclusive, matching the booking rules.
    """
    ids = sorted(set(equipment_ids))
    if not ids:
        return {}
    totals = dict(
        db.execute(
            select(EquipmentInventory.equipment_id, EquipmentInventory.total_units).where(
                EquipmentInventory.equipment_id.in_(ids)
            )
        ).all()
    )
    usage = usage_by_day(db, ids, start, end)
    days = days_between(start, end)
    result: dict[int, list[dict]] = {}
    for eid in ids:
        total = totals.get(eid, 0)
        result[eid] = [
            {
                "date": day,
                "total_units": total,
                "booked_units": usage.get((eid, day), 0),
                "available_units": max(total - usage.get((eid, day), 0), 0),
            }
            for day in days
        ]
    return result


def calendar_for_equipment(db: Session, equipment_id: int, start: date, end: date) -> list[dict]:
    return calendars_for_equipment(db, [equipment_id], start, end)[equipment_id]


def calendar_for_package(db: Session, package: Package, start: date, end: date) -> list[dict]:
    """How many copies of a package are free on each day.

    A package needs every constituent item at once, so the answer is the smallest
    `free units // quantity needed` across its items. If any item is switched off,
    the package is not bookable and every day reports 0.
    """
    days = days_between(start, end)
    parts = [item for item in package.items if item.quantity > 0]
    if not parts:
        return [{"date": day, "available_units": 0} for day in days]
    ids = [item.equipment_id for item in parts]
    calendars = calendars_for_equipment(db, ids, start, end)
    active = dict(
        db.execute(select(Equipment.id, Equipment.is_active).where(Equipment.id.in_(ids))).all()
    )
    bookable = all(active.get(item.equipment_id) for item in parts)
    return [
        {
            "date": day,
            "available_units": min(
                calendars[item.equipment_id][index]["available_units"] // item.quantity for item in parts
            )
            if bookable
            else 0,
        }
        for index, day in enumerate(days)
    ]


def peak_held(db: Session, equipment_id: int, from_day: date, exclude_booking_id: int | None = None) -> tuple[int, date | None]:  # noqa: E501
    """Highest number of units held on any single day from `from_day` onwards, and the day it happens."""
    stmt = (
        select(BookingDemand.quantity, Booking.start_date, Booking.end_date)
        .join(Booking, Booking.id == BookingDemand.booking_id)
        .where(BookingDemand.equipment_id == equipment_id, Booking.end_date >= from_day, holding_clause())
    )
    if exclude_booking_id is not None:
        stmt = stmt.where(Booking.id != exclude_booking_id)
    events: dict[date, int] = defaultdict(int)
    for qty, b_start, b_end in db.execute(stmt).all():
        events[max(b_start, from_day)] += qty
        events[b_end + timedelta(days=1)] -= qty
    running, peak, peak_day = 0, 0, None
    for day in sorted(events):
        running += events[day]
        if running > peak:
            peak, peak_day = running, day
    return peak, peak_day


# ---- compatibility helpers used by the legacy admin/public routers ----
def remaining_by_day(db: Session, equipment_id: int, start: date, end: date, *, now: datetime) -> dict[date, int]:
    """Free units per day for the legacy calendar endpoint."""
    return {
        row["date"]: row["available_units"]
        for row in calendar_for_equipment(db, equipment_id, start, end)
    }


def peak_held_ahead(db: Session, equipment_id: int, *, now: datetime) -> tuple[int, date | None]:
    """Peak units held from today onwards, used by the legacy inventory endpoint."""
    return peak_held(db, equipment_id, now.date())
