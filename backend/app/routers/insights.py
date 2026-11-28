"""Read APIs behind the Home, Stock, Dues, Insights and Operations screens."""
from __future__ import annotations

import uuid
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app import audit
from app.db import get_session
from app.i18n.languages import LANGUAGES
from app.i18n.lexicon import ALIAS_INDEX, display_name, unit_label
from app.i18n.replies import t
from app.models import Item, LedgerEntry, Party, Reminder, StockMovement, Transaction, TransactionLine, VoiceCommand
from app.schemas import ItemIn, ItemMerge, ItemPatch, PartyIn, RemindIn
from app.security import BusinessCtx, business_ctx, require_manager
from app.services import kpis
from app.services.catalog import BUSINESS_TYPES, examples_for

router = APIRouter(prefix="/v1", tags=["insights"])
f = kpis.f


@router.get("/dashboard")
async def dashboard(lang: str | None = None, ctx: BusinessCtx = Depends(business_ctx), session: AsyncSession = Depends(get_session)):
    bid = ctx.business.id
    lang = lang if lang in LANGUAGES else (ctx.user.preferred_language or "en")
    summary = await kpis.summary(session, bid)
    week = await kpis.series(session, bid, 7)
    recent = (await session.execute(select(VoiceCommand).where(VoiceCommand.business_id == bid,
                                                               VoiceCommand.status.in_(["executed", "answered", "undone"]))
                                    .order_by(VoiceCommand.created_at.desc()).limit(6))).scalars().all()
    ops = await kpis.operations(session, bid)
    return {"business": {"id": str(ctx.business.id), "name": ctx.business.name, "type": ctx.business.type,
                         "type_label": BUSINESS_TYPES.get(ctx.business.type, {}).get("label"), "role": ctx.role},
            "summary": summary, "week": week, "examples": examples_for(ctx.business.type, lang),
            "recent": [{"id": str(c.id), "transcript": c.transcript, "reply": c.reply_text, "status": c.status, "channel": c.channel,
                        "language": c.language, "created_at": c.created_at.isoformat(),
                        "kind": (c.plan or [{}])[0].get("type") if c.plan else None,
                        "amount": (c.plan or [{}])[0].get("total") if c.plan else None} for c in recent],
            "operations": {"orders_pending": len(ops.get("orders_pending", [])),
                           "production": ops.get("production", [])[:2], "fleet": ops.get("fleet")}}


@router.get("/inventory")
async def inventory(status: str | None = None, q: str | None = None, lang: str | None = None,
                    ctx: BusinessCtx = Depends(business_ctx), session: AsyncSession = Depends(get_session)):
    items = await kpis.stock_view(session, ctx.business.id)
    lang = lang if lang in LANGUAGES else (ctx.user.preferred_language or "en")
    for i in items:          # the name in the owner's language, when BOS knows it
        canon = ALIAS_INDEX.get(i["name"].lower()) or next((ALIAS_INDEX[a] for a in i.get("aliases") or [] if a in ALIAS_INDEX), None)
        local = display_name(canon, lang) if canon and lang != "en" else None
        i["label"] = local if local and local != canon else i["name"]
        i["unit_label"] = unit_label(i["unit"], lang) if lang != "en" else i["unit"]
    if status:
        items = [i for i in items if i["status"] == status or (status == "alerts" and i["status"] in ("low", "out"))]
    if q:       # the owner may search in their own language: match the shown name and every alias too
        ql = q.lower().strip()
        items = [i for i in items if ql in i["name"].lower() or ql in (i.get("label") or "").lower()
                 or any(ql in (a or "").lower() for a in i.get("aliases") or [])]
    tracked = [i for i in items if not i["service"]]
    return {"items": items, "totals": {"count": len(tracked), "stock_value": round(sum(i["stock_value"] for i in tracked), 2),
                                       "low": sum(1 for i in tracked if i["status"] == "low"),
                                       "out": sum(1 for i in tracked if i["status"] == "out"),
                                       "expiring": sum(1 for i in tracked if i["days_to_expiry"] is not None and i["days_to_expiry"] <= 60)},
            "reorder": [i for i in tracked if i["suggested_reorder"] > 0]}


