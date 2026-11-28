"""BOS data model. Every business-owned row carries business_id (multi-tenant).

Money is Numeric(14,2) and quantities Numeric(14,3); both surface as Decimal in Python
and are converted to float only at the API boundary.
"""
from __future__ import annotations

import uuid
from datetime import date, datetime, timezone
from decimal import Decimal

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base

JSONType = JSON().with_variant(JSONB(), "postgresql")
Money = Numeric(14, 2)
Qty = Numeric(14, 3)


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def new_id() -> uuid.UUID:
    return uuid.uuid4()


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc, index=True)


# --------------------------------------------------------------------------- identity
class User(TimestampMixin, Base):
    __tablename__ = "users"
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_id)
    phone: Mapped[str] = mapped_column(String(15), unique=True, index=True)
    name: Mapped[str | None] = mapped_column(String(120))
    preferred_language: Mapped[str] = mapped_column(String(8), default="en")
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    memberships: Mapped[list[Membership]] = relationship(back_populates="user", cascade="all, delete-orphan")


class Session(TimestampMixin, Base):
    __tablename__ = "sessions"
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_id)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    refresh_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    user_agent: Mapped[str | None] = mapped_column(String(255))


class Business(TimestampMixin, Base):
    __tablename__ = "businesses"
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_id)
    name: Mapped[str] = mapped_column(String(160))
    type: Mapped[str] = mapped_column(String(32))          # see app.services.catalog.BUSINESS_TYPES
    language: Mapped[str] = mapped_column(String(8), default="en")
    city: Mapped[str | None] = mapped_column(String(80))
    owner_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    settings: Mapped[dict] = mapped_column(JSONType, default=dict)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)


class Membership(TimestampMixin, Base):
    __tablename__ = "memberships"
    __table_args__ = (UniqueConstraint("user_id", "business_id", name="uq_membership"),)
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_id)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    business_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("businesses.id", ondelete="CASCADE"), index=True)
    role: Mapped[str] = mapped_column(String(20), default="owner")   # owner|manager|staff|salesman|supervisor|driver
    user: Mapped[User] = relationship(back_populates="memberships")
    business: Mapped[Business] = relationship()


# --------------------------------------------------------------------------- master data
class Party(TimestampMixin, Base):
    """A customer or supplier. balance > 0: they owe us (receivable). balance < 0: we owe them."""
    __tablename__ = "parties"
    __table_args__ = (Index("ix_party_business_name", "business_id", "name"),)
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_id)
    business_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("businesses.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(160))
    kind: Mapped[str] = mapped_column(String(12), default="customer")   # customer | supplier
    phone: Mapped[str | None] = mapped_column(String(15))
    aliases: Mapped[list] = mapped_column(JSONType, default=list)
    balance: Mapped[Decimal] = mapped_column(Money, default=Decimal("0"))
    credit_limit: Mapped[Decimal | None] = mapped_column(Money)
    gstin: Mapped[str | None] = mapped_column(String(15))           # a registered buyer or supplier
    state_code: Mapped[str | None] = mapped_column(String(2))       # place of supply
    last_activity_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Item(TimestampMixin, Base):
    __tablename__ = "items"
    __table_args__ = (Index("ix_item_business_name", "business_id", "name"),)
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_id)
    business_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("businesses.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(160))
    aliases: Mapped[list] = mapped_column(JSONType, default=list)
    unit: Mapped[str] = mapped_column(String(16), default="pcs")
    category: Mapped[str | None] = mapped_column(String(60))
    sale_price: Mapped[Decimal | None] = mapped_column(Money)
    cost_price: Mapped[Decimal | None] = mapped_column(Money)
    stock_qty: Mapped[Decimal] = mapped_column(Qty, default=Decimal("0"))
    reserved_qty: Mapped[Decimal] = mapped_column(Qty, default=Decimal("0"))
    reorder_level: Mapped[Decimal] = mapped_column(Qty, default=Decimal("0"))
    pack_size: Mapped[Decimal] = mapped_column(Qty, default=Decimal("1"))
    meta: Mapped[dict] = mapped_column(JSONType, default=dict)      # batch, expiry, brand...
    hsn: Mapped[str | None] = mapped_column(String(8))              # GST: HSN or SAC code
    gst_rate: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))  # GST: rate in %


