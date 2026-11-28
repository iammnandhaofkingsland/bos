"""Make Indian-language sentences easy for the rules engine to read, before it parses them.

Spoken Tamil, Malayalam, Kannada, Telugu, Marathi and Bengali glue small endings onto words:
"and" (அரிசியும், അരിയും, ಅಕ್ಕಿಯೂ, బియ్యమూ, চালও), case endings (அரிசியை, ಅಕ್ಕಿಯನ್ನು, బియ్యాన్ని, साखरेचा),
plurals and genitives on units (కిలోల, কেজির). Speech recognisers also leave Tamil sandhi
consonants ("ச்") as words of their own. This module:

* recognises goods and units through those endings and writes them in the engine's own words
  (அரிசியும் -> Rice, కిలోల -> kg), so "10 கிலோ அரிசியும்" reads as "10 kg Rice";
* turns the word "and" in every language into "and";
* drops stray sandhi consonants;
* marks "stock came / add to stock" in every language with the words "stock added".
"""
from __future__ import annotations

import re

from app.i18n.lexicon import ALIAS_INDEX, MODE_WORDS, UNITS

# endings that may follow a goods or unit word, by script (longest are tried first)
ENDINGS: dict[str, list[str]] = {
    "ta": ["த்துக்கு", "க்குக்", "த்தில்", "த்தில", "ாக", "க", "க்கு", "க்குச்", "யுடன்", "வுடன்", "த்தையும்", "த்தை", "த்தின்", "த்துக்கு", "களையும்", "களும்", "களை", "கள்",
           "யும்", "வும்", "மும்", "உம்", "ும்", "யோடு", "வோடு", "ோடு", "யை", "வை", "ை", "யின்", "வின்", "ின்",
           "யில்", "வில்", "ில்", "க்கு", "ஐ", "ம்", "யா", "வா", "ா"],
    "kn": ["ದಲ್ಲಿ", "ಕ್ಕೆ", "ಗೆ", "ವಾಗಿ", "ಾಗಿ", "ಗಳನ್ನೂ", "ಗಳನ್ನು", "ಯನ್ನೂ", "ವನ್ನೂ", "ಯನ್ನು", "ವನ್ನು", "ನ್ನೂ", "ನ್ನು", "ಗಳೂ", "ಗಳು", "ಯೂ", "ವೂ", "ೂ",
           "ಯು", "ವು", "ಗೆ", "ಕ್ಕೆ", "ಯ", "ವ", "ದ", "ು"],
    "te": ["గా", "కు", "లో", "లన్నీ", "లను", "ాన్ని", "న్ని", "లూ", "లు", "ల", "మూ", "ము", "యూ", "వూ", "ూ", "నూ", "ను", "ని", "కు",
           "కి", "ా", "ం"],
    "ml": ["ത്തിന്", "ത്തിൽ", "മായി", "ായി", "ിന്", "ിൽ", "കളും", "കൾ", "ുകൾ", "യുടെ", "ിന്റെ", "ിനെ", "ിന്", "യും", "വും", "ും", "യെ", "വെ", "നെ", "െ", "ം"],
    "mr": ["ीने", "ने", "ीवर", "वर", "च्या", "ाचा", "ाची", "ाचे", "ेचा", "ेची", "ेचे", "ेला", "ाही", "ही", "चा", "ची", "चे", "ला", "ना", "े"],
    "hi": ["ों", "ें", "ां", "ो", "ी"],
    "bn": ["ায়", "য়", "েতে", "তে", "ে", "গুলোও", "গুলো", "েরও", "ের", "টাও", "টা", "টিও", "টি", "কে", "ও", "র"],
}
SCRIPT_LANGS = {"Taml": ["ta"], "Knda": ["kn"], "Telu": ["te"], "Mlym": ["ml"], "Deva": ["mr", "hi"], "Beng": ["bn"]}

CONNECTORS = {"மற்றும்", "ಮತ್ತು", "మరియు", "ഒപ്പം", "പിന്നെ", "ആൻഡ്", "आणि", "व", "আর", "এবং", "और", "aur"}

# "stock", and the verbs for "came / add" that make a sentence a stock entry, in every language
STOCK_NOUNS = ("stock", "ஸ்டாக்", "சரக்கு", "ಸ್ಟಾಕ್", "ಸ್ಟಾಕ", "స్టాక్", "సరుకు", "സ്റ്റോക്ക", "സാധന", "स्टॉक",
               "स्टाक", "माल", "maal", "স্টক", "মাল")
