"""GST: GSTIN checks, tax arithmetic, the monthly returns built from BOS sales, approval with OTP, filing."""
import uuid
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy import select

from app.db import SessionLocal
from app.gst import rules
from app.gst.build import split
from app.gst.gstin import validate
from app.models import Transaction
from tests.conftest import business, login, say

ME = "29AAAAA0000A1ZY"        # Karnataka
TN_BUYER = "33AAAAA0000A1Z9"  # Tamil Nadu: inter-state, IGST
MH_SUPPLIER = "27AABCS1429B1ZU"


def test_gstin_checksum():
    assert validate("27AAPFU0939F1ZV")[0] and validate("09AAACT2727Q1ZU")[0] and validate(ME)[0]
    assert not validate("09AAACT2727Q1ZA")[0]          # one wrong character
    assert not validate("29AAAAA0000A1Z")[0]           # too short
    assert not validate("99AAAAA0000A1ZY")[0]          # no such state


def test_tax_split_and_rounding():
    assert split(Decimal("600"), Decimal("5"), True, False) == (Decimal("571.43"), Decimal("0"), Decimal("14.29"), Decimal("14.28"))
    assert split(Decimal("1180"), Decimal("18"), True, True) == (Decimal("1000.00"), Decimal("180.00"), Decimal("0"), Decimal("0"))
    assert split(Decimal("1000"), Decimal("18"), False, False) == (Decimal("1000.00"), Decimal("0"), Decimal("90.00"), Decimal("90.00"))
    assert split(Decimal("50"), Decimal("0"), True, False)[0] == Decimal("50.00")


def test_periods_and_due_dates():
    assert rules.due_date("GSTR1", "2026-10", "29") == date(2026, 11, 11)
    assert rules.due_date("GSTR3B", "2026-10", "29") == date(2026, 11, 20)
    assert rules.due_date("GSTR3B", "2026-Q3", "29") == date(2026, 10, 22)       # Karnataka: 22nd
    assert rules.due_date("GSTR3B", "2026-Q3", "09") == date(2026, 10, 24)       # Uttar Pradesh: 24th
    assert rules.due_date("CMP08", "2026-Q3", "29") == date(2026, 10, 18)
    assert rules.due_periods(date(2026, 11, 1), "monthly", "regular") == [("GSTR1", "2026-10"), ("GSTR3B", "2026-10")]
    assert rules.due_periods(date(2026, 11, 1), "quarterly", "regular") == [("IFF", "2026-10")]
    assert rules.fp("2026-Q3") == "092026"
    assert Decimal("12") not in rules.allowed_rates(date(2025, 10, 1)) and Decimal("12") in rules.allowed_rates(date(2025, 9, 1))


async def _move_to(bid: str, day: date):
    """Put every sale and purchase of the business on a day in a period that has ended."""
    async with SessionLocal() as s:
        rows = (await s.execute(select(Transaction).where(Transaction.business_id == uuid.UUID(bid)))).scalars().all()
        for i, t in enumerate(rows):
            t.created_at = datetime(day.year, day.month, day.day, 6, 0, tzinfo=timezone.utc) + timedelta(minutes=i)
        await s.commit()


async def _shop(client, phone):
    tok = await login(client, phone)
    h = await business(client, tok["access_token"], "kirana", sample=False)
    rice = (await client.post("/v1/inventory/items", json={"name": "Rice", "unit": "kg", "sale_price": 60, "stock": 500}, headers=h)).json()["id"]
    cola = (await client.post("/v1/inventory/items", json={"name": "Cola", "unit": "bottle", "sale_price": 40, "stock": 100}, headers=h)).json()["id"]
    return h, rice, cola


async def test_profile_needs_a_real_gstin(client):
    tok = await login(client, "9811200001")
    h = await business(client, tok["access_token"], "kirana", sample=False)
    r = (await client.get("/v1/gst", headers=h)).json()
    assert r["setup"] is True and r["profile"]["practice"] is True
    bad = await client.put("/v1/gst/profile", json={"gstin": "29AAAAA0000A1Z5"}, headers=h)
    assert bad.status_code == 422 and "last character" in bad.json()["detail"]
    ok = (await client.put("/v1/gst/profile", json={"gstin": ME.lower()}, headers=h)).json()["profile"]
    assert ok["gstin"] == ME and ok["state"] == "29" and ok["state_name"] == "Karnataka" and ok["registered"]
    assert (await client.put("/v1/gst/profile", json={"default_rate": 12}, headers=h)).status_code == 422   # 12% no longer exists


