"""Runs one utterance end to end and keeps the conversation going.

* 'haan' / 'yes' / 'ಹೌದು' after a confirmation prompt  -> executes the held plan
* 'nahi' / 'cancel'                                     -> cancels it
* '500' / 'paanch sau' after 'how much was it?'         -> fills the amount and executes
* 'Ramesh' after 'whose account?'                       -> fills the customer and executes
* 'undo' / 'galat ho gaya' / 'ತಪ್ಪು'                   -> reverses the last command exactly
Everything else is a new command.

Concurrency: every write path takes the per-business advisory lock *before* it reads the state it is about to
change (a command's status, stock, balances, invoice counters), so two taps or two phones can never double-post."""
from __future__ import annotations

import logging
import re
import time
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app import audit
from app.agents.context import load_vocabulary
from app.agents.graph import GRAPH
from app.agents.resolve import WRITE_TYPES, apply_total, resolve_party
from app.config import get_settings
from app.i18n.languages import LANGUAGES, ascii_digits, detect_language
from app.i18n.replies import AFFIRM, NEGATE, UNDO_WORDS, t
from app.models import (
    Delivery,
    Item,
    LedgerEntry,
    Order,
    OrderLine,
    Party,
    ProductionLog,
    ProductionOrder,
    StockMovement,
    Transaction,
    TransactionLine,
    Trip,
    Vehicle,
    VoiceCommand,
)
from app.nlu.numbers import normalize_numbers
from app.nlu.understand import understand
from app.security import BusinessCtx
from app.services import kpis

log = logging.getLogger("bos.runner")
PENDING_WINDOW = timedelta(minutes=10)
# commands BOS recorded by itself from a UPI payment message carry engine="upi" (payments/service.py):
# "undo" means the owner's own last words, never a payment that happened to arrive in the background
AUTO_ENGINE = "upi"


def _may_act_on(ctx: BusinessCtx, cmd: VoiceCommand) -> bool:
    """Only the person who said it, or the owner/a manager, may confirm, cancel or undo a command."""
    return cmd.user_id == ctx.user.id or ctx.role in ("owner", "manager")


async def _locked_command(session: AsyncSession, ctx: BusinessCtx, command_id: uuid.UUID) -> VoiceCommand | None:
    """Take the business lock first, then read the command fresh: two taps on "yes" can never both pass the check."""
    await audit.lock_business(session, ctx.business.id)
    return (await session.execute(select(VoiceCommand).where(VoiceCommand.id == command_id)
                                  .execution_options(populate_existing=True))).scalar_one_or_none()


def _looks_like_new_command(text: str, ctx: BusinessCtx, preferred: str) -> bool:
    """'stock kitna hai' while BOS waits for a name is a new question, not a customer called 'stock kitna hai'."""
    try:
        from app.nlu import rules
        u = rules.parse(text, preferred, ctx.business.type, {})
    except Exception:  # noqa: BLE001 - the rules engine must never block a follow-up
        return False
    return any(a.type != "unknown" and (a.confidence or 0) >= 0.6 for a in u.actions)


def _words(text: str) -> list[str]:
    return [w for w in re.findall(r"[\wऀ-෿']+", text.lower())]


def _only_amount(text: str) -> float | None:
    norm = normalize_numbers(text)
    words = _words(norm)
    nums = [w for w in words if re.fullmatch(r"\d+(?:\.\d+)?", w)]
    filler = {"rupees", "rupee", "rs", "rupaye", "rupay", "only", "the", "amount", "was", "it", "tha", "hai", "ka", "ke",
              "रुपये", "थे", "था", "है", "total", "₹", "ರೂಪಾಯಿ", "ரூபாய்", "రూపాయలు", "രൂപ", "টাকা"}
    if len(nums) == 1 and all(w in filler or w == nums[0] for w in words):
        return float(nums[0])
    return None