STOCK_IN_VERBS = ("add", "added", "adding", "came", "arrived", "received", "inward", "restock", "aaya", "aya", "aaye",
                  "daal", "dal", "jod", "bhar", "வந்த", "சேர்", "இறக்க", "வரவு", "ಬಂತು", "ಬಂದ", "ಸೇರಿಸ", "ಸೇರ್ಪಡ",
                  "వచ్చ", "చేర్చ", "జత", "యాడ్", "വന്ന", "ചേർ", "എത്തി", "ആഡ്", "आया", "आए", "आई", "डाल", "जोड़",
                  "जोड", "भर", "आला", "आली", "आले", "टाक", "এসেছে", "এল", "এলো", "যোগ", "ঢুক", "ঢোক", "অ্যাড")

# payment modes, currency and "I bought", each written as the engine's own English word
_MODES = {w.lower(): m for m, ws in MODE_WORDS.items() for w in ws}
_MODES.update({"ரொக்கம்": "cash", "ரொக்க": "cash", "கேஷ்": "cash", "ಕ್ಯಾಶ್": "cash", "క్యాష్": "cash", "ക്യാഷ്": "cash",
               "কাশ": "cash", "ক্যাশ": "cash", "நகத": "cash", "യുപിഐ": "upi", "யுபிஐ": "upi", "ಯುಪಿಐ": "upi",
               "యూపీఐ": "upi", "ইউপিআই": "upi", "यूपीआई": "upi", "गूगल पे": "upi", "பேடிஎம்": "upi",
               "ಬ್ಯಾಂಕ್": "bank", "வங்கி": "bank", "బ్యాంక్": "bank", "ബാങ്ക്": "bank", "ব্যাংক": "bank",
               "ಕಡ": "credit"})
_MONEY = {"ரூபாய்": "rupees", "ரூபா": "rupees", "ರೂಪಾಯಿ": "rupees", "ರೂ": "rupees", "రూపాయలు": "rupees",
          "రూపాయి": "rupees", "రూపాయల": "rupees", "രൂപ": "rupees", "টাকা": "rupees", "রুপি": "rupees",
          "रुपये": "rupees", "रुपए": "rupees", "रुपया": "rupees",
          "രൂപയ്ക്ക്": "rupees", "രൂപയുടെ": "rupees", "രൂപയ്": "rupees", "रुपयांना": "rupees", "रुपयांचे": "rupees",
          "रुपयांची": "rupees", "रुपयांचा": "rupees", "रुपयांत": "rupees", "रुपयाला": "rupees", "रुपयांचं": "rupees"}
_BOUGHT = ("வாங்கினேன்", "வாங்கினோம்", "வாங்கினேன", "ಖರೀದಿಸಿದೆ", "ಖರೀದಿಸಿದ್ದೇನೆ", "ತಂದೆ", "కొన్నాను", "కొనుగోలు",
           "വാങ്ങി", "വാങ്ങിച്ചു", "खरेदी", "विकत", "কিনলাম", "কিনেছি", "কেনা")
_ASCII_HEAD = re.compile(r"^([A-Za-z0-9]+)-[\u0900-\u0DFF]+$")    # "UPI-ல்" -> "UPI"

_SANDHI = re.compile(r"^[கசதபடற]்$")   # a lone Tamil க் ச் த் ப் ட் ற்


_RANGES = ((0x0B80, 0x0BFF, "Taml"), (0x0C80, 0x0CFF, "Knda"), (0x0C00, 0x0C7F, "Telu"), (0x0D00, 0x0D7F, "Mlym"),
           (0x0900, 0x097F, "Deva"), (0x0980, 0x09FF, "Beng"))


def _script(tok: str) -> str | None:
    for ch in tok:
        o = ord(ch)
        for lo, hi, name in _RANGES:
            if lo <= o <= hi:
                return name
    return None


def _stems(alias: str) -> list[str]:
    """An alias and the forms its stem takes before an ending (బియ్యం -> బియ్యమ, బియ్య; ഉപ്പ് -> ഉപ്പ)."""
    out = [alias]
    if alias.endswith(("ం", "ം")):
        out += [alias[:-1] + {"ం": "మ", "ം": "മ"}[alias[-1]], alias[:-1]]
    if alias.endswith(("ம்", "்", "്", "्")):
        out.append(alias[:-1] if not alias.endswith("ம்") else alias[:-2])
    if alias.endswith(("ு", "ು")):
        out.append(alias[:-1])
    return out


