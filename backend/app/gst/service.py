"""The GST agent: keeps the GST profile, numbers invoices, prepares each period's returns, asks the owner to
approve, and files after approval.

Approval is the owner's own OTP. The GST system sends an EVC code to the mobile registered on the GST portal;
the owner enters it in BOS; that code is what signs the return. BOS cannot file without it, and nobody but the
owner receives it. Before sending, BOS rebuilds the return and refuses if any sale in the period changed after
the owner approved (then the owner sees the new figures and approves again)."""
from __future__ import annotations

import uuid
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app import audit
from app.gst import rules
from app.gst.build import build, profile_of
from app.gst.gstin import STATES, clean, state_of, validate
from app.gst.provider import FilingError, WrongCode, get_provider
from app.models import Business, GstReturn, Transaction
from app.security import BusinessCtx
from app.services.timeutil import today_ist

LIVE = ("draft", "approved", "otp_sent", "needs_payment", "failed")


# --------------------------------------------------------------------------- invoice numbers
def next_invoice_no(business: Business, txn: Transaction, force: bool = False) -> str | None:
    """Consecutive, unique per financial year, at most 16 characters: BOS/26-27/00042.
    Only once the business has told BOS it is GST-registered (or when a return is being prepared)."""
    prof = profile_of(business)
    if not (prof.get("registered") or force):
        return None
    when = (txn.created_at or datetime.now(timezone.utc)) + timedelta(hours=5, minutes=30)
    fy = rules.financial_year(when.date())
    seq = dict(prof.get("seq") or {})
    n = int(seq.get(fy, 0)) + 1
    seq[fy] = n
    prof["seq"] = seq
    business.settings = {**(business.settings or {}), "gst": prof}
    prefix = (prof.get("invoice_prefix") or "BOS")[:4].upper()
    return f"{prefix}/{fy}/{n:05d}"[:16]


def next_credit_note_no(business: Business, txn: Transaction) -> str | None:
    """Credit notes for goods returned get their own series: CN/26-27/00003 (GST rule 53)."""
    prof = profile_of(business)
    if not prof.get("registered"):
        return None
    when = (txn.created_at or datetime.now(timezone.utc)) + timedelta(hours=5, minutes=30)
    fy = rules.financial_year(when.date())
    seq = dict(prof.get("cn_seq") or {})
    n = int(seq.get(fy, 0)) + 1
    seq[fy] = n
    prof["cn_seq"] = seq
    business.settings = {**(business.settings or {}), "gst": prof}
    return f"CN/{fy}/{n:05d}"[:16]


# --------------------------------------------------------------------------- profile
FIELDS = ("registered", "registered_from", "gstin", "legal_name", "scheme", "comp_type", "frequency", "prices_include_tax", "default_rate",
          "default_hsn", "aato", "portal_username", "api_enabled", "auto_prepare", "invoice_prefix")


def public_profile(business: Business) -> dict:
    p = profile_of(business)
    out = {k: p.get(k) for k in FIELDS}
    st = state_of(p.get("gstin"))
    out["state"] = st
    out["state_name"] = STATES.get(st) if st else None
    out["provider"] = get_provider().name
    out["practice"] = not get_provider().real
    return out


async def save_profile(session: AsyncSession, ctx: BusinessCtx, patch: dict) -> dict:
    await audit.lock_business(session, ctx.business.id)     # settings also hold the invoice counter
    biz = await session.get(Business, ctx.business.id)
    await session.refresh(biz)
    prof = profile_of(biz)
    for k, v in patch.items():
        if k in FIELDS and v is not None:
            prof[k] = v
    if "gstin" in patch and patch["gstin"]:
        g = clean(patch["gstin"])
        ok, why = validate(g)
        if not ok:
            raise ValueError(why)
        prof["gstin"] = g
        prof["registered"] = True
    if prof.get("default_rate") not in (None, ""):
        if float(prof["default_rate"]) not in [float(r) for r in rules.RATES_NOW]:
            raise ValueError("The default rate must be a current GST rate: 0, 0.25, 3, 5, 18 or 40.")
    if prof.get("scheme") == "composition":
        prof["frequency"] = "quarterly"
    biz.settings = {**(biz.settings or {}), "gst": prof}
    await audit.append(session, biz.id, ctx.user.id, "gst.profile", "business", str(biz.id),
                       {k: prof.get(k) for k in FIELDS if k != "portal_username"})
    await session.commit()
    return public_profile(biz)