def _result(cmd: VoiceCommand, kpis_summary: dict | None = None, undo_available: bool = False) -> dict:
    lang = cmd.reply_language or "en"
    return {
        "command_id": str(cmd.id), "status": cmd.status, "transcript": cmd.transcript, "normalized": cmd.normalized,
        "language": cmd.language, "engine": cmd.engine, "channel": cmd.channel, "confidence": cmd.confidence,
        "reply": {"text": cmd.reply_text or "", "language": lang, "bcp47": LANGUAGES.get(lang, LANGUAGES["en"]).bcp47},
        "actions": [{"type": p["type"], "party": (p.get("party") or {}).get("name"), "total": p.get("total"),
                     "mode": p.get("mode"), "confidence": p.get("confidence"),
                     "items": [{"name": ln["name"], "qty": ln["qty"], "unit": ln["unit"], "amount": ln.get("amount")} for ln in p.get("lines", [])]}
                    for p in (cmd.plan or [])],
        "cards": cmd.cards or [], "trace": cmd.trace or [],
        "confirmation": ({"required": True, "prompt": cmd.reply_text, "missing": (cmd.understanding or {}).get("_confirm", {}).get("missing", []),
                          "reason": (cmd.understanding or {}).get("_confirm", {}).get("reason")}
                         if cmd.status == "needs_confirmation" else None),
        "undo_available": undo_available, "kpis": kpis_summary, "latency_ms": cmd.latency_ms,
        "created_at": cmd.created_at.isoformat() if cmd.created_at else None,
    }


async def _pending(session: AsyncSession, ctx: BusinessCtx) -> VoiceCommand | None:
    since = datetime.now(timezone.utc) - PENDING_WINDOW
    return (await session.execute(
        select(VoiceCommand).where(VoiceCommand.business_id == ctx.business.id, VoiceCommand.user_id == ctx.user.id,
                                   VoiceCommand.created_at >= since)
        .order_by(VoiceCommand.created_at.desc()).limit(1))).scalar_one_or_none()


async def _run_graph(session: AsyncSession, ctx: BusinessCtx, cmd: VoiceCommand, state: dict) -> dict:
    settings = get_settings()
    await audit.lock_business(session, ctx.business.id)
    # the business row was read before the lock: read it again so invoice numbers (kept in settings) never repeat
    await session.refresh(ctx.business)
    return await GRAPH.ainvoke(state, config={"configurable": {"session": session, "ctx": ctx, "settings": settings},
                                              "recursion_limit": 40})


async def _pre_understand(session: AsyncSession, ctx: BusinessCtx, text: str, preferred: str) -> dict:
    """Understanding (which may call Claude for several seconds) runs *before* the business lock is taken,
    so one slow sentence never makes the rest of the shop wait."""
    t0 = time.perf_counter()
    vocab = await load_vocabulary(session, ctx.business)
    u, info = await understand(text, vocab, preferred, get_settings())
    return {"u": u.model_dump(), "info": info, "ms": int((time.perf_counter() - t0) * 1000)}


def _persist(cmd: VoiceCommand, out: dict, started: float) -> None:
    cmd.normalized = out.get("normalized") or cmd.normalized
    cmd.language = out.get("language") or cmd.language
    cmd.engine = out.get("engine") or cmd.engine
    cmd.plan = out.get("plan") or cmd.plan or []
    und = dict(out.get("understanding") or cmd.understanding or {})
    if out.get("confirm"):
        und["_confirm"] = out["confirm"]
    if out.get("nlu_info"):
        und["_nlu"] = {k: v for k, v in out["nlu_info"].items() if k != "detected"} | {"detected": out["nlu_info"].get("detected")}
    cmd.understanding = und
    conf = [p.get("confidence") for p in cmd.plan if p.get("confidence") is not None]
    cmd.confidence = min(conf) if conf else None
    cmd.status = out.get("status") or "failed"
    cmd.reply_text = out.get("reply_text") or ""
    cmd.reply_language = out.get("reply_language") or cmd.language or "en"
    cmd.cards = (cmd.cards or []) + (out.get("cards") or []) if cmd.status != "needs_confirmation" else (out.get("cards") or [])
    cmd.trace = (cmd.trace or []) + (out.get("trace") or [])
    cmd.effects = (cmd.effects or []) + (out.get("effects") or [])
    cmd.latency_ms = int((time.perf_counter() - started) * 1000)
    if cmd.status == "executed":
        cmd.executed_at = datetime.now(timezone.utc)