def _lookup(tok: str, index: dict[str, str]) -> str | None:
    """Find tok in index directly, or as a known stem followed by one of its script's endings."""
    low = tok.lower()
    if low in index:
        return index[low]
    script = _script(tok)
    if not script:
        return None
    endings = [e for lang in SCRIPT_LANGS[script] for e in ENDINGS[lang]]
    for e in sorted(set(endings), key=len, reverse=True):
        if len(tok) > len(e) + 1 and tok.endswith(e):
            stem = tok[: -len(e)]
            if stem in _STEMS.get(id(index), {}):
                return _STEMS[id(index)][stem]
            if stem in index:
                return index[stem]
    return None


_STEMS: dict[int, dict[str, str]] = {}
_GOODS_CACHE: dict[tuple, dict[str, str]] = {}


def _goods_index(catalog: dict[str, str] | None) -> dict[str, str]:
    """Lexicon goods plus this business's own catalogue, built once per catalogue (and kept alive, so the
    stem cache keyed on the dict's id can never point at a dict that has been thrown away)."""
    key = tuple(sorted((catalog or {}).items()))
    g = _GOODS_CACHE.get(key)
    if g is None:
        if len(_GOODS_CACHE) > 256:
            _GOODS_CACHE.clear(); _STEMS.clear()
        g = dict(ALIAS_INDEX)
        for alias, name in (catalog or {}).items():
            g.setdefault(alias, name)
        _GOODS_CACHE[key] = g
        _stem_index(g)
    return g


def _stem_index(index: dict[str, str]) -> dict[str, str]:
    key = id(index)
    if key not in _STEMS:
        m: dict[str, str] = {}
        for alias, canon in index.items():
            if _script(alias):
                for s in _stems(alias):
                    if len(s) >= 2:
                        m.setdefault(s, canon)
        _STEMS[key] = m
    return _STEMS[key]