# --------------------------------------------------------------------------- preparing
async def prepare(session: AsyncSession, business: Business, form: str, period: str) -> GstReturn:
    # building a return can hand out invoice numbers: same lock and a fresh counter as every other writer
    await audit.lock_business(session, business.id)
    await session.refresh(business)
    prof = profile_of(business)
    ret = (await session.execute(select(GstReturn).where(GstReturn.business_id == business.id, GstReturn.form == form,
                                                         GstReturn.period == period))).scalar_one_or_none()
    if ret and ret.status == "filed":
        return ret
    out = await build(session, business, form, period)
    if ret is None:
        ret = GstReturn(business_id=business.id, form=form, period=period, gstin=prof.get("gstin") or "")
        session.add(ret)
    if ret.status in ("approved", "otp_sent", "needs_payment") and ret.approved_fingerprint != out["fingerprint"]:
        ret.status, ret.approved_at, ret.approved_by, ret.approved_fingerprint = "draft", None, None, None   # figures changed: ask again
        ret.error = "Sales in this period changed after you approved. Please check and approve again."
    ret.gstin = prof.get("gstin") or ""
    challan = (ret.summary or {}).get("challan") if ret.status == "needs_payment" else None
    ret.payload, ret.summary, ret.issues, ret.fingerprint = out["payload"], out["summary"], out["issues"], out["fingerprint"]
    if challan:
        ret.summary = {**ret.summary, "challan": challan}          # still owed: keep showing what to pay
    ret.due_on = rules.due_date(form, period, (prof.get("gstin") or "")[:2])
    ret.prepared_at = datetime.now(timezone.utc)
    if ret.status == "failed":
        ret.status = "draft"
    await session.flush()
    return ret


async def prepare_due(session: AsyncSession, business: Business, today: date | None = None) -> list[GstReturn]:
    """What the monthly job does: prepare the returns for the period that has just ended."""
    prof = profile_of(business)
    if not (prof.get("registered") and prof.get("gstin")):
        return []
    today = today or today_ist()
    out = [await prepare(session, business, form, period) for form, period in rules.due_periods(today, prof["frequency"], prof["scheme"])]
    await session.commit()
    return out


async def cron_all(session: AsyncSession) -> dict:
    n, done = 0, 0
    for biz in (await session.execute(select(Business))).scalars().all():
        prof = profile_of(biz)
        if prof.get("registered") and prof.get("gstin") and prof.get("auto_prepare", True):
            n += 1
            done += len(await prepare_due(session, biz))
    return {"businesses": n, "returns": done}


def current_periods(prof: dict, today: date) -> list[tuple[str, str]]:
    """The running period (to watch build up) plus the ones due."""
    due = rules.due_periods(today, prof.get("frequency", "monthly"), prof.get("scheme", "regular"))
    run = []
    if prof.get("scheme") == "composition":
        run = [("CMP08", rules.quarter_period(today))]
    elif prof.get("frequency") == "quarterly":
        run = [("GSTR1", rules.quarter_period(today)), ("GSTR3B", rules.quarter_period(today))]
    else:
        run = [("GSTR1", rules.month_period(today)), ("GSTR3B", rules.month_period(today))]
    return due + [r for r in run if r not in due]


