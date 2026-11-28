"""Deterministic understanding engine.

Runs when Claude is not configured or not reachable, so a demo never dies with the Wi-Fi.
Covers English, Hinglish (Hindi in Latin letters) and Hindi/Marathi in Devanagari fully, and
gives best-effort understanding of Kannada, Tamil, Telugu, Malayalam and Bengali sentences
(party + items + payment mode). Claude handles the long tail.
"""
from __future__ import annotations

import re

from app.i18n.languages import detect_language, script_of_char
from app.i18n.lexicon import ALIAS_INDEX, MODE_WORDS, UNITS
from app.nlu.indic import TOTAL_WORDS, WHO_WORDS, canonicalize, is_stock_in, native_name
from app.nlu.numbers import CURRENCY_WORDS, normalize_numbers
from app.nlu.schema import ParsedAction, ParsedItem, Understanding
from app.nlu.translit import name_to_latin, strip_case_suffix, to_latin

# ----------------------------------------------------------------- vocabularies
SALE_VERBS = {"sold", "sell", "sells", "selling", "sale", "becha", "beche", "bechi", "bech", "bechaa", "bika", "बेचा", "बेचे",
              "बेची", "बेच", "बिका", "took", "take", "taken", "le", "liya", "li", "liye", "लिया", "ली", "लिए", "ले", "billed",
              "विकले", "विकली", "दिली", "kottidini", "koduthen", "ichanu", "diya", "diye", "दिया", "दिए", "gave", "given",
              "gaya", "gayi", "gaye", "गया", "गई", "गए"}
PURCHASE_VERBS = {"bought", "buy", "purchased", "purchase", "kharida", "kharide", "kharidi", "kharid", "खरीदा", "खरीदे",
                  "खरीदी", "procured", "विकत", "aaya", "aya", "आया", "मंगाया", "mangaya"}
ORDER_WORDS = {"ordered", "order", "orders", "booking", "booked", "mangwaya", "maanga", "ऑर्डर", "आर्डर", "requested", "wants"}
PRODUCTION_VERBS = {"completed", "complete", "finished", "produced", "manufactured", "made", "stitched", "packed",
                    "ready", "taiyar", "taiyaar", "bana", "banaye", "banaya", "bane", "तैयार", "बनाए", "बनाया", "बने", "pura", "poora"}
SHIPMENT_WORDS = {"delivered", "delivery", "reached", "pahuncha", "pahunchi", "pahunch", "पहुंचा", "पहुँचा", "पहुंची",
                  "dispatched", "dispatch", "left", "nikla", "nikli", "unloaded", "trip", "डिलीवरी"}
PAYMENT_WORDS = {"paid", "pay", "payment", "diye", "diya", "dena", "de", "di", "दिए", "दिया", "दी", "received", "receive",
                 "mila", "mile", "मिले", "मिला", "jama", "जमा", "credited", "chukaya", "chuka", "चुकाया", "returned",
                 "lautaya", "gave", "given"}
# "<name> gave / paid (me)": the third-person forms, which differ from "I gave" (a sale) in every script
PAYMENT_WORDS |= {"ಕೊಟ್ಟರು", "ಕೊಟ್ಟ", "ಕೊಟ್ಟಿದ್ದಾರೆ", "ಪಾವತಿಸಿದರು", "கொடுத்தார்", "கொடுத்தாங்க", "கொடுத்தான்", "செலுத்தினார்",
                  "ఇచ్చాడు", "ఇచ్చారు", "ఇచ్చింది", "చెల్లించాడు", "തന്നു", "അടച്ചു തന്നു", "दिले", "दिली", "দিল", "দিয়েছে", "দিলেন"}
# "<name> paid me / gave me" in the six other scripts (third person), and words for paying dues back
PAID_ME_NATIVE = {"ಕೊಟ್ಟರು", "ಕೊಟ್ಟಿದ್ದಾರೆ", "ಪಾವತಿಸಿದರು", "கொடுத்தார்", "கொடுத்தாங்க", "கொடுத்தான்", "செலுத்தினார்", "ఇచ్చాడు",
                  "ఇచ్చారు", "ఇచ్చింది", "చెల్లించాడు", "തന്നു", "দিল", "দিয়েছে", "দিলেন"}
CREDIT_REPAID = {"chukaya", "chuka", "चुकाया", "returned", "lautaya", "jama", "जमा", "received", "mila", "mile", "मिले", "मिला", "repaid"}
EXPENSE_CATEGORIES = {
    "electricity": ["electricity", "bijli", "बिजली", "light bill", "current bill", "power bill", "eb bill",
                    "ಕರೆಂಟ್", "ವಿದ್ಯುತ್", "மின்சார", "மின்", "கரண்ட்", "కరెంట్", "విద్యుత్", "കറന്റ്", "വൈദ്യുതി", "वीज", "বিদ্যুৎ", "বিদ্যুত", "কারেন্ট"],
    "rent": ["rent", "kiraya", "किराया", "bhada", "भाड़ा", "shop rent", "ಬಾಡಿಗೆ", "வாடகை", "అద్దె", "വാടക", "भाडे", "ভাড়া"],
    "salary": ["salary", "salaries", "tankhwah", "tankha", "pagaar", "पगार", "वेतन", "wages", "majdoori", "मजदूरी", "labour", "labor",
               "ಸಂಬಳ", "சம்பளம்", "జీతం", "ശമ്പളം", "বেতন", "মাইনে"],
    "fuel": ["petrol", "diesel", "fuel", "पेट्रोल", "डीजल", "cng", "ಡೀಸೆಲ್", "ಪೆಟ್ರೋಲ್", "டீசல்", "பெட்ரோல்", "డీజిల్", "పెట్రోల్", "ഡീസൽ", "പെട്രോൾ", "ডিজেল", "পেট্রোল"],
    "transport": ["transport", "freight", "tempo", "auto", "bhada", "courier", "delivery charge", "loading", "unloading", "hamali", "hamaali"],
    "tea & snacks": ["chai", "tea", "nashta", "snacks", "chai pani", "चाय"],
    "repairs": ["repair", "repairs", "maintenance", "service", "marammat"],
    "phone & internet": ["recharge", "internet", "wifi", "mobile bill", "phone bill"],
    "packaging": ["packaging", "polythene", "carry bag", "bags packing", "packing"],
}
EXPENSE_WORDS = {"expense", "expenses", "spent", "spend", "kharcha", "kharch", "kharchaa", "खर्च", "खर्चा", "bill", "बिल", "kharche",
                 "ಬಿಲ್", "ಖರ್ಚು", "பில்", "கட்டணம்", "செலவு", "బిల్లు", "ఖర్చు", "ബിൽ", "ചെലവ്", "বিল", "খরচ"}