# --------------------------------------------------------------------------- money
class Transaction(TimestampMixin, Base):
    __tablename__ = "transactions"
    # a GST invoice / credit-note number is used once per business (empty numbers are allowed many times)
    __table_args__ = (Index("ix_txn_business_created", "business_id", "created_at"),
                      Index("uq_txn_business_invoice", "business_id", "invoice_no", unique=True))
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_id)
    business_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("businesses.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(16))       # sale|purchase|expense|payment_in|payment_out
    party_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("parties.id"), index=True)
    total: Mapped[Decimal] = mapped_column(Money, default=Decimal("0"))
    paid: Mapped[Decimal] = mapped_column(Money, default=Decimal("0"))
    cost_total: Mapped[Decimal] = mapped_column(Money, default=Decimal("0"))   # COGS snapshot for sales
    mode: Mapped[str] = mapped_column(String(12), default="cash")            # cash|upi|credit|bank|card
    category: Mapped[str | None] = mapped_column(String(60))                  # expenses
    note: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(10), default="posted")         # posted|void
    command_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, index=True)
    created_by: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    voided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    invoice_no: Mapped[str | None] = mapped_column(String(16))      # GST tax invoice number (sales)
    lines: Mapped[list[TransactionLine]] = relationship(cascade="all, delete-orphan", lazy="selectin")


class TransactionLine(Base):
    __tablename__ = "transaction_lines"
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_id)
    transaction_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("transactions.id", ondelete="CASCADE"), index=True)
    item_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("items.id"))
    description: Mapped[str] = mapped_column(String(200))
    qty: Mapped[Decimal] = mapped_column(Qty, default=Decimal("1"))
    unit: Mapped[str | None] = mapped_column(String(16))
    unit_price: Mapped[Decimal] = mapped_column(Money, default=Decimal("0"))
    amount: Mapped[Decimal] = mapped_column(Money, default=Decimal("0"))
    cost_amount: Mapped[Decimal] = mapped_column(Money, default=Decimal("0"))
    hsn: Mapped[str | None] = mapped_column(String(8))              # GST rate and code as at the sale
    gst_rate: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))


class LedgerEntry(TimestampMixin, Base):
    """The khata. debit raises what the party owes us; credit lowers it."""
    __tablename__ = "ledger_entries"
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_id)
    business_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("businesses.id", ondelete="CASCADE"), index=True)
    party_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("parties.id", ondelete="CASCADE"), index=True)
    transaction_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("transactions.id"))
    direction: Mapped[str] = mapped_column(String(6))        # debit | credit
    amount: Mapped[Decimal] = mapped_column(Money)
    balance_after: Mapped[Decimal] = mapped_column(Money)
    note: Mapped[str | None] = mapped_column(String(200))


class StockMovement(TimestampMixin, Base):
    __tablename__ = "stock_movements"
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_id)
    business_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("businesses.id", ondelete="CASCADE"), index=True)
    item_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("items.id", ondelete="CASCADE"), index=True)
    qty_delta: Mapped[Decimal] = mapped_column(Qty)          # on-hand change (reserve moves reserved_qty instead)
    kind: Mapped[str] = mapped_column(String(12))            # sale|purchase|adjust|production|reserve|release|delivery
    transaction_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    ref_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    stock_after: Mapped[Decimal | None] = mapped_column(Qty)


# --------------------------------------------------------------------------- wholesale
class Order(TimestampMixin, Base):
    __tablename__ = "orders"
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_id)
    business_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("businesses.id", ondelete="CASCADE"), index=True)
    party_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("parties.id"))
    number: Mapped[str] = mapped_column(String(32))
    invoice_number: Mapped[str | None] = mapped_column(String(32))
    status: Mapped[str] = mapped_column(String(16), default="confirmed")   # confirmed|dispatched|delivered|cancelled
    total: Mapped[Decimal] = mapped_column(Money, default=Decimal("0"))
    transaction_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    command_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    lines: Mapped[list[OrderLine]] = relationship(cascade="all, delete-orphan", lazy="selectin")


class OrderLine(Base):
    __tablename__ = "order_lines"
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_id)
    order_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("orders.id", ondelete="CASCADE"), index=True)
    item_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("items.id"))
    description: Mapped[str] = mapped_column(String(200))
    qty: Mapped[Decimal] = mapped_column(Qty)
    unit: Mapped[str | None] = mapped_column(String(16))
    unit_price: Mapped[Decimal] = mapped_column(Money, default=Decimal("0"))
    amount: Mapped[Decimal] = mapped_column(Money, default=Decimal("0"))
    short_qty: Mapped[Decimal] = mapped_column(Qty, default=Decimal("0"))    # could not be reserved


