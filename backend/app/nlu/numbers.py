"""Spoken numbers -> digits, Indian style.

Handles: '42,000', '2k', '1.5 lakh', 'forty-two thousand', 'one lakh twenty thousand',
'do kilo', 'bees hazaar', 'dedh sau', 'saadhe teen', 'बीस हज़ार', native digits (೨೦, ௨௦, २०...).

Romanised Hindi number words are converted only when the next word is a unit, a multiplier,
a currency word or another number word, because 'do' (two / give) and 'saath' (sixty / with)
are ordinary words too.
"""
from __future__ import annotations

import re

from app.i18n.languages import ascii_digits
from app.i18n.lexicon import UNITS

EN_SMALL = {
    "zero": 0, "one": 1, "a": 1, "an": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7,
    "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14,
    "fifteen": 15, "sixteen": 16, "seventeen": 17, "eighteen": 18, "nineteen": 19, "twenty": 20,
    "thirty": 30, "forty": 40, "fourty": 40, "fifty": 50, "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90,
}
EN_MULT = {"hundred": 100, "thousand": 1000, "k": 1000, "lakh": 100000, "lakhs": 100000, "lac": 100000,
           "lacs": 100000, "million": 1000000, "crore": 10000000, "crores": 10000000}

HI_SMALL = {
    "ek": 1, "do": 2, "teen": 3, "char": 4, "chaar": 4, "paanch": 5, "panch": 5, "chhe": 6, "chhah": 6, "che": 6,
    "saat": 7, "aath": 8, "nau": 9, "das": 10, "gyarah": 11, "barah": 12, "baarah": 12, "terah": 13,
    "chaudah": 14, "pandrah": 15, "solah": 16, "satrah": 17, "atharah": 18, "unnis": 19, "bees": 20, "bis": 20,
    "pachchis": 25, "pachis": 25, "pachees": 25, "tees": 30, "tis": 30, "chalis": 40, "chaalis": 40,
    "pachas": 50, "pachaas": 50, "saath": 60, "sattar": 70, "pachattar": 75, "assi": 80, "nabbe": 90, # Devanagari
    "एक": 1, "दो": 2, "तीन": 3, "चार": 4, "पांच": 5, "पाँच": 5, "छह": 6, "छः": 6, "सात": 7, "आठ": 8, "नौ": 9,
    "दस": 10, "ग्यारह": 11, "बारह": 12, "पंद्रह": 15, "बीस": 20, "पच्चीस": 25, "तीस": 30, "चालीस": 40,
    "पचास": 50, "साठ": 60, "सत्तर": 70, "अस्सी": 80, "नब्बे": 90,
}
# Number words in the other six languages (speech recognisers usually write digits, but not always)
NATIVE_SMALL = {
    # Tamil
    "ஒன்று": 1, "ஒரு": 1, "இரண்டு": 2, "ரெண்டு": 2, "மூன்று": 3, "மூணு": 3, "நான்கு": 4, "நாலு": 4, "ஐந்து": 5,
    "அஞ்சு": 5, "ஆறு": 6, "ஏழு": 7, "எட்டு": 8, "ஒன்பது": 9, "பத்து": 10, "பதினைந்து": 15, "இருபது": 20,
    "இருபத்தஞ்சு": 25, "முப்பது": 30, "நாற்பது": 40, "ஐம்பது": 50, "அம்பது": 50, "அறுபது": 60, "எழுபது": 70,
    "எண்பது": 80, "தொண்ணூறு": 90, "இருநூறு": 200, "முந்நூறு": 300, "நானூறு": 400, "ஐநூறு": 500,
    "அறுநூறு": 600, "எழுநூறு": 700, "எண்ணூறு": 800, "தொள்ளாயிரம்": 900,
    # Kannada
    "ಒಂದು": 1, "ಎರಡು": 2, "ಮೂರು": 3, "ನಾಲ್ಕು": 4, "ಐದು": 5, "ಆರು": 6, "ಏಳು": 7, "ಎಂಟು": 8, "ಒಂಬತ್ತು": 9,
    "ಹತ್ತು": 10, "ಹದಿನೈದು": 15, "ಇಪ್ಪತ್ತು": 20, "ಇಪ್ಪತ್ತೈದು": 25, "ಮೂವತ್ತು": 30, "ನಲವತ್ತು": 40,
    "ಐವತ್ತು": 50, "ಅರವತ್ತು": 60, "ಎಪ್ಪತ್ತು": 70, "ಎಂಬತ್ತು": 80, "ತೊಂಬತ್ತು": 90, "ಇನ್ನೂರು": 200, "ಮುನ್ನೂರು": 300,
    "ನಾನೂರು": 400, "ಐನೂರು": 500,
    # Telugu
    "ఒకటి": 1, "ఒక": 1, "రెండు": 2, "మూడు": 3, "నాలుగు": 4, "ఐదు": 5, "ఆరు": 6, "ఏడు": 7, "ఎనిమిది": 8,
    "తొమ్మిది": 9, "పది": 10, "పదిహేను": 15, "ఇరవై": 20, "ఇరవై అయిదు": 25, "ముప్పై": 30, "నలభై": 40, "యాభై": 50,
    "అరవై": 60, "డెబ్బై": 70, "ఎనభై": 80, "తొంభై": 90, "రెండొందలు": 200, "ఐదొందలు": 500,
    # Malayalam
    "ഒന്ന്": 1, "ഒരു": 1, "രണ്ട്": 2, "മൂന്ന്": 3, "നാല്": 4, "അഞ്ച്": 5, "ആറ്": 6, "ഏഴ്": 7, "എട്ട്": 8,
    "ഒമ്പത്": 9, "പത്ത്": 10, "പതിനഞ്ച്": 15, "ഇരുപത്": 20, "ഇരുപത്തഞ്ച്": 25, "മുപ്പത്": 30, "നാല്പത്": 40,
    "അമ്പത്": 50, "അറുപത്": 60, "എഴുപത്": 70, "എൺപത്": 80, "തൊണ്ണൂറ്": 90, "ഇരുനൂറ്": 200, "അഞ്ഞൂറ്": 500,
    # Marathi (Devanagari words that differ from Hindi)
    "दोन": 2, "पाच": 5, "सहा": 6, "नऊ": 9, "दहा": 10, "पंधरा": 15, "वीस": 20, "पंचवीस": 25, "चाळीस": 40,
    "पन्नास": 50, "ऐंशी": 80, "नव्वद": 90,
    # Bengali
    "এক": 1, "দুই": 2, "দু": 2, "তিন": 3, "চার": 4, "পাঁচ": 5, "ছয়": 6, "সাত": 7, "আট": 8, "নয়": 9, "দশ": 10,
    "পনেরো": 15, "বিশ": 20, "কুড়ি": 20, "পঁচিশ": 25, "ত্রিশ": 30, "তিরিশ": 30, "চল্লিশ": 40, "পঞ্চাশ": 50,
    "ষাট": 60, "সত্তর": 70, "আশি": 80, "নব্বই": 90,
}
NATIVE_MULT = {
    "நூறு": 100, "நூற்று": 100, "ஆயிரம்": 1000, "ஆயிரத்து": 1000, "லட்சம்": 100000, "இலட்சம்": 100000,
    "ನೂರು": 100, "ನೂರ": 100, "ಸಾವಿರ": 1000, "ಸಾವಿರದ": 1000, "ಲಕ್ಷ": 100000,
    "వంద": 100, "వందల": 100, "నూరు": 100, "వెయ్యి": 1000, "వేల": 1000, "వేలు": 1000, "లక్ష": 100000, "లక్షల": 100000,
    "നൂറ്": 100, "നൂറു": 100, "ആയിരം": 1000, "ആയിരത്തി": 1000, "ലക്ഷം": 100000,
    "शंभर": 100, "हजार": 1000,
    "শ": 100, "শো": 100, "একশ": 100, "একশো": 100, "হাজার": 1000, "লাখ": 100000, "লক্ষ": 100000,
}
HI_FRACTION = {"dedh": 1.5, "dhai": 2.5, "dhaai": 2.5, "डेढ़": 1.5, "ढाई": 2.5, "sawa": 1.25, "सवा": 1.25}
HI_MULT = {"sau": 100, "so": 100, "hazaar": 1000, "hazar": 1000, "hajar": 1000, "hajaar": 1000,
           "lakh": 100000, "crore": 10000000, "karod": 10000000,
           "सौ": 100, "हज़ार": 1000, "हजार": 1000, "लाख": 100000, "करोड़": 10000000}
