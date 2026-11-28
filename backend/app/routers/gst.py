"""GST: profile, monthly returns prepared by the agent, approval with the owner's OTP, filing. See app/gst/."""
from __future__ import annotations

import hmac
import json
import uuid
from decimal import Decimal

from fastapi import APIRouter, Depends, Header, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app import audit
from app.config import get_settings
from app.db import get_session
from app.gst import rules, service
from app.gst.gstin import clean, validate
from app.models import GstReturn, Item, Party
from app.security import BusinessCtx, business_ctx, require_manager

router = APIRouter(prefix="/v1/gst", tags=["gst"])


class ProfileIn(BaseModel):
    registered: bool | None = None
    registered_from: str | None = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    gstin: str | None = Field(default=None, max_length=20)
    legal_name: str | None = Field(default=None, max_length=120)
    scheme: str | None = Field(default=None, pattern="^(regular|composition)$")
    comp_type: str | None = Field(default=None, pattern="^(trader|manufacturer|restaurant|service)$")
    frequency: str | None = Field(default=None, pattern="^(monthly|quarterly)$")
    prices_include_tax: bool | None = None
    default_rate: float | None = None
    default_hsn: str | None = Field(default=None, pattern=r"^\d{4,8}$")
    aato: str | None = Field(default=None, pattern="^(upto5cr|above5cr)$")
    portal_username: str | None = Field(default=None, max_length=60)
    api_enabled: bool | None = None
    auto_prepare: bool | None = None
    invoice_prefix: str | None = Field(default=None, pattern=r"^[A-Za-z0-9]{1,4}$")


class ItemTaxIn(BaseModel):
    hsn: str = Field(pattern=r"^\d{4,8}$")
    rate: float


class PartyTaxIn(BaseModel):
    gstin: str | None = Field(default=None, max_length=20)
    state_code: str | None = Field(default=None, pattern=r"^\d{2}$")


class OtpIn(BaseModel):
    otp: str = Field(min_length=4, max_length=8, pattern=r"^\d+$")


def _err(e: Exception):
    if isinstance(e, PermissionError):
        raise HTTPException(403, str(e)) from e
    raise HTTPException(409, str(e)) from e


@router.get("")
async def overview(ctx: BusinessCtx = Depends(business_ctx), session: AsyncSession = Depends(get_session)):
    """The GST section: profile, this period and the last ones, what to do next."""
    return await service.overview(session, ctx.business)


@router.put("/profile")
async def put_profile(body: ProfileIn, ctx: BusinessCtx = Depends(require_manager), session: AsyncSession = Depends(get_session)):
    try:
        return {"profile": await service.save_profile(session, ctx, body.model_dump(exclude_none=True))}
    except ValueError as e:
        raise HTTPException(422, str(e)) from e


@router.get("/check-gstin")
async def check_gstin(gstin: str):
    ok, why = validate(gstin)
    g = clean(gstin)
    return {"ok": ok, "reason": why, "state": g[:2] if ok else None}


@router.get("/hsn")
async def hsn(q: str = ""):
    return {"suggestions": rules.suggest(q), "rates": [float(r) for r in rules.RATES_NOW]}


@router.get("/returns/{rid}")
async def get_return(rid: uuid.UUID, ctx: BusinessCtx = Depends(business_ctx), session: AsyncSession = Depends(get_session)):
    r = await session.get(GstReturn, rid)
    if not r or r.business_id != ctx.business.id:
        raise HTTPException(404, "No such return")
    if r.status != "filed":
        r = await service.prepare(session, ctx.business, r.form, r.period)
        await session.commit()
    return service.detail(r)


@router.get("/returns/{rid}/json")
async def download(rid: uuid.UUID, ctx: BusinessCtx = Depends(business_ctx), session: AsyncSession = Depends(get_session)):
    """The return as a JSON file in the GST portal's layout, for your accountant or the offline tool."""
    r = await session.get(GstReturn, rid)
    if not r or r.business_id != ctx.business.id:
        raise HTTPException(404, "No such return")
    name = f"{r.form}_{r.gstin}_{rules.fp(r.period)}.json"
    return Response(json.dumps(r.payload, indent=1, ensure_ascii=False), media_type="application/json",
                    headers={"content-disposition": f'attachment; filename="{name}"'})


@router.post("/returns/{rid}/approve")
async def approve(rid: uuid.UUID, ctx: BusinessCtx = Depends(business_ctx), session: AsyncSession = Depends(get_session)):
    """The owner approves. BOS asks the GST system to send a code to the GST-registered mobile."""
    try:
        return await service.approve(session, ctx, rid)
    except (ValueError, PermissionError) as e:
        _err(e)


@router.post("/returns/{rid}/file")
async def file(rid: uuid.UUID, body: OtpIn, ctx: BusinessCtx = Depends(business_ctx), session: AsyncSession = Depends(get_session)):
    """The owner enters the code; BOS files and returns the acknowledgement number (ARN)."""
    try:
        return await service.submit_code(session, ctx, rid, body.otp)
    except (ValueError, PermissionError) as e:
        _err(e)