async def test_month_return_from_spoken_and_upi_sales_then_approve_and_file(client):
    h, rice, cola = await _shop(client, "9811200002")
    await client.put("/v1/gst/profile", json={"gstin": ME, "registered_from": "2026-04-01"}, headers=h)
    # sales in BOS's usual ways
    for text in ("sold 10 kg rice for 600", "sold 5 bottles cola for 200"):
        r = await say(client, h, text)
        if r["status"] == "needs_confirmation":
            await client.post(f"/v1/commands/{r['command_id']}/confirm", json={}, headers=h)
    buyer = (await client.post("/v1/parties", json={"name": "Chennai Traders"}, headers=h)).json()["id"]
    assert (await client.put(f"/v1/gst/parties/{buyer}", json={"gstin": "33AAAAA0000A1Z8"}, headers=h)).status_code == 422
    await client.put(f"/v1/gst/parties/{buyer}", json={"gstin": TN_BUYER}, headers=h)
    r = await say(client, h, "sold 20 kg rice to Chennai Traders for 1200 on credit")
    assert r["status"] in ("executed", "needs_confirmation"), (r["status"], r["reply"]["text"], r.get("understanding"))
    if r["status"] == "needs_confirmation":
        await client.post(f"/v1/commands/{r['command_id']}/confirm", json={}, headers=h)
    await client.post("/v1/payments/signals", json={"text": "Dear UPI user A/C X1234 credited by Rs500.00 trf from RAMESH Refno 433112349991 -SBI",
                                                    "sender": "AD-SBIUPI", "source": "sms"}, headers=h)
    bid = h["X-Business-Id"]
    await _move_to(bid, date(2026, 10, 15))

    ov = (await client.get("/v1/gst", headers=h)).json()
    g1 = next(x for x in ov["returns"] if x["form"] == "GSTR1" and x["period"] == "2026-10")
    g3 = next(x for x in ov["returns"] if x["form"] == "GSTR3B" and x["period"] == "2026-10")
    assert g1["due_on"] == "2026-11-11" and g3["due_on"] == "2026-11-20"
    d = (await client.get(f"/v1/gst/returns/{g1['id']}", headers=h)).json()
    codes = {i["code"] for i in d["issues"] if i["level"] == "block"}
    assert {"rate", "hsn", "api"} <= codes                            # items without HSN/rate; API access not confirmed
    assert "no_default" in codes                                     # the UPI sale has no items: needs a default rate and HSN

    # fix what the agent asked for
    await client.put(f"/v1/gst/items/{rice}", json={"hsn": "1006", "rate": 5}, headers=h)
    for it in (await client.get("/v1/gst/items", headers=h)).json()["items"]:
        if "cola" in it["name"].lower():                              # the starter catalogue's Coca-Cola is the one sold
            await client.put(f"/v1/gst/items/{it['id']}", json={"hsn": "2202", "rate": 40}, headers=h)
    assert (await client.put(f"/v1/gst/items/{rice}", json={"hsn": "1006", "rate": 12}, headers=h)).status_code == 422
    await client.put("/v1/gst/profile", json={"default_rate": 5, "default_hsn": "1006", "api_enabled": True, "portal_username": "ravi_kirana"}, headers=h)
    d = (await client.get(f"/v1/gst/returns/{g1['id']}", headers=h)).json()
    assert not [i for i in d["issues"] if i["level"] == "block"], d["issues"]
    assert any(i["code"] == "assumed" for i in d["issues"])          # the UPI sale used the default: flagged for a check
    s, p = d["summary"], d["payload"]
    # 600 rice + 200 cola + 500 UPI in Karnataka (CGST+SGST); 1200 rice to Tamil Nadu (IGST)
    assert s["invoice_value"] == 2500.0 and s["sales_count"] == 4
    assert s["igst"] == 57.14 and abs(s["cgst"] + s["sgst"] - (28.57 + 57.14 + 23.81)) < 0.02
    assert p["fp"] == "102026" and p["b2b"][0]["ctin"] == TN_BUYER and p["b2b"][0]["inv"][0]["pos"] == "33"
    assert p["b2b"][0]["inv"][0]["itms"][0]["itm_det"] == {"txval": 1142.86, "rt": 5.0, "csamt": 0, "iamt": 57.14}
    assert {(x["sply_ty"], x["rt"]) for x in p["b2cs"]} == {("INTRA", 5.0), ("INTRA", 40.0)}
    assert {x["hsn_sc"] for x in p["hsn"]["hsn_b2b"]} == {"1006"} and {x["hsn_sc"] for x in p["hsn"]["hsn_b2c"]} == {"1006", "2202"}
    assert p["doc_issue"]["doc_det"][0]["docs"][0]["totnum"] == 4
    assert s["sources"]["bank"]["amount"] == 500.0 and s["sources"]["voice"]["count"] == 3
    j = await client.get(f"/v1/gst/returns/{g1['id']}/json", headers=h)
    assert j.status_code == 200 and "GSTR1_" + ME in j.headers["content-disposition"]

    # 3B cannot go before GSTR-1
    assert (await client.post(f"/v1/gst/returns/{g3['id']}/approve", headers=h)).status_code == 409
    # approve GSTR-1 -> practice code -> file
    a = (await client.post(f"/v1/gst/returns/{g1['id']}/approve", headers=h)).json()
    assert "status" in a, a
    assert a["status"] == "otp_sent" and a["practice_code"] == "575757"
    assert (await client.post(f"/v1/gst/returns/{g1['id']}/file", json={"otp": "111111"}, headers=h)).status_code == 409
    f1 = (await client.post(f"/v1/gst/returns/{g1['id']}/file", json={"otp": "575757"}, headers=h)).json()
    assert f1["status"] == "filed" and f1["arn"].startswith("SBX29") and f1["practice"]

    # GSTR-3B: tax to pay in cash first (practice ledger is empty), then file
    d3 = (await client.get(f"/v1/gst/returns/{g3['id']}", headers=h)).json()
    assert d3["payload"]["sup_details"]["osup_det"]["txval"] == d["summary"]["taxable"]       # same figures as GSTR-1
    assert d3["summary"]["payable"]["total"] > 0
    await client.post(f"/v1/gst/returns/{g3['id']}/approve", headers=h)
    np = (await client.post(f"/v1/gst/returns/{g3['id']}/file", json={"otp": "575757"}, headers=h)).json()
    assert np["status"] == "needs_payment" and np["challan"]["total"] == d3["summary"]["payable"]["total"]
    assert (await client.get(f"/v1/gst/returns/{g3['id']}", headers=h)).json()["summary"]["challan"]["total"] > 0   # survives a refresh
    again = (await client.post(f"/v1/gst/returns/{g3['id']}/paid", headers=h)).json()
    assert again["status"] == "otp_sent"
    f3 = (await client.post(f"/v1/gst/returns/{g3['id']}/file", json={"otp": "575757"}, headers=h)).json()
    assert f3["status"] == "filed"
    ov = (await client.get("/v1/gst", headers=h)).json()
    assert {x["status"] for x in ov["returns"] if x["period"] == "2026-10"} == {"filed"}


