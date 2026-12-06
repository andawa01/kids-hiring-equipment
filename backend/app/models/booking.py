import enum
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    JSON,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base, enum_check, enum_col


class BookingStatus(enum.StrEnum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    CANCELLED = "cancelled"
    EXPIRED = "expired"
    COMPLETED = "completed"


class Fulfilment(enum.StrEnum):
    PICKUP = "pickup"
    DELIVERY = "delivery"


class ItemType(enum.StrEnum):
    EQUIPMENT = "equipment"
    PACKAGE = "package"


class PaymentMethod(enum.StrEnum):
    MPESA = "mpesa"
    CASH = "cash"
    BANK = "bank"
    OTHER = "other"


class PaymentStatus(enum.StrEnum):
    PENDING = "pending"  # waiting for the customer to approve an M-Pesa prompt
    CONFIRMED = "confirmed"  # money received
    FAILED = "failed"  # customer cancelled / timed out / wrong PIN
    VOIDED = "voided"  # recorded by mistake, cancelled by an admin


class Customer(Base):
    __tablename__ = "customers"

    id: Mapped[int] = mapped_column(primary_key=True)
    full_name: Mapped[str] = mapped_column(String(120))
    phone: Mapped[str] = mapped_column(String(32), unique=True)  # normalised +254..., one customer per phone (BOOK-4)
    email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    anonymised_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())  # fmt: off  # fmt: off  # fmt: off  # noqa: E501


class Booking(Base):
    __tablename__ = "bookings"

    id: Mapped[int] = mapped_column(primary_key=True)
    reference: Mapped[str] = mapped_column(String(16), unique=True, index=True)
    customer_id: Mapped[int] = mapped_column(ForeignKey("customers.id", ondelete="RESTRICT"), index=True)
    # what the customer typed for THIS booking (the customer record is never overwritten - BOOK-5)
    contact_name: Mapped[str] = mapped_column(String(120), default="", server_default="")
    contact_email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    start_date: Mapped[date] = mapped_column(Date)
    end_date: Mapped[date] = mapped_column(Date)  # inclusive: the last day the customer has the items
    status: Mapped[BookingStatus] = mapped_column(enum_col(BookingStatus), default=BookingStatus.PENDING)
    hold_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    fulfilment: Mapped[Fulfilment] = mapped_column(enum_col(Fulfilment), default=Fulfilment.PICKUP)
    delivery_address: Mapped[str | None] = mapped_column(Text, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    admin_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    rental_days: Mapped[int] = mapped_column(default=1)
    currency: Mapped[str] = mapped_column(String(3), default="KES", server_default="KES")
    subtotal: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=0)
    discount_total: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=0)
    booking_discount: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=0, server_default="0")
    # Offer snapshots: the title is what the customer agreed to; the id lets admin report redemptions.
    booking_offer_id: Mapped[int | None] = mapped_column(
        ForeignKey("offers.id", ondelete="SET NULL"), nullable=True, index=True
    )
    booking_offer_title: Mapped[str | None] = mapped_column(String(160), nullable=True)
    promo_code: Mapped[str | None] = mapped_column(String(32), nullable=True)  # the code the customer typed
    tax_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=0, server_default="0")
    total_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=0)
    reschedule_count: Mapped[int] = mapped_column(default=0, server_default="0")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())  # fmt: off  # fmt: off  # fmt: off  # noqa: E501

    customer: Mapped[Customer] = relationship(lazy="joined")
    items: Mapped[list["BookingItem"]] = relationship(
        back_populates="booking", cascade="all, delete-orphan", lazy="selectin", order_by="BookingItem.id"
    )
    history: Mapped[list["BookingStatusHistory"]] = relationship(
        back_populates="booking", cascade="all, delete-orphan", lazy="selectin", order_by="BookingStatusHistory.id"
    )
    payments: Mapped[list["Payment"]] = relationship(
        back_populates="booking", cascade="all, delete-orphan", lazy="selectin", order_by="Payment.id"
    )
    demand: Mapped[list["BookingDemand"]] = relationship(
        back_populates="booking",
        cascade="all, delete-orphan",
        lazy="select"
    )

    __table_args__ = (
        CheckConstraint("end_date >= start_date", name="ck_booking_dates"),
        enum_check("status", BookingStatus, "ck_bookings_status"),
        enum_check("fulfilment", Fulfilment, "ck_bookings_fulfilment"),
        Index("ix_bookings_status_dates", "status", "start_date", "end_date"),
        Index("ix_bookings_created", "created_at"),
    )

    @property
    def amount_paid(self) -> Decimal:
        return sum(
            (p.amount - p.refunded_amount for p in self.payments if p.status == PaymentStatus.CONFIRMED),
            Decimal("0.00"),
        )

    @property
    def balance(self) -> Decimal:
        return self.total_amount - self.amount_paid

    @property
    def refunded_amount(self) -> Decimal:
        return sum((p.refunded_amount for p in self.payments), Decimal("0.00"))

    @property
    def refundable_amount(self) -> Decimal:
        return sum((p.refundable_amount for p in self.payments), Decimal("0.00"))

    @property
    def payment_status(self) -> str:
        paid, total = self.amount_paid, self.total_amount
        if paid <= 0:
            return "unpaid" if total > 0 else "paid"
        if paid < total:
            return "partial"
        return "paid" if paid == total else "overpaid"


