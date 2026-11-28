from __future__ import annotations

import secrets
import uuid

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app import audit, cache
from app.config import get_settings
from app.db import get_session
from app.i18n.languages import LANGUAGES
from app.models import Business, Membership, User
from app.schemas import BusinessIn, DemoBootstrap, MemberIn
from app.security import ROLE_ACTIONS, BusinessCtx, current_user, normalize_phone, require_manager
from app.services.catalog import BUSINESS_TYPES, examples_for
from app.services.seed import seed_business, starter_items

router = APIRouter(prefix="/v1", tags=["businesses"])

DEMO_NAMES = {"kirana": "Lakshmi Kirana Stores", "construction": "Sri Balaji Building Materials", "wholesale": "Krishna FMCG Distributors",
              "manufacturing": "Kaveri Garments Pvt Ltd", "logistics": "Deccan Roadways", "medical": "Sanjeevani Pharma Distributors",
              "textile": "Kanchi Weaves", "retail": "Vidya Stationery & Gifts", "services": "Spark Electricals & AC Care"}


def _b(b: Business, role: str) -> dict:
    return {"id": str(b.id), "name": b.name, "type": b.type, "language": b.language, "city": b.city, "role": role, "is_demo": b.is_demo,
            "type_label": BUSINESS_TYPES.get(b.type, {}).get("label", b.type)}


async def create_business(session: AsyncSession, user: User, name: str, btype: str, language: str, city: str | None,
                          sample: bool, demo: bool = False) -> Business:
    b = Business(name=name, type=btype, language=language if language in LANGUAGES else "en", city=city, owner_id=user.id, is_demo=demo)
    session.add(b)
    await session.flush()
    session.add(Membership(user_id=user.id, business_id=b.id, role="owner"))
    await session.flush()
    if sample:
        from app.services.timeutil import today_ist
        await seed_business(session, b, days=max(30, today_ist().day + 31) if demo else 30)   # demo: all of last month for GST
        if demo:
            from app.gst.service import seed_demo as gst_demo
            await gst_demo(session, b)
        if demo and btype in ("kirana", "retail", "medical", "wholesale"):
            from app.payments.service import seed_demo
            await session.flush()
            await seed_demo(session, b)
    else:
        await audit.append(session, b.id, user.id, "business.created", "business", str(b.id), {"type": btype})
    return b


@router.get("/businesses")
async def list_businesses(user: User = Depends(current_user), session: AsyncSession = Depends(get_session)):
    rows = (await session.execute(select(Business, Membership.role).join(Membership, Membership.business_id == Business.id)
                                  .where(Membership.user_id == user.id).order_by(Business.created_at))).all()
    return {"businesses": [_b(b, r) for b, r in rows]}


@router.post("/businesses")
async def new_business(body: BusinessIn, user: User = Depends(current_user), session: AsyncSession = Depends(get_session)):
    if body.type not in BUSINESS_TYPES:
        raise HTTPException(422, f"Unknown business type. Use one of: {', '.join(BUSINESS_TYPES)}")
    start = body.start if body.start in ("sample", "starter", "empty") else ("sample" if body.sample_data else "empty")
    b = await create_business(session, user, body.name.strip(), body.type, body.language, body.city, start == "sample")
    if start == "starter":
        await starter_items(session, b)
    await session.commit()
    return {"business": _b(b, "owner")}


@router.post("/demo/bootstrap")
async def demo_bootstrap(body: DemoBootstrap, user: User = Depends(current_user), session: AsyncSession = Depends(get_session)):
    if not get_settings().demo_mode:
        raise HTTPException(403, "Demo mode is off")
    types = body.types or ["kirana", "construction", "wholesale", "manufacturing", "logistics", "medical", "textile", "retail", "services"]
    have = {b.type for b in (await session.execute(select(Business).join(Membership, Membership.business_id == Business.id)
                                                    .where(Membership.user_id == user.id, Business.is_demo.is_(True)))).scalars()}
    created = []
    for t in types:
        if t in BUSINESS_TYPES and t not in have:
            b = await create_business(session, user, DEMO_NAMES[t], t, user.preferred_language or "en", "Bengaluru", True, demo=True)
            created.append(_b(b, "owner"))
    await session.commit()
    return {"created": created}


@router.post("/demo/guest")
async def demo_guest(request: Request, body: DemoBootstrap | None = None, session: AsyncSession = Depends(get_session)):
    """Explore without a phone number: a private guest account with its own sample businesses, so two people
    exploring at the same time never see each other's entries. Guest numbers start with 0, which no Indian
    mobile number does, so they can never belong to a real person."""
    from app.routers.auth import issue_tokens
    s = get_settings()
    if not s.demo_mode:
        raise HTTPException(403, "Demo mode is off")
    ip = request.client.host if request.client else "?"
    if await cache.get_cache().incr(f"guest:rl:{ip}", 3600) > 12:
        raise HTTPException(429, "Too many demo accounts from this network. Please try again later.")
    lang = (body.language if body and getattr(body, "language", None) in LANGUAGES else None) or "en"
    user = User(phone="0" + "".join(secrets.choice("0123456789") for _ in range(9)), name="Guest", preferred_language=lang)
    session.add(user)
    await session.flush()
    types = (body.types if body and body.types else None) or list(DEMO_NAMES)
    for t in types:
        if t in BUSINESS_TYPES:
            await create_business(session, user, DEMO_NAMES[t], t, lang, "Bengaluru", True, demo=True)
    await session.flush()
    return await issue_tokens(session, user, request)


@router.get("/businesses/{business_id}/examples")
async def examples(business_id: uuid.UUID, lang: str = "en", user: User = Depends(current_user), session: AsyncSession = Depends(get_session)):
    b = (await session.execute(select(Business).join(Membership, Membership.business_id == Business.id)
                               .where(Membership.user_id == user.id, Business.id == business_id))).scalar_one_or_none()
    if not b:
        raise HTTPException(404, "Business not found")
    return {"examples": examples_for(b.type, lang)}


@router.post("/businesses/members")
async def add_member(body: MemberIn, ctx: BusinessCtx = Depends(require_manager), session: AsyncSession = Depends(get_session)):
    if body.role not in ROLE_ACTIONS or body.role == "owner":
        raise HTTPException(422, f"Role must be one of: {', '.join(r for r in ROLE_ACTIONS if r != 'owner')}")
    phone = normalize_phone(body.phone)
    u = (await session.execute(select(User).where(User.phone == phone))).scalar_one_or_none()
    if not u:
        u = User(phone=phone, preferred_language=ctx.business.language)
        session.add(u)
        await session.flush()
    existing = (await session.execute(select(Membership).where(Membership.user_id == u.id, Membership.business_id == ctx.business.id))).scalar_one_or_none()
    if existing and existing.role == "owner":
        raise HTTPException(403, "The owner's role cannot be changed")
    if ctx.role != "owner" and (body.role == "manager" or (existing and existing.role == "manager")):
        raise HTTPException(403, "Only the owner can add or change a manager")
    if existing:
        existing.role = body.role
    else:
        session.add(Membership(user_id=u.id, business_id=ctx.business.id, role=body.role))
    await audit.append(session, ctx.business.id, ctx.user.id, "member.added", "membership", phone, {"role": body.role})
    await session.commit()
    return {"ok": True, "phone": phone, "role": body.role}
