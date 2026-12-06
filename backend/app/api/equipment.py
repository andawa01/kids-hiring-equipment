from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy import select

from app.api.deps import AdminDep, DbDep, created
from app.api.pagination import PageDep, PageParams, paginate
from app.core.errors import Conflict, DomainError, NotFound
from app.core.security import get_current_admin
from app.core.timeutil import today_local
from app.models.booking import BookingItem
from app.models.catalog import Equipment, EquipmentInventory, PackageItem
from app.schemas.catalog import (
    BatchAvailability,
    EquipmentAvailability,
    EquipmentCreate,
    EquipmentOut,
    EquipmentUpdate,
    WhatsappLinkOut,
)
from app.schemas.common import Page
from app.services import audit, site_settings
from app.services.availability import (
    calendar_for_equipment,
    calendars_for_equipment,
    lock_inventory,
    peak_held,
    resolve_window,
)

router = APIRouter(prefix="/equipment", tags=["equipment"])
admin_router = APIRouter(
    prefix="/admin/equipment", tags=["admin: equipment"], dependencies=[Depends(get_current_admin)]
)

SORTS = {
    "default": (Equipment.sort_order.asc(), Equipment.name.asc()),
    "name": (Equipment.name.asc(),),
    "price_asc": (Equipment.price_per_day.asc(), Equipment.name.asc()),
    "price_desc": (Equipment.price_per_day.desc(), Equipment.name.asc()),
    "newest": (Equipment.created_at.desc(),),
}
Sort = Literal["default", "name", "price_asc", "price_desc", "newest"]


def _parse_equipment_ids(raw: str) -> list[int]:
    parts = [part.strip() for part in raw.split(",") if part.strip()]
    try:
        ids = list(dict.fromkeys(int(part) for part in parts))
    except ValueError:
        raise DomainError(
            "equipment_ids must be a comma-separated list of numbers.", 422, "bad_equipment_ids"
        ) from None
    if not ids or len(ids) > 50:
        raise DomainError("Ask for between 1 and 50 equipment ids.", 422, "bad_equipment_ids")
    return ids


def _filters(stmt, q, category, min_price, max_price):
    if q:
        stmt = stmt.where(Equipment.name.ilike(f"%{q.strip()}%") | Equipment.description.ilike(f"%{q.strip()}%"))
    if category:
        stmt = stmt.where(Equipment.category == category)
    if min_price is not None:
        stmt = stmt.where(Equipment.price_per_day >= min_price)
    if max_price is not None:
        stmt = stmt.where(Equipment.price_per_day <= max_price)
    return stmt


# ------------------------------------------------------------ public
@router.get("", response_model=Page[EquipmentOut], summary="Browse the catalogue")
def list_equipment(
    db: DbDep,
    page: PageParams = PageDep,
    q: str | None = Query(None, max_length=100),
    category: str | None = None,
    min_price: float | None = Query(None, ge=0),
    max_price: float | None = Query(None, ge=0),
    sort: Sort = "default",
):
    stmt = _filters(select(Equipment).where(Equipment.is_active.is_(True)), q, category, min_price, max_price)
    return paginate(db, stmt.order_by(*SORTS[sort]), page)


@router.get("/categories", response_model=list[str])
def categories(db: DbDep):
    return list(
        db.execute(select(Equipment.category).where(Equipment.is_active.is_(True)).distinct().order_by(Equipment.category))
        .scalars()
        .all()
    )


@router.get(
    "/availability",
    response_model=BatchAvailability,
    summary="Day-by-day free units for several items at once, for a month calendar",
)
def batch_availability(
    db: DbDep,
    equipment_ids: str = Query(..., description="comma-separated ids, e.g. 1,2,3 (1-50 items)"),
    start: date | None = None,
    end: date | None = None,
):
    """One request fills a whole calendar viewport. Dates are inclusive; ask for up to
    `AVAILABILITY_MAX_DAYS` days (366 by default)."""
    ids = _parse_equipment_ids(equipment_ids)
    start, end = resolve_window(start, end)
    found = set(
        db.scalars(
            select(Equipment.id).where(Equipment.id.in_(ids), Equipment.is_active.is_(True))
        ).all()
    )
    missing = [eid for eid in ids if eid not in found]
    if missing:
        raise NotFound("Equipment not found: " + ", ".join(str(eid) for eid in missing))
    calendars = calendars_for_equipment(db, ids, start, end)
    return {
        "start_date": start,
        "end_date": end,
        "items": [
            {
                "equipment_id": eid,
                "days": calendars[eid],
                "min_available": min(day["available_units"] for day in calendars[eid]),
            }
            for eid in ids
        ],
    }


@router.get("/{equipment_id}", response_model=EquipmentOut)
def get_equipment(equipment_id: int, db: DbDep):
    eq = db.get(Equipment, equipment_id)
    if eq is None or not eq.is_active:
        raise NotFound("Equipment not found.")
    return eq


