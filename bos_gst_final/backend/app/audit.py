"""Tamper-evident audit trail: each row stores sha256(prev_hash + canonical payload).
Verifying the chain proves no past entry was edited or deleted."""
from __future__ import annotations

import hashlib
import json
import uuid

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import AuditLog

GENESIS = "0" * 64


def _canonical(d: dict) -> str:
    return json.dumps(d, sort_keys=True, separators=(",", ":"), default=str, ensure_ascii=False)


async def lock_business(session: AsyncSession, business_id: uuid.UUID) -> None:
    """Serialise writes per business for the rest of this transaction (stock, balances, audit chain)."""
    if session.bind.dialect.name == "postgresql":
        await session.execute(text("SELECT pg_advisory_xact_lock(hashtext(:k))"), {"k": str(business_id)})


async def append(session: AsyncSession, business_id: uuid.UUID, actor_id: uuid.UUID | None, action: str,
                 entity: str, entity_id: str | None, payload: dict) -> AuditLog:
    prev = (await session.execute(
        select(AuditLog.hash).where(AuditLog.business_id == business_id).order_by(AuditLog.id.desc()).limit(1)
    )).scalar_one_or_none() or GENESIS
    body = {"action": action, "entity": entity, "entity_id": entity_id, "actor": str(actor_id) if actor_id else None,
            "payload": payload}
    h = hashlib.sha256((prev + _canonical(body)).encode()).hexdigest()
    row = AuditLog(business_id=business_id, actor_id=actor_id, action=action, entity=entity, entity_id=entity_id,
                   payload=payload, prev_hash=prev, hash=h)
    session.add(row)
    await session.flush()
    return row


async def verify(session: AsyncSession, business_id: uuid.UUID) -> dict:
    rows = (await session.execute(
        select(AuditLog).where(AuditLog.business_id == business_id).order_by(AuditLog.id)
    )).scalars().all()
    prev = GENESIS
    for r in rows:
        body = {"action": r.action, "entity": r.entity, "entity_id": r.entity_id,
                "actor": str(r.actor_id) if r.actor_id else None, "payload": r.payload}
        expect = hashlib.sha256((prev + _canonical(body)).encode()).hexdigest()
        if r.prev_hash != prev or r.hash != expect:
            return {"ok": False, "entries": len(rows), "broken_at": r.id}
        prev = r.hash
    return {"ok": True, "entries": len(rows), "head": prev}
