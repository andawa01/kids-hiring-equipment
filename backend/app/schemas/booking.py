from datetime import date, datetime

from pydantic import BaseModel, EmailStr, Field, field_validator, model_validator

from app.models.booking import BookingStatus, Fulfilment, ItemType, PaymentMethod, PaymentStatus
from app.schemas.catalog import PROMO_CODE_PATTERN, normalize_promo_code
from app.schemas.common import Money, ORMModel


class BookingItemIn(BaseModel):
    equipment_id: int | None = None
    package_id: int | None = None
    quantity: int = Field(default=1, ge=1, le=50)

    @model_validator(mode="after")
    def _exactly_one(self):
        if (self.equipment_id is None) == (self.package_id is None):
            raise ValueError("Each item needs exactly one of equipment_id or package_id.")
        return self


class QuoteRequest(BaseModel):
    items: list[BookingItemIn] = Field(min_length=1, max_length=30)
    start_date: date
    end_date: date
    promo_code: str | None = Field(
        default=None, pattern=PROMO_CODE_PATTERN, description="optional promo code; replaces automatic offers"
    )

    @field_validator("promo_code", mode="before")
    @classmethod
    def _normalise_code(cls, value):
        return normalize_promo_code(value)

    @model_validator(mode="after")
    def _dates(self):
        if self.end_date < self.start_date:
            raise ValueError("end_date cannot be before start_date.")
        return self


class QuoteLineOut(BaseModel):
    item_type: ItemType
    equipment_id: int | None
    package_id: int | None
    name: str
    quantity: int
    unit_price: Money
    line_subtotal: Money
    discount: Money
    line_total: Money
    offer_title: str | None = None


class QuoteOut(BaseModel):
    rental_days: int
    currency: str
    lines: list[QuoteLineOut]
    subtotal: Money
    line_discounts: Money
    booking_discount: Money
    booking_offer_title: str | None = None
    promo_code: str | None = None
    discount_total: Money
    tax_percent: float
    tax: Money
    total: Money


class CustomerIn(BaseModel):
    full_name: str = Field(min_length=2, max_length=120)
    phone: str = Field(min_length=7, max_length=20)
    email: EmailStr | None = None


class BookingCreate(QuoteRequest):
    customer: CustomerIn
    fulfilment: Fulfilment = Fulfilment.PICKUP
    delivery_address: str | None = Field(default=None, max_length=500)
    notes: str | None = Field(default=None, max_length=1000)

    @model_validator(mode="after")
    def _delivery(self):
        if self.fulfilment == Fulfilment.DELIVERY and not (self.delivery_address or "").strip():
            raise ValueError("Please enter a delivery address.")
        return self


# ---- guest actions (reference + phone replace a login) - sent in the BODY, never in the URL (SEC-5)
class LookupIn(BaseModel):
    reference: str = Field(min_length=6, max_length=16)
    phone: str = Field(min_length=7, max_length=20)


class CancelIn(LookupIn):
    reason: str | None = Field(default=None, max_length=300)


class RescheduleIn(LookupIn):
    start_date: date
    end_date: date

    @model_validator(mode="after")
    def _dates(self):
        if self.end_date < self.start_date:
            raise ValueError("end_date cannot be before start_date.")
        return self


class MpesaPayIn(LookupIn):
    amount: Money | None = Field(default=None, gt=0)
    mpesa_phone: str | None = Field(
        default=None,
        min_length=9,
        max_length=20,
        description="Phone to send the M-Pesa prompt to (defaults to the booking phone)",
    )


class BookingItemOut(ORMModel):
    item_type: ItemType
    equipment_id: int | None
    package_id: int | None
    name: str
    quantity: int
    unit_price: Money
    line_subtotal: Money
    discount: Money
    line_total: Money
    offer_title: str | None
    contents: list


class CustomerOut(ORMModel):
    id: int
    full_name: str
    phone: str
    email: str | None


class PaymentOut(ORMModel):
    id: int
    amount: Money
    currency: str
    method: PaymentMethod
    status: PaymentStatus
    provider: str
    reference: str | None
    phone: str | None
    note: str | None
    failure_reason: str | None
    refunded_amount: Money
    refundable_amount: Money
    refunded_at: datetime | None
    recorded_by: str
    received_at: datetime | None
    created_at: datetime


