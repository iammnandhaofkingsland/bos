"""What the understanding layer is told about this business so it can ground names."""
from __future__ import annotations

import uuid
from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Business, Item, Party, ProductionOrder, Vehicle
from app.services.catalog import BUSINESS_TYPES


@dataclass
class Vocabulary:
    business_name: str
    business_type: str
    business_label: str
    city: str | None
    parties: list[dict] = field(default_factory=list)
    items: list[dict] = field(default_factory=list)
    vehicles: list[str] = field(default_factory=list)
    production_refs: list[str] = field(default_factory=list)


async def load_vocabulary(session: AsyncSession, business: Business, limit: int = 150) -> Vocabulary:
    bid: uuid.UUID = business.id
    parties = (await session.execute(
        select(Party.name, Party.kind, Party.aliases).where(Party.business_id == bid)
        .order_by(Party.last_activity_at.desc().nullslast()).limit(limit))).all()
    items = (await session.execute(
        select(Item.name, Item.unit, Item.aliases, Item.meta).where(Item.business_id == bid).order_by(Item.name).limit(limit))).all()
    items = [(n, u, a) for n, u, a, m in items if not (m or {}).get("hidden")]      # removed by the owner
    vehicles = (await session.execute(select(Vehicle.reg_no).where(Vehicle.business_id == bid).limit(60))).scalars().all()
    pos = (await session.execute(select(ProductionOrder.reference).where(
        ProductionOrder.business_id == bid, ProductionOrder.status != "completed").limit(30))).scalars().all()
    return Vocabulary(
        business_name=business.name, business_type=business.type,
        business_label=BUSINESS_TYPES.get(business.type, {}).get("label", business.type), city=business.city,
        parties=[{"name": n, "kind": k, "aliases": (a or [])[:4]} for n, k, a in parties],
        items=[{"name": n, "unit": u, "aliases": (a or [])[:5]} for n, u, a in items],
        vehicles=list(vehicles), production_refs=list(pos),
    )
