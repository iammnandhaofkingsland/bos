"""Server-side speech, optional. The Flutter app does voice-in on the device (Android speech recogniser
or the Wispr Flow bubble) and voice-out with the device TTS, so BOS works with no speech keys at all.
These endpoints add: transcription of uploaded audio (web console, WhatsApp voice notes) and
studio-quality TTS for languages a device may lack."""
from __future__ import annotations

import base64
import logging

import httpx

from app.config import get_settings
from app.i18n.languages import LANGUAGES

log = logging.getLogger("bos.speech")


class SpeechUnavailable(RuntimeError):
    pass


async def transcribe(audio: bytes, filename: str, content_type: str | None, language: str | None) -> dict:
    s = get_settings()
    if s.stt_provider == "sarvam" and s.sarvam_api_key:
        code = LANGUAGES[language].bcp47 if language in LANGUAGES else "unknown"
        files = {"file": (filename or "audio.webm", audio, content_type or "application/octet-stream")}
        data = {"model": s.sarvam_stt_model, "language_code": code}
        async with httpx.AsyncClient(timeout=30) as client:
            r = await client.post("https://api.sarvam.ai/speech-to-text", files=files, data=data,
                                  headers={"api-subscription-key": s.sarvam_api_key})
        if r.status_code >= 300:
            raise SpeechUnavailable(f"Sarvam STT {r.status_code}: {r.text[:160]}")
        j = r.json()
        lang = (j.get("language_code") or "").split("-")[0] or language
        return {"text": j.get("transcript", ""), "language": lang, "provider": "sarvam"}
    raise SpeechUnavailable("No server speech-to-text configured (set STT_PROVIDER=sarvam and SARVAM_API_KEY)")


def _google_token() -> str:
    import google.auth
    import google.auth.transport.requests
    creds, _ = google.auth.default(scopes=["https://www.googleapis.com/auth/cloud-platform"])
    creds.refresh(google.auth.transport.requests.Request())
    return creds.token


def tts_provider() -> str:
    """Which server voice to use. 'auto' picks the first that can work here: Sarvam with its key, Google with an
    API key (laptop), Google with the service's own identity (Cloud Run sets K_SERVICE), otherwise none."""
    import os
    s = get_settings()
    want = (s.tts_provider or "auto").lower()
    if want == "sarvam" or (want == "auto" and s.sarvam_api_key):
        return "sarvam" if s.sarvam_api_key else "none"
    if want == "google" or (want == "auto" and (s.google_tts_api_key or os.environ.get("K_SERVICE"))):
        return "google"
    return "none"


_TTS_CACHE: dict[tuple[str, str], tuple[bytes, str]] = {}


async def synthesize(text: str, language: str) -> tuple[bytes, str]:
    s = get_settings()
    lang = LANGUAGES.get(language, LANGUAGES["en"])
    key = (lang.bcp47, text[:4500])
    if key in _TTS_CACHE:
        return _TTS_CACHE[key]
    provider = tts_provider()
    if provider == "google":
        body = {"input": {"text": text[:4500]}, "voice": {"languageCode": lang.bcp47, "ssmlGender": "FEMALE"},
                "audioConfig": {"audioEncoding": "MP3", "speakingRate": 1.0}}
        url, headers = "https://texttospeech.googleapis.com/v1/text:synthesize", {}
        if s.google_tts_api_key:
            url += f"?key={s.google_tts_api_key}"
        else:
            import asyncio
            headers["Authorization"] = f"Bearer {await asyncio.to_thread(_google_token)}"
            if s.gcp_project:
                headers["x-goog-user-project"] = s.gcp_project
        async with httpx.AsyncClient(timeout=20) as client:
            r = await client.post(url, json=body, headers=headers)
        if r.status_code >= 300:
            raise SpeechUnavailable(f"Google TTS {r.status_code}: {r.text[:160]}")
        out = base64.b64decode(r.json()["audioContent"]), "audio/mpeg"
    elif provider == "sarvam":
        body = {"text": text[:2500], "target_language_code": lang.bcp47, "model": s.sarvam_tts_model,
                "speaker": s.sarvam_tts_speaker}
        async with httpx.AsyncClient(timeout=20) as client:
            r = await client.post("https://api.sarvam.ai/text-to-speech", json=body,
                                  headers={"api-subscription-key": s.sarvam_api_key})
        if r.status_code >= 300:
            raise SpeechUnavailable(f"Sarvam TTS {r.status_code}: {r.text[:160]}")
        out = base64.b64decode(r.json()["audios"][0]), "audio/wav"
    else:
        raise SpeechUnavailable("No server voice set up: add GOOGLE_TTS_API_KEY to backend/.env (build guide), "
                                "or open BOS in Microsoft Edge, which has voices for all eight languages")
    if len(_TTS_CACHE) > 300:
        _TTS_CACHE.pop(next(iter(_TTS_CACHE)))
    _TTS_CACHE[key] = out
    return out


def capabilities() -> dict:
    s = get_settings()
    return {"stt": s.stt_provider if (s.stt_provider == "sarvam" and s.sarvam_api_key) else "device",
            "tts": tts_provider() if tts_provider() != "none" else "device",
            "understanding": f"claude:{s.anthropic_model}" if s.llm_available else "rules",
            "wispr_flow": "Any BOS text field accepts Wispr Flow dictation (Android bubble, Mac/Windows hotkey)."}