async def test_changes_after_approval_stop_the_filing(client):
    h, rice, _ = await _shop(client, "9811200003")
    await client.put("/v1/gst/profile", json={"gstin": ME, "default_rate": 5, "default_hsn": "1006", "api_enabled": True}, headers=h)
    await client.put(f"/v1/gst/items/{rice}", json={"hsn": "1006", "rate": 5}, headers=h)
    r = await say(client, h, "sold 10 kg rice for 600")
    if r["status"] == "needs_confirmation":
        await client.post(f"/v1/commands/{r['command_id']}/confirm", json={}, headers=h)
    await _move_to(h["X-Business-Id"], date(2026, 10, 10))
    g1 = next(x for x in (await client.get("/v1/gst", headers=h)).json()["returns"] if x["form"] == "GSTR1" and x["period"] == "2026-10")
    await client.post(f"/v1/gst/returns/{g1['id']}/approve", headers=h)
    r = await say(client, h, "sold 5 kg rice for 300")                 # a late entry for October
    if r["status"] == "needs_confirmation":
        await client.post(f"/v1/commands/{r['command_id']}/confirm", json={}, headers=h)
    await _move_to(h["X-Business-Id"], date(2026, 10, 10))
    x = await client.post(f"/v1/gst/returns/{g1['id']}/file", json={"otp": "575757"}, headers=h)
    assert x.status_code == 409 and "changed" in x.json()["detail"]
    d = (await client.get(f"/v1/gst/returns/{g1['id']}", headers=h)).json()
    assert d["status"] == "draft" and d["summary"]["invoice_value"] == 900.0