# Business words people say in their own script, read as the engine's English word. Matched as the start of
# a word, so endings and tenses still match (ತಯಾರಾಯಿತು, தயாரானது, తయారయ్యాయి -> completed).
_LOAN: list[tuple[tuple[str, ...], str]] = [
    (("ಆರ್ಡರ್", "ஆர்டர்", "ఆర్డర్", "ഓർഡർ", "ഓർഡറ", "ऑर्डर", "आर्डर", "অর্ডার"), "order"),
    (("ಎಕ್ಸ್‌ಪೋರ್ಟ್", "ಎಕ್ಸ್ಪೋರ್ಟ್", "எக்ஸ்போர்ட்", "ఎక్స్‌పోర్ట్", "ఎక్స్పోర్ట్", "എക്സ്പോർട്ട്", "एक्सपोर्ट", "এক্সপোর্ট"), "Export"),
    (("ದೀಪಾವಳಿ", "தீபாவளி", "దీపావళి", "ദീപാവലി", "दिवाळी", "दिवाली", "দিওয়ালি", "দীপাবলি"), "Diwali"),
    (("ಬ್ಯಾಚ್", "பேட்ச", "బ్యాచ్", "ബാച്ച", "बॅच", "बैच", "ব্যাচ"), "batch"),
    (("ತಯಾರ", "தயார", "తయార", "తయారయ", "പൂർത്തിയായ", "തയ്യാറ", "तयार", "তৈরি", "ಪೂರ್ಣಗೊ", "முடிந்தது", "పూర్తయ"), "completed"),
    (("ಬಳಸ", "ಬಳಕೆ", "பயன்படுத்த", "వాడా", "వాడి", "ఉపయోగించా", "ഉപയോഗിച്ച", "वापरल", "ব্যবহার"), "used"),
    (("ತಲುಪ", "ಡೆಲಿವರಿ", "சேர்ந்த", "டெலிவரி", "చేరింద", "చేరుకుంద", "డెలివరీ", "എത്തി", "ഡെലിവറി", "पोहोचल", "पोचल", "পৌঁছ", "ডেলিভারি"), "delivered"),
    (("ಲಾರಿ", "ಟ್ರಕ್", "லாரி", "டிரக்", "ట్రక్", "లారీ", "ലോറി", "ട്രക്ക", "ट्रक", "ট্রাক"), "trucks"),
    (("ಉತ್ಪಾದನ", "உற்பத்தி", "ఉత్పత్తి", "ഉൽപ്പാദന", "ഉത്പാദന", "उत्पादन", "प्रोडक्शन", "উৎপাদন"), "production"),
    (("ಅವಧಿ", "ಎಕ್ಸ್‌ಪೈರಿ", "காலாவதி", "గడువు", "ఎక్స్‌పైరీ", "കാലാവധി", "मुदत", "एक्सपायर", "মেয়াদ"), "expiry"),
    (("ಔಷಧ", "மருந்து", "మందు", "മരുന്ന", "औषध", "ওষুধ"), "medicines"),
    (("ಸರ್ವೀಸ್", "ಸರ್ವಿಸ್", "சர்வீஸ்", "సర్వీస్", "സർവീസ്", "सर्व्हिस", "सर्विस", "সার্ভিস"), "service"),
    (("ವೈರಿಂಗ್", "வயரிங்", "వైరింగ్", "വയറിംഗ", "വയറിങ്", "वायरिंग", "ওয়্যারিং", "ওয়ারিং"), "wiring"),
    (("ರಿಪೇರಿ", "ரிப்பேர்", "ரிப்பேர", "రిపేర్", "റിപ്പയർ", "दुरुस्ती", "रिपेयर", "रिपेअर", "রিপেয়ার"), "repair"),
    (("ಹೈದರಾಬಾದ್", "ஹைதராபாத்", "హైదరాబాద్", "ഹൈദരാബാദ", "हैदराबाद", "হায়দরাবাদ"), "Hyderabad"),
    (("ಬೆಂಗಳೂರ", "பெங்களூர", "బెంగళూర", "ബെംഗളൂര", "ബാംഗ്ലൂർ", "बेंगळुर", "बेंगलुरु", "बंगळुर", "বেঙ্গালুরু", "ব্যাঙ্গালোর"), "Bengaluru"),
    (("ಚೆನ್ನೈ", "சென்னை", "చెన్నై", "ചെന്നൈ", "चेन्नई", "চেন্নাই"), "Chennai"),
    (("ಮುಂಬೈ", "மும்பை", "ముంబై", "മുംബൈ", "मुंबई", "মুম্বই", "মুম্বাই"), "Mumbai"),
    (("ಪುಣೆ", "புனே", "పూణే", "പൂനെ", "पुणे", "পুনে"), "Pune"),
    (("ದೆಹಲಿ", "டெல்லி", "ఢిల్లీ", "ഡൽഹി", "दिल्ली", "দিল্লি"), "Delhi"),
    (("ಕೋಲ್ಕತ", "கொல்கத்தா", "కోల్‌కతా", "കൊൽക്കത്ത", "कोलकाता", "কলকাতা"), "Kolkata"),
    (("ಮೈಸೂರ", "மைசூர", "మైసూర", "മൈസൂർ", "म्हैसूर", "মহীশূর"), "Mysuru"),
    (("ಕೊಚ್ಚಿ", "கொச்சி", "కొచ్చి", "കൊച്ചി", "कोची", "কোচি"), "Kochi"),
    (("ಕೊಯಮತ್ತೂರ", "கோயம்புத்தூர", "కోయంబత్తూర", "കോയമ്പത്തൂർ", "कोइंबतूर", "কোয়েম্বাটুর"), "Coimbatore"),
    (("ಹೊಸೂರ", "ஓசூர", "హోసూర", "ഹോസൂർ", "होसूर", "হোসুর"), "Hosur"),
    (("ಸ್ಕೂಲ್", "ஸ்கூல்", "స్కూల్", "സ്കൂൾ", "स्कूल", "স্কুল"), ""),
    (("ಪೆಂಡಿಂಗ್", "பெண்டிங்", "పెండింగ్", "പെൻഡിംഗ്", "पेंडिंग", "পেন্ডিং"), "pending"),
    (("ಹೇಗ", "எப்படி", "ఎలా", "എങ്ങനെ", "कसे", "कसा", "কেমন"), "how"),
    (("ಎಷ್ಟು", "எத்தனை", "எவ்வளவு", "ఎన్ని", "ఎంత", "എത്ര", "किती", "কত"), "how"),
]
_LOAN_FLAT = sorted(((p, w) for ps, w in _LOAN for p in ps), key=lambda x: -len(x[0]))
# "total" and "who" in each script: they start a question, never a name
TOTAL_WORDS = {"ಒಟ್ಟು", "ಒಟ್ಟಾರೆ", "மொத்த", "மொத்தம்", "మొత్తం", "ആകെ", "മൊത്തം", "एकूण", "कुल", "মোট", "total"}
WHO_WORDS = {"ಯಾರು", "ಯಾರ", "யார்", "யாருக்கு", "ఎవరు", "ఎవరికి", "ആർക്കൊക്കെ", "ആര്", "ആരൊക്കെ", "कोणाकडे", "कोणाला",
             "कोणी", "কার", "কে", "কারা", "who", "kaun", "कौन", "किसका", "किसने"}