class Delivery(TimestampMixin, Base):
    __tablename__ = "deliveries"
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_id)
    business_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("businesses.id", ondelete="CASCADE"), index=True)
    order_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("orders.id", ondelete="CASCADE"), index=True)
    status: Mapped[str] = mapped_column(String(16), default="queued")    # queued|dispatched|delivered
    sequence: Mapped[int] = mapped_column(Integer, default=0)
    updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


# --------------------------------------------------------------------------- manufacturing
class ProductionOrder(TimestampMixin, Base):
    __tablename__ = "production_orders"
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_id)
    business_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("businesses.id", ondelete="CASCADE"), index=True)
    reference: Mapped[str] = mapped_column(String(120))
    item_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("items.id"))
    target_qty: Mapped[Decimal] = mapped_column(Qty, default=Decimal("0"))
    completed_qty: Mapped[Decimal] = mapped_column(Qty, default=Decimal("0"))
    daily_target: Mapped[Decimal | None] = mapped_column(Qty)
    due_date: Mapped[date | None] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(16), default="in_progress")   # in_progress|completed


class ProductionLog(TimestampMixin, Base):
    __tablename__ = "production_logs"
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_id)
    business_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("businesses.id", ondelete="CASCADE"), index=True)
    production_order_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("production_orders.id", ondelete="CASCADE"), index=True)
    qty: Mapped[Decimal] = mapped_column(Qty)
    command_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)


# --------------------------------------------------------------------------- logistics
class Vehicle(TimestampMixin, Base):
    __tablename__ = "vehicles"
    __table_args__ = (UniqueConstraint("business_id", "reg_no", name="uq_vehicle_reg"),)
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_id)
    business_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("businesses.id", ondelete="CASCADE"), index=True)
    reg_no: Mapped[str] = mapped_column(String(16))      # normalised: KA01AB1234
    kind: Mapped[str] = mapped_column(String(30), default="truck")
    driver_name: Mapped[str | None] = mapped_column(String(80))


class Trip(TimestampMixin, Base):
    __tablename__ = "trips"
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_id)
    business_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("businesses.id", ondelete="CASCADE"), index=True)
    vehicle_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("vehicles.id", ondelete="CASCADE"), index=True)
    party_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("parties.id"))
    order_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("orders.id"))
    origin: Mapped[str | None] = mapped_column(String(80))
    destination: Mapped[str | None] = mapped_column(String(80))
    status: Mapped[str] = mapped_column(String(16), default="in_transit")   # scheduled|in_transit|delivered
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    freight: Mapped[Decimal | None] = mapped_column(Money)


# --------------------------------------------------------------------------- collections
class Reminder(TimestampMixin, Base):
    __tablename__ = "reminders"
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_id)
    business_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("businesses.id", ondelete="CASCADE"), index=True)
    party_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("parties.id", ondelete="CASCADE"), index=True)
    amount: Mapped[Decimal] = mapped_column(Money)
    channel: Mapped[str] = mapped_column(String(12), default="whatsapp")
    message: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(12), default="prepared")   # prepared|sent


# --------------------------------------------------------------------------- voice + agents
class VoiceCommand(TimestampMixin, Base):
    __tablename__ = "voice_commands"
    __table_args__ = (Index("ix_cmd_business_created", "business_id", "created_at"),)
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_id)
    business_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("businesses.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    channel: Mapped[str] = mapped_column(String(12), default="text")       # wispr|mic|text|whatsapp|api
    transcript: Mapped[str] = mapped_column(Text)
    normalized: Mapped[str | None] = mapped_column(Text)
    language: Mapped[str | None] = mapped_column(String(10))
    engine: Mapped[str | None] = mapped_column(String(10))                  # claude|rules
    confidence: Mapped[float | None] = mapped_column()
    understanding: Mapped[dict] = mapped_column(JSONType, default=dict)
    plan: Mapped[list] = mapped_column(JSONType, default=list)
    status: Mapped[str] = mapped_column(String(20), default="received")    # executed|needs_confirmation|answered|cancelled|undone|failed|not_understood
    reply_text: Mapped[str | None] = mapped_column(Text)
    reply_language: Mapped[str | None] = mapped_column(String(8))
    cards: Mapped[list] = mapped_column(JSONType, default=list)
    trace: Mapped[list] = mapped_column(JSONType, default=list)
    effects: Mapped[list] = mapped_column(JSONType, default=list)
    latency_ms: Mapped[int | None] = mapped_column(Integer)
    executed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    undone_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class AuditLog(Base):
    """Append-only, hash-chained per business: hash = sha256(prev_hash || canonical payload)."""
    __tablename__ = "audit_log"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    business_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("businesses.id", ondelete="CASCADE"), index=True)
    actor_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    action: Mapped[str] = mapped_column(String(40))
    entity: Mapped[str] = mapped_column(String(30))
    entity_id: Mapped[str | None] = mapped_column(String(64))
    payload: Mapped[dict] = mapped_column(JSONType, default=dict)
    prev_hash: Mapped[str] = mapped_column(String(64))
    hash: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)


