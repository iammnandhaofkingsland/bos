from __future__ import annotations

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents import runner
from app.db import get_session
from app.schemas import SpeakIn
from app.security import BusinessCtx, business_ctx, current_user
from app.services import speech

router = APIRouter(prefix="/v1/voice", tags=["voice"])
MAX_AUDIO = 8 * 1024 * 1024


@router.get("/capabilities")
async def caps():
    return speech.capabilities()


@router.post("/transcribe")
async def transcribe(file: UploadFile = File(...), language: str | None = Form(None), _=Depends(current_user)):
    data = await file.read(MAX_AUDIO + 1)
    if len(data) > MAX_AUDIO:
        raise HTTPException(413, "Audio too large (max 8 MB, about 30 seconds)")
    try:
        return await speech.transcribe(data, file.filename, file.content_type, language)
    except speech.SpeechUnavailable as e:
        raise HTTPException(503, str(e)) from e


@router.post("/command")
async def voice_command(file: UploadFile = File(...), language: str | None = Form(None), ctx: BusinessCtx = Depends(business_ctx),
                        session: AsyncSession = Depends(get_session)):
    """Audio in -> transcript -> agents -> reply. One round trip for clients that record audio."""
    data = await file.read(MAX_AUDIO + 1)
    if len(data) > MAX_AUDIO:
        raise HTTPException(413, "Audio too large")
    try:
        tr = await speech.transcribe(data, file.filename, file.content_type, language)
    except speech.SpeechUnavailable as e:
        raise HTTPException(503, str(e)) from e
    return await runner.handle(session, ctx, tr["text"], channel="mic", language_hint=tr.get("language") or language)


@router.post("/speak")
async def speak(body: SpeakIn, _=Depends(current_user)):
    try:
        audio, mime = await speech.synthesize(body.text, body.language)
    except speech.SpeechUnavailable as e:
        raise HTTPException(503, str(e)) from e
    return Response(content=audio, media_type=mime, headers={"Cache-Control": "private, max-age=3600"})
