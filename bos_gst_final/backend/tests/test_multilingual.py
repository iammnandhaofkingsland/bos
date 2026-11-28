"""The same everyday sentences in all eight languages (and Hinglish) must mean the same thing.

Each row: language, sentence, expected action, expected goods, who (by sound), payment mode, question metric.
Covers the "and" endings (அரிசியும், ಅಕ್ಕಿಯೂ, బియ్యమూ, അരിയും, চালও), endings on units, money and modes,
native number words, "add to stock" in every language, and glued "50kg".
"""
import pytest

from app.agents.resolve import match_key, phonetic
from app.nlu.rules import parse
from tests.multilingual_matrix import M


@pytest.mark.parametrize("lang,text,typ,items,party,mode,metric", M, ids=[f"{r[0]}-{i}" for i, r in enumerate(M)])
def test_sentence(lang, text, typ, items, party, mode, metric):
    a = parse(text, lang, "kirana", {}).actions[0]
    assert a.type == typ, a
    if items:
        assert {i.name for i in a.items} == items, a.items
    if party:
        assert phonetic(match_key(a.party or "")).startswith(phonetic(match_key(party))[:4]), a.party
    if mode:
        assert a.payment_mode == mode, a.payment_mode
    if metric:
        assert a.metric == metric, a.metric


def test_goods_alone_is_not_booked_as_a_sale_without_asking():
    a = parse("50 kg rice", "en", "kirana", {}).actions[0]
    assert a.type == "sale" and a.confidence < 0.6       # the guardrail asks first


def test_stock_came_without_supplier_or_price_is_stock_not_a_purchase():
    a = parse("50 kilo chawal stock mein aaya", "hi", "kirana", {}).actions[0]
    assert a.type == "stock_adjust" and a.direction == "in"


def test_tamil_sandhi_consonant_never_becomes_part_of_an_item():
    a = parse("ரமேஷுக்குச் ச் 10 கிலோ அரிசியும் கடனாக கொடுத்தேன்", "ta", "kirana", {}).actions[0]
    assert {i.name for i in a.items} == {"Rice"}
