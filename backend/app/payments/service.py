"""UPI payments that arrive without the owner saying anything.

Two set-ups, chosen in Payments → Connect:

* merchant  – the shop shows a PhonePe / Paytm / Google Pay / BharatPe QR. The merchant app announces each
              payment. With "check against bank" on (the default) BOS waits for the bank's own credit message
              for the same money (same UPI reference, or same amount within the time window) before it records
              the sale, and marks it Verified. A settlement credit (the merchant paying out a batch) verifies
              every waiting payment it adds up to.
* bank      – the shop shows the bank's own UPI QR. The bank's credit SMS is the record; BOS adds it at once.
              If a merchant notification for the same money turns up as well, the entry is upgraded to Verified.

Every payment becomes an ordinary BOS command (VoiceCommand) with channel bank | merchant | verified, so it shows up
in history, counts in today's sales, and can be undone like anything spoken. A payer who owes money is credited
against their dues first; the rest is a UPI sale."""
from __future__ import annotations

import hashlib
import secrets
import time
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app import audit
from app.agents.resolve import build_plan, resolve_party
from app.agents.runner import _persist, _result, _run_graph, apply_reversal
from app.i18n.languages import LANGUAGES
from app.i18n.replies import fmt_inr, t
from app.models import Business, Membership, Party, PaymentDevice, PaymentSignal, Transaction, User, VoiceCommand
from app.nlu.schema import ParsedAction
from app.payments.parse import Payment, parse
from app.security import BusinessCtx
from app.services import kpis
from app.services.timeutil import day_bounds, today_ist

DEFAULTS = {"enabled": True, "mode": "bank", "verify": True, "window_min": 30, "retain_days": 180}
LIVE = ("recorded", "waiting", "review")


def settings_of(business: Business) -> dict:
    return {**DEFAULTS, **((business.settings or {}).get("payments") or {})}


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def new_token() -> str:
    return "bosp_" + secrets.token_urlsafe(24)


def _aware(d: datetime | None) -> datetime:
    if d is None:
        return datetime.now(timezone.utc)
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


async def owner_ctx(session: AsyncSession, business: Business, user_id: uuid.UUID | None = None) -> BusinessCtx:
    user = await session.get(User, user_id or business.owner_id)
    m = (await session.execute(select(Membership).where(Membership.business_id == business.id,
                                                        Membership.user_id == user.id))).scalar_one_or_none()
    return BusinessCtx(user, business, m.role if m else "owner")


# --------------------------------------------------------------------------- matching
async def _counterpart(session: AsyncSession, sig: PaymentSignal, want: str, statuses: tuple[str, ...],
                       window: timedelta) -> PaymentSignal | None:
    q = select(PaymentSignal).where(PaymentSignal.business_id == sig.business_id, PaymentSignal.source == want,
                                    PaymentSignal.status.in_(statuses), PaymentSignal.matched_id.is_(None),
                                    PaymentSignal.id != sig.id)
    rows = (await session.execute(q.order_by(PaymentSignal.received_at))).scalars().all()
    if sig.ref:
        for r in rows:
            if r.ref == sig.ref:
                return r
    at = _aware(sig.received_at)
    near = [r for r in rows if r.amount == sig.amount and abs(_aware(r.received_at) - at) <= window and not (r.ref and sig.ref)]
    if not near:
        return None
    if sig.payer_name:                       # two ₹100 payments in ten minutes: prefer the one with the same name
        same = [r for r in near if r.payer_name and r.payer_name.lower() == sig.payer_name.lower()]
        if same:
            return same[0]
    return min(near, key=lambda r: abs(_aware(r.received_at) - at))


def _subset_sum(rows: list[PaymentSignal], target: Decimal) -> list[PaymentSignal] | None:
    """Waiting merchant payments that a settlement credit pays out. Oldest-first run, then a small search."""
    run, acc = [], Decimal("0")
    for r in rows:
        run.append(r)
        acc += r.amount
        if acc == target:
            return run
    rows = rows[:18]
    best: list[PaymentSignal] | None = None

    def walk(i: int, picked: list[PaymentSignal], total: Decimal) -> None:
        nonlocal best
        if best is not None or total > target:
            return
        if total == target and picked:
            best = list(picked)
            return
        for j in range(i, len(rows)):
            picked.append(rows[j])
            walk(j + 1, picked, total + rows[j].amount)
            picked.pop()
    walk(0, [], Decimal("0"))
    return best