async def handle(session: AsyncSession, ctx: BusinessCtx, text: str, channel: str = "text",
                 language_hint: str | None = None) -> dict:
    started = time.perf_counter()
    text = (text or "").strip()
    bid, uid = ctx.business.id, ctx.user.id          # captured now: a rollback expires ORM objects
    preferred = language_hint or ctx.user.preferred_language or ctx.business.language or "en"
    words = _words(text)
    # ------------------------------------------------ follow-ups to the previous turn
    pending = await _pending(session, ctx)
    if pending and pending.status == "needs_confirmation" and words:
        short = len(words) <= 4
        if short and any(w in AFFIRM for w in words) and not any(w in NEGATE for w in words):
            return await confirm(session, ctx, pending.id, started=started)
        if short and any(w in NEGATE for w in words):
            return await cancel(session, ctx, pending.id)
        reason = ((pending.understanding or {}).get("_confirm") or {}).get("reason")
        if reason == "missing_amount":
            amt = _only_amount(text)
            if amt is not None:
                return await confirm(session, ctx, pending.id, amount=amt, started=started)
        if reason == "missing_party" and short and not any(ch.isdigit() for ch in text) and "?" not in text \
                and not _looks_like_new_command(text, ctx, preferred):
            return await confirm(session, ctx, pending.id, party=text, started=started)
    # "undo", "galat ho gaya", "that was wrong": short and without figures. "2 kilo cheeni wapas" is a return, not an undo.
    if words and len(words) <= 5 and not any(ch.isdigit() for ch in ascii_digits(text)) \
            and (any(w in UNDO_WORDS for w in words) or text.lower() in ("undo", "undo last", "undo that")):
        return await undo_last(session, ctx, language_hint=detect_language(text, preferred)["language"])
    # ------------------------------------------------ new command
    try:
        pre = await _pre_understand(session, ctx, text, preferred)
        cmd = VoiceCommand(business_id=ctx.business.id, user_id=ctx.user.id, channel=channel, transcript=text, status="received")
        session.add(cmd)
        await session.flush()
        out = await _run_graph(session, ctx, cmd, {"text": text, "channel": channel, "preferred_language": preferred, "pre": pre,
                                                   "command_id": str(cmd.id), "trace": [], "cards": [], "effects": [], "replies": []})
        _persist(cmd, out, started)
        if cmd.status == "executed":
            await audit.append(session, ctx.business.id, ctx.user.id, "command.executed", "voice_command", str(cmd.id),
                               {"transcript": text, "actions": [p["type"] for p in cmd.plan], "effects": len(cmd.effects)})
        await session.commit()
    except Exception as e:  # never lose the user's words: record the failure in a fresh transaction
        log.exception("command failed")
        await session.rollback()
        lang = detect_language(text, preferred)["language"]
        failed = VoiceCommand(business_id=bid, user_id=uid, channel=channel, transcript=text,
                              status="failed", reply_language=lang, reply_text=t(lang, "server_error"),
                              trace=[{"agent": "System", "title": "Could not complete", "detail": type(e).__name__, "ms": 0,
                                      "status": "error", "icon": "error"}],
                              latency_ms=int((time.perf_counter() - started) * 1000))
        session.add(failed)
        await session.commit()
        return _result(failed)
    return _result(cmd, out.get("kpis"), undo_available=cmd.status == "executed")


async def confirm(session: AsyncSession, ctx: BusinessCtx, command_id: uuid.UUID, amount: float | None = None,
                  party: str | None = None, started: float | None = None) -> dict:
    started = started or time.perf_counter()
    cmd = await _locked_command(session, ctx, command_id)
    if not cmd or cmd.business_id != ctx.business.id or cmd.status != "needs_confirmation":
        raise ValueError("Nothing is waiting for confirmation")
    if not _may_act_on(ctx, cmd):
        raise PermissionError("Only the person who said it, or the owner, can confirm this")
    plan = [dict(p) for p in cmd.plan]
    for p in plan:
        if p["type"] in WRITE_TYPES and not ctx.can(p["type"]):
            raise PermissionError("Your role cannot record this")
    conf = (cmd.understanding or {}).get("_confirm") or {}
    idx = conf.get("idx", 0)
    if amount is not None and idx < len(plan):
        apply_total(plan[idx], amount)
    if party and idx < len(plan):
        kind = "supplier" if plan[idx]["type"] in ("purchase", "payment_out") else "customer"
        plan[idx]["party"] = await resolve_party(session, ctx.business.id, party, kind)
        plan[idx]["missing"] = [m for m in plan[idx].get("missing", []) if m != "party"]
    for p in plan:
        if p.get("missing"):
            # still incomplete: ask again rather than writing half a record
            cmd.plan = plan
            await session.commit()
            return _result(cmd)
    lang = cmd.reply_language or cmd.language or "en"
    try:
        out = await _run_graph(session, ctx, cmd, {"confirmed": True, "plan": plan, "text": cmd.transcript, "language": lang,
                                                   "preferred_language": lang, "command_id": str(cmd.id), "status": "executing",
                                                   "trace": [{"agent": "You", "title": "Confirmed", "detail": f"amount ₹{amount}" if amount else (party or "yes"),
                                                              "ms": 0, "status": "done", "icon": "check"}],
                                                   "cards": [], "effects": [], "replies": []})
        cmd.cards = []
        _persist(cmd, out, started)
        await audit.append(session, ctx.business.id, ctx.user.id, "command.confirmed", "voice_command", str(cmd.id),
                           {"amount": amount, "party": party, "effects": len(cmd.effects)})
        await session.commit()
    except Exception:  # nothing was written: the question stays open, so the owner can simply say yes again
        log.exception("confirm failed")
        await session.rollback()
        cmd = (await session.execute(select(VoiceCommand).where(VoiceCommand.id == command_id)
                                     .execution_options(populate_existing=True))).scalar_one()
        res = _result(cmd)
        res["reply"]["text"] = t(lang, "server_error")
        return res
    return _result(cmd, out.get("kpis"), undo_available=True)