@router.post("/inventory/items")
async def add_item(body: ItemIn, ctx: BusinessCtx = Depends(require_manager), session: AsyncSession = Depends(get_session)):
    it = Item(business_id=ctx.business.id, name=body.name.strip(), unit=body.unit, category=body.category,
              sale_price=Decimal(str(body.sale_price)) if body.sale_price is not None else None,
              cost_price=Decimal(str(body.cost_price)) if body.cost_price is not None else None,
              stock_qty=Decimal(str(body.stock)), reorder_level=Decimal(str(body.reorder_level)), aliases=[body.name.lower()])
    session.add(it)
    await session.flush()
    await audit.append(session, ctx.business.id, ctx.user.id, "item.created", "item", str(it.id), body.model_dump())
    await kpis.invalidate(ctx.business.id)
    await session.commit()
    return {"id": str(it.id)}


@router.patch("/inventory/items/{item_id}")
async def patch_item(item_id: uuid.UUID, body: ItemPatch, ctx: BusinessCtx = Depends(require_manager), session: AsyncSession = Depends(get_session)):
    await audit.lock_business(session, ctx.business.id)
    it = await session.get(Item, item_id)
    if not it or it.business_id != ctx.business.id:
        raise HTTPException(404, "Item not found")
    await session.refresh(it)
    for k, col in (("sale_price", "sale_price"), ("cost_price", "cost_price"), ("reorder_level", "reorder_level")):
        v = getattr(body, k)
        if v is not None:
            setattr(it, col, Decimal(str(v)))
    if body.stock is not None:              # a counted stock: record the difference like any other stock change
        new = Decimal(str(body.stock))
        delta = new - (it.stock_qty or Decimal("0"))
        if delta:
            it.stock_qty = new
            session.add(StockMovement(business_id=ctx.business.id, item_id=it.id, qty_delta=delta, kind="adjust", stock_after=new))
    if body.name and body.name.strip() and body.name.strip() != it.name:
        old_name = it.name
        it.name = body.name.strip()[:160]
        it.aliases = list(dict.fromkeys([*(it.aliases or []), it.name.lower(), old_name.lower()]))   # the old name still finds it
    if body.unit:
        it.unit = body.unit[:16]
    await audit.append(session, ctx.business.id, ctx.user.id, "item.updated", "item", str(it.id), body.model_dump(exclude_none=True))
    await kpis.invalidate(ctx.business.id)
    await session.commit()
    return {"ok": True}


async def _own_item(session: AsyncSession, ctx: BusinessCtx, item_id) -> Item:
    it = await session.get(Item, item_id)
    if not it or it.business_id != ctx.business.id or (it.meta or {}).get("hidden"):
        raise HTTPException(404, "Item not found")
    return it


@router.delete("/inventory/items/{item_id}")
async def remove_item(item_id: uuid.UUID, ctx: BusinessCtx = Depends(require_manager), session: AsyncSession = Depends(get_session)):
    """Take an item off the list. Its past bills keep their lines; BOS just never matches it again."""
    await audit.lock_business(session, ctx.business.id)
    it = await _own_item(session, ctx, item_id)
    it.meta = {**(it.meta or {}), "hidden": True, "hidden_stock": str(it.stock_qty)}
    it.stock_qty = Decimal("0"); it.reserved_qty = Decimal("0")
    await audit.append(session, ctx.business.id, ctx.user.id, "item.removed", "item", str(it.id), {"name": it.name})
    await kpis.invalidate(ctx.business.id)
    await session.commit()
    return {"ok": True}


@router.post("/inventory/items/{item_id}/merge")
async def merge_item(item_id: uuid.UUID, body: ItemMerge, ctx: BusinessCtx = Depends(require_manager),
                     session: AsyncSession = Depends(get_session)):
    """Fold a duplicate (say, a misheard "அரிசியும்") into the real item: stock adds up, its name becomes an alias."""
    await audit.lock_business(session, ctx.business.id)
    src = await _own_item(session, ctx, item_id)
    try:
        dst = await _own_item(session, ctx, uuid.UUID(body.into))
    except ValueError:
        raise HTTPException(422, "into must be an item id") from None
    if src.id == dst.id:
        raise HTTPException(422, "Pick a different item")
    dst.stock_qty = (dst.stock_qty or 0) + (src.stock_qty or 0)
    dst.reserved_qty = (dst.reserved_qty or 0) + (src.reserved_qty or 0)      # goods held for orders move too
    dst.aliases = list(dict.fromkeys([*(dst.aliases or []), src.name.lower(), *[a.lower() for a in (src.aliases or [])]]))[:40]
    src.meta = {**(src.meta or {}), "hidden": True, "merged_into": str(dst.id)}
    src.stock_qty = Decimal("0"); src.reserved_qty = Decimal("0")
    await audit.append(session, ctx.business.id, ctx.user.id, "item.merged", "item", str(src.id), {"from": src.name, "into": dst.name})
    await kpis.invalidate(ctx.business.id)
    await session.commit()
    return {"ok": True, "into": {"id": str(dst.id), "name": dst.name, "stock": float(dst.stock_qty)}}


