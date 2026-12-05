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

from sqlalchemy import func, select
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
    promo_code: str | None = None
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
    """Offers that apply automatically: running today and not gated behind a promo code."""
    on = on or today_local()
    offers = db.execute(select(Offer).where(Offer.is_active.is_(True), Offer.code.is_(None))).scalars().all()
    return [o for o in offers if (o.starts_on is None or o.starts_on <= on) and (o.ends_on is None or on <= o.ends_on)]


def promo_offer(db: Session, code: str, on: date | None = None) -> Offer:
    """The offer behind a code the customer typed, or a 422 explaining why it cannot be used."""
    on = on or today_local()
    found = db.execute(select(Offer).where(func.upper(Offer.code) == code.strip().upper())).scalars().first()
    if found is None or not found.is_active:
        raise DomainError("That promo code is not valid.", 422, "invalid_promo_code")
    if found.starts_on is not None and on < found.starts_on:
        raise DomainError(f"That promo code can be used from {found.starts_on.isoformat()}.", 422, "promo_not_running")
    if found.ends_on is not None and on > found.ends_on:
        raise DomainError(f"That promo code expired on {found.ends_on.isoformat()}.", 422, "promo_not_running")
    return found


def build_quote(
    db: Session, items: list, start: date, end: date, on: date | None = None, promo_code: str | None = None
) -> Quote:
    """`items` are objects with equipment_id / package_id / quantity (BookingItemIn).

    An entered promo code is the only offer evaluated: it must be valid and must discount something,
    otherwise the customer gets a 422 instead of a silently unchanged price."""
    days = rental_days(start, end)
    if days > settings.max_rental_days:
        raise DomainError(f"Bookings can be at most {settings.max_rental_days} days long.", 422, "too_long")

    # merge duplicate lines of the same thing
    wanted: dict[tuple[str, int], int] = {}
    for it in items:
        key = ("equipment", it.equipment_id) if it.equipment_id else ("package", it.package_id)
        wanted[key] = wanted.get(key, 0) + it.quantity

    promo = promo_offer(db, promo_code, on) if promo_code else None
    offers = [promo] if promo else active_offers(db, on)
    promo_matched = False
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
            promo_matched = promo_matched or (promo is not None and promo in matches)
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
            promo_matched = promo_matched or (promo is not None and promo in matches)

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
    if promo is not None and promo.applies_to == OfferScope.ALL:
        promo_matched = True

    if promo is not None:
        if not promo_matched:
            raise DomainError(
                "This promo code does not apply to the items in this booking.", 422, "promo_not_applicable"
            )
        if line_discounts + booking_discount == 0:
            if promo.min_subtotal is not None:
                raise DomainError(
                    f"This promo code needs a subtotal of at least {promo.min_subtotal}.", 422, "promo_minimum_not_met"
                )
            raise DomainError("This promo code gives no discount on this booking.", 422, "promo_not_applicable")

    return Quote(
        days,
        lines,
        subtotal,
        line_discounts,
        booking_discount,
        booking_offer.title if booking_offer else None,
        booking_offer.id if booking_offer else None,
        promo.code if promo else None,
        tax_percent=Decimal(str(site_settings.get_float(db, "tax_percent", settings.tax_percent))),
        currency=settings.currency,
    )
