"""UPI payments read from bank SMS and merchant-app notifications. See app/payments/service.py."""
from __future__ import annotations

import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app import audit, cache
from app.db import get_session
from app.models import Business, PaymentDevice, PaymentSignal
from app.payments import service
from app.security import BusinessCtx, business_ctx, require_manager

router = APIRouter(prefix="/v1/payments", tags=["payments"])


class PaySettingsIn(BaseModel):
    enabled: bool | None = None
    mode: str | None = Field(default=None, pattern="^(merchant|bank)$")
    verify: bool | None = None
    window_min: int | None = Field(default=None, ge=5, le=720)
    retain_days: int | None = Field(default=None, ge=7, le=730)


class DeviceIn(BaseModel):
    name: str = Field(default="My phone", max_length=60)
    kind: str = Field(default="android", pattern="^(android|iphone|other)$")


class MessageIn(BaseModel):
    text: str = Field(min_length=1, max_length=1200)
    sender: str | None = Field(default=None, max_length=40)
    source: str | None = Field(default=None, pattern="^(sms|notification)$")
    app: str | None = Field(default=None, max_length=80)        # Android package that posted a notification
    received_at: datetime | None = None


def _inbox_url(request: Request, token: str) -> str:
    base = str(request.base_url).rstrip("/")
    if request.headers.get("x-forwarded-proto") == "https" and base.startswith("http://"):
        base = "https://" + base[7:]
    return f"{base}/v1/payments/inbox/{token}"


def _when(d: datetime | None) -> datetime | None:
    if d is None:
        return None
    d = d if d.tzinfo else d.replace(tzinfo=timezone.utc)
    now = datetime.now(timezone.utc)
    return d if abs((now - d).total_seconds()) < 7 * 86400 else now      # a phone with a wrong clock


@router.get("")
async def list_today(lang: str | None = None, ctx: BusinessCtx = Depends(business_ctx), session: AsyncSession = Depends(get_session)):
    """Today's UPI payments, totals by source, and a sentence to read aloud."""
    return await service.today(session, ctx.business, lang or ctx.user.preferred_language)


@router.get("/settings")
async def get_settings_(request: Request, ctx: BusinessCtx = Depends(business_ctx), session: AsyncSession = Depends(get_session)):
    devs = (await session.execute(select(PaymentDevice).where(PaymentDevice.business_id == ctx.business.id,
                                                              PaymentDevice.revoked_at.is_(None))
                                  .order_by(PaymentDevice.created_at))).scalars().all()
    return {"settings": service.settings_of(ctx.business),
            "devices": [{"id": str(d.id), "name": d.name, "kind": d.kind,
                         "last_seen_at": d.last_seen_at.isoformat() if d.last_seen_at else None} for d in devs]}


@router.put("/settings")
async def put_settings(body: PaySettingsIn, ctx: BusinessCtx = Depends(require_manager), session: AsyncSession = Depends(get_session)):
    await audit.lock_business(session, ctx.business.id)    # the same settings field holds the GST invoice counter
    biz = await session.get(Business, ctx.business.id)
    await session.refresh(biz)
    cur = service.settings_of(biz) | {k: v for k, v in body.model_dump().items() if v is not None}
    biz.settings = {**(biz.settings or {}), "payments": cur}
    await audit.append(session, biz.id, ctx.user.id, "payments.settings", "business", str(biz.id), cur)
    await session.commit()
    return {"settings": cur}


@router.post("/devices")
async def add_device(body: DeviceIn, request: Request, ctx: BusinessCtx = Depends(require_manager),
                     session: AsyncSession = Depends(get_session)):
    """A link the owner's phone sends payment messages to. The token is shown once; only its hash is kept."""
    token = service.new_token()
    dev = PaymentDevice(business_id=ctx.business.id, user_id=ctx.user.id, name=body.name, kind=body.kind,
                        token_hash=service.hash_token(token))
    session.add(dev)
    await session.flush()
    await audit.append(session, ctx.business.id, ctx.user.id, "payments.device_added", "payment_device", str(dev.id), {"kind": body.kind})
    await session.commit()
    return {"id": str(dev.id), "token": token, "inbox_url": _inbox_url(request, token), "name": dev.name, "kind": dev.kind}