class PaymentStartedOut(BaseModel):
    payment_id: int
    status: PaymentStatus
    message: str


class HistoryOut(ORMModel):
    from_status: str | None
    to_status: str
    changed_by: str
    note: str | None
    created_at: datetime


class BookingPublicOut(ORMModel):
    """What a customer sees when they look up their own booking."""

    reference: str
    status: BookingStatus
    start_date: date
    end_date: date
    rental_days: int
    fulfilment: Fulfilment
    delivery_address: str | None
    hold_expires_at: datetime | None
    items: list[BookingItemOut]
    currency: str
    subtotal: Money
    discount_total: Money
    booking_offer_title: str | None
    promo_code: str | None
    tax_amount: Money
    total_amount: Money
    amount_paid: Money
    balance: Money
    refunded_amount: Money
    refundable_amount: Money
    payment_status: str
    reschedule_count: int
    created_at: datetime


class BookingAdminOut(BookingPublicOut):
    id: int
    customer: CustomerOut
    contact_name: str
    contact_email: str | None
    notes: str | None
    admin_note: str | None
    payments: list[PaymentOut]
    history: list[HistoryOut]


class BookingListItem(ORMModel):
    id: int
    reference: str
    status: BookingStatus
    start_date: date
    end_date: date
    customer: CustomerOut
    contact_name: str
    currency: str
    total_amount: Money
    amount_paid: Money
    balance: Money
    payment_status: str
    hold_expires_at: datetime | None
    created_at: datetime


class DecisionIn(BaseModel):
    note: str | None = Field(default=None, max_length=500)
    override: bool = Field(default=False, description="approve even though the 2-hour hold already ran out")


class PaymentIn(BaseModel):
    amount: Money = Field(gt=0)
    method: PaymentMethod = PaymentMethod.MPESA
    reference: str | None = Field(default=None, max_length=80, description="M-Pesa code / bank reference (must be unique)")  # noqa: E501
    note: str | None = Field(default=None, max_length=500)


class PayOnDeliveryIn(BaseModel):
    """Simulated pay-on-delivery collection. Omit `amount` to settle the whole balance."""

    amount: Money | None = Field(default=None, gt=0)
    method: PaymentMethod = Field(default=PaymentMethod.CASH, description="how the money was handed over")
    reference: str | None = Field(default=None, max_length=80, description="receipt / reference (optional; must be unique)")  # noqa: E501
    note: str | None = Field(default=None, max_length=500)


class RefundIn(BaseModel):
    """Refund all or part of a confirmed payment. Omit `amount` to refund what is left."""

    amount: Money | None = Field(default=None, gt=0)
    reason: str | None = Field(default=None, max_length=300)


class VoidIn(BaseModel):
    reason: str | None = Field(default=None, max_length=300)


class AdminMpesaIn(BaseModel):
    amount: Money | None = Field(default=None, gt=0)
    phone: str | None = Field(default=None, min_length=9, max_length=20)


class CalendarEvent(BaseModel):
    id: int
    reference: str
    status: BookingStatus
    start_date: date
    end_date: date
    customer_name: str
    summary: str

# Phone number normalization for Kenyan numbers

def normalize_ke_phone(phone: str) -> str:
    """Normalize a Kenyan phone number to E.164 format (+254...).
    Accepts raw input like "0712 345 678", "+254712345678", "712345678", etc.
    Returns the number in +254 format.
    """
    cleaned = phone.strip().replace(" ", "").replace("-", "").replace("(", "").replace(")", "")
    if cleaned.startswith("+254"):
        return cleaned
    if cleaned.startswith("254"):
        return "+" + cleaned
    if cleaned.startswith("0"):
        # Kenyan domestic format: 0712 345 678 -> +254712345678
        return "+254" + cleaned[1:]
    if cleaned.startswith("254"):
        return "+" + cleaned
    # Assume it's a local number without leading 0
    return "+254" + cleaned