# "paid" in the six other scripts: never part of a name or a product
EXPENSE_VERBS_NATIVE = {"ಕಟ್ಟಿದೆ", "ಕಟ್ಟಿದ್ದೇನೆ", "ಪಾವತಿಸಿದೆ", "செலுத்தினேன்", "கட்டினேன்", "కట్టాను", "చెల్లించాను", "അടച്ചു", "भरले", "भरला", "দিলাম", "দিয়েছি"}
STOCK_IN_WORDS = {"stock", "added", "add", "restock", "restocked", "aaya", "aaye", "आया", "received", "inward", "jodo", "daalo", "dalo"}
# "I gave / sold" in the six other scripts: a sale, never a name or a product
SALE_VERBS_NATIVE = {"கொடுத்தேன்", "கொடுத்தோம்", "விற்றேன்", "வித்தேன்", "விற்பனை", "ಕೊಟ್ಟೆ", "ಕೊಟ್ಟೆವು", "ಮಾರಿದೆ",
                     "ಮಾರಾಟ", "ఇచ్చాను", "ఇచ్చాం", "అమ్మాను", "అమ్మకం", "കൊടുത്തു", "വിറ്റു", "നൽകി", "विकले",
                     "विकली", "विकला", "দিলাম", "দিয়েছি", "বেচলাম", "বিক্রি", "বেচেছি"}
USED_WORDS = {"used", "use", "consumed", "consume", "istemal", "upyog", "lagaya", "laga", "lag", "kharch", "इस्तेमाल",
              "उपयोग", "लगा", "लगाया", "खपत", "khapat", "issued", "issue"}
STOCK_OUT_WORDS = {"damaged", "damage", "kharab", "खराब", "expired", "expire", "wasted", "waste", "broken", "toota", "toot",
                   "lost", "chori", "spoiled", "sada", "sad gaya", "fata"}
QUESTION_WORDS = {"kitna", "kitne", "kitni", "kya", "how", "what", "which", "whats", "what's", "show", "tell", "batao", "bata",
                  "bolo", "कितना", "कितने", "कितनी", "क्या", "बताओ", "दिखाओ", "किती", "काय", "enna", "evvalavu", "eshtu",
                  "entha", "ethra", "koto", "kaun", "kon", "who", "list", "status", "any",
                  "ಎಷ್ಟು", "ಯಾವ", "ಯಾವುದು", "எவ்வளவு", "எந்த", "என்ன", "ఎంత", "ఏవి", "ఏమి", "എത്ര", "ഏത്", "ഏതൊക്കെ",
                  "কত", "কোন", "কী", "कोणते", "कोणता"}
METRICS = [
    ("expiring", ["expiring", "expiry", "expire", "expires", "expired", "एक्सपायरी", "khatam hone wali dawai"]),
    ("low_stock", ["ಕಡಿಮೆ", "குறைவ", "తక్కువ", "കുറവ", "কম", "कमी", "संपले", "ಖಾಲಿ", "தீர்ந்த", "అయిపోయ", "തീർന്ന", "ফুরিয়ে", "low stock", "low on stock", "running low", "running out", "khatam", "khatm", "खत्म", "kam hai", "kam ho",
                   "reorder", "out of stock", "stock out", "finish", "kami", "low", "short", "कम"]),
    ("party_balance", []),  # decided by subject + dues words
    ("outstanding", ["paid yet", "not paid", "unpaid", "yet to pay", "hasn't paid", "haven't paid", "hasnt paid",
                     "not yet paid", "ಬಾಕಿ", "நிலுவை", "பாக்கி", "బాకీ", "കുടിശ്ശിക", "ബാക്കി", "বাকি", "पैसे येणे", "outstanding", "baaki", "baki", "बाकी", "बकाया", "due", "dues", "owe", "owes", "udhaar", "udhar", "उधार",
                     "pending payment", "lena hai", "receivable", "receivables", "thakbaki", "थकबाकी", "collection", "collections"]),
    ("gst_month", ["gst", "जीएसटी", "ಜಿಎಸ್‌ಟಿ", "ಜಿಎಸ್ಟಿ", "ஜிஎஸ்டி", "జీఎస్టీ", "ജിഎസ്ടി", "জিএসটি", "gst return", "tax return"]),
    ("upi_today", ["upi", "phonepe", "phone pe", "paytm", "gpay", "google pay", "bharatpe", "qr", "online payment", "online payments",
                   "यूपीआई", "ಯುಪಿಐ", "யுபிஐ", "యూపీఐ", "യുപിഐ", "ইউপিআই", "फोनपे", "पेटीएम"]),
    ("profit_today", ["ಲಾಭ", "லாபம", "లాభ", "ലാഭ", "লাভ", "नफा", "profit", "munafa", "fayda", "faayda", "labh", "मुनाफा", "मुनाफ़ा", "फायदा", "लाभ", "kamai", "कमाई", "margin"]),
    ("sales_today", ["earn", "earned", "earning", "earnings", "income", "ಮಾರಾಟ", "விற்பனை", "అమ్మకా", "అమ్మక", "വിൽപ്പന", "বিক্রি", "বিক্রয়", "sale", "sales", "bikri", "बिक्री", "bika", "galla", "dhanda", "dhandha", "revenue", "turnover", "becha", "विक्री"]),
    ("expenses_today", ["ಖರ್ಚು", "செலவு", "ఖర్చు", "ചെലവ്", "খরচ", "expense", "expenses", "kharcha", "खर्च", "kharch", "spent"]),
    ("cash_today", ["cash", "nakad", "नकद", "cash in hand"]),
    ("orders_pending", ["pending order", "pending orders", "orders pending", "deliveries", "delivery queue", "orders"]),
    ("production_status", ["production", "progress", "output", "kitna bana", "batch", "how far"]),
    ("fleet_status", ["fleet", "trucks", "truck", "gaadi", "gaadiyan", "vehicles", "trips", "utilization", "utilisation"]),
    ("stock_level", ["ಸ್ಟಾಕ್", "ஸ்டாக்", "స్టాక్", "സ്റ്റോക്ക", "স্টক", "स्टॉक", "माल", "stock", "maal", "bacha", "bache", "बचा", "inventory", "kitna hai", "kitne hai"]),
]
STOP_WORDS = {"to", "for", "on", "from", "and", "aur", "और", "ko", "ne", "se", "ka", "ki", "ke", "को", "ने", "से", "का", "की", "के",
              "udhaar", "udhar", "credit", "cash", "rupees", "rupee", "rs", "rupaye", "₹", "the", "a", "an", "of", "in", "at",
              "with", "today", "aaj", "आज", "kal", "mein", "me", "में", "hai", "है", "tha", "was", "is", "has", "have", "had", "worth",
              "amount", "total", "each", "per", "rate", "@", "becha", "beche", "sold", "took", "liya", "li", "le", "gaya", "diya",
              "diye", "paid", "order", "ordered", "by", "via", "upi", "gpay", "phonepe", "paytm", "bank", "then", "phir", "also",
              "bhi", "उधार", "नकद", "रुपये", "दिए", "दिया", "लिया", "बेचा", "बेचे", "ला", "आहे", "kiya", "किया", "kar", "karo",
              "please", "just", "only", "sirf", "wala", "wale", "vala", "maal", "saman", "samaan", "items", "item", "goods",
              "completed", "finished", "made", "produced", "export", "delivery", "delivered", "truck", "into", "added"}