@router.delete("/devices/{device_id}")
async def remove_device(device_id: uuid.UUID, ctx: BusinessCtx = Depends(require_manager), session: AsyncSession = Depends(get_session)):
    dev = await session.get(PaymentDevice, device_id)
    if not dev or dev.business_id != ctx.business.id:
        raise HTTPException(404, "No such device")
    dev.revoked_at = datetime.now(timezone.utc)
    await audit.append(session, ctx.business.id, ctx.user.id, "payments.device_removed", "payment_device", str(dev.id), {})
    await session.commit()
    return {"removed": True}


@router.post("/inbox/{token}")
async def inbox(token: str, request: Request, session: AsyncSession = Depends(get_session)):
    """Where the BOS phone app (Android) or an iPhone Shortcut sends a payment message. No login: the token is the key.
    Accepts JSON {text, sender, source, received_at} or a plain-text body."""
    dev = await service.device_for(session, token)
    if not dev:
        raise HTTPException(404, "Unknown or removed device link")
    if await cache.get_cache().incr(f"payin:rl:{dev.id}", 3600) > 600:
        raise HTTPException(429, "Too many messages from this phone in the last hour")
    ctype = request.headers.get("content-type", "")
    raw = await request.body()
    if len(raw) > 4000:
        raise HTTPException(413, "Message too long")
    if "json" in ctype:
        try:
            body = MessageIn.model_validate_json(raw)
        except ValueError as e:
            raise HTTPException(422, "Send {\"text\": \"…\"}") from e
    else:
        txt = raw.decode("utf-8", "ignore").strip()
        if not txt:
            raise HTTPException(422, "Empty message")
        body = MessageIn(text=txt[:1200])
    biz = await session.get(Business, dev.business_id)
    dev.last_seen_at = datetime.now(timezone.utc)
    channel = "notification" if body.source == "notification" else ("shortcut" if dev.kind == "iphone" else "sms")
    return await service.ingest(session, biz, body.text, sender=body.sender or body.app, source=body.source,
                                channel=channel, received_at=_when(body.received_at), device_id=dev.id, user_id=dev.user_id)


@router.post("/signals")
async def paste(body: MessageIn, ctx: BusinessCtx = Depends(business_ctx), session: AsyncSession = Depends(get_session)):
    """Paste a message to test the reader, or to add a payment the phone missed."""
    return await service.ingest(session, ctx.business, body.text, sender=body.sender, source=body.source, channel="paste",
                                received_at=_when(body.received_at), user_id=ctx.user.id)


@router.post("/{signal_id}/accept")
async def accept(signal_id: uuid.UUID, ctx: BusinessCtx = Depends(business_ctx), session: AsyncSession = Depends(get_session)):
    try:
        return await service.accept(session, ctx, signal_id)
    except ValueError as e:
        raise HTTPException(409, str(e)) from e


@router.post("/{signal_id}/ignore")
async def ignore(signal_id: uuid.UUID, ctx: BusinessCtx = Depends(business_ctx), session: AsyncSession = Depends(get_session)):
    try:
        return await service.ignore(session, ctx, signal_id)
    except ValueError as e:
        raise HTTPException(409, str(e)) from e


@router.delete("/{signal_id}")
async def forget(signal_id: uuid.UUID, ctx: BusinessCtx = Depends(require_manager), session: AsyncSession = Depends(get_session)):
    """Delete the stored message text for good (the books entry, if any, stays)."""
    sig = await session.get(PaymentSignal, signal_id)
    if not sig or sig.business_id != ctx.business.id:
        raise HTTPException(404, "No such payment")
    sig.masked_text, sig.payer_vpa = "[deleted by owner]", None
    await audit.append(session, ctx.business.id, ctx.user.id, "payment.text_deleted", "payment_signal", str(sig.id), {})
    await session.commit()
    return {"deleted": True}
