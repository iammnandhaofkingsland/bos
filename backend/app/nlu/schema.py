"""What 'understanding' an utterance produces, whichever engine (Claude or rules) produced it."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

ActionType = Literal["sale", "purchase", "expense", "payment_in", "payment_out", "order",
                     "production", "shipment", "stock_adjust", "query", "unknown"]
ACTION_TYPES = list(ActionType.__args__)  # type: ignore[attr-defined]
PaymentMode = Literal["cash", "upi", "credit", "bank"]
QUERY_METRICS = ["sales_today", "profit_today", "outstanding", "party_balance", "low_stock", "stock_level",
                 "cash_today", "orders_pending", "production_status", "fleet_status", "top_items", "expenses_today", "expiring"]


class ParsedItem(BaseModel):
    name: str
    qty: float | None = None
    unit: str | None = None
    unit_price: float | None = None
    amount: float | None = None


class ParsedAction(BaseModel):
    type: ActionType
    party: str | None = None
    items: list[ParsedItem] = Field(default_factory=list)
    amount: float | None = None          # total value stated by the speaker
    paid_amount: float | None = None     # part paid now (partial payment on a sale)
    payment_mode: PaymentMode | None = None
    category: str | None = None          # expense category
    reference: str | None = None         # production order / order reference
    vehicle: str | None = None           # normalised reg no, e.g. KA01AB1234
    location: str | None = None
    status: str | None = None            # shipment status: delivered|dispatched
    direction: Literal["in", "out"] | None = None   # stock_adjust
    metric: str | None = None            # query metric
    subject: str | None = None           # query subject: party or item
    party_native: str | None = None      # the name as written in the speaker's script, for a new customer
    discount: float | None = None        # rupees taken off the total ("discount 10", "50 off")
    days_ago: int | None = None          # 1 = yesterday, 2 = day before yesterday; None = today
    confidence: float = 0.8


class Understanding(BaseModel):
    language: str = "en"
    actions: list[ParsedAction] = Field(default_factory=list)
    engine: str = "rules"
    normalized: str = ""
    notes: str | None = None


def _nullable(schema: dict) -> dict:
    return {"anyOf": [schema, {"type": "null"}]}


def understanding_json_schema() -> dict:
    """JSON schema for Claude structured outputs: every key required, optional values nullable,
    additionalProperties false on every object (an API requirement)."""
    item = {
        "type": "object",
        "properties": {
            "name": {"type": "string", "description": "Item name in English/Latin script, as close to a known item as possible"},
            "qty": _nullable({"type": "number"}),
            "unit": _nullable({"type": "string", "description": "kg, g, l, ml, bag, crate, carton, box, packet, bottle, pcs, dozen, m, strip, quintal, ton"}),
            "unit_price": _nullable({"type": "number"}),
            "amount": _nullable({"type": "number"}),
        },
        "required": ["name", "qty", "unit", "unit_price", "amount"],
        "additionalProperties": False,
    }
    action = {
        "type": "object",
        "properties": {
            "type": {"type": "string", "enum": [t for t in ACTION_TYPES if t != "unknown"] + ["unknown"]},
            "party": _nullable({"type": "string", "description": "Customer/supplier name in Latin script"}),
            "items": {"type": "array", "items": item},
            "amount": _nullable({"type": "number", "description": "Total rupees stated by the speaker"}),
            "paid_amount": _nullable({"type": "number"}),
            "payment_mode": _nullable({"type": "string", "enum": ["cash", "upi", "credit", "bank"]}),
            "category": _nullable({"type": "string"}),
            "reference": _nullable({"type": "string"}),
            "vehicle": _nullable({"type": "string", "description": "Vehicle registration without spaces, e.g. KA01AB1234"}),
            "location": _nullable({"type": "string"}),
            "status": _nullable({"type": "string"}),
            "direction": _nullable({"type": "string", "enum": ["in", "out"]}),
            "metric": _nullable({"type": "string", "enum": QUERY_METRICS}),
            "subject": _nullable({"type": "string"}),
            "discount": _nullable({"type": "number", "description": "Rupees taken off the total, when a discount was said"}),
            "days_ago": _nullable({"type": "integer", "description": "1 when it happened yesterday, 2 the day before; null for today"}),
            "confidence": {"type": "number", "description": "0.0-1.0: how sure you are about this action"},
        },
        "required": ["type", "party", "items", "amount", "paid_amount", "payment_mode", "category", "reference",
                     "vehicle", "location", "status", "direction", "metric", "subject", "discount", "days_ago", "confidence"],
        "additionalProperties": False,
    }
    return {
        "type": "object",
        "properties": {
            "language": {"type": "string", "description": "Language the user spoke: en, hi, kn, ta, te, ml, mr or bn"},
            "actions": {"type": "array", "items": action},
            "notes": _nullable({"type": "string"}),
        },
        "required": ["language", "actions", "notes"],
        "additionalProperties": False,
    }
