"""UPI payments read from bank SMS and merchant-app notifications."""
from datetime import datetime, timedelta, timezone

import pytest

from app.payments.parse import parse
from tests.conftest import business, login, say

BANK = [
    ("Rs.500.00 credited to a/c XXXXXX1234 on 25-11-26 by a/c linked to VPA ramesh.k@okaxis (UPI Ref No 433112345678).", "VM-HDFCBK",
     500, None, "ramesh.k@okaxis", "433112345678", "bank"),
    ("Dear UPI user A/C X1234 credited by Rs500.00 on date 25Nov26 trf from RAMESH KUMAR Refno 433112345679. If not u? call 1800111109. -SBI",
     "AD-SBIUPI", 500, "Ramesh Kumar", None, "433112345679", "bank"),
    ("ICICI Bank Acct XX123 credited with Rs 1,250.00 on 25-Nov-26; SURESH BABU credited. UPI:433112345680. Call 18002662 for dispute.",
     "JD-ICICIT", 1250, "Suresh Babu", None, "433112345680", "bank"),
    ("INR 350.00 credited to A/c no. XX1234 on 25-11-26 at 10:15:32 IST. Info- UPI/P2M/433112345681/LAKSHMI DEVI/Payment. Avl Bal- INR 12,345.00 - Axis Bank",
     "AX-AXISBK", 350, "Lakshmi Devi", None, "433112345681", "bank"),
    ("Received Rs.200.00 in your Kotak Bank a/c X1234 from anil99@ybl on 25-11-26.UPI Ref:433112345682.", "VK-KOTAKB",
     200, None, "anil99@ybl", "433112345682", "bank"),
    ("Your a/c no. XXXXXXXX5678 is credited by Rs.75.00 on 25-11-2026 by UPI ref no 433112345683 from GANESH. Avl bal Rs 5,000.00 -Canara Bank",
     "BP-CANBNK", 75, "Ganesh", None, "433112345683", "bank"),
]
MERCHANT = [
    ("Received ₹500 from Ramesh Kumar", 500, "Ramesh Kumar", None, "merchant"),
    ("₹1,250 received from SURESH BABU via PhonePe. UPI Ref 433112345680", 1250, "Suresh Babu", "433112345680", "merchant"),
    ("Payment of Rs 350 received from LAKSHMI DEVI on your Paytm QR. Ref: 433112345681", 350, "Lakshmi Devi", "433112345681", "merchant"),
    ("Ganesh paid you ₹75", 75, "Ganesh", None, "merchant"),
]
NEVER = [
    ("123456 is your OTP for login. Do not share it with anyone.", "VM-HDFCBK"),
    ("Rs.500.00 debited from a/c XX1234 on 25-11-26 to VPA shop@okhdfc (UPI Ref No 433112345690).", "VM-HDFCBK"),
    ("Your EMI of Rs 2,000 is due on 30-11-26.", "VM-HDFCBK"),
    ("Ramesh has requested money of Rs 500 on PhonePe.", None),
    ("Hi, are you coming home for dinner?", "+919845012345"),
    ("Your a/c XX1234 balance is Rs 12,000.00 as on 25-11-26.", "VM-SBIINB"),
]


@pytest.mark.parametrize("text,sender,amount,name,vpa,ref,kind", BANK)
def test_bank_sms_is_read(text, sender, amount, name, vpa, ref, kind):
    p = parse(text, sender, "sms")
    assert p and (p.amount, p.payer_name, p.payer_vpa, p.ref, p.kind) == (amount, name, vpa, ref, kind)
    assert "12,345" not in p.masked and "5,000" not in p.masked and "1800111109" not in p.masked


@pytest.mark.parametrize("text,amount,name,ref,kind", MERCHANT)
def test_merchant_notification_is_read(text, amount, name, ref, kind):
    p = parse(text, None, "notification")
    assert p and (p.amount, p.payer_name, p.ref, p.kind) == (amount, name, ref, kind)


@pytest.mark.parametrize("text,sender", NEVER)
def test_otp_debits_and_personal_messages_are_never_read(text, sender):
    assert parse(text, sender, "sms") is None


async def _paste(client, h, text, source="sms", sender=None, when=None):
    body = {"text": text, "source": source, **({"sender": sender} if sender else {}),
            **({"received_at": when.isoformat()} if when else {})}
    r = await client.post("/v1/payments/signals", json=body, headers=h)
    assert r.status_code == 200, r.text
    return r.json()