# --------------------------------------------------------------------------- recording
async def _record(session: AsyncSession, ctx: BusinessCtx, sig: PaymentSignal, channel: str,
                  other: PaymentSignal | None = None) -> dict:
    """Turn one payment into books: dues first, the rest a UPI sale. Runs the same agent graph as a spoken command."""
    started = time.perf_counter()
    biz = ctx.business
    lang = biz.language if biz.language in LANGUAGES else "en"
    name = sig.payer_name or (other.payer_name if other else None)
    vpa = sig.payer_vpa or (other.payer_vpa if other else None)
    ref = sig.ref or (other.ref if other else None)
    amount = float(sig.amount)
    party = None
    if name:
        cand = await resolve_party(session, biz.id, name, "customer")
        if cand and cand.get("id") and not cand.get("ambiguous") and cand.get("kind") == "customer":
            party = cand
    if party is None and vpa:
        for p in (await session.execute(select(Party).where(Party.business_id == biz.id))).scalars().all():
            if vpa in [a.lower() for a in (p.aliases or [])]:
                party = {"id": str(p.id), "name": p.name, "balance": float(p.balance or 0)}
                break
    due = max(0.0, float(party["balance"])) if party else 0.0
    actions: list[ParsedAction] = []
    if party and due > 0:
        actions.append(ParsedAction(type="payment_in", party=party["name"], amount=round(min(due, amount), 2), payment_mode="upi", confidence=1.0))
    rest = round(amount - (min(due, amount) if party else 0.0), 2)
    if rest > 0:
        actions.append(ParsedAction(type="sale", party=party["name"] if party else None, amount=rest, payment_mode="upi", confidence=1.0))
    plan = await build_plan(session, biz, actions)
    shown = name or (vpa.split("@")[0] if vpa else None) or t(lang, "upi_someone")
    where = {"bank": sig.bank or "bank", "merchant": sig.provider or "merchant app", "verified": "merchant + bank"}[channel]
    note = f"UPI · {shown}" + (f" · ref {ref}" if ref else "") + f" · {where}"
    for p in plan:
        p["note"], p["paid"], p["mode"], p["missing"] = note, p["total"], "upi", []
        if party:
            p["party"] = {**(p.get("party") or {}), "id": party["id"], "name": party["name"], "new": False}
        else:
            p["party"] = None
    transcript = f"UPI ₹{fmt_inr(amount)} from {shown}"
    cmd = VoiceCommand(business_id=biz.id, user_id=ctx.user.id, channel=channel, transcript=transcript, language=lang,
                       reply_language=lang, engine="upi", status="received",
                       understanding={"payment": {"signal_id": str(sig.id), "source": channel, "bank": sig.bank,
                                                  "provider": sig.provider or (other.provider if other else None)}})
    session.add(cmd)
    await session.flush()
    out = await _run_graph(session, ctx, cmd, {"confirmed": True, "plan": plan, "text": transcript, "language": lang,
                                               "preferred_language": lang, "command_id": str(cmd.id), "status": "executing",
                                               "trace": [{"agent": "Payments Agent", "title": f"UPI credit read from {where}",
                                                          "detail": note, "ms": 0, "status": "done", "icon": "qr_code"}],
                                               "cards": [], "effects": [], "replies": []})
    _persist(cmd, out, started)
    key = "upi_collected" if party and due > 0 and rest <= 0 else "upi_recorded"
    cmd.reply_text = t(lang, key, amount=fmt_inr(amount), name=shown)
    sig.status, sig.command_id, sig.decided_at = "recorded", cmd.id, datetime.now(timezone.utc)
    sig.kind = "payment_in" if key == "upi_collected" else ("mixed" if party and due > 0 else "sale")
    sig.party_id = uuid.UUID(party["id"]) if party else None
    sig.verified = channel == "verified"
    await audit.append(session, biz.id, ctx.user.id, "payment.recorded", "payment_signal", str(sig.id),
                       {"amount": amount, "source": channel, "ref": ref, "command_id": str(cmd.id)})
    return _result(cmd)