CURRENCY_WORDS = {"rs", "rs.", "rupees", "rupee", "rupaye", "rupay", "rupiya", "rupiye", "₹", "inr",
                  "रुपये", "रुपए", "रु", "ರೂಪಾಯಿ", "ரூபாய்", "రూపాయలు", "രൂപ", "টাকা"}

HI_SMALL.update({k: v for k, v in NATIVE_SMALL.items() if " " not in k})
HI_MULT.update(NATIVE_MULT)
ALL_WORDS = set(EN_SMALL) | set(EN_MULT) | set(HI_SMALL) | set(HI_MULT) | set(HI_FRACTION) | {"saadhe", "sadhe", "साढ़े"}
_TOKEN = re.compile(r"[\wऀ-෿₹.,'-]+|\S", re.UNICODE)


def _fmt(n: float) -> str:
    return str(int(n)) if float(n).is_integer() else f"{n:g}"


def _is_numberish(tok: str) -> bool:
    return bool(re.fullmatch(r"\d+(?:\.\d+)?", tok))


def _parse_run(words: list[str]) -> float | None:
    """Parse a run of number words/digits into a value, Indian-scale aware."""
    total = 0.0
    current = 0.0
    seen = False
    half = False
    for w in words:
        if w in ("saadhe", "sadhe", "साढ़े"):
            half = True
            continue
        if _is_numberish(w):
            current += float(w); seen = True
        elif w in EN_SMALL:
            if w in ("a", "an"):
                current += 1 if current == 0 else 0
            else:
                current += EN_SMALL[w]
            seen = True
        elif w in HI_SMALL:
            current += HI_SMALL[w]; seen = True
        elif w in HI_FRACTION:
            current += HI_FRACTION[w]; seen = True
        elif w in EN_MULT or w in HI_MULT:
            m = EN_MULT.get(w) or HI_MULT.get(w)
            if half:
                current += 0.5; half = False
            if current == 0:
                current = 1
            if m == 100:
                current *= 100
            else:
                total += current * m
                current = 0
            seen = True
        elif w in ("and", "aur"):
            continue
        else:
            return None
    if half:
        current += 0.5
    return total + current if seen else None