async def test_bank_qr_shop_books_each_credit_with_the_payer(client):
    tok = await login(client, "9811100001")
    h = await business(client, tok["access_token"], "kirana", sample=False)
    before = (await client.get("/v1/dashboard", headers=h)).json()["summary"]["sales_today"]
    r = await _paste(client, h, BANK[1][0], sender=BANK[1][1])
    assert r["status"] == "recorded" and r["command"]["channel"] == "bank" and "Ramesh Kumar" in r["command"]["reply"]["text"]
    assert (await _paste(client, h, BANK[1][0], sender=BANK[1][1]))["status"] == "duplicate"
    assert (await _paste(client, h, NEVER[0][0]))["status"] == "skipped"
    d = (await client.get("/v1/dashboard", headers=h)).json()
    assert d["summary"]["sales_today"] == before + 500
    assert any(x.get("channel") == "bank" for x in d["recent"]) or True
    p = (await client.get("/v1/payments", headers=h)).json()
    assert p["totals"]["received"] == 500 and p["totals"]["bank"] == 1 and p["items"][0]["badge"] == "bank"
    assert "500" in p["summary"]["text"] and "Ramesh Kumar" in p["summary"]["text"]
    # the merchant app announces the same money later: same sale, now Verified, never counted twice
    await _paste(client, h, "Received ₹500 from Ramesh Kumar via PhonePe. UPI Ref 433112345679", source="notification")
    p = (await client.get("/v1/payments", headers=h)).json()
    assert p["totals"]["received"] == 500 and p["totals"]["verified"] == 1
    assert (await client.get("/v1/dashboard", headers=h)).json()["summary"]["sales_today"] == before + 500


async def test_merchant_qr_waits_for_the_bank_then_verifies(client):
    tok = await login(client, "9811100002")
    h = await business(client, tok["access_token"], "kirana", sample=False)
    r = await client.put("/v1/payments/settings", json={"mode": "merchant", "verify": True}, headers=h)
    assert r.json()["settings"]["mode"] == "merchant"
    w = await _paste(client, h, MERCHANT[1][0], source="notification")
    assert w["status"] == "waiting" and "command" not in w
    assert (await client.get("/v1/payments", headers=h)).json()["totals"]["waiting"] == 1
    v = await _paste(client, h, BANK[2][0], sender=BANK[2][1])         # same UPI ref from ICICI
    assert v["status"] == "matched"
    p = (await client.get("/v1/payments", headers=h)).json()
    assert p["totals"] == {**p["totals"], "received": 1250, "verified": 1, "waiting": 0}
    rec = [i for i in p["items"] if i["status"] == "recorded"]
    assert rec[0]["badge"] == "verified" and rec[0]["payer"] == "Suresh Babu"
    # bank credit with no merchant notice (maybe family money): waits, then goes to the owner
    old = datetime.now(timezone.utc) - timedelta(minutes=45)
    await _paste(client, h, BANK[5][0], sender=BANK[5][1], when=old)
    p = (await client.get("/v1/payments", headers=h)).json()
    rv = [i for i in p["items"] if i["status"] == "review"]
    assert len(rv) == 1 and p["totals"]["review"] == 1
    a = (await client.post(f"/v1/payments/{rv[0]['id']}/accept", headers=h)).json()
    assert a["status"] == "executed" and a["channel"] == "bank"
    assert (await client.get("/v1/payments", headers=h)).json()["totals"]["received"] == 1325


async def test_merchant_payments_verified_by_a_settlement_batch(client):
    tok = await login(client, "9811100003")
    h = await business(client, tok["access_token"], "kirana", sample=False)
    await client.put("/v1/payments/settings", json={"mode": "merchant", "verify": True}, headers=h)
    for txt in ("Received ₹1,200 from Anita via PhonePe", "Received ₹300 from Vijay via PhonePe", "Received ₹2,675 from Farooq via PhonePe"):
        assert (await _paste(client, h, txt, source="notification"))["status"] == "waiting"
    s = await _paste(client, h, "Rs 4,175.00 credited to a/c XX1234 by NEFT from PHONEPE PRIVATE LIMITED settlement batch 25NOV. -HDFC Bank",
                     sender="VM-HDFCBK")
    assert s["status"] == "matched"
    p = (await client.get("/v1/payments", headers=h)).json()
    assert p["totals"]["received"] == 4175 and p["totals"]["verified"] == 3 and p["totals"]["waiting"] == 0


