"""Name-grade transliteration of any major Indic script to Latin.

Trick: the Unicode blocks for Devanagari, Bengali, Tamil, Telugu, Kannada and Malayalam share
the ISCII layout, so (codepoint - block_start + 0x0900) gives the Devanagari equivalent for nearly
every letter. We map everything onto Devanagari, then Devanagari onto Latin. Good enough to match
'ரமேஷ்', 'ರಮೇಶ್', 'রমেশ' and 'रमेश' to the customer 'Ramesh'.
"""
from __future__ import annotations

import re

_BLOCKS = [0x0980, 0x0B80, 0x0C00, 0x0C80, 0x0D00]  # Beng, Taml, Telu, Knda, Mlym
_MLYM_CHILLU = {"ൺ": "ण्", "ൻ": "न्", "ർ": "र्", "ൽ": "ल्", "ൾ": "ळ्"}

_VOWELS = {"अ": "a", "आ": "aa", "इ": "i", "ई": "ee", "उ": "u", "ऊ": "oo", "ऋ": "ri", "ए": "e", "ऐ": "ai",
           "ओ": "o", "औ": "au", "ऎ": "e", "ऒ": "o", "ऍ": "e", "ऑ": "o"}
_CONS = {"क": "k", "ख": "kh", "ग": "g", "घ": "gh", "ङ": "n", "च": "ch", "छ": "chh", "ज": "j", "झ": "jh",
         "ञ": "n", "ट": "t", "ठ": "th", "ड": "d", "ढ": "dh", "ण": "n", "त": "t", "थ": "th", "द": "d",
         "ध": "dh", "न": "n", "ऩ": "n", "प": "p", "फ": "ph", "ब": "b", "भ": "bh", "म": "m", "य": "y",
         "र": "r", "ऱ": "r", "ल": "l", "ळ": "l", "ऴ": "zh", "व": "v", "श": "sh", "ष": "sh", "स": "s", "ह": "h",
         "क़": "q", "ख़": "kh", "ग़": "g", "ज़": "z", "ड़": "r", "ढ़": "rh", "फ़": "f"}
_MATRAS = {"ा": "aa", "ि": "i", "ी": "ee", "ु": "u", "ू": "oo", "ृ": "ri", "े": "e", "ै": "ai", "ो": "o",
           "ौ": "au", "ॆ": "e", "ॊ": "o", "ॅ": "e", "ॉ": "o"}
_MARKS = {"ं": "n", "ँ": "n", "ः": "h"}
_VIRAMA = "्"
_NUKTA = "़"


def to_devanagari(text: str) -> str:
    out = []
    for ch in text:
        if ch in _MLYM_CHILLU:
            out.append(_MLYM_CHILLU[ch]); continue
        cp = ord(ch)
        for start in _BLOCKS:
            if start <= cp < start + 0x80:
                ch = chr(cp - start + 0x0900)
                break
        out.append(ch)
    return "".join(out)


def to_latin(text: str) -> str:
    s = to_devanagari(text).replace("‌", "").replace("‍", "")
    out: list[str] = []
    i = 0
    while i < len(s):
        ch = s[i]
        nxt = s[i + 1] if i + 1 < len(s) else ""
        if nxt == _NUKTA and ch + _NUKTA in _CONS:
            ch = ch + _NUKTA; i += 1; nxt = s[i + 1] if i + 1 < len(s) else ""
        if ch in _CONS:
            out.append(_CONS[ch])
            if nxt in _MATRAS:
                out.append(_MATRAS[nxt]); i += 2; continue
            if nxt == _VIRAMA:
                i += 2; continue
            # inherent vowel, dropped at word end (schwa deletion)
            end = (not nxt) or (not ("ऀ" <= nxt <= "ॿ")) or nxt in _MARKS and (i + 2 >= len(s) or not ("ऀ" <= s[i + 2] <= "ॿ"))
            if not end:
                out.append("a")
            i += 1; continue
        if ch in _VOWELS:
            out.append(_VOWELS[ch]); i += 1; continue
        if ch in _MARKS:
            out.append(_MARKS[ch]); i += 1; continue
        if ch in (_VIRAMA, _NUKTA) or ch in _MATRAS:
            i += 1; continue
        out.append(ch); i += 1
    return "".join(out)


_SUFFIXES_BY_SCRIPT = {
    "Knda": ["ninda", "inda", "alli", "kke", "ige", "ge", "ke", "ga"],
    "Taml": ["ukku", "ikku", "akku", "kku", "kitta", "idam", "ku", "ai"],
    "Telu": ["nundi", "kosam", "ki", "ku", "ni", "nu"],
    "Mlym": ["ukku", "inte", "kku", "inu", "nte", "nu", "in", "il"],
    "Beng": ["der", "ke", "er", "ra", "r"],
    "Deva": ["kade", "kadun", "la", "na", "ne", "che", "chi", "cha", "ko"],
}
_GENERIC = ["ukku", "ikku", "kku", "inu", "ige", "ge", "ke", "kki", "ki", "ku", "nu", "la", "na", "ko"]


def strip_case_suffix(word: str, script: str | None = None) -> str:
    """'rameshukku' -> 'ramesh', 'rameshge' -> 'ramesh', 'rameshla' -> 'ramesh' (script-aware)."""
    w = word.lower()
    for suf in sorted(_SUFFIXES_BY_SCRIPT.get(script or "", _GENERIC), key=len, reverse=True):
        if w.endswith(suf) and len(w) - len(suf) >= 3:
            w = w[: -len(suf)]
            # a schwa left at the morpheme boundary: 'ramesha' + 'ke' -> 'ramesh'
            if len(w) > 4 and w.endswith("a") and not w.endswith("aa") and w[-2] not in "aeiou":
                w = w[:-1]
            break
    return w


def name_to_latin(name: str) -> str:
    """Transliterate a spoken name and title-case it: 'रमेश कुमार' -> 'Ramesh Kumar'."""
    if all(ord(c) < 0x0900 for c in name):
        return name.strip()
    lat = to_latin(name)
    # Tamil writes S and Ch with one letter (ச); names almost always start with S: சுரேஷ் -> Suresh
    if any("\u0b80" <= c <= "\u0bff" for c in name):
        lat = re.sub(r"(^|\s)ch", lambda m: m.group(1) + "s", lat)
    # names are written the everyday way: राजू -> Raju, not Raajoo
    lat = re.sub(r"aa(?=[^aeiou]|$)", "a", lat).replace("oo", "u")
    return " ".join(w.capitalize() for w in lat.split())
