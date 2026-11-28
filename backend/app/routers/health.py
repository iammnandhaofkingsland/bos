from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.cache import get_cache
from app.config import get_settings
from app.db import get_session
from app.i18n.languages import LANGUAGES
from app.services.catalog import BUSINESS_TYPES
from app.services.sms import provider as sms_provider
from app.services.speech import capabilities

router = APIRouter(tags=["health"])
VERSION = "1.0.0"


@router.get("/healthz")
async def healthz():
    return {"ok": True, "version": VERSION}


@router.get("/readyz")
async def readyz(session: AsyncSession = Depends(get_session)):
    db = cache = False
    try:
        await session.execute(text("select 1")); db = True
    except Exception:
        pass
    try:
        cache = await get_cache().ping()
    except Exception:
        pass
    return {"ok": db, "database": db, "cache": cache, "version": VERSION}


@router.get("/v1/meta")
async def meta():
    s = get_settings()
    return {"app": s.app_name, "version": VERSION, "demo_mode": s.demo_mode,
            "languages": [{"code": lg.code, "name": lg.name, "native": lg.native, "bcp47": lg.bcp47} for lg in LANGUAGES.values()],
            "business_types": [{"key": k, "label": v["label"], "icon": v["icon"], "agents": v["agents"]} for k, v in BUSINESS_TYPES.items()],
            "voice": capabilities(), "confirm_above": s.confirm_above_rupees,
            "sign_in": {"sms": sms_provider() != "console", "code_on_screen": (s.otp_on_screen or "auto").lower() == "always"
                        or ((s.otp_on_screen or "auto").lower() == "auto" and sms_provider() == "console" and not s.is_prod)}}