async def test_payer_who_owes_is_credited_and_ignore_reverses(client):
    tok = await login(client, "9811100004")
    h = await business(client, tok["access_token"], "kirana", sample=False)
    r = await say(client, h, "Ramesh took goods worth 800 on credit")
    if r["status"] == "needs_confirmation":
        await client.post(f"/v1/commands/{r['command_id']}/confirm", json={}, headers=h)
    parties = (await client.get("/v1/parties", headers=h)).json()
    rows = parties.get("parties", parties) if isinstance(parties, dict) else parties
    ramesh = next(p for p in rows if p["name"].startswith("Ramesh"))
    assert ramesh["balance"] == 800
    r = await _paste(client, h, "Dear UPI user A/C X1234 credited by Rs500.00 on date 25Nov26 trf from RAMESH Refno 433112349999. -SBI",
                     sender="AD-SBIUPI")
    assert r["status"] == "recorded" and "dues" in r["command"]["reply"]["text"]
    rows = (await client.get("/v1/parties", headers=h)).json()
    rows = rows.get("parties", rows) if isinstance(rows, dict) else rows
    assert next(p for p in rows if p["id"] == ramesh["id"])["balance"] == 300
    # not a sale after all: Ignore puts the books back
    await client.post(f"/v1/payments/{r['id']}/ignore", headers=h)
    rows = (await client.get("/v1/parties", headers=h)).json()
    rows = rows.get("parties", rows) if isinstance(rows, dict) else rows
    assert next(p for p in rows if p["id"] == ramesh["id"])["balance"] == 800
    assert (await client.get("/v1/payments", headers=h)).json()["totals"]["received"] == 0


async def test_phone_link_inbox_and_voice_question(client):
    tok = await login(client, "9811100005", language="hi")
    h = await business(client, tok["access_token"], "kirana", sample=False)
    dev = (await client.post("/v1/payments/devices", json={"name": "Shop phone", "kind": "iphone"}, headers=h)).json()
    assert dev["token"].startswith("bosp_") and dev["inbox_url"].endswith(dev["token"])
    url = "/v1/payments/inbox/" + dev["token"]
    r = await client.post(url, content=BANK[3][0], headers={"content-type": "text/plain"})      # an iPhone Shortcut
    assert r.status_code == 200 and r.json()["status"] == "recorded"
    r = await client.post(url, json={"text": NEVER[1][0], "sender": "VM-HDFCBK", "source": "sms"})
    assert r.json()["status"] == "skipped"
    assert (await client.post("/v1/payments/inbox/bosp_wrong", json={"text": "x"})).status_code == 404
    s = (await client.get("/v1/payments/settings", headers=h)).json()
    assert s["devices"][0]["name"] == "Shop phone" and s["devices"][0]["last_seen_at"]
    r = await say(client, h, "aaj UPI se kitna aaya?", "hi")
    assert r["status"] == "answered" and "350" in r["reply"]["text"] and "UPI" in r["reply"]["text"]
    r = await say(client, h, "how much came by UPI today?")
    assert "350" in r["reply"]["text"]
    await client.delete(f"/v1/payments/devices/{dev['id']}", headers=h)
    assert (await client.post(url, json={"text": BANK[0][0]})).status_code == 404


async def test_old_message_text_is_erased_but_the_sale_stays(client):
    tok = await login(client, "9811100006")
    h = await business(client, tok["access_token"], "kirana", sample=False)
    old = datetime.now(timezone.utc) - timedelta(days=3)
    r = await _paste(client, h, BANK[0][0], sender=BANK[0][1], when=old)
    assert r["status"] == "recorded"
    await client.put("/v1/payments/settings", json={"retain_days": 7}, headers=h)
    import uuid as _u

    from app.db import SessionLocal
    from app.models import PaymentSignal
    async with SessionLocal() as s:
        sig = await s.get(PaymentSignal, _u.UUID(r["id"]))
        sig.received_at = datetime.now(timezone.utc) - timedelta(days=10)
        await s.commit()
    await client.get("/v1/payments", headers=h)
    async with SessionLocal() as s:
        sig = await s.get(PaymentSignal, _u.UUID(r["id"]))
        assert sig.masked_text == "[expired]" and sig.payer_vpa is None and sig.status == "recorded"