NAME_STOP = STOP_WORDS | {"who", "whom", "which", "whose", "me", "most", "highest", "maximum", "sabse", "zyada", "kaun", "kis", "kisne",
                          "medicines", "medicine", "items", "trucks", "orders", "order", "going", "how", "kitne", "kitni", "i", "we", "my", "our", "maine", "humne", "mera", "hamara", "aaj", "today", "yesterday", "kal",
                          "customer", "grahak", "sir", "bhai", "ji", "please", "pls", "record", "note", "likho", "add", "entry",
                          "sale", "sales", "purchase", "bought", "expense", "payment", "salesman", "supervisor", "driver",
                          "shop", "dukaan", "store", "what", "much", "does", "do", "owe", "owes", "kitna", "show", "tell",
                          "batao", "is", "are", "the", "completed", "finished", "sold", "received", "got", "credit", "cash",
                          "electricity", "rent", "salary", "bill", "stock", "from", "then", "also"}
CITIES = {"hyderabad", "bengaluru", "bangalore", "chennai", "mumbai", "pune", "delhi", "new delhi", "kolkata", "hosur",
          "mysuru", "mysore", "coimbatore", "madurai", "vijayawada", "visakhapatnam", "vizag", "kochi", "cochin",
          "thiruvananthapuram", "trivandrum", "ahmedabad", "surat", "jaipur", "lucknow", "kanpur", "nagpur", "nashik",
          "indore", "bhopal", "patna", "ranchi", "bhubaneswar", "guwahati", "salem", "tiruppur", "erode", "trichy",
          "hubli", "mangaluru", "mangalore", "belagavi", "warangal", "guntur", "nellore", "kozhikode", "thrissur",
          "noida", "gurgaon", "gurugram", "faridabad", "ludhiana", "amritsar", "chandigarh", "raipur", "vadodara", "rajkot"}
RAILS = {"neft", "rtgs", "imps", "upi", "gpay", "phonepe", "paytm", "cheque", "check", "cash", "card", "bank", "online",
         "google pay", "bhim", "net banking", "dd", "demand draft"}
ITEM_STOP: set[str] = set()   # filled below, after all vocabularies exist
VEHICLE_RE = re.compile(r"\b([A-Z]{2})[\s-]?(\d{1,2})[\s-]?([A-Z]{1,3})?[\s-]?(\d{3,4})\b")
_WORD_RE = re.compile(r"[\wऀ-෿₹.@'&-]+", re.UNICODE)
ITEM_STOP.update(STOP_WORDS, STOCK_OUT_WORDS, STOCK_IN_WORDS, SALE_VERBS, PURCHASE_VERBS, ORDER_WORDS,
                 PRODUCTION_VERBS, SHIPMENT_WORDS, PAYMENT_WORDS, EXPENSE_WORDS,
                 {w.lower() for ws in MODE_WORDS.values() for w in ws if " " not in w},
                 {"बाकीत", "বাকিতে", "उधारी", "दिली", "दिला", "kotte", "koduthen", "done"}, EXPENSE_VERBS_NATIVE,
                 {w for ws in EXPENSE_CATEGORIES.values() for w in ws if " " not in w and not w.isascii()})
ITEM_STOP.update(USED_WORDS, {"hua", "hui", "hue", "हुआ", "हुई", "हुए", "ho", "gaya", "for", "production", "factory"})
ITEM_STOP.difference_update({"oil", "tea", "dal"})
DISCOUNT_WORDS = {"discount", "disc", "minus", "less", "off", "kam", "chhoot", "chhut", "chut", "छूट", "डिस्काउंट", "ರಿಯಾಯಿತಿ",
                  "தள்ளுபடி", "తగ్గింపు", "ഡിസ്കൗണ്ട്", "সূট", "ছাড়", "सूट"}
RETURN_WORDS = {"returned", "return", "returns", "wapas", "vapas", "wapis", "vapis", "lautaya", "lautai", "lautaye", "वापस",
                "लौटाया", "लौटाई", "परत", "ವಾಪಸ್", "ಹಿಂತಿರುಗಿಸಿದರು", "திருப்பி", "திருப்பிக்", "తిరిగి", "వాపస్", "തിരികെ", "ফেরত"}
