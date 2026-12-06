from datetime import date, datetime

from pydantic import BaseModel, Field, field_validator, model_validator

from app.models.catalog import AgeCategory, DiscountType, OfferScope
from app.schemas.common import Money, ORMModel


# ---------- Equipment ----------
class EquipmentBase(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    description: str = Field(default="", max_length=5000)
    category: str = Field(default="General", max_length=80)
    image_url: str | None = None
    gallery: list[str] = Field(default=[], max_length=12)
    price_per_day: Money = Field(ge=0)
    is_active: bool = True
    sort_order: int = Field(default=0, ge=0, description="lower numbers appear first; ties fall back to name")


class EquipmentCreate(EquipmentBase):
    total_units: int = Field(default=1, ge=0)


class EquipmentUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=160)
    description: str | None = Field(default=None, max_length=5000)
    category: str | None = Field(default=None, max_length=80)
    image_url: str | None = None
    gallery: list[str] | None = Field(default=None, max_length=12)
    price_per_day: Money | None = Field(default=None, ge=0)
    is_active: bool | None = None
    sort_order: int | None = Field(default=None, ge=0)
    total_units: int | None = Field(default=None, ge=0)


class EquipmentOut(EquipmentBase, ORMModel):
    id: int
    total_units: int
    created_at: datetime | None = None


class DayAvailability(BaseModel):
    date: date
    total_units: int
    booked_units: int
    available_units: int


class EquipmentAvailability(BaseModel):
    equipment_id: int
    days: list[DayAvailability]
    min_available: int


class BatchAvailabilityItem(BaseModel):
    equipment_id: int
    days: list[DayAvailability]
    min_available: int


class BatchAvailability(BaseModel):
    start_date: date
    end_date: date
    items: list[BatchAvailabilityItem]


class PackageAvailabilityDay(BaseModel):
    date: date
    available_units: int = Field(description="how many copies of the whole package are free that day")


class PackageAvailability(BaseModel):
    package_id: int
    days: list[PackageAvailabilityDay]
    min_available: int


class WhatsappLinkOut(BaseModel):
    equipment_id: int
    name: str
    message: str
    whatsapp_link: str = Field(
        description="ready-to-open wa.me URL with the message prefilled; empty when the owner has not set a number"
    )


# ---------- Packages ----------
class PackageItemIn(BaseModel):
    equipment_id: int
    quantity: int = Field(default=1, ge=1, le=100)


class PackageItemOut(ORMModel):
    equipment_id: int
    equipment_name: str
    quantity: int


class PackageBase(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    description: str = Field(default="", max_length=5000)
    age_category: AgeCategory
    price: Money = Field(gt=0)
    image_url: str | None = None
    is_active: bool = True
    sort_order: int = Field(default=0, ge=0, description="lower numbers appear first within an age group")


class PackageCreate(PackageBase):
    items: list[PackageItemIn] = Field(min_length=1, max_length=50)


class PackageUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=160)
    description: str | None = None
    age_category: AgeCategory | None = None
    price: Money | None = Field(default=None, gt=0)
    image_url: str | None = None
    is_active: bool | None = None
    sort_order: int | None = Field(default=None, ge=0)
    items: list[PackageItemIn] | None = Field(default=None, min_length=1, max_length=50)


class PackageOut(PackageBase, ORMModel):
    id: int
    items: list[PackageItemOut]
    is_bookable: bool = Field(description="false if an item is switched off or the package needs more units than exist")


# ---------- Offers ----------
PROMO_CODE_PATTERN = r"^[A-Z0-9_-]{3,32}$"


def normalize_promo_code(value: str | None) -> str | None:
    """Codes are compared and stored upper-case without surrounding spaces."""
    if value is None:
        return None
    return value.strip().upper() or None


class OfferBase(BaseModel):
    title: str = Field(min_length=1, max_length=160)
    code: str | None = Field(
        default=None,
        pattern=PROMO_CODE_PATTERN,
        description="promo code; an offer with a code applies only when the customer enters it",
    )
    description: str = Field(default="", max_length=2000)
    discount_type: DiscountType
    discount_value: Money = Field(gt=0)
    max_discount: Money | None = Field(default=None, gt=0, description="cap for the discount (useful for % offers)")
    min_subtotal: Money | None = Field(default=None, gt=0, description="offer only applies from this amount")
    applies_to: OfferScope = OfferScope.ALL
    equipment_id: int | None = None
    package_id: int | None = None
    starts_on: date | None = None
    ends_on: date | None = None
    is_active: bool = True

    @field_validator("code", mode="before")
    @classmethod
    def _normalise_code(cls, value):
        return normalize_promo_code(value)

    @model_validator(mode="after")
    def _check(self):
        if self.discount_type == DiscountType.PERCENT and self.discount_value > 100:
            raise ValueError("A percentage discount cannot be more than 100.")
        if self.starts_on and self.ends_on and self.ends_on < self.starts_on:
            raise ValueError("ends_on cannot be before starts_on.")
        if self.applies_to == OfferScope.ALL and (self.equipment_id or self.package_id):
            raise ValueError("A whole-booking offer cannot target one item or package.")
        if self.applies_to == OfferScope.EQUIPMENT and self.package_id:
            raise ValueError("An equipment offer cannot target a package.")
        if self.applies_to == OfferScope.PACKAGE and self.equipment_id:
            raise ValueError("A package offer cannot target equipment.")
        return self


class OfferCreate(OfferBase):
    pass


class OfferUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=160)
    code: str | None = Field(default=None, pattern=PROMO_CODE_PATTERN)
    description: str | None = None
    discount_type: DiscountType | None = None
    discount_value: Money | None = Field(default=None, gt=0)
    max_discount: Money | None = Field(default=None, gt=0)
    min_subtotal: Money | None = Field(default=None, gt=0)
    applies_to: OfferScope | None = None
    equipment_id: int | None = None
    package_id: int | None = None
    starts_on: date | None = None
    ends_on: date | None = None
    is_active: bool | None = None

    @field_validator("code", mode="before")
    @classmethod
    def _normalise_code(cls, value):
        return normalize_promo_code(value)


class OfferOut(OfferBase, ORMModel):
    id: int


class OfferRedemptionOut(BaseModel):
    offer_id: int
    title: str
    code: str | None = None
    is_active: bool
    discount_type: DiscountType
    discount_value: Money
    bookings: int = Field(description="live bookings that received this offer")
    lines: int = Field(description="booking lines it discounted (0 for whole-booking offers)")
    total_discount: Money


class InventoryUpdate(BaseModel):
    total_units: int = Field(ge=0)
