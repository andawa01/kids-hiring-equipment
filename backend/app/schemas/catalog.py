from datetime import date
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

class EquipmentAvailability(BaseModel):
    pass

from app.models.catalog import AgeCategory, Package
from app.schemas.booking import normalize_ke_phone


class EquipmentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    name: str
    slug: str
    description: str
    image_url: str | None
    category: str | None
    price_per_day: Decimal


class PackageItemOut(BaseModel):
    equipment_id: UUID
    name: str
    quantity: int


class PackageOut(BaseModel):
    id: UUID
    name: str
    description: str
    age_category: str
    price: Decimal
    items: list[PackageItemOut]


class AdminPackageOut(PackageOut):
    is_active: bool


class PackageItemIn(BaseModel):
    equipment_id: UUID
    quantity: int = Field(default=1, ge=1, le=50)


class PackageCreate(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    description: str = ""
    age_category: AgeCategory
    price: Decimal = Field(ge=0)
    is_active: bool = True
    items: list[PackageItemIn] = Field(min_length=1)


class PackageUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=200)
    description: str | None = None
    age_category: AgeCategory | None = None
    price: Decimal | None = Field(default=None, ge=0)
    is_active: bool | None = None


class PackageItemUpdate(BaseModel):
    quantity: int = Field(ge=1, le=50)


def package_to_out(p: Package, *, admin: bool = False) -> PackageOut | AdminPackageOut:
    items = [
        PackageItemOut(equipment_id=i.equipment_id, name=i.equipment.name, quantity=i.quantity)
        for i in p.items
    ]
    if admin:
        return AdminPackageOut(
            id=p.id, name=p.name, description=p.description, age_category=p.age_category,
            price=p.price, items=items, is_active=p.is_active,
        )
    return PackageOut(
        id=p.id, name=p.name, description=p.description, age_category=p.age_category,
        price=p.price, items=items,
    )


class OfferOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    title: str
    description: str
    discount_type: str
    discount_value: Decimal
    starts_on: date | None
    ends_on: date | None


class AdminOfferOut(OfferOut):
    is_active: bool


class OfferCreate(BaseModel):
    title: str = Field(min_length=2, max_length=200)
    description: str = ""
    discount_type: Literal["percent", "fixed"] = "percent"
    discount_value: Decimal = Field(gt=0)
    starts_on: date | None = None
    ends_on: date | None = None
    is_active: bool = True


class OfferUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=2, max_length=200)
    description: str | None = None
    discount_type: Literal["percent", "fixed"] | None = None
    discount_value: Decimal | None = Field(default=None, gt=0)
    starts_on: date | None = None
    ends_on: date | None = None
    is_active: bool | None = None


class TransportOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    name: str
    phone: str
    area: str | None
    type: str


class AdminTransportOut(TransportOut):
    is_active: bool


class TransportCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    phone: str
    area: str | None = Field(default=None, max_length=200)
    type: Literal["driver", "boda"] = "driver"
    is_active: bool = True

    @field_validator("phone")
    @classmethod
    def _phone(cls, v: str) -> str:
        return normalize_ke_phone(v)


class TransportUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    phone: str | None = None
    area: str | None = Field(default=None, max_length=200)
    type: Literal["driver", "boda"] | None = None
    is_active: bool | None = None

    @field_validator("phone")
    @classmethod
    def _phone(cls, v: str | None) -> str | None:
        return normalize_ke_phone(v) if v is not None else v


class DayAvailability(BaseModel):
    date: date
    available: int


class SettingUpdate(BaseModel):
    value: str = Field(max_length=500)


class SettingOut(BaseModel):
    key: str
    value: str


# ---- admin inputs ----
class EquipmentCreate(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    description: str = ""
    image_url: str | None = None
    category: str | None = None
    price_per_day: Decimal = Field(ge=0)
    total_quantity: int = Field(ge=0, default=1)


class EquipmentUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=200)
    description: str | None = None
    image_url: str | None = None
    category: str | None = None
    price_per_day: Decimal | None = Field(default=None, ge=0)
    is_active: bool | None = None


class InventoryUpdate(BaseModel):
    total_quantity: int = Field(ge=0)


class LoginIn(BaseModel):
    email: str
    password: str