YESTERDAY_WORDS = {"yesterday", "நேற்று", "ನಿನ್ನೆ", "నిన్న", "ഇന്നലെ", "গতকাল", "काल"}
DAY_BEFORE_WORDS = {"parso", "parson", "परसों", "ಮೊನ್ನೆ", "మొన్న", "മിനിഞ്ഞാന്ന്", "পরশু", "day before yesterday", "நேற்று முன்தினம்", "முந்தாநாள்"}
# "kal" is yesterday or tomorrow: yesterday only with a past-tense verb
PAST_VERBS = {"becha", "beche", "bechi", "diya", "diye", "di", "liya", "liye", "li", "kharida", "kharide", "kharidi", "mila",
              "mile", "aaya", "aayi", "aaye", "gaya", "gayi", "gaye", "hua", "hui", "hue", "kiya", "kiye", "bika", "biki", "bike",
              "बेचा", "बेचे", "बेची", "दिया", "दिए", "लिया", "लिए", "खरीदा", "मिला", "मिले", "आया", "गया", "हुआ", "किया", "बिका",
              "विकले", "दिले", "घेतले", "केले", "আজ", "বিক্রি", "sold", "paid", "bought", "received", "spent", "took"}
ITEM_STOP.update(DISCOUNT_WORDS, RETURN_WORDS, YESTERDAY_WORDS, {"parso", "parson", "kal"})


def _tokens(text: str) -> list[str]:
    return [t.strip(".,!?;:'") for t in _WORD_RE.findall(text) if t.strip(".,!?;:'")]


def _num(tok: str) -> float | None:
    t = tok.replace("₹", "")
    try:
        return abs(float(t))        # "-2 kg": nobody sells minus two kilos
    except ValueError:
        return None


def _has_any(words: set[str], low: str, vocab: set[str]) -> bool:
    return any((v in words) if " " not in v else (v in low) for v in vocab)


def detect_mode(low: str, words: set[str]) -> str | None:
    for mode in ("credit", "upi", "bank", "cash"):
        for w in MODE_WORDS[mode]:
            if (" " in w and w in low) or w in words:
                return mode
    return None


def extract_vehicle(text: str) -> str | None:
    m = VEHICLE_RE.search(text.upper())
    if not m:
        return None
    return "".join(p for p in m.groups() if p)


def extract_location(text: str, low: str) -> str | None:
    for c in sorted(CITIES, key=len, reverse=True):
        if re.search(rf"\b{re.escape(c)}\b", low):
            return c.title()
    m = re.search(r"\b(?:in|at|to)\s+([A-Z][a-zA-Z]+)", text)
    return m.group(1) if m else None


def _canonical_item(phrase: str) -> str:
    """Map a spoken item phrase to its canonical name where the lexicon knows it, else keep it."""
    p = phrase.lower().strip()
    if p in ALIAS_INDEX:
        # keep brand words ("ultratech cement") — the resolver matches against the business catalogue
        return phrase.strip() if len(p.split()) > 1 else ALIAS_INDEX[p]
    for w in p.split():
        if w in ALIAS_INDEX and len(p.split()) == 1:
            return ALIAS_INDEX[w]
    return phrase.strip()


def extract_items_and_amounts(tokens: list[str]) -> tuple[list[ParsedItem], list[tuple[float, str]], set[int]]:
    """Return (items, [(amount, tag)], consumed token indexes). tag: 'amount' | 'paid' | 'rate'."""
    items: list[ParsedItem] = []
    amounts: list[tuple[float, str]] = []
    spans: list[int] = []          # start token of each item
    apos: list[int] = []           # token index of each amount
    used: set[int] = set()
    low = [t.lower() for t in tokens]
    n = len(tokens)
    for i, tok in enumerate(low):
        val = _num(tok)
        if val is None or i in used:
            continue
        prev = low[i - 1] if i > 0 else ""
        nxt = low[i + 1] if i + 1 < n else ""
        nxt2 = low[i + 2] if i + 2 < n else ""
        currency_before = prev in CURRENCY_WORDS or tokens[i].startswith("₹") or prev in {"for", "amount", "worth", "total",
                                                                                          "of", "rate", "@", "price", "paid",
                                                                                          "diye", "received", "jama", "bill"}
        currency_after = nxt in CURRENCY_WORDS or nxt in {"ka", "ke", "ki", "का", "के", "की", "only", "/-"}
        is_paid = prev in {"paid", "diye", "diya", "advance", "jama", "received", "mile", "mila"} or nxt2 in {"diye", "diya", "paid", "mile", "mila", "दिए"}
        unit = UNITS.get(nxt)
        # quantity: "10 kg rice", "100 bags of cement", "20 cement bags", "500 shirts"
        if unit or (nxt and not currency_after and not currency_before and nxt not in ITEM_STOP and _num(nxt) is None
                    and prev not in DISCOUNT_WORDS):
            j = i + 1
            if unit:
                j += 1
                if j < n and low[j] == "of":
                    j += 1
            phrase: list[str] = []
            while j < n and len(phrase) < 4:
                w = low[j]
                if _num(w) is not None and phrase and " ".join(x.lower() for x in phrase + [w]) in ALIAS_INDEX:
                    phrase.append(tokens[j]); j += 1          # "Dolo 650", "Paracetamol 500"
                    continue
                if w in ITEM_STOP and not (w in ("of",) and phrase) or _num(w) is not None or w in CURRENCY_WORDS:
                    break
                if phrase and len(phrase) == 1 and phrase[0].lower() in ALIAS_INDEX and ord(tokens[j][0]) >= 0x0900:
                    break                           # Indic word order: the goods word is followed by verbs, not more name
                if w in UNITS and phrase and (" ".join(x.lower() for x in phrase + [w]) in ALIAS_INDEX
                                              or " ".join(x.lower() for x in phrase + [UNITS[w]]) in ALIAS_INDEX):
                    phrase.append(tokens[j]); j += 1          # "School Bag", "Water Bottle": the unit word is part of the name
                    continue
                if w in UNITS and phrase:          # "20 cement bags": trailing unit
                    unit = unit or UNITS[w]; j += 1
                    break
                phrase.append(tokens[j]); j += 1
            if phrase:
                name = _canonical_item(" ".join(phrase))
                items.append(ParsedItem(name=name, qty=val, unit=unit or None))
                spans.append(i)
                used.update(range(i, j))
                continue
            if unit:  # "10 kg" with item before: "rice 10 kg"
                k = i - 1
                if k >= 0 and low[k] not in ITEM_STOP and _num(low[k]) is None:
                    items.append(ParsedItem(name=_canonical_item(tokens[k]), qty=val, unit=unit))
                    spans.append(k)
                    used.update({k, i, i + 1})
                    continue
        tag = "paid" if is_paid and amounts else ("rate" if prev in {"@", "rate", "per", "each"} or nxt in {"each", "per"}
                                                  or (nxt in CURRENCY_WORDS and nxt2 in {"each", "per"}) else "amount")
        if prev in TOTAL_MARKERS or (i > 1 and f"{low[i - 2]} {prev}" in TOTAL_MARKERS):
            tag = "total"
        after = DISCOUNT_WORDS - {"minus", "less"}        # "100 minus 10": 100 is the price, 10 the discount
        if prev in DISCOUNT_WORDS or nxt in after or (nxt in CURRENCY_WORDS and nxt2 in after):
            tag = "discount"
        amounts.append((val, tag))
        apos.append(i)
        used.add(i)
    if len(items) >= 2:
        amounts = _bind_to_items(items, spans, amounts, apos)
    return items, amounts, used