# --------------------------------------------------------------------------- the entry point
async def ingest(session: AsyncSession, business: Business, text: str, sender: str | None = None, source: str | None = None,
                 channel: str = "sms", received_at: datetime | None = None, device_id: uuid.UUID | None = None,
                 user_id: uuid.UUID | None = None) -> dict:
    """Read one message. Returns {"status": skipped|duplicate|recorded|waiting|matched|info|off, ...}.
    Nothing is stored for a message that is not a UPI credit."""
    cfg = settings_of(business)
    if not cfg["enabled"]:
        return {"status": "off"}
    pay: Payment | None = parse(text, sender, source)
    if pay is None:
        return {"status": "skipped"}
    await audit.lock_business(session, business.id)
    dup = (await session.execute(select(PaymentSignal).where(PaymentSignal.business_id == business.id,
                                                             PaymentSignal.fingerprint == pay.fingerprint))).scalar_one_or_none()
    if dup:
        return {"status": "duplicate", "id": str(dup.id)}
    sig = PaymentSignal(business_id=business.id, device_id=device_id, source=pay.kind, channel=channel,
                        amount=Decimal(str(pay.amount)), payer_name=pay.payer_name, payer_vpa=pay.payer_vpa, ref=pay.ref,
                        bank=pay.bank, provider=pay.provider, account_last4=pay.account_last4, masked_text=pay.masked,
                        fingerprint=pay.fingerprint, received_at=_aware(received_at), status="waiting")
    session.add(sig)
    await session.flush()
    window = timedelta(minutes=int(cfg["window_min"]))
    ctx = await owner_ctx(session, business, user_id)
    result: dict | None = None
    if pay.kind == "bank":
        m = await _counterpart(session, sig, "merchant", ("waiting", "review"), window)
        if m:                                                  # merchant said it first; the bank confirms it
            result = await _record(session, ctx, m, "verified", other=sig)
            sig.status, sig.matched_id, m.matched_id, sig.verified = "matched", m.id, sig.id, True
        elif cfg["mode"] == "merchant" and cfg["verify"]:
            pass                                               # may be a personal credit; wait for the merchant app
        else:
            result = await _record(session, ctx, sig, "bank")
    elif pay.kind == "merchant":
        b = await _counterpart(session, sig, "bank", ("waiting", "review"), window)
        if b:
            result = await _record(session, ctx, sig, "verified", other=b)
            b.status, b.matched_id, sig.matched_id, b.verified = "matched", sig.id, b.id, True
        else:
            done = await _counterpart(session, sig, "bank", ("recorded",), window)
            if done:                                           # bank SMS already booked it: just upgrade the badge
                sig.status, sig.matched_id, done.matched_id, done.verified = "matched", done.id, sig.id, True
                if done.command_id:
                    cmd = await session.get(VoiceCommand, done.command_id)
                    if cmd:
                        cmd.channel = "verified"
                if sig.payer_name and not done.payer_name:
                    done.payer_name = sig.payer_name
            elif not cfg["verify"]:
                result = await _record(session, ctx, sig, "merchant")
    else:                                                      # settlement: a payout of many merchant payments
        day0, _ = day_bounds(today_ist() - timedelta(days=3))
        waiting = (await session.execute(select(PaymentSignal).where(
            PaymentSignal.business_id == business.id, PaymentSignal.source == "merchant",
            PaymentSignal.status.in_(("waiting", "review")), PaymentSignal.matched_id.is_(None),
            PaymentSignal.received_at >= day0).order_by(PaymentSignal.received_at))).scalars().all()
        batch = _subset_sum(list(waiting), sig.amount)
        sig.status = "info"
        if batch:
            for m in batch:
                await _record(session, ctx, m, "verified", other=sig)
                m.matched_id = sig.id
            sig.status, sig.verified = "matched", True
    await kpis.invalidate(business.id)
    await session.commit()
    out = {"status": sig.status, "id": str(sig.id), "source": sig.source, "amount": float(sig.amount),
           "payer": sig.payer_name, "verified": sig.verified}
    if result:
        out["command"] = {"id": result["command_id"], "reply": result["reply"], "channel": result["channel"]}
    return out


async def sweep(session: AsyncSession, business: Business) -> int:
    """Payments that waited longer than the window for their other half go to the owner to decide."""
    cfg = settings_of(business)
    cutoff = datetime.now(timezone.utc) - timedelta(minutes=int(cfg["window_min"]))
    rows = (await session.execute(select(PaymentSignal).where(PaymentSignal.business_id == business.id,
                                                              PaymentSignal.status == "waiting",
                                                              PaymentSignal.received_at < cutoff))).scalars().all()
    for r in rows:
        r.status = "review"
    # storage limit: message text older than the retention period is erased (the books entry stays)
    old = datetime.now(timezone.utc) - timedelta(days=int(cfg["retain_days"]))
    purged = (await session.execute(update(PaymentSignal).where(
        PaymentSignal.business_id == business.id, PaymentSignal.received_at < old,
        PaymentSignal.masked_text != "[expired]").values(masked_text="[expired]", payer_vpa=None))).rowcount
    if rows or purged:
        await session.commit()
    return len(rows)