async def cancel(session: AsyncSession, ctx: BusinessCtx, command_id: uuid.UUID) -> dict:
    cmd = await _locked_command(session, ctx, command_id)
    if not cmd or cmd.business_id != ctx.business.id or cmd.status != "needs_confirmation":
        raise ValueError("Nothing to cancel")
    if not _may_act_on(ctx, cmd):
        raise PermissionError("Only the person who said it, or the owner, can cancel this")
    lang = cmd.reply_language or "en"
    cmd.status, cmd.reply_text, cmd.cards = "cancelled", t(lang, "cancelled"), []
    cmd.trace = (cmd.trace or []) + [{"agent": "You", "title": "Cancelled", "detail": "", "ms": 0, "status": "done", "icon": "close"}]
    await session.commit()
    return _result(cmd)


async def undo_last(session: AsyncSession, ctx: BusinessCtx, language_hint: str | None = None,
                    command_id: uuid.UUID | None = None) -> dict:
    settings = get_settings()
    lang = language_hint if language_hint in LANGUAGES else (ctx.user.preferred_language or "en")
    bid, uid = ctx.business.id, ctx.user.id
    await audit.lock_business(session, bid)          # before reading: two "undo"s can never reverse the same entry twice
    q = select(VoiceCommand).where(VoiceCommand.business_id == bid, VoiceCommand.status == "executed")
    if command_id:
        q = q.where(VoiceCommand.id == command_id)
    else:
        q = q.where(VoiceCommand.user_id == uid, or_(VoiceCommand.engine.is_(None), VoiceCommand.engine != AUTO_ENGINE))
    target = (await session.execute(q.order_by(VoiceCommand.executed_at.desc().nullslast()).limit(1)
                                    .execution_options(populate_existing=True))).scalar_one_or_none()
    if target and command_id and not _may_act_on(ctx, target):
        raise PermissionError("Only the person who said it, or the owner, can undo this")
    note = VoiceCommand(business_id=bid, user_id=uid, channel="text", transcript="undo", language=lang, reply_language=lang)
    window = datetime.now(timezone.utc) - timedelta(minutes=settings.undo_window_minutes)
    if not target or (target.executed_at and target.executed_at < window):
        note.status, note.reply_text = "answered", t(lang, "nothing_to_undo")
        session.add(note)
        await session.commit()
        return _result(note)
    reversed_n = await apply_reversal(session, ctx, target)
    target.status, target.undone_at = "undone", datetime.now(timezone.utc)
    note.status, note.reply_text = "undone", t(lang, "undone")
    note.trace = [{"agent": "Ledger Agent", "title": "Reversed the last entry", "detail": f"{reversed_n} changes undone for \"{target.transcript[:80]}\"",
                   "ms": 0, "status": "done", "icon": "undo"}]
    note.cards = [{"id": uuid.uuid4().hex[:10], "kind": "undo", "title": t(lang, "undone"), "subtitle": target.transcript[:80],
                   "amount": None, "tone": "neutral", "icon": "undo", "agent": "Ledger Agent", "meta": {"undone_command_id": str(target.id)}}]
    session.add(note)
    await audit.append(session, bid, uid, "command.undone", "voice_command", str(target.id), {"changes": reversed_n})
    await kpis.invalidate(bid)
    await session.commit()
    return _result(note, await kpis.summary(session, bid, use_cache=False))