async def overview(session: AsyncSession, business: Business) -> dict:
    prof = profile_of(business)
    if not (prof.get("registered") and prof.get("gstin")):
        return {"profile": public_profile(business), "returns": [], "setup": True}
    today = today_ist()
    for form, period in current_periods(prof, today):
        await prepare(session, business, form, period)
    await session.commit()
    rows = (await session.execute(select(GstReturn).where(GstReturn.business_id == business.id)
                                  .order_by(GstReturn.period.desc(), GstReturn.form))).scalars().all()
    return {"profile": public_profile(business), "setup": False, "returns": [brief(r) for r in rows[:24]],
            "next": next_action(rows, today), "alerts": await after_filing_changes(session, business, rows)}


async def after_filing_changes(session: AsyncSession, business: Business, rows: list[GstReturn]) -> list[dict]:
    """Sales cancelled or undone after their period was filed. A filed return cannot change; these need a credit
    note in a later GSTR-1 (or an amendment). BOS shows them so nothing is missed."""
    out = []
    for r in rows:
        if r.form not in ("GSTR1", "CMP08") or r.status != "filed" or not r.filed_at:
            continue
        start, end = rules.bounds(r.period)
        from app.services.timeutil import day_bounds
        t0, t1 = day_bounds(start)[0], day_bounds(end)[0]
        late = (await session.execute(select(Transaction).where(
            Transaction.business_id == business.id, Transaction.kind == "sale", Transaction.status == "void",
            Transaction.created_at >= t0, Transaction.created_at < t1, Transaction.voided_at > r.filed_at))).scalars().all()
        if late:
            out.append({"period": r.period, "label": rules.label(r.period), "count": len(late),
                        "amount": round(float(sum((t.total for t in late), Decimal("0"))), 2),
                        "invoices": [t.invoice_no for t in late if t.invoice_no][:10],
                        "text": f"{len(late)} sale(s) from {rules.label(r.period)} were cancelled after it was filed. "
                                "Issue a credit note for each in your next GSTR-1 (ask your accountant if unsure)."})
    return out


def brief(r: GstReturn) -> dict:
    s = r.summary or {}
    blocks = [i for i in (r.issues or []) if i.get("level") == "block" and i.get("code") != "open"]
    running = rules.bounds(r.period)[1] > today_ist()
    return {"id": str(r.id), "form": r.form, "period": r.period, "label": rules.label(r.period),
            "status": "running" if running and r.status == "draft" else r.status,
            "due_on": r.due_on.isoformat() if r.due_on else None, "tax": s.get("tax", 0), "taxable": s.get("taxable", 0),
            "payable": (s.get("payable") or {}).get("total"), "sales_count": s.get("sales_count", 0), "blocking": len(blocks),
            "warnings": len([i for i in (r.issues or []) if i.get("level") == "warn"]), "arn": r.arn,
            "filed_at": r.filed_at.isoformat() if r.filed_at else None, "error": r.error}


def next_action(rows: list[GstReturn], today: date) -> dict | None:
    open_ = [r for r in rows if r.status != "filed" and r.due_on and rules.bounds(r.period)[1] <= today]
    if not open_:
        return None
    r = min(open_, key=lambda x: (x.due_on, x.form != "GSTR1"))
    return {"id": str(r.id), "form": r.form, "period": r.period, "label": rules.label(r.period), "due_on": r.due_on.isoformat(),
            "days": (r.due_on - today).days, "status": r.status,
            "blocking": len([i for i in r.issues or [] if i.get("level") == "block" and i.get("code") != "open"])}


def detail(r: GstReturn) -> dict:
    return {**brief(r), "summary": r.summary, "issues": r.issues, "payload": r.payload, "fingerprint": r.fingerprint,
            "approved_at": r.approved_at.isoformat() if r.approved_at else None, "practice": (r.provider or get_provider().name) == "sandbox"}


