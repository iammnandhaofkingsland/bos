from __future__ import annotations

import hmac
import json
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app import cache
from app.config import get_settings
from app.db import get_session
from app.i18n.languages import LANGUAGES
from app.models import Business, Membership, Session, User
from app.schemas import MeUpdate, OtpRequest, OtpVerify, RefreshIn
from app.security import current_user, hash_refresh, make_access_token, make_refresh_token, new_otp, normalize_phone, otp_hash
from app.services.sms import provider as sms_provider
from app.services.sms import send_otp

router = APIRouter(prefix="/v1", tags=["auth"])


async def _businesses(session: AsyncSession, user: User) -> list[dict]:
    rows = (await session.execute(select(Business, Membership.role).join(Membership, Membership.business_id == Business.id)
                                  .where(Membership.user_id == user.id).order_by(Business.created_at))).all()
    return [{"id": str(b.id), "name": b.name, "type": b.type, "language": b.language, "city": b.city, "role": role,
             "is_demo": b.is_demo} for b, role in rows]


def _user(u: User) -> dict:
    return {"id": str(u.id), "phone": u.phone, "name": u.name, "preferred_language": u.preferred_language}


@router.post("/auth/otp/request")
async def otp_request(body: OtpRequest, request: Request):
    s = get_settings()
    phone = normalize_phone(body.phone)
    c = cache.get_cache()
    ip = request.client.host if request.client else "?"
    demo = s.demo_mode and phone in s.demo_phone_set
    # Demo numbers are exempt so a stage rehearsal can never lock itself out.
    if not demo and (await c.incr(f"otp:rl:{phone}", s.otp_window_seconds) > s.otp_requests_per_window or
                     await c.incr(f"otp:rl:ip:{ip}", s.otp_window_seconds) > s.otp_requests_per_window * 6):
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Too many OTP requests. Please wait a few minutes.")
    code = s.demo_otp if demo else new_otp()
    await c.set(f"otp:{phone}", json.dumps({"h": otp_hash(phone, code), "n": 0}), ex=s.otp_ttl_seconds)
    await c.delete(f"otp:n:{phone}")                 # a fresh code gets a fresh set of tries
    sent = False if demo else await send_otp(phone, code)
    mode = (s.otp_on_screen or "auto").lower()
    show = demo or mode == "always" or (mode == "auto" and sms_provider() == "console" and not s.is_prod)
    if not sent and not show:
        await c.delete(f"otp:{phone}")
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "We could not send the SMS. Please try again in a minute.")
    # delivery tells the screen what to say: "sent to +91 …", or "test mode: here is your code"
    return {"sent": bool(sent or show), "ttl": s.otp_ttl_seconds, "demo": demo, "delivery": "sms" if sent else "screen",
            "resend_after": 30, "dev_otp": code if show else None}


@router.post("/auth/otp/verify")
async def otp_verify(body: OtpVerify, request: Request, session: AsyncSession = Depends(get_session)):
    s = get_settings()
    phone = normalize_phone(body.phone)
    c = cache.get_cache()
    raw = await c.get(f"otp:{phone}")
    if not raw:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "OTP expired. Please request a new one.")
    st = json.loads(raw)
    # an atomic counter (Redis INCR): guesses sent at the same moment cannot share one attempt
    if await c.incr(f"otp:n:{phone}", s.otp_ttl_seconds) > s.otp_max_attempts:
        await c.delete(f"otp:{phone}", f"otp:n:{phone}")
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Too many wrong attempts. Request a new OTP.")
    if not hmac.compare_digest(st["h"], otp_hash(phone, body.otp.strip())):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "That OTP is not correct.")
    await c.delete(f"otp:{phone}", f"otp:n:{phone}")
    user = (await session.execute(select(User).where(User.phone == phone))).scalar_one_or_none()
    if not user:
        user = User(phone=phone, name=body.name, preferred_language=body.language if body.language in LANGUAGES else "en")
        session.add(user)
    elif body.language in LANGUAGES:
        user.preferred_language = body.language
    user.last_login_at = datetime.now(timezone.utc)
    await session.flush()
    raw_refresh, h = make_refresh_token()
    session.add(Session(user_id=user.id, refresh_hash=h, expires_at=datetime.now(timezone.utc) + timedelta(days=s.jwt_refresh_days),
                        user_agent=(request.headers.get("user-agent") or "")[:250]))
    await session.commit()
    return {"access_token": make_access_token(user), "refresh_token": raw_refresh, "token_type": "bearer",
            "user": _user(user), "businesses": await _businesses(session, user)}


async def issue_tokens(session: AsyncSession, user: User, request: Request) -> dict:
    s = get_settings()
    raw_refresh, h = make_refresh_token()
    session.add(Session(user_id=user.id, refresh_hash=h, expires_at=datetime.now(timezone.utc) + timedelta(days=s.jwt_refresh_days),
                        user_agent=(request.headers.get("user-agent") or "")[:250]))
    await session.commit()
    return {"access_token": make_access_token(user), "refresh_token": raw_refresh, "token_type": "bearer",
            "user": _user(user), "businesses": await _businesses(session, user)}


@router.post("/auth/refresh")
async def refresh(body: RefreshIn, session: AsyncSession = Depends(get_session)):
    row = (await session.execute(select(Session).where(Session.refresh_hash == hash_refresh(body.refresh_token)))).scalar_one_or_none()
    if not row or row.revoked_at or row.expires_at < datetime.now(timezone.utc):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Please sign in again")
    user = await session.get(User, row.user_id)
    if not user:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Please sign in again")
    raw_refresh, h = make_refresh_token()          # rotate on every use
    row.revoked_at = datetime.now(timezone.utc)
    session.add(Session(user_id=user.id, refresh_hash=h, expires_at=row.expires_at, user_agent=row.user_agent))
    await session.commit()
    return {"access_token": make_access_token(user), "refresh_token": raw_refresh, "token_type": "bearer"}


@router.post("/auth/logout")
async def logout(body: RefreshIn, session: AsyncSession = Depends(get_session)):
    row = (await session.execute(select(Session).where(Session.refresh_hash == hash_refresh(body.refresh_token)))).scalar_one_or_none()
    if row and not row.revoked_at:
        row.revoked_at = datetime.now(timezone.utc)
        await session.commit()
    return {"ok": True}


@router.get("/me")
async def me(user: User = Depends(current_user), session: AsyncSession = Depends(get_session)):
    return {"user": _user(user), "businesses": await _businesses(session, user)}


@router.patch("/me")
async def update_me(body: MeUpdate, user: User = Depends(current_user), session: AsyncSession = Depends(get_session)):
    if body.name is not None:
        user.name = body.name.strip()[:120]
    if body.preferred_language in LANGUAGES:
        user.preferred_language = body.preferred_language
    await session.commit()
    return {"user": _user(user)}