TOTAL_MARKERS = {"total", "kul", "in all", "altogether", "overall", "मिलाकर", "कुल", "ಒಟ್ಟು", "மொத்தம்", "మొత్తం", "ആകെ", "মোট", "एकूण"}


def _bind_to_items(items: list[ParsedItem], spans: list[int], amounts: list[tuple[float, str]],
                   apos: list[int]) -> list[tuple[float, str]]:
    """With two or more goods in one sentence, a price said right after a good belongs to that good:
    "4 biscuits 10 rupees each and 2 tea 50" -> biscuits ₹10 each, tea ₹50. One price for several goods,
    or one marked as a total, stays the sale's total."""
    line = [(k, v, t) for k, (v, t) in enumerate(amounts) if t in ("amount", "rate")]
    if not line:
        return amounts
    if len(line) == 1 and line[0][2] == "amount":
        k = line[0][0]
        # one price said between two goods ("2 kg rice 100 and 3 eggs") is the first good's price;
        # one price at the end or the start ("sugar and dal for 220") is the sale's total
        if not any(st > apos[k] for st in spans) or not any(st < apos[k] for st in spans):
            return amounts
    taken: set[int] = set()
    for k, v, t in line:
        before = [n for n, st in enumerate(spans) if st < apos[k]]
        if not before:
            continue
        it = items[before[-1]]
        if it.amount is not None or it.unit_price is not None:
            continue
        if t == "rate":
            it.unit_price = v
        else:
            it.amount = v
        taken.add(k)
    return [a for k, a in enumerate(amounts) if k not in taken]


HONORIFICS = {"ji", "jee", "bhai", "bhaiya", "sir", "saab", "sahab", "saheb", "madam", "anna", "akka", "didi", "garu",
              "avare", "chettan", "dada", "babu", "seth", "sethji", "जी", "भाई", "साहब", "दीदी"}


def _clean_name(words: list[str]) -> str | None:
    keep: list[str] = []
    for w in words:
        lw = w.lower()
        if lw in HONORIFICS and keep:
            continue           # "Mehta ji", "Ramesh bhai": the name is the word before
        if lw in NAME_STOP or _num(lw) is not None or lw in UNITS or lw in ALIAS_INDEX or lw in CURRENCY_WORDS:
            keep = []      # restart: the name is the run right before the particle
            continue
        keep.append(w)
    keep = keep[-3:]
    if not keep:
        return None
    name = " ".join(keep)
    if any(ord(c) >= 0x0900 for c in name):
        name = name_to_latin(name)
        name = " ".join(strip_case_suffix(x, "Deva").capitalize() if i == len(name.split()) - 1 else x
                        for i, x in enumerate(name.split()))
    return name.strip(" '") or None


def extract_party(text: str, tokens: list[str], kind: str) -> str | None:
    low = [t.lower() for t in tokens]
    # Hindi/Marathi particles: "<name> ko/ne/se/ka" ; Devanagari "<name> को/ने/से/का"
    particles = {"ko", "ne", "se", "ka", "ki", "ke", "को", "ने", "से", "का", "की", "के", "kade", "ला", "नी", "कडून"}
    for i, w in enumerate(low):
        if w in particles and i > 0:
            name = _clean_name(tokens[max(0, i - 3):i])
            if name:
                return name
    # Marathi suffix form "रमेशला"
    for i, t in enumerate(tokens):
        if re.fullmatch(r"[ऀ-ॿ]+(ला|ना|कडे|ने|नी)", t) and len(t) > 4 and t not in ITEM_STOP:
            words = [re.sub(r"(ला|ना|कडे|ने|नी)$", "", t)]
            j = i - 1           # a firm's name runs over several words: "शर्मा स्टोअर्सने" -> Sharma Stores
            while j >= 0 and len(words) < 3 and re.fullmatch(r"[ऀ-ॿ]+", tokens[j]) and tokens[j].lower() not in ITEM_STOP \
                    and tokens[j].lower() not in ALIAS_INDEX and tokens[j].lower() not in UNITS:
                words.insert(0, tokens[j]); j -= 1
            return name_to_latin(" ".join(words))
    # English: "to X", "from X", "for X" (capitalised), or leading subject "X took/paid/ordered"
    for prep in ("to", "from", "for", "by", "at"):
        m = re.search(rf"\b{prep}\s+((?:[A-Z][\w.&'-]*)(?:\s+[A-Z][\w.&'-]*){{0,3}})", text)
        if m:
            span = m.group(1).split()
            while span and (span[-1].lower() in NAME_STOP or span[-1].lower() in UNITS or span[-1].lower() in ALIAS_INDEX):
                span.pop()
            # a run of two or more capitalised words is a firm's name even if one word is also a product
            # ("Karnataka Cement Agencies", "UltraTech Dealer"); a single word goes through the usual cleaning
            cand = " ".join(span) if len(span) >= 2 else _clean_name(m.group(1).split())
            if cand and cand.lower() in RAILS:
                continue
            if cand and cand.lower() not in CITIES:
                return cand
    m = re.match(r"\s*((?:[A-Z][\w.&'-]*)(?:\s+[A-Z][\w.&'-]*){0,3})(?:\s+(?:ji|bhai|sir|saab|sahab|anna|garu|didi|madam))?\s+(?:took|bought|ordered|paid|gave|has|owes|wants|returned|sent|purchased|picked)\b", text)
    if m:
        cand = _clean_name(m.group(1).split())
        if cand:
            return cand
    m = re.search(r"\b(?i:paid|pay|gave)\s+(?:to\s+)?((?:[A-Z][\w.&'-]*)(?:\s+[A-Z][\w.&'-]*){0,2})", text)
    if m:
        cand = _clean_name(m.group(1).split())
        if cand:
            return cand
    m = re.search(r"\b(?:does|did|is)\s+((?:[A-Z][\w.&'-]*)(?:\s+[A-Z][\w.&'-]*){0,2})\s+(?:owe|have|pay)", text)
    if m:
        return _clean_name(m.group(1).split())
    m = re.search(r"((?:[A-Z][\w.&'-]*)(?:\s+[A-Z][\w.&'-]*){0,2})'s\b", text)
    if m:
        return _clean_name(m.group(1).split())
    # A Latin-script name inside an Indian-language sentence: "Ramesh Builders 500 ರೂಪಾಯಿ ಕೊಟ್ಟರು"
    if any(ord(c) >= 0x0900 for c in text):
        m = re.match(r"\s*((?:[A-Z][\w.&'-]*)(?:\s+[A-Z][\w.&'-]*){0,3})\s+(?:(?:ने|यांनी|ನವರು|அவர்கள்)\s+)?\d", text)
        if m:
            cand = _clean_name(m.group(1).split())
            if cand:
                return cand
    # Other Indic scripts: a leading name-like word with a case suffix (ರಮೇಶ್‌ಗೆ, ரமேஷுக்கு, రమేష్‌కి)
    if tokens and any(ord(c) >= 0x0980 for c in tokens[0]) and not ALIAS_INDEX.get(tokens[0].lower()) \
            and tokens[0] not in TOTAL_WORDS and tokens[0] not in WHO_WORDS and tokens[0] not in QUESTION_WORDS \
            and tokens[0].lower() not in ITEM_STOP and not _expense_category(tokens[0].lower(), {tokens[0].lower()}):
        lat = strip_case_suffix(to_latin(tokens[0]), script_of_char(tokens[0][0]))
        if "\u0b80" <= tokens[0][0] <= "\u0bff" and lat.startswith("ch"):
            lat = "s" + lat[2:]          # Tamil ச starts most names with S: சுரேஷ் -> Suresh
        if len(lat) >= 3:
            return lat.capitalize()
    return None