async def accept(session: AsyncSession, ctx: BusinessCtx, signal_id: uuid.UUID) -> dict:
    sig = await session.get(PaymentSignal, signal_id)
    if not sig or sig.business_id != ctx.business.id or sig.status not in ("waiting", "review", "ignored"):
        raise ValueError("This payment can't be added")
    await audit.lock_business(session, ctx.business.id)
    res = await _record(session, ctx, sig, "merchant" if sig.source == "merchant" else "bank")
    await kpis.invalidate(ctx.business.id)
    await session.commit()
    return res


async def ignore(session: AsyncSession, ctx: BusinessCtx, signal_id: uuid.UUID) -> dict:
    """Not a sale (a family transfer, a refund…). If it was already booked, the entry is reversed."""
    sig = await session.get(PaymentSignal, signal_id)
    if not sig or sig.business_id != ctx.business.id or sig.status == "ignored":
        raise ValueError("Nothing to ignore")
    await audit.lock_business(session, ctx.business.id)
    if sig.status == "recorded" and sig.command_id:
        cmd = await session.get(VoiceCommand, sig.command_id)
        if cmd and cmd.status == "executed":
            await apply_reversal(session, ctx, cmd)
            cmd.status, cmd.undone_at = "undone", datetime.now(timezone.utc)
    sig.status, sig.decided_at = "ignored", datetime.now(timezone.utc)
    await audit.append(session, ctx.business.id, ctx.user.id, "payment.ignored", "payment_signal", str(sig.id), {"amount": float(sig.amount)})
    await kpis.invalidate(ctx.business.id)
    await session.commit()
    return {"status": "ignored", "id": str(sig.id)}


# --------------------------------------------------------------------------- reading back
def as_dict(r: PaymentSignal) -> dict:
    badge = "verified" if r.verified else r.source
    return {"id": str(r.id), "source": r.source, "badge": badge, "channel": r.channel, "status": r.status,
            "verified": r.verified, "amount": float(r.amount), "payer": r.payer_name, "vpa": r.payer_vpa, "ref": r.ref,
            "bank": r.bank, "provider": r.provider, "account": f"XX{r.account_last4}" if r.account_last4 else None,
            "text": r.masked_text, "kind": r.kind, "command_id": str(r.command_id) if r.command_id else None,
            "received_at": _aware(r.received_at).isoformat()}


async def today(session: AsyncSession, business: Business, lang: str | None = None, day=None) -> dict:
    await sweep(session, business)
    d = day or today_ist()
    start, end = day_bounds(d)
    rows = (await session.execute(select(PaymentSignal).where(
        PaymentSignal.business_id == business.id, PaymentSignal.received_at >= start, PaymentSignal.received_at < end)
        .order_by(PaymentSignal.received_at.desc()))).scalars().all()
    pending = (await session.execute(select(PaymentSignal).where(
        PaymentSignal.business_id == business.id, PaymentSignal.status.in_(("waiting", "review")),
        PaymentSignal.received_at < start))).scalars().all()        # older items still needing a decision
    rec = [r for r in rows if r.status == "recorded"]
    lang = lang if lang in LANGUAGES else (business.language or "en")
    totals = {"received": float(sum((r.amount for r in rec), Decimal("0"))), "count": len(rec),
              "verified": len([r for r in rec if r.verified]), "bank": len([r for r in rec if not r.verified and r.source == "bank"]),
              "merchant": len([r for r in rec if not r.verified and r.source == "merchant"]),
              "waiting": len([r for r in rows + pending if r.status == "waiting"]),
              "review": len([r for r in rows + pending if r.status == "review"])}
    key, params = summary_params(rec, totals, lang)
    text = t(lang, key, **params)
    if totals["waiting"]:
        text += " " + t(lang, "upi_waiting", count=totals["waiting"])
    return {"date": d.isoformat(), "settings": settings_of(business), "totals": totals,
            "by_source": await money_in_by_source(session, business.id, start, end),
            "items": _paired(list(pending) + list(rows)),
            "summary": {"text": text, "language": lang, "bcp47": LANGUAGES[lang].bcp47}}


async def money_in_by_source(session: AsyncSession, bid: uuid.UUID, start: datetime, end: datetime) -> dict:
    """Money received today, split by how it reached BOS: said by the owner, a bank SMS, a merchant app, or both."""
    rows = (await session.execute(
        select(VoiceCommand.channel, func.coalesce(func.sum(Transaction.paid), 0), func.count(Transaction.id))
        .select_from(Transaction).outerjoin(VoiceCommand, VoiceCommand.id == Transaction.command_id)
        .where(Transaction.business_id == bid, Transaction.status == "posted", Transaction.kind.in_(("sale", "payment_in")),
               Transaction.created_at >= start, Transaction.created_at < end)
        .group_by(VoiceCommand.channel))).all()
    out = {k: {"amount": 0.0, "count": 0} for k in ("voice", "bank", "merchant", "verified")}
    for ch, amt, n in rows:
        k = ch if ch in ("bank", "merchant", "verified") else "voice"
        out[k]["amount"] += float(amt or 0)
        out[k]["count"] += int(n or 0)
    return out


