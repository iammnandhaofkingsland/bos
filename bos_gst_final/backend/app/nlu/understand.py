"""Pick the understanding engine: Claude first, deterministic rules as the safety net."""
from __future__ import annotations

import logging
import time

from app.agents.context import Vocabulary
from app.config import Settings
from app.i18n.languages import LANGUAGES, detect_language
from app.nlu import llm, rules
from app.nlu.numbers import normalize_numbers
from app.nlu.schema import Understanding

log = logging.getLogger("bos.nlu")


async def understand(text: str, vocab: Vocabulary, preferred_language: str, settings: Settings) -> tuple[Understanding, dict]:
    detected = detect_language(text, preferred_language)
    info: dict = {"detected": detected, "engine": "rules", "fallback_reason": None}
    t0 = time.perf_counter()
    catalog = {}
    for it in vocab.items:
        catalog[it["name"].lower()] = it["name"]
        for a in it.get("aliases") or []:
            catalog.setdefault(a.lower(), it["name"])
    rules_u = rules.parse(text, preferred_language, vocab.business_type, catalog)
    rules_ms = int((time.perf_counter() - t0) * 1000)
    if settings.llm_available:
        try:
            u, meta = await llm.extract(text, vocab, preferred_language, settings)
            if not u.actions or all(a.type == "unknown" for a in u.actions):
                if any(a.type != "unknown" and a.confidence >= 0.8 for a in rules_u.actions):
                    info.update(engine="rules", fallback_reason="claude_unknown_rules_confident", llm=meta)
                    rules_u.normalized = rules_u.normalized or normalize_numbers(text)
                    return _finish(rules_u, detected), info
            u.normalized = rules_u.normalized or normalize_numbers(text)
            info.update(engine="claude", llm=meta)
            return _finish(u, detected), info
        except Exception as e:  # network, timeout, schema, auth — never let the user see a crash
            log.warning("Claude understanding failed, using rules: %s", e)
            info["fallback_reason"] = f"{type(e).__name__}"
    info["rules_ms"] = rules_ms
    return _finish(rules_u, detected), info


def _finish(u: Understanding, detected: dict) -> Understanding:
    # trust script detection over the model for native scripts; trust the model for romanised speech
    if detected.get("script") != "Latn" or u.language not in LANGUAGES:
        u.language = detected["language"]
    return u