def normalize_numbers(text: str, hinglish: bool = False) -> str:
    """Rewrite every spoken number as digits. Returns new text (original casing kept elsewhere)."""
    text = ascii_digits(text)
    # "rs.90", "Rs90", "₹ 90", "90/-": a currency mark glued to the figure
    text = re.sub(r"\b(rs\.?|inr)\s*(?=\d)", "rs ", text, flags=re.I)
    text = re.sub(r"(\d)\s*/-", r"\1 rupees", text)
    # fractions said as words before a unit: "half kg", "aadha kilo", "paav kilo", "quarter litre", "pauna kilo"
    text = re.sub(r"\b(?:half|aadha|aadhi|aadhe|adha|adhi|आधा|आधी|आधे)(?:\s+(?:a|an|ek))?\s+(?=(?:kgs?|kilos?|kilo|ltrs?|litres?|liters?|litre|liter|l|dozen|kg|किलो|लीटर|दर्जन)\b)",
                  "0.5 ", text, flags=re.I)
    text = re.sub(r"\b(?:paav|pav|paao|quarter|पाव)(?:\s+(?:a|an))?\s+(?=(?:kgs?|kilos?|kilo|ltrs?|litres?|liters?|litre|liter|l|kg|किलो|लीटर)\b)",
                  "0.25 ", text, flags=re.I)
    text = re.sub(r"\b(?:pauna|paune|पौना)\s+(?=(?:kgs?|kilos?|kilo|ltrs?|litres?|liters?|kg|किलो|लीटर)\b)", "0.75 ", text, flags=re.I)
    # "one and a half kg", "2 and a half kg"
    text = re.sub(r"\b(\d+|one|two|three|four|five|six|seven|eight|nine|ten)\s+and\s+a\s+half\b",
                  lambda m: _fmt((float(m.group(1)) if m.group(1).isdigit() else EN_SMALL[m.group(1).lower()]) + 0.5), text, flags=re.I)
    # 42,000 / 1,25,000 -> 42000 / 125000
    text = re.sub(r"(?<=\d),(?=\d{2,3}\b)", "", text)
    text = re.sub(r"(?<=\d),(?=\d{2,3}\b)", "", text)
    # 2k / 2.5k / 1.5l(akh) / 3cr
    text = re.sub(r"\b(\d+(?:\.\d+)?)\s?k\b", lambda m: _fmt(float(m.group(1)) * 1000), text, flags=re.I)
    # compact lakh forms without a space: 1.5L, 2lakh
    text = re.sub(r"\b(\d+(?:\.\d+)?)(?:lakhs?|lacs?|L)\b", lambda m: _fmt(float(m.group(1)) * 100000), text)
    text = re.sub(r"\b(\d+(?:\.\d+)?)(?:crores?|cr)\b", lambda m: _fmt(float(m.group(1)) * 10000000), text, flags=re.I)
    # "50kg", "2.5ltr", "10pcs": a number glued to its unit
    text = re.sub(r"\b(\d+(?:\.\d+)?)(kgs?|kilos?|gms?|g|ltrs?|litres?|liters?|l|ml|pcs|pc|nos|bags?|boxes|box|"
                  r"packets?|pkts?|dozens?|mtrs?|m|tons?|tonnes?|bottles?|cartons?|crates?|strips?)\b",
                  r"\1 \2", text, flags=re.I)
    # Bengali counters glued to the number: "5টা", "10টি", "2খানা"
    text = re.sub(r"(\d+(?:\.\d+)?)(?:টা|টি|টো|খানা)", r"\1", text)
    # "forty-two" -> "forty two"
    text = re.sub(r"\b([a-z]+)-([a-z]+)\b", lambda m: f"{m.group(1)} {m.group(2)}" if m.group(1).lower() in EN_SMALL else m.group(0), text, flags=re.I)

    tokens = text.split()
    out: list[str] = []
    i = 0
    while i < len(tokens):
        raw = tokens[i]
        tok = raw.lower().strip(".,!?;:")
        trail = raw[len(raw.rstrip(".,!?;:")):] if raw.rstrip(".,!?;:") != raw else ""
        if tok in ALL_WORDS or _is_numberish(tok):
            j = i
            run: list[str] = []
            while j < len(tokens):
                t = tokens[j].lower().strip(".,!?;:")
                small = t in EN_SMALL or t in HI_SMALL or t in HI_FRACTION
                if run and small and _is_numberish(run[-1]):
                    break   # '500 do' = 'give 500', not 502
                if run and _is_numberish(t) and _is_numberish(run[-1]):
                    break   # two separate figures, e.g. '10 20'
                if t in ALL_WORDS or _is_numberish(t) or (t in ("and", "aur") and run and j + 1 < len(tokens)
                                                          and tokens[j + 1].lower().strip(".,!?;:") in ALL_WORDS):
                    run.append(t); j += 1
                    if tokens[j - 1] != tokens[j - 1].rstrip(".,!?;:"):
                        break
                else:
                    break
            # strip trailing connectors
            while run and run[-1] in ("and", "aur"):
                run.pop(); j -= 1
            nxt = tokens[j].lower().strip(".,!?;:") if j < len(tokens) else ""
            only_hindi = all((w in HI_SMALL or w in HI_FRACTION) for w in run)
            only_article = run in (["a"], ["an"])
            guard_ok = True
            if only_article:
                guard_ok = nxt in EN_MULT or nxt in UNITS
            elif only_hindi and not any(_is_numberish(w) for w in run):
                guard_ok = nxt in UNITS or nxt in CURRENCY_WORDS or nxt in HI_MULT or nxt in EN_MULT
            value = _parse_run(run) if run else None
            if value is not None and guard_ok and run:
                last_raw = tokens[j - 1]
                last_trail = last_raw[len(last_raw.rstrip(".,!?;:")):]
                out.append(_fmt(value) + last_trail)
                i = j
                continue
        out.append(raw if not trail else raw)
        i += 1
    return " ".join(out)
