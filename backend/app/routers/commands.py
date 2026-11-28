from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents import runner
from app.agents.graph import mermaid
from app.db import get_session
from app.models import VoiceCommand
from app.schemas import CommandIn, ConfirmIn
from app.security import BusinessCtx, business_ctx

router = APIRouter(prefix="/v1/commands", tags=["commands"])


@router.post("")
async def run_command(body: CommandIn, ctx: BusinessCtx = Depends(business_ctx), session: AsyncSession = Depends(get_session)):
    """The heart of BOS: one sentence in, business actions + a spoken reply out."""
    return await runner.handle(session, ctx, body.text, channel=body.channel, language_hint=body.language)


@router.post("/{command_id}/confirm")
async def confirm(command_id: uuid.UUID, body: ConfirmIn, ctx: BusinessCtx = Depends(business_ctx),
                  session: AsyncSession = Depends(get_session)):
    try:
        return await runner.confirm(session, ctx, command_id, amount=body.amount, party=body.party)
    except PermissionError as e:
        raise HTTPException(403, str(e)) from e
    except ValueError as e:
        raise HTTPException(409, str(e)) from e


@router.post("/{command_id}/cancel")
async def cancel(command_id: uuid.UUID, ctx: BusinessCtx = Depends(business_ctx), session: AsyncSession = Depends(get_session)):
    try:
        return await runner.cancel(session, ctx, command_id)
    except PermissionError as e:
        raise HTTPException(403, str(e)) from e
    except ValueError as e:
        raise HTTPException(409, str(e)) from e


@router.post("/undo")
async def undo(command_id: uuid.UUID | None = None, ctx: BusinessCtx = Depends(business_ctx), session: AsyncSession = Depends(get_session)):
    try:
        return await runner.undo_last(session, ctx, command_id=command_id)
    except PermissionError as e:
        raise HTTPException(403, str(e)) from e


@router.get("")
async def history(limit: int = 30, ctx: BusinessCtx = Depends(business_ctx), session: AsyncSession = Depends(get_session)):
    rows = (await session.execute(select(VoiceCommand).where(VoiceCommand.business_id == ctx.business.id)
                                  .order_by(VoiceCommand.created_at.desc()).limit(max(1, min(limit, 200))))).scalars().all()
    return {"commands": [runner._result(c) for c in reversed(rows)]}


@router.get("/graph")
async def graph_diagram():
    """Mermaid source of the live LangGraph workflow, for docs and judges."""
    return {"mermaid": mermaid()}


@router.get("/{command_id}")
async def get_command(command_id: uuid.UUID, ctx: BusinessCtx = Depends(business_ctx), session: AsyncSession = Depends(get_session)):
    c = await session.get(VoiceCommand, command_id)
    if not c or c.business_id != ctx.business.id:
        raise HTTPException(404, "Not found")
    return runner._result(c)