def _query_metric(low: str, words: set[str]) -> str | None:
    for metric, vocab in METRICS:
        for v in vocab:
            if (" " in v and v in low) or v in words:
                return metric
            if not v.isascii() and " " not in v and len(v) >= 3 and any(w.startswith(v) for w in words):
                return metric          # Indic words carry case endings: ಕಡಿಮೆ → ಕಡಿಮೆಯಾಗಿದೆ, லாபம் → லாபத்தை
    return None


def _expense_category(low: str, words: set[str]) -> str | None:
    for cat, vocab in EXPENSE_CATEGORIES.items():
        for v in vocab:
            if (" " in v and v in low) or v in words:
                return cat
            if not v.isascii() and len(v) >= 3 and any(w.startswith(v) for w in words):
                return cat        # Indic words carry endings: மின்சாரக், ವಿದ್ಯುತ್ ಬಿಲ್ಲು
    return None


def _same_sound(a: str, b: str) -> bool:
    sa, sb = re.sub(r"[^a-z]", "", a.lower()), re.sub(r"[^a-z]", "", b.lower())
    return bool(sa) and bool(sb) and (sa[:3] == sb[:3] or sa[1:4] == sb[1:4])


def parse(text: str, preferred_language: str = "en", business_type: str | None = None,
          catalog: dict[str, str] | None = None) -> Understanding:
    """catalog: alias (lowercase) -> item name, from this business's own item list."""
    lang = detect_language(text, preferred_language)
    norm = normalize_numbers(canonicalize(text, catalog), hinglish=lang.get("romanized", False))
    sentences = [s.strip() for s in re.split(r"(?<=[.;।])\s+|\s+(?:then|phir|फिर)\s+", norm) if s.strip()]
    actions: list[ParsedAction] = []
    for s in sentences or [norm]:
        a = _parse_one(s, business_type, catalog or {})
        if a:
            actions.append(a)
    if not actions:
        actions = [ParsedAction(type="unknown", confidence=0.0)]
    # a name said in an Indian script keeps its own spelling for a new customer ("கணேஷ்", not a guessed "Kanesh")
    raw = text.split()
    for a in actions:
        if a.party and not a.party_native:
            for tok in raw[:4]:
                nat = native_name(tok)
                if nat and len(nat) >= 2 and _same_sound(name_to_latin(nat), a.party):
                    a.party_native = nat
                    break
    return Understanding(language=lang["language"], actions=actions, engine="rules", normalized=norm)


def _catalog_mention(text: str, catalog: dict[str, str]) -> str | None:
    """Longest catalogue alias that appears in the sentence ('ac service', 'wiring', 'ultratech')."""
    low = " " + re.sub(r"[^\w\u0900-\u0DFF ]+", " ", text.lower()) + " "
    for alias in sorted(catalog, key=len, reverse=True):
        if len(alias) >= 3 and f" {alias} " in low and alias not in ITEM_STOP:
            return catalog[alias]
    return None


def _parse_one(text: str, business_type: str | None = None, catalog: dict[str, str] | None = None) -> ParsedAction | None:
    a = _parse_core(text, business_type, catalog)
    if a is None or a.type in ("query", "unknown", "shipment", "production", "order"):
        return a
    tokens = _tokens(text)
    low = " " + text.lower() + " "
    words = {t.lower() for t in tokens}
    _items, amounts, _u = extract_items_and_amounts(tokens)
    disc = sum(v for v, tag in amounts if tag == "discount")
    if disc and a.type in ("sale", "purchase", "order"):
        a.discount = disc
    # when: "yesterday", "kal ... becha" (kal is tomorrow too, so only with a past verb), "parso", "day before yesterday"
    if any((w in low) if " " in w else (w in words) for w in DAY_BEFORE_WORDS):
        a.days_ago = 2
    elif words & YESTERDAY_WORDS or (words & {"kal", "कल"} and words & PAST_VERBS):
        a.days_ago = 1
    # goods coming back from a customer: a sale in reverse
    if words & RETURN_WORDS and a.items and a.type in ("sale", "stock_adjust") and not (words & PURCHASE_VERBS):
        a.type, a.direction = "sale", "in"
        if a.payment_mode is None and a.party:
            a.payment_mode = "credit"          # taken off the customer's khata
    # nothing sold is no sale: a zero quantity or amount is a value still to ask for
    for it in a.items:
        if it.qty is not None and it.qty <= 0:
            it.qty = None
        if it.amount is not None and it.amount <= 0:
            it.amount = None
    if a.amount is not None and a.amount <= 0:
        a.amount = None
    return a


