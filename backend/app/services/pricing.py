"""Price calculation for equipment, packages and offers.

* Equipment: price_per_day x quantity x number of days.
* Package:   its own fixed price x quantity (covers the whole booking period).
* Offers apply automatically if they are active today and inside their dates:
    - a line offer (equipment / package) discounts matching lines; if several match, the best one wins
    - then ONE whole-booking offer (the best) discounts what is left.
"""

from dataclasses import dataclass, field
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.errors import DomainError, NotFound
from app.core.timeutil import today_local
from app.models.booking import ItemType
from app.models.catalog import DiscountType, Equipment, Offer, OfferScope, Package
from app.services import site_settings

CENT = Decimal("0.01")


def money(value: Decimal) -> Decimal:
    return Decimal(value).quantize(CENT, rounding=ROUND_HALF_UP)


def rental_days(start: date, end: date) -> int:
    return (end - start).days + 1


@dataclass
class QuoteLine:
    item_type: ItemType
    equipment_id: int | None
    package_id: int | None
    name: str
    quantity: int
    unit_price: Decimal
    line_subtotal: Decimal
    discount: Decimal = Decimal("0.00")
    offer_id: int | None = None
    offer_title: str | None = None
    contents: list = field(default_factory=list)

    @property
    def line_total(self) -> Decimal:
        return self.line_subtotal - self.discount


@dataclass
class Quote:
    rental_days: int
    lines: list[QuoteLine]
    subtotal: Decimal
    line_discounts: Decimal
    booking_discount: Decimal
    booking_offer_title: str | None
    booking_offer_id: int | None = None
    tax_percent: Decimal = Decimal("0")
    currency: str = "KES"

    @property
    def discount_total(self) -> Decimal:
        return self.line_discounts + self.booking_discount

    @property
    def taxable(self) -> Decimal:
        return self.subtotal - self.discount_total

    @property
    def tax(self) -> Decimal:
        return money(self.taxable * self.tax_percent / Decimal(100))

    @property
    def total(self) -> Decimal:
        return self.taxable + self.tax

    def demand(self) -> dict[int, int]:
        """Units of each equipment item the whole quote needs."""
        need: dict[int, int] = {}
        for line in self.lines:
            if line.item_type == ItemType.EQUIPMENT and line.equipment_id is not None:
                need[line.equipment_id] = need.get(line.equipment_id, 0) + line.quantity
            elif line.item_type == ItemType.PACKAGE:
                for part in line.contents:
                    need[part["equipment_id"]] = need.get(part["equipment_id"], 0) + part["quantity"] * line.quantity
        return need


def _discount(offer: Offer, amount: Decimal) -> Decimal:
    """Discount an offer gives on `amount`: honours the minimum spend and the maximum discount cap."""
    if offer.min_subtotal is not None and amount < Decimal(offer.min_subtotal):
        return Decimal("0.00")
    if offer.discount_type == DiscountType.PERCENT:
        value = amount * Decimal(offer.discount_value) / Decimal(100)
    else:
        value = Decimal(offer.discount_value)
    if offer.max_discount is not None:
        value = min(value, Decimal(offer.max_discount))
    return money(min(value, amount))


def active_offers(db: Session, on: date | None = None) -> list[Offer]:
    on = on or today_local()
    offers = db.execute(select(Offer).where(Offer.is_active.is_(True))).scalars().all()
    return [o for o in offers if (o.starts_on is None or o.starts_on <= on) and (o.ends_on is None or on <= o.ends_on)]


def build_quote(db: Session, items: list, start: date, end: date, on: date | None = None) -> Quote:
    """`items` are objects with equipment_id / package_id / quantity (BookingItemIn)."""
    days = rental_days(start, end)
    if days > settings.max_rental_days:
        raise DomainError(f"Bookings can be at most {settings.max_rental_days} days long.", 422, "too_long")

    # merge duplicate lines of the same thing
    wanted: dict[tuple[str, int], int] = {}
    for it in items:
        key = ("equipment", it.equipment_id) if it.equipment_id else ("package", it.package_id)
        wanted[key] = wanted.get(key, 0) + it.quantity

    offers = active_offers(db, on)
    lines: list[QuoteLine] = []

    for (kind, ident), qty in wanted.items():
        if kind == "equipment":
            eq = db.get(Equipment, ident)
            if eq is None or not eq.is_active:
                raise NotFound(f"Equipment #{ident} is not available for hire.")
            unit = money(eq.price_per_day)
            line = QuoteLine(ItemType.EQUIPMENT, eq.id, None, eq.name, qty, unit, money(unit * days * qty))
            scope = OfferScope.EQUIPMENT
            matches = [o for o in offers if o.applies_to == scope and o.equipment_id in (None, eq.id)]
        else:
            pkg = db.get(Package, ident)
            if pkg is None or not pkg.is_active:
                raise NotFound(f"Package #{ident} is not available.")
            for part in pkg.items:
                if not part.equipment.is_active:
                    raise DomainError(
                        f"'{part.equipment.name}' in package '{pkg.name}' is not currently available.", 409, "package_unavailable"  # noqa: E501
                    )
            unit = money(pkg.price)
            line = QuoteLine(
                ItemType.PACKAGE,
                None,
                pkg.id,
                pkg.name,
                qty,
                unit,
                money(unit * qty),
                contents=[{"equipment_id": p.equipment_id, "name": p.equipment.name, "quantity": p.quantity} for p in pkg.items],  # noqa: E501
            )
            scope = OfferScope.PACKAGE
            matches = [o for o in offers if o.applies_to == scope and o.package_id in (None, pkg.id)]

        best, best_offer = Decimal("0.00"), None
        for o in matches:
            d = _discount(o, line.line_subtotal)
            if d > best:
                best, best_offer = d, o
        line.discount, line.offer_title = best, (best_offer.title if best_offer else None)
        line.offer_id = best_offer.id if best_offer else None
        lines.append(line)

    subtotal = money(sum((line.line_subtotal for line in lines), Decimal("0")))
    line_discounts = money(sum((line.discount for line in lines), Decimal("0")))
    remaining = subtotal - line_discounts

    booking_discount, booking_offer = Decimal("0.00"), None
    for o in (o for o in offers if o.applies_to == OfferScope.ALL):
        d = _discount(o, remaining)
        if d > booking_discount:
            booking_discount, booking_offer = d, o

    return Quote(
        days,
        lines,
        subtotal,
        line_discounts,
        booking_discount,
        booking_offer.title if booking_offer else None,
        booking_offer.id if booking_offer else None,
        tax_percent=Decimal(str(site_settings.get_float(db, "tax_percent", settings.tax_percent))),
        currency=settings.currency,
    )