class BookingItem(Base):
    """One line of a booking. Prices and package contents are COPIED here at
    booking time, so later price/package edits never change an existing booking."""

    __tablename__ = "booking_items"

    id: Mapped[int] = mapped_column(primary_key=True)
    booking_id: Mapped[int] = mapped_column(ForeignKey("bookings.id", ondelete="CASCADE"), index=True)
    item_type: Mapped[ItemType] = mapped_column(enum_col(ItemType))
    equipment_id: Mapped[int | None] = mapped_column(
        ForeignKey("equipment.id", ondelete="SET NULL"),
        nullable=True,
        index=True
    )
    package_id: Mapped[int | None] = mapped_column(
        ForeignKey("packages.id", ondelete="SET NULL"),
        nullable=True,
        index=True
    )
    name: Mapped[str] = mapped_column(String(160))
    quantity: Mapped[int] = mapped_column(default=1)
    unit_price: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    line_subtotal: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    discount: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=0)
    line_total: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    offer_id: Mapped[int | None] = mapped_column(
        ForeignKey("offers.id", ondelete="SET NULL"), nullable=True, index=True
    )
    offer_title: Mapped[str | None] = mapped_column(String(160), nullable=True)
    # For packages: [{"equipment_id": 1, "name": "...", "quantity": 2}, ...] as agreed at booking time
    contents: Mapped[list] = mapped_column(JSON, default=list)

    booking: Mapped[Booking] = relationship(back_populates="items")

    __table_args__ = (
        CheckConstraint("quantity > 0", name="ck_booking_item_qty_pos"),
        enum_check("item_type", ItemType, "ck_booking_items_item_type"),
    )


class BookingDemand(Base):
    """How many units of each piece of equipment a booking needs (packages already expanded).
    A plain, indexed table so availability is computed with one small SQL query instead of
    loading and expanding every overlapping booking (BOOK-14 / PERF-3)."""

    __tablename__ = "booking_demand"

    id: Mapped[int] = mapped_column(primary_key=True)
    booking_id: Mapped[int] = mapped_column(ForeignKey("bookings.id", ondelete="CASCADE"), index=True)
    equipment_id: Mapped[int] = mapped_column(ForeignKey("equipment.id", ondelete="CASCADE"), index=True)
    quantity: Mapped[int] = mapped_column()

    booking: Mapped[Booking] = relationship(back_populates="demand")

    __table_args__ = (
        CheckConstraint("quantity > 0", name="ck_booking_demand_qty_pos"),
        UniqueConstraint("booking_id", "equipment_id", name="uq_booking_demand"),
    )


class BookingStatusHistory(Base):
    __tablename__ = "booking_status_history"

    id: Mapped[int] = mapped_column(primary_key=True)
    booking_id: Mapped[int] = mapped_column(ForeignKey("bookings.id", ondelete="CASCADE"), index=True)
    from_status: Mapped[str | None] = mapped_column(String(20), nullable=True)
    to_status: Mapped[str] = mapped_column(String(20))
    changed_by: Mapped[str] = mapped_column(String(120), default="customer")
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    booking: Mapped[Booking] = relationship(back_populates="history")


class Payment(Base):
    __tablename__ = "payments"

    id: Mapped[int] = mapped_column(primary_key=True)
    booking_id: Mapped[int] = mapped_column(ForeignKey("bookings.id", ondelete="CASCADE"), index=True)
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    currency: Mapped[str] = mapped_column(String(3), default="KES", server_default="KES")
    method: Mapped[PaymentMethod] = mapped_column(enum_col(PaymentMethod), default=PaymentMethod.MPESA)
    status: Mapped[PaymentStatus] = mapped_column(
        enum_col(PaymentStatus), default=PaymentStatus.CONFIRMED, server_default="confirmed"
    )
    provider: Mapped[str] = mapped_column(String(20), default="manual", server_default="manual")  # manual | mpesa_stk
    reference: Mapped[str | None] = mapped_column(String(80), nullable=True)  # M-Pesa receipt / bank ref
    checkout_request_id: Mapped[str | None] = mapped_column(String(100), nullable=True, unique=True)
    merchant_request_id: Mapped[str | None] = mapped_column(String(100), nullable=True)
    phone: Mapped[str | None] = mapped_column(String(32), nullable=True)
    idempotency_key: Mapped[str | None] = mapped_column(String(80), nullable=True, unique=True)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    failure_reason: Mapped[str | None] = mapped_column(String(255), nullable=True)
    raw_callback: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    refunded_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=0, server_default="0")
    refunded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    recorded_by: Mapped[str] = mapped_column(String(120), default="")
    received_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())  # fmt: off  # fmt: off  # fmt: off  # noqa: E501

    booking: Mapped[Booking] = relationship(back_populates="payments")

    @property
    def refundable_amount(self) -> Decimal:
        if self.status != PaymentStatus.CONFIRMED:
            return Decimal("0.00")
        return max(self.amount - self.refunded_amount, Decimal("0.00"))

    __table_args__ = (
        CheckConstraint("amount > 0", name="ck_payment_amount_pos"),
        CheckConstraint("refunded_amount >= 0 AND refunded_amount <= amount", name="ck_payment_refund_bounds"),
        enum_check("method", PaymentMethod, "ck_payments_method"),
        enum_check("status", PaymentStatus, "ck_payments_status"),
        # the same M-Pesa code can never be recorded twice (DB-7)
        UniqueConstraint("method", "reference", name="uq_payment_method_reference"),
    )