def _loan(tok: str) -> str | None:
    for p, w in _LOAN_FLAT:
        if tok.startswith(p):
            return w
    return None          # "" means: drop the word


_NATIVE_UNITS = {k: v for k, v in UNITS.items() if _script(k)}


# Case endings on a person's name, and what the name ends with once they are taken off
_NAME_CASE = {
    "Taml": [("வுக்கு", ""), ("ுக்கு", "்"), ("க்கு", ""), ("ிடம்", "்"), ("இடம்", ""), ("ுடைய", "்"), ("ின்", "்")],
    "Knda": [("ಿಗೆ", "್"), ("ಗೆ", ""), ("ಕ್ಕೆ", ""), ("ರಿಂದ", ""), ("ಅವರು", "")],
    "Telu": [("కు", ""), ("కి", ""), ("గారు", "")],
    "Mlym": [("ിന്", "്"), ("ന്", ""), ("യ്ക്ക്", ""), ("ക്ക്", "")],
    "Deva": [("कडून", ""), ("कडे", ""), ("ला", ""), ("ना", ""), ("ने", "")],
    "Beng": [("কে", ""), ("দের", ""), ("র", "")],
}


def native_name(token: str) -> str | None:
    """ரமேஷுக்கு -> ரமேஷ், ರಮೇಶ್‌ಗೆ -> ರಮೇಶ್, রমেশকে -> রমেশ: the name the way its owner writes it."""
    tok = token.replace("\u200c", "").replace("\u200d", "").strip(".,!?;:")
    script = _script(tok)
    if not script:
        return None
    for end, put in _NAME_CASE.get(script, []):
        if tok.endswith(end) and len(tok) > len(end) + 1:
            return tok[: -len(end)] + put
    return tok


def is_stock_in(text: str) -> bool:
    low = text.lower()
    has_noun = any(n in low for n in STOCK_NOUNS)
    has_verb = any(v in low for v in STOCK_IN_VERBS)
    english_add = bool(re.search(r"\b(add|added|adding|restock(ed)?|inward)\b", low))
    return (has_noun and has_verb) or english_add


def canonicalize(text: str, catalog: dict[str, str] | None = None) -> str:
    """Rewrite goods, units and 'and' in Indian-language sentences into the engine's words."""
    if not any(_script(c) for c in text):
        return text
    goods = _goods_index(catalog)
    for idx in (_NATIVE_UNITS, _MODES, _MONEY):
        _stem_index(idx)
    out: list[str] = []
    for raw in text.split():
        tok = raw.strip(".,!?;:")
        trail = raw[len(tok):] if raw.startswith(tok) else ""
        if not tok:
            out.append(raw); continue
        if _SANDHI.match(tok):
            continue                                   # a stray "ச்" between two words
        if tok in CONNECTORS:
            out.append("and" + trail); continue
        m = _ASCII_HEAD.match(tok)
        if m:
            out.append(m.group(1) + trail); continue
        if _script(tok):
            if tok.startswith(_BOUGHT):
                out.append("bought" + trail); continue
            mode = _lookup(tok, _MODES) if tok.lower() not in _MODES else None   # exact words are read as they are
            if mode:
                out.append(mode + trail); continue
            money = _lookup(tok, _MONEY)
            if money:
                out.append(money + trail); continue
            unit = _lookup(tok, _NATIVE_UNITS)
            if unit:
                out.append(unit + trail); continue
            good = _lookup(tok, goods)
            if good:
                out.append(good + trail); continue
            word = _loan(tok)
            if word is not None:
                if word:
                    out.append(word + trail)
                continue
        out.append(raw)
    return " ".join(out)