# --------------------------------------------------------------------------- UPI payments read from messages
class PaymentSignal(TimestampMixin, Base):
    """One UPI credit BOS read from a bank SMS, a merchant-app notification, or a message the owner pasted.

    Only credits are ever stored, and only in masked form (no balance, no full account number, no phone number).
    source: bank | merchant | settlement. status: recorded | waiting | matched | review | ignored | info.
    'verified' is True when a merchant notification was matched to the bank's own message for the same money."""
    __tablename__ = "payment_signals"
    __table_args__ = (UniqueConstraint("business_id", "fingerprint", name="uq_payment_fp"),
                      Index("ix_paysig_business_received", "business_id", "received_at"))
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_id)
    business_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("businesses.id", ondelete="CASCADE"), index=True)
    device_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    source: Mapped[str] = mapped_column(String(12))              # bank | merchant | settlement
    channel: Mapped[str] = mapped_column(String(12), default="sms")   # sms | notification | paste | shortcut | aa
    amount: Mapped[Decimal] = mapped_column(Money)
    payer_name: Mapped[str | None] = mapped_column(String(120))
    payer_vpa: Mapped[str | None] = mapped_column(String(120))
    ref: Mapped[str | None] = mapped_column(String(20), index=True)
    bank: Mapped[str | None] = mapped_column(String(40))
    provider: Mapped[str | None] = mapped_column(String(20))
    account_last4: Mapped[str | None] = mapped_column(String(4))
    masked_text: Mapped[str] = mapped_column(Text)
    fingerprint: Mapped[str] = mapped_column(String(32))
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)
    status: Mapped[str] = mapped_column(String(10), default="waiting")
    verified: Mapped[bool] = mapped_column(Boolean, default=False)
    matched_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)     # the other half of a merchant + bank pair
    kind: Mapped[str | None] = mapped_column(String(12))           # sale | payment_in | mixed (once recorded)
    party_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    command_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class PaymentDevice(TimestampMixin, Base):
    """A phone allowed to send payment messages to this business. Only a hash of its token is stored."""
    __tablename__ = "payment_devices"
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_id)
    business_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("businesses.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(String(60), default="My phone")
    kind: Mapped[str] = mapped_column(String(12), default="android")    # android | iphone | other
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


# --------------------------------------------------------------------------- GST returns prepared by the agent
class GstReturn(TimestampMixin, Base):
    """One return for one period: GSTR1, IFF, GSTR3B or CMP08.

    status: draft (prepared, may have issues) -> approved (owner said yes; data fingerprint frozen) ->
    otp_sent (GST system sent the owner an EVC code) -> filed (ARN received). needs_payment: GSTR-3B with tax
    to pay in cash first. failed: the GST system refused; error says why. A change to the period's sales after
    approval sends it back to draft."""
    __tablename__ = "gst_returns"
    __table_args__ = (UniqueConstraint("business_id", "form", "period", name="uq_gst_return"),)
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_id)
    business_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("businesses.id", ondelete="CASCADE"), index=True)
    form: Mapped[str] = mapped_column(String(8))
    period: Mapped[str] = mapped_column(String(8))                 # 2026-10 or 2026-Q3
    gstin: Mapped[str] = mapped_column(String(15))
    status: Mapped[str] = mapped_column(String(14), default="draft")
    payload: Mapped[dict] = mapped_column(JSONType, default=dict)  # exactly what is sent to the GST system
    summary: Mapped[dict] = mapped_column(JSONType, default=dict)  # totals and tables for the screen
    issues: Mapped[list] = mapped_column(JSONType, default=list)
    fingerprint: Mapped[str] = mapped_column(String(64), default="")
    due_on: Mapped[date | None] = mapped_column(Date)
    prepared_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    approved_by: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    approved_fingerprint: Mapped[str | None] = mapped_column(String(64))
    provider: Mapped[str | None] = mapped_column(String(20))
    provider_ref: Mapped[str | None] = mapped_column(String(80))
    arn: Mapped[str | None] = mapped_column(String(30))
    filed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    error: Mapped[str | None] = mapped_column(Text)
