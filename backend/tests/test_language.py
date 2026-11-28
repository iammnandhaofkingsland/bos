"""Numbers, scripts, transliteration and reply templates across all eight languages."""
import string

import pytest

from app.i18n.languages import detect_language
from app.i18n.replies import R, fmt_inr
from app.nlu.numbers import normalize_numbers
from app.nlu.translit import strip_case_suffix, to_latin


@pytest.mark.parametrize("raw,expected", [
    ("forty-two thousand rupees", "42000 rupees"), ("one lakh twenty thousand five hundred", "120500"),
    ("1 lakh twenty thousand", "120000"), ("1.5 lakh", "150000"), ("2.5k", "2500"), ("₹1,25,000", "₹125000"),
    ("do kilo cheeni", "2 kilo cheeni"), ("bees hazaar", "20000"), ("dedh sau", "150"), ("saadhe teen kilo", "3.5 kilo"),
    ("रमेश को बीस हज़ार", "रमेश को 20000"), ("೨೦ ಚೀಲ", "20 ಚೀಲ"), ("Ramesh ko 500 do", "Ramesh ko 500 do"),
    ("Do you have rice?", "Do you have rice?"), ("Ramesh took a bag of rice", "Ramesh took 1 bag of rice"), ("5 l oil", "5 l oil"),
])
def test_numbers(raw, expected):
    assert normalize_numbers(raw) == expected


@pytest.mark.parametrize("word", ["रमेश", "ரமேஷ்", "ರಮೇಶ್", "రమేష్", "രമേശ്", "রমেশ"])
def test_six_scripts_transliterate_to_ramesh(word):
    assert to_latin(word) == "ramesh"


@pytest.mark.parametrize("word,script", [("rameshukku", "Taml"), ("rameshge", "Knda"), ("rameshinu", "Mlym"), ("rameshake", "Beng")])
def test_case_suffixes(word, script):
    assert strip_case_suffix(word, script) == "ramesh"


@pytest.mark.parametrize("text,lang", [("Ramesh ko 20 cement bags becha", "hi"), ("रमेश को 20 बोरी", "hi"), ("ರಮೇಶ್ 20 ಚೀಲ", "kn"),
                                       ("ரமேஷ் 10 கிலோ", "ta"), ("రమేష్ 10 కిలో", "te"), ("രമേശ് 2 ലിറ്റർ", "ml"),
                                       ("रमेशला दहा किलो साखर उधारी दिली आहे", "mr"), ("রমেশ 5 কেজি", "bn"), ("Sold 100 bags", "en")])
def test_language_detection(text, lang):
    assert detect_language(text)["language"] == lang


def test_every_language_has_every_reply_with_valid_placeholders():
    keys = set(R["en"])
    for lang, table in R.items():
        assert set(table) == keys, lang
        for k, v in table.items():
            en = {f for _, f, _, _ in string.Formatter().parse(R["en"][k]) if f}
            mine = {f for _, f, _, _ in string.Formatter().parse(v) if f}
            assert mine <= en, (lang, k, mine - en)


def test_indian_grouping():
    assert fmt_inr(42000) == "42,000" and fmt_inr(1234567.5) == "12,34,568" and fmt_inr(12.5) == "12.50" and fmt_inr(125000) == "1,25,000"