# --------------------------------------------------------------------------- approval and filing
async def _get(session: AsyncSession, ctx: BusinessCtx, rid: uuid.UUID) -> GstReturn:
    r = await session.get(GstReturn, rid)
    if not r or r.business_id != ctx.business.id:
        raise ValueError("No such return")
    return r


async def approve(session: AsyncSession, ctx: BusinessCtx, rid: uuid.UUID) -> dict:
    """The owner says yes. BOS rebuilds the return, checks nothing blocks it, freezes the figures, and asks the
    GST system to send the owner's registered mobile a code."""
    if ctx.role != "owner":
        raise PermissionError("Only the owner can approve a GST return.")
    await audit.lock_business(session, ctx.business.id)
    r = await _get(session, ctx, rid)
    if r.status == "filed":
        raise ValueError("This return is already filed.")
    biz = await session.get(Business, ctx.business.id)
    r = await prepare(session, biz, r.form, r.period)
    blocks = [i for i in r.issues if i.get("level") == "block"]
    if blocks:
        await session.commit()
        raise ValueError("Fix these first: " + " ".join(i["text"] for i in blocks[:3]))
    if r.form == "GSTR3B":
        g1 = (await session.execute(select(GstReturn).where(GstReturn.business_id == biz.id, GstReturn.form == "GSTR1",
                                                            GstReturn.period == r.period))).scalar_one_or_none()
        if not g1 or g1.status != "filed":
            await session.commit()
            raise ValueError("File GSTR-1 for this period first. GSTR-3B takes its sales figures from GSTR-1 and cannot change them.")
    prof = profile_of(biz)
    prov = get_provider()
    r.approved_by, r.approved_at, r.approved_fingerprint = ctx.user.id, datetime.now(timezone.utc), r.fingerprint
    r.provider, r.error = prov.name, None
    try:
        needs_session = prov.real and not _session_live(prof)
        sent = await (prov.request_otp(r.gstin, prof.get("portal_username") or "") if needs_session
                      else prov.request_evc(r.gstin, r.form, rules.fp(r.period)))
    except FilingError as e:
        r.status, r.error = "failed", str(e)
        await session.commit()
        raise ValueError(str(e)) from e
    r.status = "otp_sent"
    r.provider_ref = "session" if needs_session else "evc"
    await audit.append(session, biz.id, ctx.user.id, "gst.approved", "gst_return", str(r.id),
                       {"form": r.form, "period": r.period, "fingerprint": r.fingerprint, "tax": (r.summary or {}).get("tax")})
    await session.commit()
    return {"status": r.status, "step": r.provider_ref, "practice_code": sent.get("practice_code"), "to": sent.get("to")}


def _session_live(prof: dict) -> bool:
    until = prof.get("api_session_until")
    return bool(until) and datetime.fromisoformat(until) > datetime.now(timezone.utc)


