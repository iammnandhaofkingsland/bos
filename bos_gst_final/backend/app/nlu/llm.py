"""Claude as the understanding engine (structured outputs).

We use output_config.format=json_schema rather than a forced tool call: the current Sonnet/Opus 5.5
models reject tool_choice 'any'/'tool' with a 400, while structured outputs work on all models and
guarantee schema-valid JSON."""
from __future__ import annotations

import json
import time

from app.agents.context import Vocabulary
from app.config import Settings
from app.nlu.schema import QUERY_METRICS, Understanding, understanding_json_schema

try:
    import anthropic
except Exception:  # pragma: no cover
    anthropic = None

_client = None


def _get_client(settings: Settings):
    global _client
    if _client is None:
        _client = anthropic.AsyncAnthropic(api_key=settings.anthropic_api_key, timeout=settings.llm_timeout_seconds,
                                           max_retries=1)
    return _client


def build_system_prompt(v: Vocabulary, preferred_language: str) -> str:
    parties = "; ".join(f"{p['name']} ({p['kind']}{', aka ' + '/'.join(p['aliases']) if p['aliases'] else ''})" for p in v.parties) or "none yet"
    items = "; ".join(f"{i['name']} [{i['unit']}]" for i in v.items) or "none yet"
    return f"""You are the understanding layer of BOS (Bharat VoiceOS), a voice-first operating system for Indian small businesses.
The owner or a staff member has just spoken (often dictated through Wispr Flow) one sentence about their business.
Turn it into structured business actions. Never invent facts that were not said.

BUSINESS: {v.business_name} — {v.business_label}{f', {v.city}' if v.city else ''}. User's preferred language: {preferred_language}.
KNOWN CUSTOMERS/SUPPLIERS (use these exact spellings when the speaker means one of them): {parties}
KNOWN ITEMS [unit] (map spoken names, translations and brands to these names): {items}
KNOWN VEHICLES: {', '.join(v.vehicles) or 'none'}
OPEN PRODUCTION ORDERS: {', '.join(v.production_refs) or 'none'}

HOW PEOPLE SPEAK HERE
- English, Hindi, Kannada, Tamil, Telugu, Malayalam, Marathi or Bengali, in native script or romanised, often switching
  language mid-sentence ("Ramesh ko 20 cement bags becha, amount twenty thousand").
- Return party and item names in Latin script. Prefer the known spelling; translate common goods to English or to the known
  item name (chawal/अरिसी/ಅಕ್ಕಿ -> Rice, cheeni -> Sugar, tel -> Cooking Oil).
- Numbers as digits. Indian scale: lakh = 100000, crore = 10000000. "do kilo" = 2 kg, "bees hazaar" = 20000, "dedh sau" = 150.
- Units: kg, g, l, ml, bag, crate, carton, box, packet, bottle, pcs, dozen, m, strip, quintal, ton, roll, trip, job.

ACTION TYPES
- sale: goods/services sold or taken by a customer ("X took", "sold to X", "X ko becha", "X ne liya"). payment_mode credit when
  udhaar/credit/baaki/khata or a named customer took goods without paying; paid_amount when they paid part now.
  A customer RETURNING goods ("Ramesh returned 2 kg sugar", "2 kilo cheeni wapas aayi") is a sale with direction "in";
  amount is the value returned (positive).
- purchase: goods bought from a supplier ("bought from X", "X se kharida").
- expense: money spent running the business with no goods for resale (rent, electricity, salary, diesel, tea). category in
  lowercase English: electricity, rent, salary, fuel, transport, tea & snacks, repairs, phone & internet, packaging, other.
- payment_in: a customer paid us ("X ne 500 diye", "received 2000 from X", "X paid by UPI").
- payment_out: we paid someone with no goods involved ("paid X 5000", "X ko 5000 diye").
- order: a customer placed an order for later delivery (wholesale / distribution).
- production: units produced or finished; items = the product; reference = the order or batch it is for.
- shipment: a vehicle trip event; vehicle = registration without spaces; status delivered or dispatched; location = city.
- stock_adjust: stock added with no supplier/money (direction in) or damaged/expired/lost (direction out).
- query: a question. metric is one of {', '.join(QUERY_METRICS)}; subject = the party or item asked about, if any.
- unknown: anything that is not about running this business.

RULES
- amount = total rupees the speaker stated; null when not stated (never compute or guess prices).
- unit_price only when stated per unit ("@ 45", "45 rupaye kilo"). With several goods, put each good's own price on its item
  (item.amount for its line total, item.unit_price for "each"/"per") and leave amount null unless a total was said.
- discount = rupees taken off ("discount 10", "50 off", "10 kam kiye"); amount stays the price before the discount.
- days_ago = 1 for yesterday ("yesterday", "kal ... becha", "நேற்று", "ನಿನ್ನೆ", "నిన్న"), 2 for the day before; else null.
- One sentence can carry several actions (a sale and a separate payment): return each in order.
- confidence = your probability that the action is exactly right; lower it when the party, items or amount are unclear.
- language = the language the user mainly spoke: en, hi, kn, ta, te, ml, mr or bn (Hinglish counts as hi)."""


async def extract(text: str, vocab: Vocabulary, preferred_language: str, settings: Settings) -> tuple[Understanding, dict]:
    if anthropic is None:
        raise RuntimeError("anthropic SDK not installed")
    client = _get_client(settings)
    t0 = time.perf_counter()
    resp = await client.messages.create(
        model=settings.anthropic_model,
        max_tokens=1500,
        system=build_system_prompt(vocab, preferred_language),
        messages=[{"role": "user", "content": text}],
        output_config={"format": {"type": "json_schema", "schema": understanding_json_schema()}},
    )
    ms = int((time.perf_counter() - t0) * 1000)
    if resp.stop_reason in ("refusal", "max_tokens"):
        raise RuntimeError(f"Claude stop_reason={resp.stop_reason}")
    raw = next((b.text for b in resp.content if getattr(b, "type", "") == "text"), None)
    if not raw:
        raise RuntimeError("Claude returned no text block")
    data = json.loads(raw)
    for a in data.get("actions", []):
        a["type"] = str(a.get("type", "unknown")).lower()
        if a.get("payment_mode"):
            a["payment_mode"] = str(a["payment_mode"]).lower()
        a["items"] = [i for i in a.get("items") or [] if i.get("name")]
    u = Understanding(language=data.get("language") or preferred_language, actions=data.get("actions") or [],
                      engine="claude", notes=data.get("notes"))
    usage = getattr(resp, "usage", None)
    meta = {"model": settings.anthropic_model, "ms": ms,
            "input_tokens": getattr(usage, "input_tokens", None), "output_tokens": getattr(usage, "output_tokens", None)}
    return u, meta