@router.get("/parties")
async def parties(kind: str | None = None, ctx: BusinessCtx = Depends(business_ctx), session: AsyncSession = Depends(get_session)):
    q = select(Party).where(Party.business_id == ctx.business.id)
    if kind:
        q = q.where(Party.kind == kind)
    rows = (await session.execute(q.order_by(Party.balance.desc()))).scalars().all()
    return {"parties": [{"id": str(p.id), "name": p.name, "kind": p.kind, "phone": p.phone, "balance": f(p.balance),
                         "last_activity_at": p.last_activity_at.isoformat() if p.last_activity_at else None} for p in rows]}


@router.post("/parties")
async def add_party(body: PartyIn, ctx: BusinessCtx = Depends(business_ctx), session: AsyncSession = Depends(get_session)):
    if not (ctx.can("sale") or ctx.can("purchase")):
        raise HTTPException(403, "Your role cannot add customers or suppliers")
    name = body.name.strip()[:160]
    if len(name) < 2:
        raise HTTPException(422, "Enter a name")
    if body.kind not in ("customer", "supplier"):
        raise HTTPException(422, "kind must be customer or supplier")
    await audit.lock_business(session, ctx.business.id)
    same = (await session.execute(select(Party).where(Party.business_id == ctx.business.id,
                                                      func.lower(Party.name) == name.lower()))).scalars().first()
    if same:                                # one khata per person: never a second "Ramesh"
        return {"id": str(same.id), "existing": True}
    p = Party(business_id=ctx.business.id, name=name, kind=body.kind, phone=body.phone, aliases=[name.lower()],
              credit_limit=Decimal(str(body.credit_limit)) if body.credit_limit else None)
    session.add(p)
    await session.flush()
    await audit.append(session, ctx.business.id, ctx.user.id, "party.created", "party", str(p.id), {"name": name, "kind": body.kind})
    await session.commit()
    return {"id": str(p.id)}


@router.get("/parties/{party_id}")
async def party_detail(party_id: uuid.UUID, ctx: BusinessCtx = Depends(business_ctx), session: AsyncSession = Depends(get_session)):
    p = await session.get(Party, party_id)
    if not p or p.business_id != ctx.business.id:
        raise HTTPException(404, "Not found")
    entries = (await session.execute(select(LedgerEntry, Transaction).outerjoin(Transaction, Transaction.id == LedgerEntry.transaction_id)
                                     .where(LedgerEntry.party_id == p.id).order_by(LedgerEntry.created_at.desc()).limit(60))).all()
    rec = {r["party_id"]: r for r in await kpis.receivables(session, ctx.business.id)}.get(str(p.id))
    return {"party": {"id": str(p.id), "name": p.name, "kind": p.kind, "phone": p.phone, "balance": f(p.balance),
                      "credit_limit": f(p.credit_limit) if p.credit_limit else None,
                      "days": rec["days"] if rec else 0, "risk": rec["risk"] if rec else "low"},
            "ledger": [{"id": str(e.id), "direction": e.direction, "amount": f(e.amount), "balance_after": f(e.balance_after),
                        "note": e.note, "created_at": e.created_at.isoformat(),
                        "items": ", ".join(f"{float(ln.qty):g} {ln.unit or ''} {ln.description}".replace("  ", " ") for ln in (t.lines if t else []))[:120],
                        "mode": t.mode if t else None, "void": bool(t and t.status == "void")} for e, t in entries]}


