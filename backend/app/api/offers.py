from decimal import Decimal

from fastapi import APIRouter, Depends, Response
from pydantic import ValidationError
from sqlalchemy import distinct, func, select

from app.api.deps import AdminDep, DbDep, created
from app.api.pagination import PageDep, PageParams, paginate
from app.core.errors import DomainError, NotFound
from app.core.security import get_current_admin
from app.models.booking import Booking, BookingItem, BookingStatus
from app.models.catalog import Equipment, Offer, Package
from app.schemas.catalog import OfferCreate, OfferOut, OfferRedemptionOut, OfferUpdate
from app.schemas.common import Page
from app.services import audit
from app.services.pricing import active_offers, money

router = APIRouter(prefix="/offers", tags=["offers"])
admin_router = APIRouter(prefix="/admin/offers", tags=["admin: offers"], dependencies=[Depends(get_current_admin)])


def _check_code(db, code, offer_id=None):
    if code is None:
        return
    taken = db.execute(select(Offer).where(Offer.code == code)).scalars().first()
    if taken is not None and taken.id != offer_id:
        raise DomainError("Another offer already uses that promo code.", 409, "duplicate_promo_code")


def _check_targets(db, equipment_id, package_id):
    if equipment_id is not None and db.get(Equipment, equipment_id) is None:
        raise DomainError("That equipment does not exist.", 422, "unknown_equipment")
    if package_id is not None and db.get(Package, package_id) is None:
        raise DomainError("That package does not exist.", 422, "unknown_package")


@router.get("", response_model=Page[OfferOut], summary="Offers that are running today")
def current_offers(db: DbDep, page: PageParams = PageDep):
    rows = sorted(active_offers(db), key=lambda o: (o.ends_on is None, o.ends_on, o.id))
    result = {"items": rows[page.offset : page.offset + page.limit], "total": len(rows)}
    result["limit"] = page.limit
    result["offset"] = page.offset
    return result


@admin_router.get("", response_model=Page[OfferOut])
def admin_list(db: DbDep, page: PageParams = PageDep, active: bool | None = None):
    stmt = select(Offer).order_by(Offer.id.desc())
    if active is not None:
        stmt = stmt.where(Offer.is_active.is_(active))
    return paginate(db, stmt, page)


@admin_router.get(
    "/stats",
    response_model=Page[OfferRedemptionOut],
    summary="How often each offer was redeemed and how much it gave away",
)
def stats(db: DbDep, page: PageParams = PageDep):
    """One row per offer, including offers nobody used yet. Cancelled, rejected and expired
    requests do not count as redemptions; an offer deleted since is dropped from the report."""
    live = Booking.status.in_((BookingStatus.PENDING, BookingStatus.APPROVED, BookingStatus.COMPLETED))
    per: dict[int, dict] = {}

    booking_rows = db.execute(
        select(Booking.booking_offer_id, func.count(Booking.id), func.coalesce(func.sum(Booking.booking_discount), 0))
        .where(Booking.booking_offer_id.isnot(None), live)
        .group_by(Booking.booking_offer_id)
    ).all()
    for offer_id, bookings, amount in booking_rows:
        if offer_id is None:  # filtered in SQL; this only narrows the type
            continue
        per[offer_id] = {"bookings": bookings, "lines": 0, "discount": Decimal(str(amount))}

    line_rows = db.execute(
        select(
            BookingItem.offer_id,
            func.count(distinct(BookingItem.booking_id)),
            func.count(BookingItem.id),
            func.coalesce(func.sum(BookingItem.discount), 0),
        )
        .join(Booking, BookingItem.booking_id == Booking.id)
        .where(BookingItem.offer_id.isnot(None), live)
        .group_by(BookingItem.offer_id)
    ).all()
    for offer_id, bookings, lines, amount in line_rows:
        if offer_id is None:
            continue
        row = per.setdefault(offer_id, {"bookings": 0, "lines": 0, "discount": Decimal("0")})
        row["bookings"] += bookings
        row["lines"] = lines
        row["discount"] += Decimal(str(amount))

    items = []
    for offer in db.execute(select(Offer)).scalars():
        row = per.get(offer.id, {"bookings": 0, "lines": 0, "discount": Decimal("0")})
        items.append(
            OfferRedemptionOut(
                offer_id=offer.id,
                title=offer.title,
                code=offer.code,
                is_active=offer.is_active,
                discount_type=offer.discount_type,
                discount_value=offer.discount_value,
                bookings=row["bookings"],
                lines=row["lines"],
                total_discount=money(row["discount"]),
            )
        )
    items.sort(key=lambda o: (-o.bookings, -o.total_discount, o.offer_id))
    return {
        "items": items[page.offset : page.offset + page.limit],
        "total": len(items),
        "limit": page.limit,
        "offset": page.offset,
    }


@admin_router.get("/{offer_id}", response_model=OfferOut)
def admin_get(offer_id: int, db: DbDep):
    offer = db.get(Offer, offer_id)
    if offer is None:
        raise NotFound("Offer not found.")
    return offer


@admin_router.post("", response_model=OfferOut, status_code=201)
def create(data: OfferCreate, response: Response, admin: AdminDep, db: DbDep):
    _check_targets(db, data.equipment_id, data.package_id)
    _check_code(db, data.code)
    offer = Offer(**data.model_dump())
    db.add(offer)
    db.flush()
    audit.add(db, admin, "create", "offer", offer.id, after=audit.snap(offer))
    db.commit()
    created(response, f"/admin/offers/{offer.id}")
    return offer


@admin_router.put("/{offer_id}", response_model=OfferOut, include_in_schema=False)
@admin_router.patch("/{offer_id}", response_model=OfferOut, summary="Edit an offer (send only what changes)")
def update(offer_id: int, data: OfferUpdate, admin: AdminDep, db: DbDep):
    offer = db.get(Offer, offer_id)
    if offer is None:
        raise NotFound("Offer not found.")
    before = audit.snap(offer)
    for key, value in data.model_dump(exclude_unset=True).items():
        setattr(offer, key, value)
    try:  # re-validate the combined result with the same rules as creation
        OfferCreate.model_validate({c: getattr(offer, c) for c in OfferCreate.model_fields})
    except ValidationError as exc:
        db.rollback()
        msg_parts = [e["msg"].replace("Value error, ", "") for e in exc.errors()]
        raise DomainError("; ".join(msg_parts), 422, "invalid_offer") from None
    _check_targets(db, offer.equipment_id, offer.package_id)
    _check_code(db, offer.code, offer.id)
    audit.add(db, admin, "update", "offer", offer.id, before=before, after=audit.snap(offer))
    db.commit()
    return offer


@admin_router.delete("/{offer_id}", status_code=204)
def delete(offer_id: int, admin: AdminDep, db: DbDep):
    offer = db.get(Offer, offer_id)
    if offer is None:
        raise NotFound("Offer not found.")
    audit.add(db, admin, "delete", "offer", offer.id, before=audit.snap(offer))
    db.delete(offer)
    db.commit()
