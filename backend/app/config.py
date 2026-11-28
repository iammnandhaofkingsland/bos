"""Runtime configuration. Every value can be set through an environment variable
of the same name (case-insensitive). On Cloud Run, secrets arrive from Secret Manager
as environment variables; nothing secret is ever baked into the image."""
from __future__ import annotations

from functools import lru_cache

from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # --- core ---
    env: str = "dev"                                   # dev | test | prod
    app_name: str = "BOS — Bharat VoiceOS"
    log_level: str = "INFO"
    cors_origins: str = "*"                            # comma separated

    # --- data ---
    database_url: str = "postgresql+asyncpg://bos:bos@127.0.0.1:5432/bos"
    redis_url: str = ""                                # empty -> in-process cache (single instance only)
    db_pool_size: int = 5
    db_max_overflow: int = 5

    # --- auth ---
    jwt_secret: str = "change-me-in-prod-please-32-bytes-min"
    jwt_access_minutes: int = 60 * 24
    jwt_refresh_days: int = 30
    otp_ttl_seconds: int = 300
    otp_max_attempts: int = 5
    otp_requests_per_window: int = 5
    otp_window_seconds: int = 900

    # --- demo ---
    # demo sign-in (fixed code 123456) and guest accounts. Unset: on for dev/test, OFF in production unless
    # DEMO_MODE=true is set on purpose (a hackathon stage or a closed pilot).
    demo_mode: bool | None = None
    demo_phones: str = "9999900001,9999900002,9999900003"
    demo_otp: str = "123456"

    # --- SMS ---
    sms_provider: str = "console"                      # console | 2factor | msg91 | twilio
    msg91_auth_key: str = ""
    msg91_template_id: str = ""
    twofactor_api_key: str = ""
    twofactor_template: str = ""
    twilio_account_sid: str = ""
    twilio_auth_token: str = ""
    twilio_from: str = ""
    # When the code may be shown on the sign-in screen instead of (or as well as) an SMS:
    #   auto   - only while no SMS provider is set up and this is not production (the laptop)
    #   always - test mode for a hackathon or a closed pilot: any number can sign in; the screen says so
    #   never  - real verification only; if the SMS fails, sign-in fails
    otp_on_screen: str = "auto"
    # GST filing: "sandbox" (practice, nothing is sent) or "gsp" (your GST Suvidha Provider's API)
    gst_provider: str = "sandbox"
    gsp_base_url: str | None = None
    gsp_api_key: str | None = None
    gsp_api_secret: str | None = None
    cron_key: str | None = None                        # Cloud Scheduler sends this to /v1/gst/cron

    # --- LLM (Claude) ---
    anthropic_api_key: str = ""
    anthropic_model: str = "claude-sonnet-5-5"
    llm_timeout_seconds: float = 12.0
    llm_enabled: bool = True                           # auto-disabled when no key

    # --- speech ---
    stt_provider: str = "none"                         # none | sarvam
    tts_provider: str = "auto"                         # auto | none | google | sarvam
    google_tts_api_key: str = ""                       # laptop: a Google Cloud API key limited to Text-to-Speech
    sarvam_api_key: str = ""
    sarvam_stt_model: str = "saaras:v4"
    sarvam_tts_model: str = "bulbul:v3"
    sarvam_tts_speaker: str = "shubh"
    gcp_project: str = ""

    # --- agent policy ---
    confirm_above_rupees: float = 100000.0             # read back and wait for "yes" above this value
    confirm_min_confidence: float = 0.6
    undo_window_minutes: int = 30

    @field_validator("database_url")
    @classmethod
    def _asyncpg_driver(cls, v: str) -> str:
        # Accept plain postgres URLs (Cloud SQL docs, Heroku style) and pin the async driver.
        if v.startswith("postgres://"):
            v = "postgresql://" + v[len("postgres://"):]
        if v.startswith("postgresql://"):
            v = "postgresql+asyncpg://" + v[len("postgresql://"):]
        return v

    @model_validator(mode="after")
    def _demo_default(self):
        if self.demo_mode is None:
            self.demo_mode = self.env != "prod"
        return self

    @property
    def llm_available(self) -> bool:
        return self.llm_enabled and bool(self.anthropic_api_key)

    @property
    def demo_phone_set(self) -> set[str]:
        return {p.strip()[-10:] for p in self.demo_phones.split(",") if p.strip()}

    @property
    def cors_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def is_prod(self) -> bool:
        return self.env == "prod"


@lru_cache
def get_settings() -> Settings:
    return Settings()
