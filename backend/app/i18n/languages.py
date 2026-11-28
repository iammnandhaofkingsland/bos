"""The eight BOS languages, script detection and code-mix detection."""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass


@dataclass(frozen=True)
class Language:
    code: str
    name: str
    native: str
    bcp47: str
    script: str


LANGUAGES: dict[str, Language] = {
    "en": Language("en", "English", "English", "en-IN", "Latn"),
    "hi": Language("hi", "Hindi", "हिन्दी", "hi-IN", "Deva"),
    "kn": Language("kn", "Kannada", "ಕನ್ನಡ", "kn-IN", "Knda"),
    "ta": Language("ta", "Tamil", "தமிழ்", "ta-IN", "Taml"),
    "te": Language("te", "Telugu", "తెలుగు", "te-IN", "Telu"),
    "ml": Language("ml", "Malayalam", "മലയാളം", "ml-IN", "Mlym"),
    "mr": Language("mr", "Marathi", "मराठी", "mr-IN", "Deva"),
    "bn": Language("bn", "Bengali", "বাংলা", "bn-IN", "Beng"),
}
SUPPORTED = tuple(LANGUAGES)

# Unicode blocks -> script
_SCRIPT_RANGES = [
    (0x0900, 0x097F, "Deva"),
    (0x0980, 0x09FF, "Beng"),
    (0x0B80, 0x0BFF, "Taml"),
    (0x0C00, 0x0C7F, "Telu"),
    (0x0C80, 0x0CFF, "Knda"),
    (0x0D00, 0x0D7F, "Mlym"),
]
_SCRIPT_TO_LANG = {"Beng": "bn", "Taml": "ta", "Telu": "te", "Knda": "kn", "Mlym": "ml"}

# Romanised Hindi (Hinglish) function words. Two or more hits => Hinglish.
HINGLISH_MARKERS = {
    "ko", "ne", "ka", "ki", "ke", "se", "hai", "hain", "tha", "diya", "diye", "di", "liya", "liye", "li",
    "becha", "beche", "bechi", "bech", "udhaar", "udhar", "rupaye", "rupay", "rupiya", "kitna", "kitne",
    "kitni", "aaj", "kal", "aur", "baaki", "baki", "wala", "wale", "mein", "me", "maal", "kilo",
    "gaya", "gayi", "gaye", "kharida", "kharide", "kharidi", "hazaar", "hazar", "sau", "lakh",
    "bata", "batao", "dena", "lena", "jama", "nakad", "nagad", "kharcha", "bana", "banaye", "pahunch",
    "pahuncha", "chawal", "cheeni", "chini", "tel", "doodh", "aata", "atta", "dal", "daal", "kya",
    "kaisa", "kaise", "kaisi", "chal", "raha", "rahi", "rahe", "hua", "hui", "hue", "kab", "kahan", "kaun", "abhi",
    "bacha", "bache", "karo", "karna", "wapas", "galat", "sahi", "theek", "haan", "nahi", "bhai", "taiyar",
}
# Marathi markers in Devanagari (to separate mr from hi)
MARATHI_MARKERS = {"आहे", "केले", "दिले", "घेतले", "ला", "चे", "ची", "च्या", "आणि", "किती", "झाले", "विकले", "उधारी"}


def script_of_char(ch: str) -> str | None:
    cp = ord(ch)
    for lo, hi, name in _SCRIPT_RANGES:
        if lo <= cp <= hi:
            return name
    if ch.isascii() and ch.isalpha():
        return "Latn"
    return None


def script_profile(text: str) -> dict[str, int]:
    counts: dict[str, int] = {}
    for ch in text:
        s = script_of_char(ch)
        if s:
            counts[s] = counts.get(s, 0) + 1
    return counts


def latin_words(text: str) -> list[str]:
    return re.findall(r"[a-zA-Z]+", text.lower())


# Hinglish markers that are also everyday English words ("Who owes me freight?") count only alongside a clear one
_ALSO_ENGLISH = {"me", "chal", "kal", "sahi", "dal", "daal", "atta", "aata", "kilo", "lakh", "maal"}
# English sentence words: with one of these, a single Indian food word ("sold 250 g dal") is not Hinglish
_ENGLISH_ANCHORS = {"sold", "bought", "received", "paid", "sale", "purchase", "for", "to", "from", "each", "worth",
                    "spent", "gave", "credit", "the", "of", "and", "how", "much", "what", "today", "stock"}


def is_hinglish(text: str) -> bool:
    words = latin_words(text)
    strong = sum(1 for w in words if w in HINGLISH_MARKERS and w not in _ALSO_ENGLISH)
    weak = sum(1 for w in words if w in _ALSO_ENGLISH)
    if set(words) & _ENGLISH_ANCHORS and strong < 2:
        return False
    return strong >= 2 or (strong >= 1 and (weak >= 1 or len(words) <= 4))


def detect_language(text: str, preferred: str = "en") -> dict:
    """Return {'language': code, 'script': ..., 'mixed': bool, 'romanized': bool}.

    'mixed' means two scripts, or Hinglish (Hindi grammar in Latin letters with English words).
    """
    prof = script_profile(text)
    if not prof:
        return {"language": preferred, "script": "Latn", "mixed": False, "romanized": False}
    indic = {k: v for k, v in prof.items() if k != "Latn"}
    latin = prof.get("Latn", 0)
    if indic:
        script = max(indic, key=indic.get)
        if script == "Deva":
            words = set(re.findall(r"[ऀ-ॿ]+", text))
            lang = "mr" if (preferred == "mr" or words & MARATHI_MARKERS) else "hi"
        else:
            lang = _SCRIPT_TO_LANG[script]
        mixed = latin > 0 and latin >= 0.15 * sum(prof.values())
        return {"language": lang, "script": script, "mixed": mixed, "romanized": False}
    # Latin only
    if is_hinglish(text):
        return {"language": "hi", "script": "Latn", "mixed": True, "romanized": True}
    # Romanised speech in another Indian language: trust the user's preference.
    if preferred not in ("en", "hi") and preferred in LANGUAGES:
        return {"language": preferred, "script": "Latn", "mixed": True, "romanized": True}
    return {"language": "en", "script": "Latn", "mixed": False, "romanized": False}


def ascii_digits(text: str) -> str:
    """Convert native digits (०१२, ೧೨, ௧௨, ౧౨, ൧൨, ১২ ...) to ASCII."""
    out = []
    for ch in text:
        if ch.isdigit() and not ch.isascii():
            try:
                out.append(str(unicodedata.digit(ch)))
                continue
            except (TypeError, ValueError):
                pass
        out.append(ch)
    return "".join(out)
