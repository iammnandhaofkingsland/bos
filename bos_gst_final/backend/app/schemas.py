from __future__ import annotations

from pydantic import BaseModel, Field


class OtpRequest(BaseModel):
    phone: str


class OtpVerify(BaseModel):
    phone: str
    otp: str = Field(min_length=4, max_length=8)
    name: str | None = None
    language: str | None = None


class RefreshIn(BaseModel):
    refresh_token: str


class MeUpdate(BaseModel):
    name: str | None = None
    preferred_language: str | None = None


class BusinessIn(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    type: str
    language: str = "en"
    city: str | None = None
    sample_data: bool = True
    # how a new business starts: "sample" (a month of made-up history to explore), "starter" (the usual items for
    # this trade, with prices, zero stock, no customers, no history) or "empty" (nothing at all)
    start: str | None = None


class DemoBootstrap(BaseModel):
    types: list[str] | None = None
    language: str | None = None


class MemberIn(BaseModel):
    phone: str
    role: str = "staff"


class CommandIn(BaseModel):
    text: str = Field(min_length=1, max_length=2000)
    channel: str = "text"          # wispr | mic | text | whatsapp | api
    language: str | None = None


class ConfirmIn(BaseModel):
    amount: float | None = None
    party: str | None = None


class SpeakIn(BaseModel):
    text: str = Field(min_length=1, max_length=4500)
    language: str = "en"


class ItemIn(BaseModel):
    name: str
    unit: str = "pcs"
    sale_price: float | None = None
    cost_price: float | None = None
    stock: float = 0
    reorder_level: float = 0
    category: str | None = None


class ItemPatch(BaseModel):
    name: str | None = None
    unit: str | None = None
    sale_price: float | None = None
    cost_price: float | None = None
    reorder_level: float | None = None
    stock: float | None = None


class ItemMerge(BaseModel):
    into: str      # the item id that keeps the stock and the name


class PartyIn(BaseModel):
    name: str
    kind: str = "customer"
    phone: str | None = None
    credit_limit: float | None = None


class RemindIn(BaseModel):
    language: str | None = None
