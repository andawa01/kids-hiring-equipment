import enum
import re
import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base, enum_check, enum_col


def _default_slug(context) -> str:
    """Readable URL slug derived from the name, with a short suffix so duplicates never clash."""
    name = str(context.get_current_parameters().get("name") or "item")
    base = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "item"
    return f"{base}-{uuid.uuid4().hex[:8]}"


class AgeCategory(enum.StrEnum):
    KIDS = "kids"
    TEENAGERS = "teenagers"
    YOUTHS = "youths"
    ADULTS = "adults"
    ELDERLY = "elderly"


class DiscountType(enum.StrEnum):
    PERCENT = "percent"
    FIXED = "fixed"


class OfferScope(enum.StrEnum):
    ALL = "all"  # whole booking
    EQUIPMENT = "equipment"  # equipment lines (one item, or all equipment if no target)
    PACKAGE = "package"  # package lines (one package, or all packages if no target)


class Equipment(Base):
    __tablename__ = "equipment"

    id: Mapped[int] = mapped_column(primary_key=True)
    uuid: Mapped[str] = mapped_column(String(36), unique=True, nullable=False, default=lambda: str(uuid.uuid4()))
    slug: Mapped[str] = mapped_column(String(160), unique=True, index=True, default=_default_slug)
    name: Mapped[str] = mapped_column(String(160), index=True)
    description: Mapped[str] = mapped_column(Text, default="")
    category: Mapped[str] = mapped_column(String(80), default="General", index=True)
    image_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    gallery: Mapped[list] = mapped_column(JSON, default=list)
    price_per_day: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    sort_order: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())  # noqa: E501  # noqa: E501

    inventory: Mapped["EquipmentInventory"] = relationship(
        back_populates="equipment", uselist=False, cascade="all, delete-orphan", lazy="joined"
    )

    __table_args__ = (CheckConstraint("price_per_day >= 0", name="ck_equipment_price_nonneg"),)

    @property
    def total_units(self) -> int:
        return self.inventory.total_units if self.inventory else 0


class EquipmentInventory(Base):
    """How many physical units of each item the business owns.
    This row is locked while a booking is checked, which serialises
    competing requests and is what makes double-booking impossible."""

    __tablename__ = "equipment_inventory"

    id: Mapped[int] = mapped_column(primary_key=True)
    equipment_id: Mapped[int] = mapped_column(ForeignKey("equipment.id", ondelete="CASCADE"), unique=True)
    total_units: Mapped[int] = mapped_column(default=1)

    equipment: Mapped[Equipment] = relationship(back_populates="inventory")

    __table_args__ = (CheckConstraint("total_units >= 0", name="ck_inventory_units_nonneg"),)


class Package(Base):
    __tablename__ = "packages"

    id: Mapped[int] = mapped_column(primary_key=True)
    uuid: Mapped[str] = mapped_column(String(36), unique=True, nullable=False, default=lambda: str(uuid.uuid4()))
    slug: Mapped[str] = mapped_column(String(160), unique=True, index=True, default=_default_slug)
    name: Mapped[str] = mapped_column(String(160), index=True)
    description: Mapped[str] = mapped_column(Text, default="")
    age_category: Mapped[AgeCategory] = mapped_column(enum_col(AgeCategory), index=True)
    price: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    image_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    sort_order: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())  # noqa: E501  # noqa: E501

    items: Mapped[list["PackageItem"]] = relationship(
        back_populates="package", cascade="all, delete-orphan", lazy="selectin", order_by="PackageItem.id"
    )

    __table_args__ = (
        CheckConstraint("price >= 0", name="ck_package_price_nonneg"),
        enum_check("age_category", AgeCategory, "ck_packages_age_category"),
    )

    @property
    def is_bookable(self) -> bool:
        """Check if package is bookable."""
        return bool(self.items) and all(i.equipment.is_active and i.equipment.total_units >= i.quantity for i in self.items)  # noqa: E501


class PackageItem(Base):
    __tablename__ = "package_items"

    id: Mapped[int] = mapped_column(primary_key=True)
    package_id: Mapped[int] = mapped_column(ForeignKey("packages.id", ondelete="CASCADE"), index=True)
    equipment_id: Mapped[int] = mapped_column(ForeignKey("equipment.id", ondelete="RESTRICT"), index=True)
    quantity: Mapped[int] = mapped_column(default=1)

    package: Mapped[Package] = relationship(back_populates="items")
    equipment: Mapped[Equipment] = relationship(lazy="joined")

    __table_args__ = (
        CheckConstraint("quantity > 0", name="ck_package_item_qty_pos"),
        UniqueConstraint("package_id", "equipment_id", name="uq_package_equipment"),
    )

    @property
    def equipment_name(self) -> str:
        return self.equipment.name if self.equipment else ""


class Offer(Base):
    __tablename__ = "offers"

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(160))
    # An offer with a code is NOT applied automatically: the customer must enter the code (BOOK-10).
    code: Mapped[str | None] = mapped_column(String(32), nullable=True, unique=True)
    description: Mapped[str] = mapped_column(Text, default="")
    discount_type: Mapped[DiscountType] = mapped_column(enum_col(DiscountType))
    discount_value: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    applies_to: Mapped[OfferScope] = mapped_column(enum_col(OfferScope), default=OfferScope.ALL)
    max_discount: Mapped[Decimal | None] = mapped_column(Numeric(10, 2), nullable=True)  # cap for percentage offers
    min_subtotal: Mapped[Decimal | None] = mapped_column(Numeric(10, 2), nullable=True)  # noqa: E501
    equipment_id: Mapped[int | None] = mapped_column(
        ForeignKey("equipment.id", ondelete="CASCADE"), nullable=True, index=True
    )
    package_id: Mapped[int | None] = mapped_column(
        ForeignKey("packages.id", ondelete="CASCADE"), nullable=True, index=True
    )
    starts_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    ends_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())  # noqa: E501  # noqa: E501

    __table_args__ = (
        CheckConstraint("discount_value >= 0", name="ck_offer_value_nonneg"),
        enum_check("discount_type", DiscountType, "ck_offers_discount_type"),
        enum_check("applies_to", OfferScope, "ck_offers_applies_to"),
    )