@router.get(
    "/{equipment_id}/availability",
    response_model=EquipmentAvailability,
    summary="Day-by-day free units, to grey out dates on the booking calendar",
)
def availability(equipment_id: int, db: DbDep, start: date | None = None, end: date | None = None):
    eq = db.get(Equipment, equipment_id)
    if eq is None or not eq.is_active:
        raise NotFound("Equipment not found.")
    start, end = resolve_window(start, end)
    days = calendar_for_equipment(db, equipment_id, start, end)
    return {"equipment_id": equipment_id, "days": days, "min_available": min(d["available_units"] for d in days)}


@router.get(
    "/{equipment_id}/whatsapp-link",
    response_model=WhatsappLinkOut,
    summary="A WhatsApp chat link with this item's name prefilled, for the page's chat button",
)
def whatsapp_link_for_equipment(equipment_id: int, db: DbDep):
    """`whatsapp_link` is "" when the owner has not set a WhatsApp number, so the button can be hidden."""
    eq = db.get(Equipment, equipment_id)
    if eq is None or not eq.is_active:
        raise NotFound("Equipment not found.")
    message = f"Hi {site_settings.get(db, 'business_name', 'PartyPlay')}, I would like to ask about {eq.name}."
    return {
        "equipment_id": eq.id,
        "name": eq.name,
        "message": message,
        "whatsapp_link": site_settings.whatsapp_chat_link(db, message),
    }


# ------------------------------------------------------------ admin
@admin_router.get("", response_model=Page[EquipmentOut], summary="All equipment, including switched-off items")
def admin_list(
    db: DbDep,
    page: PageParams = PageDep,
    q: str | None = Query(None, max_length=100),
    category: str | None = None,
    active: bool | None = None,
    sort: Sort = "default",
):
    stmt = _filters(select(Equipment), q, category, None, None)
    if active is not None:
        stmt = stmt.where(Equipment.is_active.is_(active))
    return paginate(db, stmt.order_by(*SORTS[sort]), page)


@admin_router.get("/{equipment_id}", response_model=EquipmentOut)
def admin_get(equipment_id: int, db: DbDep):
    eq = db.get(Equipment, equipment_id)
    if eq is None:
        raise NotFound("Equipment not found.")
    return eq


@admin_router.post("", response_model=EquipmentOut, status_code=201)
def create(data: EquipmentCreate, response: Response, admin: AdminDep, db: DbDep):
    eq = Equipment(**data.model_dump(exclude={"total_units"}))
    eq.inventory = EquipmentInventory(total_units=data.total_units)
    db.add(eq)
    db.flush()
    audit.add(db, admin, "create", "equipment", eq.id, after={**audit.snap(eq), "total_units": data.total_units})
    db.commit()
    created(response, f"/admin/equipment/{eq.id}")
    return eq


@admin_router.put("/{equipment_id}", response_model=EquipmentOut, include_in_schema=False)
@admin_router.patch(
    "/{equipment_id}", response_model=EquipmentOut,
    summary="Change details, price, photos or stock (send only what changes)"
)
def update(equipment_id: int, data: EquipmentUpdate, admin: AdminDep, db: DbDep):
    eq = db.get(Equipment, equipment_id)
    if eq is None:
        raise NotFound("Equipment not found.")
    before = {**audit.snap(eq), "total_units": eq.total_units}
    changes = data.model_dump(exclude_unset=True)
    units = changes.pop("total_units", None)
    if units is not None and units < eq.total_units:
        # BOOK-1: never lower stock below what is already promised to customers
        lock_inventory(db, [eq.id])
        peak, day = peak_held(db, eq.id, today_local())
        if units < peak:
            raise Conflict(
                f"Cannot lower stock to {units}: {peak} units are already reserved on {day}. "
                "Cancel or move those bookings first.",
                "stock_below_holds",
                {"requested_units": units, "peak_held": peak, "first_day": day.isoformat() if day else None},
            )
    for key, value in changes.items():
        setattr(eq, key, value)
    if units is not None:
        eq.inventory.total_units = units
    audit.add(
        db, admin, "update", "equipment", eq.id,
        before=before,
        after={**audit.snap(eq), "total_units": eq.total_units}
    )
    db.commit()
    return eq


@admin_router.delete("/{equipment_id}", status_code=204)
def delete(equipment_id: int, admin: AdminDep, db: DbDep):
    eq = db.get(Equipment, equipment_id)
    if eq is None:
        raise NotFound("Equipment not found.")
    if (
        db.execute(select(BookingItem.id).where(BookingItem.equipment_id == equipment_id).limit(1)).first()
        or db.execute(select(PackageItem.id).where(PackageItem.equipment_id == equipment_id).limit(1)).first()
    ):
        raise Conflict(
            "This item is part of past bookings or packages. Switch it to inactive instead of deleting it.",
            "in_use"
        )
    audit.add(db, admin, "delete", "equipment", eq.id, before=audit.snap(eq))
    db.delete(eq)
    db.commit()
