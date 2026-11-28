"""Sale amounts: several goods with their own prices, per-unit prices, discounts, units, returns, back-dated entries.
Each case checks the parsed sentence and, end to end, that today's sales on Home move by exactly the right amount."""
import uuid
from datetime import timedelta

import pytest
from sqlalchemy import select

from app.db import SessionLocal
from app.i18n.languages import detect_language
from app.models import Item, Party, Transaction
from app.nlu.numbers import normalize_numbers
from app.nlu.rules import parse
from app.services.timeutil import ist_date, today_ist
from tests.conftest import business, login, say


def _one(text, lang="en"):
    return parse(text, lang).actions[0]


@pytest.mark.parametrize("text,amount,lines", [
    ("sold 4 biscuits 10 rupees each and 2 tea 50", None, [("Biscuits", 4.0, 10.0, None), ("Tea Powder", 2.0, None, 50.0)]),
    ("sold 2 kg sugar 100 and 1 kg dal 120", None, [("Sugar", 2.0, None, 100.0), ("Toor Dal", 1.0, None, 120.0)]),
    ("sold 2 kg rice 100 and 3 eggs", None, [("Rice", 2.0, None, 100.0), ("Eggs", 3.0, None, None)]),
    ("sold 2 kg rice and 3 eggs at 7 each", None, [("Rice", 2.0, None, None), ("Eggs", 3.0, 7.0, None)]),
    ("sold 2 kg sugar and 1 kg dal for 220", 220.0, [("Sugar", 2.0, None, None), ("Toor Dal", 1.0, None, None)]),
    ("sold 2 kg sugar for 100 and 1 kg dal for 120, total 220", 220.0, [("Sugar", 2.0, None, 100.0), ("Toor Dal", 1.0, None, 120.0)]),
    ("3 sabun 120 rupaye aur 2 kilo chawal 100 rupaye becha", None, [("Soap", 3.0, None, 120.0), ("Rice", 2.0, None, 100.0)]),
])
def test_each_good_keeps_its_own_price(text, amount, lines):
    a = _one(text)
    assert a.type == "sale" and a.amount == amount
    assert [(i.name, i.qty, i.unit_price, i.amount) for i in a.items] == lines


def test_spoken_quantities_and_rupee_marks():
    assert normalize_numbers("sold half kg dal for 60") == "sold 0.5 kg dal for 60"
    assert normalize_numbers("aadha kilo dal", hinglish=True) == "0.5 kilo dal"
    assert normalize_numbers("paav kilo chai") == "0.25 kilo chai"
    assert normalize_numbers("one and a half kg sugar") == "1.5 kg sugar"
    assert normalize_numbers("sold sugar 2 kg rs.90") == "sold sugar 2 kg rs 90"
    assert _one("sold sugar 2 kg rs.90").amount == 90.0 and _one("sold sugar 2 kg rs.90").items[0].name == "Sugar"
    assert _one("sold -2 kg sugar for 100").items[0].qty == 2.0
    assert _one("sold 0 kg sugar").items[0].qty is None
    assert _one("sold 2 kg sugar for 0").amount is None


def test_discounts_dates_returns_and_direction():
    for text in ("discount 10 on 2 kg sugar 100", "sold 2 kg sugar 100 minus 10 discount", "sold 2 kg sugar for 100, 10 rupees off",
                 "2 kilo cheeni 100 mein becha, 10 rupaye kam kiye"):
        a = _one(text)
        assert (a.amount, a.discount) == (100.0, 10.0), text
    assert _one("yesterday sold 2 kg sugar for 100").days_ago == 1
    assert _one("kal 300 ka saaman becha").days_ago == 1
    assert _one("parso 2 kilo cheeni 90 mein becha").days_ago == 2
    assert _one("நேற்று 2 கிலோ சர்க்கரை 100 ரூபாய்க்கு விற்றேன்", "ta").days_ago == 1
    assert _one("kal 300 dena hai Ramesh ko").days_ago is None            # tomorrow, not yesterday
    r = _one("Ramesh returned 2 kg sugar")
    assert (r.type, r.direction, r.payment_mode) == ("sale", "in", "credit")
    assert _one("Ramesh returned 2000").type == "payment_in"                # money back, not goods
    assert _one("gave 300 to Sharma Traders").type == "payment_out"
    assert _one("Ramesh paid 1000").type == "payment_in"


