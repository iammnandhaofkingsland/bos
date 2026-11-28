"""Every 'Try saying…' chip, in every language, must mean what it shows.

The first sentence of each industry is its main action, the second a payment, stock use or expense,
the last two are questions."""
import pytest

from app.nlu.rules import parse
from app.services.catalog import BUSINESS_TYPES
from app.services.examples import EXAMPLES

EXPECT = {
    "kirana": [("sale", None), ("payment_in", None), ("query", "low_stock"), ("query", "sales_today")],
    "construction": [("sale", None), ("payment_in", None), ("query", "stock_level"), ("query", "outstanding")],
    "wholesale": [("order", None), ("payment_in", None), ("query", "orders_pending"), ("query", "low_stock")],
    "manufacturing": [("production", None), ("stock_adjust", None), ("query", "production_status"), ("query", "profit_today")],
    "textile": [("production", None), ("sale", None), ("query", "production_status"), ("query", "outstanding")],
    "logistics": [("shipment", None), ("expense", None), ("query", "fleet_status"), ("query", "outstanding")],
    "medical": [("sale", None), ("payment_in", None), ("query", "expiring"), ("query", "low_stock")],
    "retail": [("sale", None), ("sale", None), ("query", "sales_today"), ("query", "low_stock")],
    "services": [("sale", None), ("sale", None), ("query", "outstanding"), ("query", "sales_today")],
}


def catalog(bt):
    c = {}
    for it in BUSINESS_TYPES[bt]["items"]:
        c[it[0].lower()] = it[0]
        for a in it[7]:
            c.setdefault(a.lower(), it[0])
    return c


CASES = [(bt, lang, i, s) for bt, by in EXAMPLES.items() for lang, ss in by.items() for i, s in enumerate(ss)]


@pytest.mark.parametrize("bt,lang,i,text", CASES, ids=[f"{c[0]}-{c[1]}-{c[2]}" for c in CASES])
def test_example(bt, lang, i, text):
    a = parse(text, lang, bt, catalog(bt)).actions[0]
    typ, metric = EXPECT[bt][i]
    assert a.type == typ, (a.type, a.metric, [x.name for x in a.items], a.party)
    if metric:
        assert a.metric == metric, a.metric
    if typ in ("sale", "order", "production", "stock_adjust"):
        assert a.items, a
        if bt != "services":                     # a job is one job unless a count is said
            assert a.items[0].qty, a.items


def test_every_industry_has_every_language():
    for bt in BUSINESS_TYPES:
        assert set(EXAMPLES[bt]) == {"kn", "ta", "te", "ml", "mr", "bn"}, bt
