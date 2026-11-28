"""Mentor demos: realistic events played into a DEMO shop, so anyone can see each feature work in a minute.

Every scenario uses the same code path as real life: a payment message goes through the same reader and matcher
as a message from the BOS phone app; the GST demo uses the same return builder and practice filing.
Scenarios only run in demo businesses (Business.is_demo), never in a real shop's books."""
from __future__ import annotations

import random
from datetime import datetime, timezone

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Business, GstReturn, Item, Party
from app.payments import service as payments

NAMES = ["KAVYA RAO", "IMRAN SHEIKH", "DEEPA NAIR", "ARJUN MEHTA", "SUNITA DEVI", "RAHUL VERMA", "FATIMA BEGUM", "VIKRAM SINGH",
         "LATHA KRISHNAN", "MOHAN DAS", "PRIYA IYER", "SURESH GOWDA", "ANJALI SEN", "KARTHIK RAJ", "NEHA JOSHI", "PRAKASH PATIL"]
SCENARIOS = ["bank_sms", "merchant", "merchant_bank", "dues_upi", "gst_reset"]


def _ref() -> str:
    return "6" + "".join(random.choices("0123456789", k=11))


def _amount() -> int:
    return random.choice([120, 180, 240, 260, 340, 380, 450, 520, 640, 760, 880])


async def run(session: AsyncSession, ctx, name: str, params: dict | None = None) -> dict:
    biz: Business = ctx.business
    if not biz.is_demo:
        raise PermissionError("Demos only run in a demo shop, never in your own books. Open the demo shop first.")
    params = params or {}
    now = datetime.now(timezone.utc)
    if name == "bank_sms":
        payer, amt, ref = random.choice(NAMES), _amount(), _ref()
        text = f"Dear UPI user A/C X4821 credited by Rs{amt}.00 on date {now:%d%b%y} trf from {payer} Refno {ref}. -SBI"
        res = await payments.ingest(session, biz, text, sender="AD-SBIUPI", source="sms", channel="sms", received_at=now, user_id=ctx.user.id)
        return {"scenario": name, "message": text, "sender": "AD-SBIUPI (State Bank of India SMS)", "result": res}
    if name == "merchant":
        payer, amt, ref = random.choice(NAMES), _amount(), _ref()
        name_t = payer.title()
        text = f"₹{amt} received from {name_t} via PhonePe. UPI Ref {ref}"
        res = await payments.ingest(session, biz, text, sender="com.phonepe.app", source="notification", channel="notification",
                                    received_at=now, user_id=ctx.user.id)
        return {"scenario": name, "message": text, "sender": "PhonePe Business app notification", "result": res,
                "next": {"name": "merchant_bank", "params": {"amount": amt, "ref": ref, "payer": payer}}}
    if name == "merchant_bank":
        amt, ref, payer = int(params.get("amount") or _amount()), str(params.get("ref") or _ref()), str(params.get("payer") or random.choice(NAMES))
        text = f"INR {amt}.00 credited to A/c no. XX4821. Info- UPI/P2M/{ref}/{payer}/Payment. - Axis Bank"
        res = await payments.ingest(session, biz, text, sender="AX-AXISBK", source="sms", channel="sms", received_at=now, user_id=ctx.user.id)
        return {"scenario": name, "message": text, "sender": "AX-AXISBK (Axis Bank SMS)", "result": res}
    if name == "dues_upi":
        who = (await session.execute(select(Party).where(Party.business_id == biz.id, Party.kind == "customer", Party.balance > 0)
                                     .order_by(Party.balance.desc()).limit(1))).scalars().first()
        if not who:
            raise ValueError("No customer owes money in this demo shop right now.")
        amt = int(min(float(who.balance), 500))
        text = f"Dear UPI user A/C X4821 credited by Rs{amt}.00 on date {now:%d%b%y} trf from {who.name.upper()} Refno {_ref()}. -SBI"
        before = float(who.balance)
        res = await payments.ingest(session, biz, text, sender="AD-SBIUPI", source="sms", channel="sms", received_at=now, user_id=ctx.user.id)
        await session.refresh(who)
        return {"scenario": name, "message": text, "sender": "AD-SBIUPI (State Bank of India SMS)", "result": res,
                "party": {"name": who.name, "before": before, "after": float(who.balance)}}
    if name == "gst_reset":
        return await _gst_reset(session, biz)
    raise ValueError(f"Unknown demo. Use one of: {', '.join(SCENARIOS)}")


async def _gst_reset(session: AsyncSession, biz: Business) -> dict:
    """Start the GST demo again: forget prepared and filed returns, leave one item without HSN and rate (the
    'fix' step), and empty the practice tax ledger, so approval, the code and 'pay tax first' all show again."""
    from app.gst import service as gst
    from app.gst.provider import get_provider
    await gst.seed_demo(session, biz)
    items = (await session.execute(select(Item).where(Item.business_id == biz.id).order_by(Item.name))).scalars().all()
    if len(items) > 2:
        items[-1].hsn, items[-1].gst_rate = None, None
    await session.execute(delete(GstReturn).where(GstReturn.business_id == biz.id))
    prov = get_provider()
    if not prov.real:
        for k in [k for k in prov.cash if k.endswith(str(biz.id))]:
            prov.cash.pop(k, None)
    await session.commit()
    return {"scenario": "gst_reset", "ok": True, "item_to_fix": items[-1].name if len(items) > 2 else None}