def test_english_with_an_indian_food_word_stays_english():
    assert detect_language("sold 250 g dal", "en")["language"] == "en"
    assert detect_language("dal 2 kilo becha", "en")["language"] == "hi"


async def _today(client, h):
    return (await client.get("/v1/dashboard", headers=h)).json()["summary"]


async def test_home_moves_by_exactly_the_sale(client):
    tok = (await login(client, "9300000101"))["access_token"]
    h = await business(client, tok, "kirana")
    s0 = await _today(client, h)
    r = await say(client, h, "sold 4 biscuits 10 rupees each and 2 tea 50")
    assert r["status"] == "executed" and r["actions"][0]["total"] == 90.0
    s1 = await _today(client, h)
    assert round(s1["sales_today"] - s0["sales_today"], 2) == 90.0 and s1["bills_today"] == s0["bills_today"] + 1
    r = await say(client, h, "sold 2 kg sugar 100 and 1 kg dal 120, 20 discount")
    assert r["actions"][0]["total"] == 200.0 and "20" in r["reply"]["text"]
    s2 = await _today(client, h)
    assert round(s2["sales_today"] - s1["sales_today"], 2) == 200.0
    # a sentence with figures in it is never taken as "undo"
    r = await say(client, h, "2 किलो चीनी वापस", language="hi")
    assert r["status"] != "undone"


async def test_return_reverses_sale_stock_and_khata(client):
    tok = (await login(client, "9300000102"))["access_token"]
    h = await business(client, tok, "kirana")
    bid = uuid.UUID(h["X-Business-Id"])
    await say(client, h, "sold 2 kg sugar to Ramesh for 100 on credit")
    async with SessionLocal() as s:
        sugar = (await s.execute(select(Item).where(Item.business_id == bid, Item.name == "Sugar"))).scalar_one()
        ram = (await s.execute(select(Party).where(Party.business_id == bid, Party.name.like("Ramesh%")))).scalars().first()
        stock0, bal0 = sugar.stock_qty, ram.balance
    s0 = await _today(client, h)
    r = await say(client, h, "Ramesh returned 1 kg sugar 50")
    assert r["status"] == "executed", r["reply"]
    assert "khata" in r["reply"]["text"]
    s1 = await _today(client, h)
    assert round(s0["sales_today"] - s1["sales_today"], 2) == 50.0 and s1["bills_today"] == s0["bills_today"]
    async with SessionLocal() as s:
        sugar = await s.get(Item, sugar.id)
        ram = await s.get(Party, ram.id)
        assert sugar.stock_qty == stock0 + 1 and ram.balance == bal0 - 50
    # undo puts it all back
    r = await say(client, h, "undo")
    assert r["status"] == "undone"
    assert (await _today(client, h))["sales_today"] == s0["sales_today"]


async def test_yesterday_lands_in_yesterdays_books(client):
    tok = (await login(client, "9300000103"))["access_token"]
    h = await business(client, tok, "kirana")
    s0 = await _today(client, h)
    r = await say(client, h, "yesterday sold 2 kg sugar for 100")
    assert r["status"] == "executed" and "yesterday" in r["reply"]["text"]
    async with SessionLocal() as s:
        t = (await s.execute(select(Transaction).where(Transaction.command_id == uuid.UUID(r["command_id"])))).scalars().all()
        assert [ist_date(x.created_at) for x in t] == [today_ist() - timedelta(days=1)]
    s1 = await _today(client, h)
    assert s1["sales_today"] == s0["sales_today"] and round(s1["sales_yesterday"] - s0["sales_yesterday"], 2) == 100.0


async def test_app_files_and_live_figures_are_never_stale(client):
    r = await client.get("/app/app.js")
    assert r.status_code == 200 and r.headers["cache-control"] == "no-cache"
    tok = (await login(client, "9300000104"))["access_token"]
    h = await business(client, tok, "kirana", sample=False)
    assert (await client.get("/v1/dashboard", headers=h)).headers["cache-control"] == "no-store"