def _parse_core(text: str, business_type: str | None = None, catalog: dict[str, str] | None = None) -> ParsedAction | None:
    catalog = catalog or {}
    tokens = _tokens(text)
    if not tokens:
        return None
    low = " " + text.lower() + " "
    words = {t.lower() for t in tokens}
    vehicle = extract_vehicle(text)
    items, amounts, _used = extract_items_and_amounts(tokens)
    amount = next((v for v, tag in amounts if tag == "total"), None)
    if amount is None:
        amount = next((v for v, tag in amounts if tag == "amount"), None)
    paid = next((v for v, tag in amounts if tag == "paid"), None)
    rate = next((v for v, tag in amounts if tag == "rate"), None)
    if rate is not None and len(items) == 1 and items[0].unit_price is None:
        items[0].unit_price = rate
    mode = detect_mode(low, words)
    is_question = "?" in text or bool(words & QUESTION_WORDS)

    # 1. shipment
    if vehicle and (words & SHIPMENT_WORDS or "complet" in low):
        status = "dispatched" if words & {"dispatched", "dispatch", "left", "nikla", "nikli"} else "delivered"
        return ParsedAction(type="shipment", vehicle=vehicle, location=extract_location(text, low.strip()),
                            status=status, party=None, confidence=0.9)

    # 2. questions
    if is_question and not (items and amount):
        metric = _query_metric(low, words)
        party = extract_party(text, tokens, "customer")
        subject = None
        dues = _has_any(words, low, {"baaki", "baki", "बाकी", "बकाया", "due", "dues", "owe", "owes", "udhaar", "udhar",
                                     "उधार", "balance", "pending", "khata", "lena", "थकबाकी",
                                     "ಬಾಕಿ", "நிலுவை", "பாக்கி", "బాకీ", "കുടിശ്ശിക", "ബാക്കി", "বাকি", "देणे"}) or \
            any(w.startswith(("ಬಾಕಿ", "நிலுவை", "பாக்கி", "బాకీ", "കുടിശ്ശിക", "ബാക്കി", "বাকি")) for w in words)
        if business_type in ("manufacturing", "textile") and (metric in (None, "orders_pending", "production_status")) \
                and (words & {"order", "batch", "going", "progress", "production", "kitna", "hua", "done"}):
            return ParsedAction(type="query", metric="production_status", confidence=0.85)
        if party and (party.lower() in {"who", "kaun", "kis"} or words & TOTAL_WORDS or words & WHO_WORDS):
            party = None                       # "total dues?", "who owes what?" ask about everyone
        if (metric in (None, "outstanding") or dues or "pending" in words) and words & {"order", "orders", "ऑर्डर", "आर्डर"} \
                and not party:
            metric = "orders_pending"          # "kitne order baaki hain?" asks about orders, not money
        if dues and not party and metric in (None, "party_balance"):
            metric = "outstanding"
        named = _catalog_mention(text, catalog) if catalog else None
        if named and not items and metric in (None, "stock_level", "low_stock") and not dues:
            return ParsedAction(type="query", metric="stock_level", subject=named, confidence=0.85)
        if party and dues:
            metric, subject = "party_balance", party
        elif metric in (None, "stock_level", "sales_today") and (items or any(w in ALIAS_INDEX for w in words)):
            item_word = items[0].name if items else next(ALIAS_INDEX[w] for w in words if w in ALIAS_INDEX)
            if metric != "sales_today":
                metric, subject = "stock_level", item_word
        if metric:
            return ParsedAction(type="query", metric=metric, subject=subject, confidence=0.85)

    # 3. production
    factory = business_type in ("manufacturing", "textile")
    if (words & PRODUCTION_VERBS or (factory and "done" in words)) and items and not mode:
        ref = None
        m = re.match(r"\s*([A-Za-z][\w-]*)\s+order\b(?!\s+(?:no|number|#))", text, re.I) or \
            re.search(r"\bfor\s+(?:the\s+)?([\w\s-]{2,40}?)\s+order\b", text, re.I) or \
            re.search(r"\b([\w-]+(?:\s[\w-]+)?)\s+order\s+(?:ke\s+liye|के\s+लिए)", text, re.I) or \
            re.search(r"\border\s+(?:no\.?|number|#)?\s*([\w-]+)", text, re.I) or \
            re.search(r"\b([A-Za-z][\w-]*\s+batch)\b", text, re.I)
        if m:
            ref = m.group(1).strip()
            ref = ref if ref.lower().endswith(("order", "batch")) else f"{ref} order"
        return ParsedAction(type="production", items=items[:1], reference=ref, confidence=0.88)

    # 4. order (wholesale)
    if words & ORDER_WORDS and items:
        party = extract_party(text, tokens, "customer")
        return ParsedAction(type="order", party=party, items=items, amount=amount, payment_mode=mode,
                            confidence=0.88 if party else 0.6)

    party = extract_party(text, tokens, "customer")
    category = _expense_category(low, words)
    if not items:
        named = _catalog_mention(text, catalog)
        if named and (amount is not None or words & SALE_VERBS or words & PURCHASE_VERBS):
            items = [ParsedItem(name=named, qty=None)]

    # 5. expense — unless what was named is something this business itself sells ("AC service", "wiring")
    paid_out = bool(re.search(r"\b(paid|pay|spent|spend)\b(?!\s+(?:by|via|through|in|using)\b)", text, re.I))
    if category and catalog and _catalog_mention(text, catalog) and not (words & EXPENSE_WORDS - {"bill"}) and not paid_out:
        category = None
        if not items:
            items = [ParsedItem(name=_catalog_mention(text, catalog), qty=None)]
    if category and party and not words & PAYMENT_WORDS and any(ord(c) >= 0x0980 for c in text) and (words & EXPENSE_VERBS_NATIVE or words & EXPENSE_WORDS):
        party = None
    if (words & EXPENSE_WORDS or words & EXPENSE_VERBS_NATIVE or (category and not party)) and amount is not None and not (items and (words & SALE_VERBS or words & SALE_VERBS_NATIVE or mode == "credit")) \
            and not (mode == "credit" and party and not category):
        if not (party and words & PAYMENT_WORDS and not category):
            return ParsedAction(type="expense", amount=amount, category=category or "other", payment_mode=mode or "cash",
                                party=None, confidence=0.85)

    # 5b. an expense named without its amount ("paid electricity bill"): keep it, the guardrail asks "how much?"
    if amount is None and category and not items and not (party and words & PAYMENT_WORDS and not words & EXPENSE_WORDS):
        return ParsedAction(type="expense", amount=None, category=category, payment_mode=mode or "cash", party=None, confidence=0.75)

    # 5c. goods arriving with no supplier and no price ("add stock of 50 kg rice", "50 கிலோ அரிசி ஸ்டாக்கில் சேர்"):
    #     a stock entry. With a supplier or a price it is a purchase (which also adds the stock).
    stock_in = is_stock_in(text)
    if items and stock_in and amount is None and not (party and (words & PURCHASE_VERBS or re.search(r"\bfrom\s+[A-Z]", text))) \
            and not words & STOCK_OUT_WORDS and not (words & SALE_VERBS - {"gaya", "gayi", "gaye", "diya", "diye", "de", "di"}):
        return ParsedAction(type="stock_adjust", items=items, direction="in", confidence=0.85)

    # 6. purchase
    purchase_signal = bool(words & PURCHASE_VERBS) or bool(re.search(r"\bfrom\s+[A-Z]", text)) or \
        bool(re.search(r"\b(se|से)\s+(liya|li|liye|kharida|kharide|लिया|ली|लिए|खरीदा|मंगाया)", low))
    if purchase_signal and items and (party or amount is not None) and not (words & {"sold", "becha", "beche", "बेचा"}):
        return ParsedAction(type="purchase", party=party, items=items, amount=amount, paid_amount=paid,
                            payment_mode=mode, confidence=0.85 if amount or party else 0.65)

    # 6b. credit given as an amount: "Ramesh took 500 on credit", "रमेश को 500 उधार दिया", "ரமேஷுக்கு 500 கடன் கொடுத்தேன்".
    #     The customer now owes it: a credit sale for that amount, never money coming in.
    if not items and amount is not None and mode == "credit" and party:
        incoming = bool(re.search(r"\b(ne|ने)\b", low)) or bool(words & CREDIT_REPAID) or bool(words & PAID_ME_NATIVE)
        if not incoming:
            return ParsedAction(type="sale", party=party, items=[], amount=amount, payment_mode="credit", confidence=0.85)

    # 7. payments (money without goods)
    if not items and amount is not None and (words & PAYMENT_WORDS or mode):
        incoming = bool(re.search(r"\b(ne|ने)\b", low)) or bool(words & {"received", "receive", "mila", "mile", "मिले", "मिला", "jama", "जमा", "credited", "returned", "lautaya"}) \
            or bool(re.match(r"\s*[A-Z][\w.&'-]*(?:\s+[A-Z][\w.&'-]*){0,3}\s+(paid|gave|sent|returned)\b", text))
        outgoing = bool(re.search(r"\b(?i:paid|pay|gave)\s+(?:to\s+)?[A-Z]", text)) or bool(re.search(r"\b(ko|को)\b", low)) \
            or bool(re.search(r"\b(?:paid|gave|sent|transferred|pay)\b.*\bto\s+\S", text, re.I))
        kind = "payment_in" if incoming or not outgoing else "payment_out"
        return ParsedAction(type=kind, party=party, amount=amount, payment_mode=mode or "cash",
                            confidence=0.88 if party else 0.55)

    # 8. stock adjustments
    if items and not party and amount is None and words & USED_WORDS and not words & SALE_VERBS - {"le", "li", "liya"}:
        return ParsedAction(type="stock_adjust", items=items, direction="out", reference="used", confidence=0.85)
    if items and not party and (words & STOCK_OUT_WORDS):
        return ParsedAction(type="stock_adjust", items=items, direction="out", confidence=0.85)
    if items and not party and amount is None and (words & STOCK_IN_WORDS) and not (words & SALE_VERBS - {"gaya", "gayi", "gaye"}):
        return ParsedAction(type="stock_adjust", items=items, direction="in", confidence=0.82)

    # goods named without a quantity, e.g. "sold rice to Anita" -> amount will be asked for
    if not items and (words & SALE_VERBS or words & PURCHASE_VERBS):
        for tok in tokens:
            canon = ALIAS_INDEX.get(tok.lower())
            if canon and tok.lower() not in ITEM_STOP:
                items = [ParsedItem(name=canon, qty=None)]
                break
        if items and words & PURCHASE_VERBS and not words & {"sold", "becha", "beche", "बेचा"}:
            return ParsedAction(type="purchase", party=party, items=items, amount=amount, payment_mode=mode, confidence=0.7)

    # 9. sale (default when goods are named)
    if items or (amount is not None and (words & SALE_VERBS)):
        conf = 0.9 if (items and (party or mode)) else 0.75
        sold = bool(words & SALE_VERBS or words & SALE_VERBS_NATIVE)
        if items and not party and not mode and amount is None and not sold:
            conf = 0.5          # goods and nothing else: ask before booking a sale
        if not items and amount is not None:
            conf = 0.65
        if mode is None and paid is not None and amount is not None and paid < amount:
            mode = "credit"
        return ParsedAction(type="sale", party=party, items=items, amount=amount, paid_amount=paid,
                            payment_mode=mode, confidence=conf)

    # 10. stand-alone metric words without a question mark ("today's sales", "aaj ka hisaab")
    metric = _query_metric(low, words)
    if metric and len(tokens) <= 6:
        return ParsedAction(type="query", metric=metric, subject=party if metric == "party_balance" else None, confidence=0.7)
    return None