def _paired(rows: list[PaymentSignal]) -> list[dict]:
    """A merchant notice and the bank SMS for the same money are one payment: show one row carrying both."""
    by_id = {r.id: r for r in rows}
    out = []
    for r in rows:
        if r.status == "matched" and r.source != "settlement":
            continue
        d = as_dict(r)
        other = by_id.get(r.matched_id) if r.matched_id else None
        if other is not None:
            d["pair"] = {"source": other.source, "bank": other.bank, "provider": other.provider, "text": other.masked_text,
                         "ref": other.ref, "received_at": _aware(other.received_at).isoformat()}
        out.append(d)
    return out


def summary_params(rec: list[PaymentSignal], totals: dict, lang: str) -> tuple[str, dict]:
    if not rec:
        return "upi_none", {}
    latest = ", ".join(t(lang, "upi_item", amount=fmt_inr(float(r.amount)), name=r.payer_name or t(lang, "upi_someone"))
                       for r in sorted(rec, key=lambda r: _aware(r.received_at), reverse=True)[:3])
    return "upi_summary", {"amount": fmt_inr(totals["received"]), "count": totals["count"], "verified": totals["verified"],
                           "latest": t(lang, "upi_latest", items=latest)}


async def spoken_today(session: AsyncSession, business: Business, lang: str) -> tuple[str, dict, float]:
    """For the voice question 'how much came by UPI today?' (read-only: runs inside a command)."""
    start, end = day_bounds(today_ist())
    rows = (await session.execute(select(PaymentSignal).where(
        PaymentSignal.business_id == business.id, PaymentSignal.received_at >= start,
        PaymentSignal.received_at < end))).scalars().all()
    rec = [r for r in rows if r.status == "recorded"]
    totals = {"received": float(sum((r.amount for r in rec), Decimal("0"))), "count": len(rec),
              "verified": len([r for r in rec if r.verified])}
    key, params = summary_params(rec, totals, lang)
    return key, params, totals["received"]


async def device_for(session: AsyncSession, token: str) -> PaymentDevice | None:
    if not token or not token.startswith("bosp_") or len(token) > 80:
        return None
    dev = (await session.execute(select(PaymentDevice).where(PaymentDevice.token_hash == hash_token(token)))).scalar_one_or_none()
    return dev if dev and dev.revoked_at is None else None


async def seed_demo(session: AsyncSession, business: Business) -> None:
    """A few UPI payments for a demo shop, so the Payments screen shows every kind of entry."""
    custs = (await session.execute(select(Party).where(Party.business_id == business.id, Party.kind == "customer",
                                                       Party.balance > 0).order_by(Party.name).limit(1))).scalars().all()
    owing = custs[0].name.upper() if custs else "RAMESH KUMAR"
    now = datetime.now(timezone.utc)
    start, _ = day_bounds(today_ist())
    span = max((now - start).total_seconds(), 600)

    def at(frac: float) -> datetime:
        return start + timedelta(seconds=span * frac)
    msgs = [
        (f"Dear UPI user A/C X4821 credited by Rs640.00 on date today trf from KAVYA RAO Refno 6331{business.id.int % 10**8:08d}. -SBI",
         "AD-SBIUPI", "sms", at(0.35)),
        (f"Rs.1,180.00 credited to a/c XXXXXX4821 by a/c linked to VPA imran.sheikh@okicici (UPI Ref No 6331{(business.id.int // 7) % 10**8:08d}).",
         "VM-HDFCBK", "sms", at(0.55)),
        (f"₹420 received from DEEPA NAIR via PhonePe. UPI Ref 6332{(business.id.int // 11) % 10**8:08d}", "com.phonepe.app", "notification", at(0.7)),
        (f"INR 420.00 credited to A/c no. XX4821. Info- UPI/P2M/6332{(business.id.int // 11) % 10**8:08d}/DEEPA NAIR/Payment. - Axis Bank",
         "AX-AXISBK", "sms", at(0.71)),
        (f"Dear UPI user A/C X4821 credited by Rs300.00 on date today trf from {owing} Refno 6333{(business.id.int // 13) % 10**8:08d}. -SBI",
         "AD-SBIUPI", "sms", at(0.85)),
    ]
    for text, sender, src, when in msgs:
        await ingest(session, business, text, sender=sender, source=src, channel=src if src == "notification" else "sms",
                     received_at=min(when, now))