@router.post("/returns/{rid}/paid")
async def paid(rid: uuid.UUID, ctx: BusinessCtx = Depends(business_ctx), session: AsyncSession = Depends(get_session)):
    try:
        if service.get_provider().real:
            return await service.paid(session, ctx, rid)
        return await service.sandbox_fund(session, ctx, rid)
    except (ValueError, PermissionError) as e:
        _err(e)


@router.put("/items/{item_id}")
async def item_tax(item_id: uuid.UUID, body: ItemTaxIn, ctx: BusinessCtx = Depends(require_manager), session: AsyncSession = Depends(get_session)):
    """Set an item's HSN and rate. Sale lines of the period that had no rate pick it up; filed periods never change."""
    item = await session.get(Item, item_id)
    if not item or item.business_id != ctx.business.id:
        raise HTTPException(404, "No such item")
    if Decimal(str(body.rate)) not in rules.RATES_NOW:
        raise HTTPException(422, "Use a current GST rate: 0, 0.25, 3, 5, 18 or 40.")
    item.hsn, item.gst_rate = body.hsn, Decimal(str(body.rate))
    await audit.append(session, ctx.business.id, ctx.user.id, "gst.item", "item", str(item.id), {"hsn": body.hsn, "rate": body.rate})
    await session.commit()
    return {"id": str(item.id), "name": item.name, "hsn": item.hsn, "rate": float(item.gst_rate)}


@router.get("/items")
async def items(ctx: BusinessCtx = Depends(business_ctx), session: AsyncSession = Depends(get_session)):
    rows = (await session.execute(select(Item).where(Item.business_id == ctx.business.id).order_by(Item.name))).scalars().all()
    return {"items": [{"id": str(i.id), "name": i.name, "unit": i.unit, "hsn": i.hsn,
                       "rate": float(i.gst_rate) if i.gst_rate is not None else None, "suggest": rules.suggest(i.name)} for i in rows]}


@router.put("/parties/{party_id}")
async def party_tax(party_id: uuid.UUID, body: PartyTaxIn, ctx: BusinessCtx = Depends(require_manager), session: AsyncSession = Depends(get_session)):
    """A customer's or supplier's GSTIN (makes their sales B2B, their purchases eligible for input credit)."""
    party = await session.get(Party, party_id)
    if not party or party.business_id != ctx.business.id:
        raise HTTPException(404, "No such customer or supplier")
    if body.gstin:
        ok, why = validate(body.gstin)
        if not ok:
            raise HTTPException(422, why)
        party.gstin, party.state_code = clean(body.gstin), clean(body.gstin)[:2]
    elif body.gstin == "":
        party.gstin = None
    if body.state_code:
        party.state_code = body.state_code
    await audit.append(session, ctx.business.id, ctx.user.id, "gst.party", "party", str(party.id), {"gstin": party.gstin})
    await session.commit()
    return {"id": str(party.id), "name": party.name, "gstin": party.gstin, "state_code": party.state_code}


@router.get("/parties")
async def parties(ctx: BusinessCtx = Depends(business_ctx), session: AsyncSession = Depends(get_session)):
    rows = (await session.execute(select(Party).where(Party.business_id == ctx.business.id).order_by(Party.name))).scalars().all()
    return {"parties": [{"id": str(p.id), "name": p.name, "kind": p.kind, "gstin": p.gstin, "state_code": p.state_code} for p in rows]}


@router.get("/invoices")
async def invoices(period: str, ctx: BusinessCtx = Depends(business_ctx), session: AsyncSession = Depends(get_session)):
    """Every sale in the period with its invoice number and tax, for checking line by line."""
    from app.gst.build import collect
    sales, _ = await collect(session, ctx.business, period)
    return {"invoices": [{"invoice_no": s.txn.invoice_no, "date": s.txn.created_at.isoformat(), "party": s.party.name if s.party else None,
                          "gstin": s.gstin, "value": float(s.value), "taxable": float(sum(ln.taxable for ln in s.lines)),
                          "tax": float(sum(ln.igst + ln.cgst + ln.sgst for ln in s.lines)), "inter": s.inter,
                          "lines": [{"desc": ln.desc, "hsn": ln.hsn, "rate": float(ln.rate) if ln.rate is not None else None,
                                     "amount": float(ln.amount), "assumed": ln.assumed} for ln in s.lines]} for s in sales]}


@router.post("/cron")
async def cron(x_cron_key: str | None = Header(default=None), session: AsyncSession = Depends(get_session)):
    """Cloud Scheduler calls this early each month (07_gst_scheduler.sh): the agent prepares every GST business's returns."""
    key = get_settings().cron_key
    if not key or not x_cron_key or not hmac.compare_digest(x_cron_key, key):
        raise HTTPException(403, "Wrong or missing X-Cron-Key")
    return await service.cron_all(session)


