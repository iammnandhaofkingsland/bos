"""BOS — Bharat VoiceOS API. One FastAPI service on Cloud Run serves the REST API and the web console."""
from __future__ import annotations

import logging
import time
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from app import logging_config
from app.config import get_settings
from app.routers import auth, businesses, commands, demo, gst, health, insights, payments, voice

logging_config.setup()
log = logging.getLogger("bos")
WEB_DIR = Path(__file__).parent / "web"


@asynccontextmanager
async def lifespan(app: FastAPI):
    s = get_settings()
    log.info("BOS starting env=%s llm=%s demo=%s cache=%s", s.env, "claude" if s.llm_available else "rules",
             s.demo_mode, "redis" if s.redis_url else "memory")
    if s.is_prod and s.jwt_secret.startswith("change-me"):
        raise RuntimeError("JWT_SECRET must be set in production")
    if s.is_prod and s.demo_mode:
        log.warning("DEMO_MODE is ON in production: anyone can sign in to the demo numbers with code %s "
                    "and create guest accounts. Set DEMO_MODE=false for real shops.", s.demo_otp)
    yield


app = FastAPI(title="BOS — Bharat VoiceOS", version=health.VERSION, lifespan=lifespan,
              description="Run your business by talking. Voice -> understanding -> agents -> business outcomes.")
app.add_middleware(GZipMiddleware, minimum_size=1024)
app.add_middleware(CORSMiddleware, allow_origins=get_settings().cors_list, allow_credentials=False,
                   allow_methods=["*"], allow_headers=["*"])


@app.middleware("http")
async def timing(request: Request, call_next):
    t0 = time.perf_counter()
    response = await call_next(request)
    response.headers["X-Response-Time-ms"] = str(int((time.perf_counter() - t0) * 1000))
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    path = request.url.path
    if path.startswith("/app") and "Cache-Control" not in response.headers:
        # after an update the browser must ask again (a quick 304 when nothing changed), never run yesterday's app.js
        response.headers["Cache-Control"] = "no-cache"
    elif path.startswith("/v1/") and request.method == "GET" and "Cache-Control" not in response.headers:
        response.headers["Cache-Control"] = "no-store"         # live figures: never from a cache
    return response


@app.exception_handler(ValueError)
async def value_error(_: Request, exc: ValueError):
    return JSONResponse({"detail": str(exc)}, status_code=400)


for r in (health.router, auth.router, businesses.router, commands.router, voice.router, insights.router, payments.router, gst.router,
          demo.router):
    app.include_router(r)

if WEB_DIR.exists():
    app.mount("/app", StaticFiles(directory=WEB_DIR, html=True), name="web")


@app.get("/", include_in_schema=False)
async def root():
    return RedirectResponse("/app/")