@router.get("/collections")
async def collections(lang: str | None = None, ctx: BusinessCtx = Depends(business_ctx), session: AsyncSession = Depends(get_session)):
    lang = lang if lang in LANGUAGES else (ctx.user.preferred_language or "en")
    rec = await kpis.receivables(session, ctx.business.id)
    for r in rec:
        msg = kpis.reminder_text(lang, ctx.business.name, r["name"], r["balance"], r["days"])
        r["whatsapp"] = kpis.whatsapp_link(r["phone"], msg)
        r["message"] = msg
        r["recommendation"] = t(lang, "rec_call" if r["days"] > 30 else "rec_remind" if r["days"] > 7 else "rec_ok")
    week_ago = datetime.now(timezone.utc) - timedelta(days=7)
    collected = (await session.execute(select(func.sum(Transaction.total)).where(
        Transaction.business_id == ctx.business.id, Transaction.kind == "payment_in", Transaction.status == "posted",
        Transaction.created_at >= week_ago))).scalar() or 0
    return {"receivables": rec,
            "totals": {"outstanding": round(sum(r["balance"] for r in rec), 2),
                       "overdue": round(sum(r["balance"] for r in rec if r["status"] == "overdue"), 2),
                       "customers": len(rec), "collected_7d": f(collected),
                       "high_risk": sum(1 for r in rec if r["risk"] == "high")}}


@router.post("/collections/{party_id}/remind")
async def remind(party_id: uuid.UUID, body: RemindIn, ctx: BusinessCtx = Depends(business_ctx), session: AsyncSession = Depends(get_session)):
    p = await session.get(Party, party_id)
    if not p or p.business_id != ctx.business.id:
        raise HTTPException(404, "Not found")
    lang = body.language if body.language in LANGUAGES else (ctx.user.preferred_language or "en")
    rec = {r["party_id"]: r for r in await kpis.receivables(session, ctx.business.id)}.get(str(p.id))
    days = rec["days"] if rec else 0
    msg = kpis.reminder_text(lang, ctx.business.name, p.name, float(p.balance or 0), days)
    session.add(Reminder(business_id=ctx.business.id, party_id=p.id, amount=p.balance or 0, message=msg))
    await session.commit()
    return {"message": msg, "whatsapp": kpis.whatsapp_link(p.phone, msg)}


@router.get("/analytics")
async def analytics(days: int = 30, ctx: BusinessCtx = Depends(business_ctx), session: AsyncSession = Depends(get_session)):
    days = max(7, min(days, 90))
    bid = ctx.business.id
    s = await kpis.series(session, bid, days)
    since = datetime.now(timezone.utc) - timedelta(days=days)
    top = (await session.execute(select(TransactionLine.description, func.sum(TransactionLine.amount), func.sum(TransactionLine.qty))
                                 .join(Transaction, Transaction.id == TransactionLine.transaction_id)
                                 .where(Transaction.business_id == bid, Transaction.kind == "sale", Transaction.status == "posted",
                                        Transaction.created_at >= since)
                                 .group_by(TransactionLine.description).order_by(func.sum(TransactionLine.amount).desc()).limit(6))).all()
    exp = (await session.execute(select(Transaction.category, func.sum(Transaction.total)).where(
        Transaction.business_id == bid, Transaction.kind == "expense", Transaction.status == "posted", Transaction.created_at >= since)
        .group_by(Transaction.category).order_by(func.sum(Transaction.total).desc()))).all()
    hl = await kpis.health_and_lending(session, bid)
    totals = defaultdict(float)
    for d in s:
        for k in ("sales", "collections", "expenses", "purchases", "profit", "cash_in", "cash_out"):
            totals[k] += d[k]
    half = len(s) // 2
    prev, cur = sum(d["sales"] for d in s[:half]), sum(d["sales"] for d in s[half:])
    return {"days": days, "series": s, "totals": {k: round(v, 2) for k, v in totals.items()},
            "growth_pct": round(100 * (cur - prev) / prev, 1) if prev else None,
            "top_items": [{"name": n, "amount": f(a), "qty": float(q or 0)} for n, a, q in top],
            "expenses_by_category": [{"category": c or "other", "amount": f(a)} for c, a in exp],
            **hl}


@router.get("/operations")
async def operations(ctx: BusinessCtx = Depends(business_ctx), session: AsyncSession = Depends(get_session)):
    return await kpis.operations(session, ctx.business.id)


@router.get("/audit/verify")
async def verify_audit(ctx: BusinessCtx = Depends(require_manager), session: AsyncSession = Depends(get_session)):
    return await audit.verify(session, ctx.business.id)