async def test_voice_question_and_monthly_job(client, monkeypatch):
    h, rice, _ = await _shop(client, "9811200004")
    r = await say(client, h, "how much GST this month?")
    assert "GSTIN" in r["reply"]["text"]
    await client.put("/v1/gst/profile", json={"gstin": ME, "api_enabled": True}, headers=h)
    await client.put(f"/v1/gst/items/{rice}", json={"hsn": "1006", "rate": 5}, headers=h)
    r = await say(client, h, "sold 10 kg rice for 600")
    if r["status"] == "needs_confirmation":
        await client.post(f"/v1/commands/{r['command_id']}/confirm", json={}, headers=h)
    r = await say(client, h, "GST kitna hai?", "hi")
    assert r["status"] == "answered" and "GST" in r["reply"]["text"]
    from app.config import get_settings
    monkeypatch.setattr(get_settings(), "cron_key", "k-123")
    assert (await client.post("/v1/gst/cron", headers={"X-Cron-Key": "nope"})).status_code == 403
    out = (await client.post("/v1/gst/cron", headers={"X-Cron-Key": "k-123"})).json()
    assert out["businesses"] >= 1


async def test_composition_dealer_gets_cmp08(client):
    h, rice, _ = await _shop(client, "9811200005")
    await client.put("/v1/gst/profile", json={"gstin": ME, "scheme": "composition", "comp_type": "trader", "api_enabled": True}, headers=h)
    r = await say(client, h, "sold 10 kg rice for 600")
    if r["status"] == "needs_confirmation":
        await client.post(f"/v1/commands/{r['command_id']}/confirm", json={}, headers=h)
    await _move_to(h["X-Business-Id"], date(2026, 8, 5))
    ov = (await client.get("/v1/gst", headers=h)).json()
    assert ov["profile"]["frequency"] == "quarterly"
    cmp = [x for x in ov["returns"] if x["form"] == "CMP08"]
    assert cmp
    from app.db import SessionLocal as S
    from app.models import GstReturn
    async with S() as s:
        from app.gst.service import prepare
        from app.models import Business
        biz = await s.get(Business, uuid.UUID(h["X-Business-Id"]))
        ret = await prepare(s, biz, "CMP08", "2026-Q3")
        await s.commit()
        assert isinstance(ret, GstReturn) and ret.summary["tax"] == 6.0 and ret.summary["cgst"] == 3.0


async def test_goods_returned_become_credit_notes(client):
    """A registered buyer's return is a credit note (CDNR) with its own CN/ series; a walk-in return nets in B2CS."""
    h, rice, _cola = await _shop(client, "9811200009")
    await client.put("/v1/gst/profile", json={"gstin": ME, "registered_from": "2026-04-01", "api_enabled": True,
                                              "default_rate": 5, "default_hsn": "1006"}, headers=h)
    await client.put(f"/v1/gst/items/{rice}", json={"hsn": "1006", "rate": 5}, headers=h)
    buyer = (await client.post("/v1/parties", json={"name": "Chennai Traders"}, headers=h)).json()["id"]
    await client.put(f"/v1/gst/parties/{buyer}", json={"gstin": TN_BUYER}, headers=h)
    for text in ("sold 20 kg rice to Chennai Traders for 1200 on credit", "Chennai Traders returned 5 kg rice 300",
                 "sold 10 kg rice for 600", "returned 2 kg rice 120"):
        r = await say(client, h, text)
        if r["status"] == "needs_confirmation":
            r = (await client.post(f"/v1/commands/{r['command_id']}/confirm", json={}, headers=h)).json()
        assert r["status"] == "executed", (text, r["reply"]["text"])
    await _move_to(h["X-Business-Id"], date(2026, 10, 15))
    g1 = next(x for x in (await client.get("/v1/gst", headers=h)).json()["returns"] if x["form"] == "GSTR1" and x["period"] == "2026-10")
    d = (await client.get(f"/v1/gst/returns/{g1['id']}", headers=h)).json()
    p, s = d["payload"], d["summary"]
    note = p["cdnr"][0]
    assert note["ctin"] == TN_BUYER and note["nt"][0]["ntty"] == "C" and note["nt"][0]["nt_num"].startswith("CN/")
    assert note["nt"][0]["val"] == 300.0 and note["nt"][0]["itms"][0]["itm_det"]["txval"] == 285.71
    assert p["b2b"][0]["inv"][0]["val"] == 1200.0                                   # the invoice itself is unchanged
    assert p["b2cs"][0]["txval"] == round((600 - 120) * 100 / 105, 2)                 # walk-in sale net of its return
    assert {x["doc_num"] for x in p["doc_issue"]["doc_det"]} == {1, 5}
    assert s["returns_value"] == 420.0 and s["credit_notes"][0]["value"] == 300.0