async def submit_code(session: AsyncSession, ctx: BusinessCtx, rid: uuid.UUID, otp: str) -> dict:
    """The owner enters the code. BOS checks the figures again, saves the return, checks tax can be paid from the
    cash ledger (GSTR-3B / CMP-08), and files with EVC. Returns the ARN."""
    if ctx.role != "owner":
        raise PermissionError("Only the owner can file a GST return.")
    await audit.lock_business(session, ctx.business.id)
    r = await _get(session, ctx, rid)
    if r.status not in ("otp_sent",):
        raise ValueError("Approve the return first.")
    biz = await session.get(Business, ctx.business.id)
    fresh = await build(session, biz, r.form, r.period)
    if fresh["fingerprint"] != r.approved_fingerprint:
        await prepare(session, biz, r.form, r.period)
        await session.commit()
        raise ValueError("Sales in this period changed after you approved. Nothing was filed. Check the new figures and approve again.")
    prov = get_provider()
    prof = profile_of(biz)
    fp = rules.fp(r.period)
    try:
        if r.provider_ref == "session":            # first code opened an API session; now ask for the EVC code
            await prov.verify_otp(r.gstin, prof.get("portal_username") or "", otp)
            prof["api_session_until"] = (datetime.now(timezone.utc) + timedelta(hours=6)).isoformat()
            biz.settings = {**(biz.settings or {}), "gst": prof}
            sent = await prov.request_evc(r.gstin, r.form, fp)
            r.provider_ref = "evc"
            await session.commit()
            return {"status": "otp_sent", "step": "evc", "practice_code": sent.get("practice_code")}
        await prov.save(r.gstin, r.form, fp, r.payload)
        pay = (r.summary or {}).get("payable")
        if r.form in ("GSTR3B", "CMP08") and pay and pay.get("total", 0) > 0:
            bal = await prov.cash_balance(_ledger_key(prov, r))
            short = {h: round(pay[h] - bal.get(h, 0), 2) for h in ("igst", "cgst", "sgst") if pay[h] - bal.get(h, 0) > 0.009}
            if short:
                r.status = "needs_payment"
                r.error = None
                r.summary = {**r.summary, "challan": {**short, "total": round(sum(short.values()), 2)}}
                await audit.append(session, biz.id, ctx.user.id, "gst.needs_payment", "gst_return", str(r.id), short)
                await session.commit()
                return {"status": "needs_payment", "challan": r.summary["challan"]}
        res = await prov.file(r.gstin, r.form, fp, r.payload, otp)
        if not prov.real and pay and r.form in ("GSTR3B", "CMP08"):
            prov.fund(_ledger_key(prov, r), {h: -float(pay.get(h, 0)) for h in ("igst", "cgst", "sgst")})   # filing uses the cash
    except WrongCode as e:
        await session.commit()
        raise ValueError(str(e)) from e
    except FilingError as e:
        r.status, r.error = "failed", str(e)
        await audit.append(session, biz.id, ctx.user.id, "gst.failed", "gst_return", str(r.id), {"error": str(e)[:200]})
        await session.commit()
        raise ValueError(str(e)) from e
    r.status, r.arn, r.filed_at, r.error = "filed", res["arn"], datetime.now(timezone.utc), None
    await audit.append(session, biz.id, ctx.user.id, "gst.filed", "gst_return", str(r.id),
                       {"form": r.form, "period": r.period, "arn": r.arn, "provider": prov.name, "fingerprint": r.fingerprint})
    await session.commit()
    return {"status": "filed", "arn": r.arn, "practice": not prov.real}


async def paid(session: AsyncSession, ctx: BusinessCtx, rid: uuid.UUID) -> dict:
    """The owner paid the challan from their bank (BOS never pays tax). Ask for a fresh code to file."""
    if ctx.role != "owner":
        raise PermissionError("Only the owner can file a GST return.")
    await audit.lock_business(session, ctx.business.id)
    r = await _get(session, ctx, rid)
    if r.status != "needs_payment":
        raise ValueError("Nothing to pay for this return.")
    r.status = "approved"
    await session.commit()
    return await approve(session, ctx, rid)


async def sandbox_fund(session: AsyncSession, ctx: BusinessCtx, rid: uuid.UUID) -> dict:
    """Practice mode only: pretend the challan was paid, then carry on to filing."""
    if ctx.role != "owner":
        raise PermissionError("Only the owner can file a GST return.")
    prov = get_provider()
    if prov.real:
        raise ValueError("Only in practice mode. Pay the challan from your bank, then tap I have paid.")
    r = await _get(session, ctx, rid)
    prov.fund(_ledger_key(prov, r), (r.summary or {}).get("challan") or {})
    return await paid(session, ctx, rid)


def _ledger_key(prov, r) -> str:
    """The real portal keeps one cash ledger per GSTIN. In practice mode every demo shop shares one made-up GSTIN,
    so each shop gets its own pretend ledger."""
    return r.gstin if prov.real else f"{r.gstin}:{r.business_id}"