async def _item_used_elsewhere(session: AsyncSession, item_id: uuid.UUID, cmd_id: uuid.UUID) -> bool:
    """Is a voice-created item on any live bill or order other than the one being undone?"""
    lines = (await session.execute(select(func.count()).select_from(TransactionLine)
                                   .join(Transaction, Transaction.id == TransactionLine.transaction_id)
                                   .where(TransactionLine.item_id == item_id, Transaction.status == "posted",
                                          (Transaction.command_id.is_(None)) | (Transaction.command_id != cmd_id)))).scalar() or 0
    orders = (await session.execute(select(func.count()).select_from(OrderLine).join(Order, Order.id == OrderLine.order_id)
                                    .where(OrderLine.item_id == item_id, Order.status != "cancelled",
                                           (Order.command_id.is_(None)) | (Order.command_id != cmd_id)))).scalar() or 0
    return bool(lines or orders)


async def apply_reversal(session: AsyncSession, ctx: BusinessCtx, cmd: VoiceCommand) -> int:
    n = 0
    bid = ctx.business.id
    for e in reversed(cmd.effects or []):
        op = e["op"]
        if op == "void_txn":
            txn = await session.get(Transaction, uuid.UUID(e["id"]))
            if txn and txn.status == "posted":
                txn.status, txn.voided_at = "void", datetime.now(timezone.utc)
        elif op == "ledger":
            party = await session.get(Party, uuid.UUID(e["party_id"]))
            delta = Decimal(str(e["delta"]))
            party.balance = (party.balance or 0) - delta
            session.add(LedgerEntry(business_id=bid, party_id=party.id, direction="credit" if delta > 0 else "debit",
                                    amount=abs(delta), balance_after=party.balance, note="Reversed (undo)"))
        elif op == "stock":
            item = await session.get(Item, uuid.UUID(e["item_id"]))
            d = Decimal(str(e["delta"]))
            item.stock_qty = (item.stock_qty or 0) - d
            session.add(StockMovement(business_id=bid, item_id=item.id, qty_delta=-d, kind="adjust", stock_after=item.stock_qty))
        elif op == "reserve":
            item = await session.get(Item, uuid.UUID(e["item_id"]))
            item.reserved_qty = max(Decimal("0"), (item.reserved_qty or 0) - Decimal(str(e["delta"])))
        elif op == "order":
            order = await session.get(Order, uuid.UUID(e["id"]))
            order.status = "cancelled"
            d = await session.get(Delivery, uuid.UUID(e["delivery_id"]))
            if d:
                await session.delete(d)
        elif op == "order_status":
            order = await session.get(Order, uuid.UUID(e["id"]))
            order.status = e["before"]
        elif op == "production_log":
            lg = await session.get(ProductionLog, uuid.UUID(e["id"]))
            po = await session.get(ProductionOrder, uuid.UUID(e["po_id"]))
            if lg:
                await session.delete(lg)
            if po:
                po.completed_qty = (po.completed_qty or 0) - Decimal(str(e["qty"]))
                po.status = e.get("before_status") or "in_progress"
        elif op == "trip":
            trip = await session.get(Trip, uuid.UUID(e["id"]))
            b = e["before"]
            trip.status = b["status"]
            trip.completed_at = datetime.fromisoformat(b["completed_at"]) if b.get("completed_at") else None
            trip.destination = b.get("destination")
        elif op == "trip_created":
            trip = await session.get(Trip, uuid.UUID(e["id"]))
            if trip:
                await session.delete(trip)
        elif op == "created":
            # records the command made up on the spot. Effects run newest first, so by now everything that used
            # them in this command has already been reversed.
            await session.flush()
            model, rid = e.get("model"), uuid.UUID(e["id"])
            if model == "Item":
                item = await session.get(Item, rid)
                if item and not await _item_used_elsewhere(session, item.id, cmd.id):
                    item.meta = {**(item.meta or {}), "hidden": True, "undone": True}
                    item.stock_qty, item.reserved_qty = Decimal("0"), Decimal("0")
            elif model == "Vehicle":
                v = await session.get(Vehicle, rid)
                trips = (await session.execute(select(func.count()).select_from(Trip).where(Trip.vehicle_id == rid))).scalar() or 0
                if v and not trips:
                    await session.delete(v)
            elif model == "ProductionOrder":
                po = await session.get(ProductionOrder, rid)
                logs = (await session.execute(select(func.count()).select_from(ProductionLog)
                                              .where(ProductionLog.production_order_id == rid))).scalar() or 0
                if po and not logs:
                    await session.delete(po)
            # a new customer/supplier is kept: their voided bills still name them, and their balance is back to zero
        n += 1
    await session.flush()
    return n
