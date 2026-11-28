"""Mentor demos: play a realistic event into a demo shop, or open the demo shop from a real account."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app import demo
from app.config import get_settings
from app.db import get_session
from app.models import Business, Membership, User
from app.security import BusinessCtx, business_ctx, current_user

router = APIRouter(prefix="/v1/demo", tags=["demo"])


class ScenarioIn(BaseModel):
    params: dict | None = None


@router.post("/scenario/{name}")
async def scenario(name: str, body: ScenarioIn | None = None, ctx: BusinessCtx = Depends(business_ctx),
                   session: AsyncSession = Depends(get_session)):
    if not get_settings().demo_mode:
        raise HTTPException(403, "Demo mode is off")
    try:
        return await demo.run(session, ctx, name, (body.params if body else None) or {})
    except PermissionError as e:
        raise HTTPException(403, str(e)) from e
    except ValueError as e:
        raise HTTPException(422, str(e)) from e


@router.post("/open")
async def open_demo(user: User = Depends(current_user), session: AsyncSession = Depends(get_session)):
    """The demo kirana for this account, created on first use, so an owner with a real shop can try every demo
    without touching their own books."""
    if not get_settings().demo_mode:
        raise HTTPException(403, "Demo mode is off")
    from app.routers.businesses import DEMO_NAMES, _b, create_business
    b = (await session.execute(select(Business).join(Membership, Membership.business_id == Business.id)
                               .where(Membership.user_id == user.id, Business.is_demo.is_(True), Business.type == "kirana"))).scalars().first()
    if b is None:
        b = await create_business(session, user, DEMO_NAMES["kirana"], "kirana", user.preferred_language or "en", "Bengaluru", True, demo=True)
        await session.commit()
    return {"business": _b(b, "owner")}