# --------------------------------------------------------------------------- voice
async def spoken(session: AsyncSession, business: Business) -> tuple[str, dict]:
    prof = profile_of(business)
    if not (prof.get("registered") and prof.get("gstin")):
        return "gst_none", {}
    today = today_ist()
    prev = rules.due_periods(today, prof["frequency"], prof["scheme"])
    form, period = (prev[0] if prev else (("CMP08", rules.quarter_period(today)) if prof["scheme"] == "composition"
                                         else ("GSTR1", rules.month_period(today))))
    if form == "GSTR1":
        form = "GSTR3B"            # the tax figure the owner cares about
    r = (await session.execute(select(GstReturn).where(GstReturn.business_id == business.id, GstReturn.form == form,
                                                       GstReturn.period == period))).scalar_one_or_none()
    if r is None:
        out = await build(session, business, form, period)
        s, status, arn, due, blocks = out["summary"], "draft", None, rules.due_date(form, period, prof["gstin"][:2]), \
            len([i for i in out["issues"] if i["level"] == "block" and i["code"] not in ("open", "api")])
    else:
        s, status, arn, due = r.summary, r.status, r.arn, r.due_on
        blocks = len([i for i in r.issues if i["level"] == "block" and i["code"] not in ("open", "api")])
    pay = (s.get("payable") or {}).get("total", s.get("tax", 0))
    params = {"period": rules.label(period), "sales": f"{s.get('invoice_value', 0):,.0f}", "tax": f"{s.get('tax', 0):,.0f}",
              "pay": f"{pay:,.0f}", "due": due.strftime("%d %b") if due else "", "arn": arn or "", "n": blocks}
    key = "gst_filed" if status == "filed" else ("gst_issues" if blocks else "gst_ready")
    return key, params


# --------------------------------------------------------------------------- demo
DEMO_GSTIN = "29DEMOA1234B1Z2"        # a made-up Karnataka GSTIN with a valid check character
DEMO_BUYER = "33AAAAA0000A1Z9"        # made-up Tamil Nadu GSTIN: shows an inter-state B2B sale
TYPE_DEFAULT = {"kirana": (5, "2106"), "wholesale": (5, "1006"), "medical": (5, "3004"), "textile": (5, "6205"),
                "retail": (18, "8517"), "construction": (18, "2523"), "manufacturing": (18, "8708"),
                "logistics": (18, "9965"), "services": (18, "9987")}


async def seed_demo(session: AsyncSession, business: Business) -> None:
    """A demo shop is GST-registered in practice mode, with HSN and rates on all items but one, so the GST section
    shows a real month, a B2B customer in another state, and one thing for the owner to fix."""
    from app.models import Item, Party
    rate, hsn = TYPE_DEFAULT.get(business.type, (18, "9987"))
    today = today_ist()
    fy_start = date(today.year if today.month >= 4 else today.year - 1, 4, 1)
    prof = profile_of(business) | {"registered": True, "registered_from": fy_start.isoformat(), "gstin": DEMO_GSTIN,
                                   "legal_name": business.name, "api_enabled": True, "portal_username": "demo_owner",
                                   "default_rate": rate, "default_hsn": hsn}
    business.settings = {**(business.settings or {}), "gst": prof}
    items = (await session.execute(select(Item).where(Item.business_id == business.id).order_by(Item.name))).scalars().all()
    for n, it in enumerate(items):
        if n == len(items) - 1 and len(items) > 2:
            continue                                     # left without HSN and rate on purpose
        sug = rules.suggest(it.name)
        it.hsn, it.gst_rate = (sug[0]["hsn"], Decimal(str(sug[0]["rate"]))) if sug else (hsn, Decimal(str(rate)))
    buyer = (await session.execute(select(Party).where(Party.business_id == business.id, Party.kind == "customer")
                                   .order_by(Party.name))).scalars().first()
    if buyer:
        buyer.gstin, buyer.state_code = DEMO_BUYER, "33"
    await session.flush()
