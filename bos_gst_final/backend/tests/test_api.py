"""End to end through HTTP: sign-in, every industry in the brief, conversation follow-ups, roles, undo, audit."""
from tests.conftest import business, login, say


async def test_otp_login_refresh_and_me(client):
    r = await client.post("/v1/auth/otp/request", json={"phone": "+91 98450 11111"})
    assert r.json()["sent"]
    bad = await client.post("/v1/auth/otp/verify", json={"phone": "9845011111", "otp": "000000"})
    assert bad.status_code == 400
    ok = await client.post("/v1/auth/otp/verify", json={"phone": "9845011111", "otp": r.json()["dev_otp"]})
    tokens = ok.json()
    me = await client.get("/v1/me", headers={"Authorization": f"Bearer {tokens['access_token']}"})
    assert me.json()["user"]["phone"] == "9845011111"
    ref = await client.post("/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert ref.status_code == 200
    reuse = await client.post("/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert reuse.status_code == 401          # refresh tokens rotate
    assert (await client.get("/v1/me")).status_code == 401


async def test_invalid_phone_and_rate_limit(client):
    assert (await client.post("/v1/auth/otp/request", json={"phone": "12345"})).status_code == 422
    codes = [(await client.post("/v1/auth/otp/request", json={"phone": "9845022222"})).status_code for _ in range(7)]
    assert 429 in codes


async def test_kirana_story(client):
    s = await login(client)
    h = await business(client, s["access_token"], "kirana")
    r = await say(client, h, "How much does Ramesh owe?")
    assert r["status"] == "answered" and "4,200" in r["reply"]["text"]
    r = await say(client, h, "Ramesh took 10 kg rice and 5 litres oil on credit.")
    assert r["status"] == "executed" and "5,495" in r["reply"]["text"]
    agents = [t["agent"] for t in r["trace"]]
    for a in ("Voice Agent", "Resolver", "Guardrail Agent", "Ledger Agent", "Inventory Agent", "Collections Agent", "Analytics Agent"):
        assert a in agents
    assert r["kpis"]["outstanding"] > 0 and r["undo_available"]
    r = await say(client, h, "Ramesh ko 2 kilo cheeni udhaar")
    assert r["reply"]["language"] == "hi" and "चीनी" in r["reply"]["text"]
    r = await say(client, h, "galat ho gaya")
    assert r["status"] == "undone"
    party = (await client.get("/v1/parties?kind=customer", headers=h)).json()["parties"]
    assert next(p for p in party if p["name"] == "Ramesh Kumar")["balance"] == 5495
    # ask-the-amount loop
    r = await say(client, h, "Sold rice to Anita")
    assert r["status"] == "needs_confirmation" and r["confirmation"]["missing"] == ["amount"]
    r = await say(client, h, "500")
    assert r["status"] == "executed" and "₹500" in r["reply"]["text"]
    # Kannada
    r = await say(client, h, "ರಮೇಶ್‌ಗೆ 10 ಕೆಜಿ ಅಕ್ಕಿ ಸಾಲ")
    assert r["reply"]["language"] == "kn" and "ಅಕ್ಕಿ" in r["reply"]["text"]
    audit = (await client.get("/v1/audit/verify", headers=h)).json()
    assert audit["ok"] and audit["entries"] >= 5


async def test_construction_high_value_needs_yes(client):
    s = await login(client, "9999900002")
    h = await business(client, s["access_token"], "construction")
    r = await say(client, h, "Sold 100 bags of UltraTech cement to Ramesh Builders on credit for forty-two thousand rupees.")
    assert r["status"] == "executed" and "42,000" in r["reply"]["text"]
    r = await say(client, h, "Sold 200 bags UltraTech cement to Green Homes for 126000 on credit")
    assert r["status"] == "needs_confirmation"
    r = await say(client, h, "nahi")
    assert r["status"] == "cancelled"
    r = await say(client, h, "Sold 200 bags UltraTech cement to Green Homes for 126000 on credit")
    r = await say(client, h, "haan")
    assert r["status"] == "executed"


async def test_wholesale_order_invoice_delivery(client):
    s = await login(client, "9999900003")
    h = await business(client, s["access_token"], "wholesale")
    r = await say(client, h, "Sharma Stores ordered 20 Coke crates and 10 biscuit cartons.")
    assert r["status"] == "executed"
    kinds = {c["kind"] for c in r["cards"]}
    assert {"order", "invoice", "delivery"} <= kinds
    ops = (await client.get("/v1/operations", headers=h)).json()
    assert any(o["party"] == "Sharma Stores" for o in ops["orders_pending"])


async def test_manufacturing_and_logistics_and_services(client):
    s = await login(client, "9999900001")
    h = await business(client, s["access_token"], "manufacturing")
    r = await say(client, h, "Completed 500 shirts for the export order.")
    assert r["status"] == "executed" and "74%" in r["reply"]["text"]
    r = await say(client, h, "How is the export order going?")
    assert r["status"] == "answered" and "Export order" in r["reply"]["text"]
    h = await business(client, s["access_token"], "logistics")
    r = await say(client, h, "Truck KA01AB1234 completed delivery in Hyderabad.")
    assert r["status"] == "executed" and any(c["kind"] == "invoice" for c in r["cards"])
    h = await business(client, s["access_token"], "services")
    r = await say(client, h, "AC service for Mehta Residence, 1200 rupees, paid by UPI")
    assert r["status"] == "executed" and r["actions"][0]["type"] == "sale"


async def test_driver_role_cannot_record_sales(client):
    owner = await login(client, "9999900001")
    h = await business(client, owner["access_token"], "logistics", name="Role test")
    r = await client.post("/v1/businesses/members", json={"phone": "9845033333", "role": "driver"}, headers=h)
    assert r.status_code == 200
    driver = await login(client, "9845033333")
    dh = {"Authorization": f"Bearer {driver['access_token']}", "X-Business-Id": h["X-Business-Id"]}
    r = await say(client, dh, "Sold 10 bags cement to Ramesh for 4000")
    assert r["status"] == "not_allowed"
    r = await say(client, dh, "Truck KA05MN4321 dispatched")
    assert r["status"] == "executed"


async def test_read_screens(client):
    s = await login(client)
    h = await business(client, s["access_token"], "medical")
    d = (await client.get("/v1/dashboard", headers=h)).json()
    assert d["summary"]["sales_today"] >= 0 and len(d["week"]) == 7 and d["examples"]
    inv = (await client.get("/v1/inventory", headers=h)).json()
    assert inv["totals"]["expiring"] >= 1
    col = (await client.get("/v1/collections?lang=hi", headers=h)).json()
    assert col["receivables"] and col["receivables"][0]["whatsapp"].startswith("https://wa.me/91")
    an = (await client.get("/v1/analytics?days=30", headers=h)).json()
    assert len(an["series"]) == 30 and 0 <= an["health"]["score"] <= 100 and len(an["forecast"]["next_7_days"]) == 7
    r = await say(client, h, "Which medicines are expiring soon?")
    assert r["status"] == "answered" and "Amoxicillin" in r["reply"]["text"]
    assert (await client.get("/v1/dashboard", headers={**h, "X-Business-Id": "00000000-0000-0000-0000-000000000000"})).status_code == 403


async def test_meta_health_graph(client):
    assert (await client.get("/healthz")).json()["ok"]
    assert (await client.get("/readyz")).json()["database"]
    m = (await client.get("/v1/meta")).json()
    assert len(m["languages"]) == 8 and len(m["business_types"]) == 9
    g = (await client.get("/v1/commands/graph")).json()["mermaid"]
    assert "ledger" in g and "inventory" in g


async def test_expense_without_amount_asks_then_fills(client):
    tok = (await login(client))["access_token"]
    kirana = await business(client, tok, "kirana")
    r = await say(client, kirana, "Paid electricity bill")
    assert r["status"] == "needs_confirmation" and r["confirmation"]["reason"] == "missing_amount"
    r = await say(client, kirana, "1850")
    assert r["status"] == "executed"
    assert any(c["amount"] == 1850 for c in r["cards"])


async def test_demo_numbers_are_never_rate_limited(client):
    for _ in range(12):
        r = await client.post("/v1/auth/otp/request", json={"phone": "9999900002"})
        assert r.status_code == 200


async def test_tamil_stock_in_then_fix_a_duplicate_item(client):
    """The owner's report: "add 50 kg rice and 50 kg sugar" in Tamil must add stock to Rice and Sugar,
    and a duplicate item can be merged, renamed or removed from the Stock screen."""
    s = await login(client, "9999900004")
    h = await business(client, s["access_token"], "kirana")
    inv = {i["name"]: i for i in (await client.get("/v1/inventory?lang=ta", headers=h)).json()["items"]}
    r = await say(client, h, "50 கிலோ அரிசியும் 50 கிலோ சர்க்கரையும் ஸ்டாக்கில் சேர்", "ta")
    assert r["status"] == "executed" and r["reply"]["language"] == "ta"
    after = {i["name"]: i for i in (await client.get("/v1/inventory?lang=ta", headers=h)).json()["items"]}
    assert after["Rice"]["available"] == inv["Rice"]["available"] + 50
    assert after["Sugar"]["available"] == inv["Sugar"]["available"] + 50
    assert set(after) == set(inv)                                   # no new, misheard items
    assert after["Rice"]["label"] == "அரிசி" and after["Rice"]["unit_label"] == "கிலோ"
    # a duplicate below zero: shown honestly, merged into the real item
    dup = (await client.post("/v1/inventory/items", json={"name": "ச் அரிசியும்", "unit": "kg", "stock": -10}, headers=h)).json()["id"]
    row = next(i for i in (await client.get("/v1/inventory", headers=h)).json()["items"] if i["id"] == dup)
    assert row["below_zero"] and row["days_of_cover"] is None and row["stock_value"] == 0
    m = await client.post(f"/v1/inventory/items/{dup}/merge", json={"into": after["Rice"]["id"]}, headers=h)
    assert m.status_code == 200 and m.json()["into"]["stock"] == after["Rice"]["stock"] - 10
    names = [i["name"] for i in (await client.get("/v1/inventory", headers=h)).json()["items"]]
    assert "ச் அரிசியும்" not in names
    r = await say(client, h, "ச் அரிசியும் எவ்வளவு ஸ்டாக்?", "ta")       # the old name now finds Rice
    assert "அரிசி" in r["reply"]["text"] or "Rice" in r["reply"]["text"]
    # rename keeps the old name as an alias; remove hides it for good
    onion = after["Onion"]["id"]
    assert (await client.patch(f"/v1/inventory/items/{onion}", json={"name": "Red Onion"}, headers=h)).status_code == 200
    r = await say(client, h, "How much onion is left?")
    assert "Red Onion" in r["reply"]["text"]
    assert (await client.delete(f"/v1/inventory/items/{onion}", headers=h)).status_code == 200
    assert "Red Onion" not in [i["name"] for i in (await client.get("/v1/inventory", headers=h)).json()["items"]]
    assert (await client.delete(f"/v1/inventory/items/{onion}", headers=h)).status_code == 404


async def test_industry_operations_feed_their_screens(client):
    s = await login(client, "9999900004")
    svc = await business(client, s["access_token"], "services")
    await say(client, svc, "AC service for Mehta Residence, 1200 rupees, paid by UPI")
    ops = (await client.get("/v1/operations", headers=svc)).json()
    assert ops["jobs"] and ops["jobs"][0]["job"] == "AC Service" and ops["jobs"][0]["today"]
    tex = await business(client, s["access_token"], "textile")
    r = await say(client, tex, "தீபாவளி பேட்சுக்கு 120 சேலை தயாரானது", "ta")
    assert r["status"] == "executed" and "Diwali batch" in r["reply"]["text"]
    r = await say(client, tex, "உற்பத்தி எப்படி போகிறது?", "ta")
    assert r["status"] == "answered"
    log = await business(client, s["access_token"], "logistics")
    r = await say(client, log, "KA01AB1234 ಲಾರಿ ಹೈದರಾಬಾದ್ ತಲುಪಿತು", "kn")
    assert r["status"] == "executed" and "Hyderabad" in r["reply"]["text"]
    d = (await client.get("/v1/dashboard?lang=bn", headers=tex)).json()
    assert any("শাড়ি" in e or "উৎপাদন" in e for e in d["examples"])          # the textile chips, in Bengali


async def test_new_owner_from_scratch_any_number(client):
    """A real owner: any mobile number, a business that starts empty or with the usual items, every screen works."""
    r = (await client.post("/v1/auth/otp/request", json={"phone": "+91 70123 45678"})).json()
    assert r["sent"] and r["delivery"] == "screen" and r["dev_otp"]       # laptop: no SMS set up, code shown
    tok = (await client.post("/v1/auth/otp/verify", json={"phone": "7012345678", "otp": r["dev_otp"], "language": "ta"})).json()
    assert tok["businesses"] == [] and tok["user"]["preferred_language"] == "ta"
    auth = {"Authorization": f"Bearer {tok['access_token']}"}
    assert (await client.patch("/v1/me", json={"name": "Selvi"}, headers=auth)).json()["user"]["name"] == "Selvi"
    for start, btype in (("empty", "kirana"), ("starter", "medical"), ("starter", "services")):
        b = (await client.post("/v1/businesses", json={"name": f"Selvi {btype}", "type": btype, "language": "ta", "start": start},
                               headers=auth)).json()["business"]
        h = {**auth, "X-Business-Id": b["id"]}
        d = (await client.get("/v1/dashboard?lang=ta", headers=h)).json()
        assert d["summary"]["sales_today"] == 0 and d["recent"] == [] and d["examples"]
        inv = (await client.get("/v1/inventory?lang=ta", headers=h)).json()
        assert (len(inv["items"]) == 0) == (start == "empty")
        assert all(i["stock"] == 0 for i in inv["items"])
        for path in ("/v1/operations", "/v1/collections?lang=ta", "/v1/analytics?days=30", "/v1/parties"):
            assert (await client.get(path, headers=h)).status_code == 200, path
    # the very first sentence of an empty kirana: a new item is asked about, then booked
    h = {**auth, "X-Business-Id": (await client.get("/v1/businesses", headers=auth)).json()["businesses"][0]["id"]}
    r = await say(client, h, "Added 20 kg rice to stock")
    assert r["status"] in ("executed", "needs_confirmation")
    item = await client.post("/v1/inventory/items", json={"name": "Sugar", "unit": "kg", "sale_price": 45, "stock": 30}, headers=h)
    assert item.status_code == 200
    r = await say(client, h, "Sold 2 kg sugar for cash")
    assert r["status"] == "executed" and "90" in r["reply"]["text"]
    # the first person who owes them: a new customer, a credit sale for the amount, never "money received"
    r = await say(client, h, "ரமேஷுக்கு 500 ரூபாய் கடன் கொடுத்தேன்", "ta")
    if r["status"] == "needs_confirmation":
        r = (await client.post(f"/v1/commands/{r['command_id']}/confirm", json={}, headers=h)).json()
    assert r["status"] == "executed", r
    dues = (await client.get("/v1/collections", headers=h)).json()
    assert dues["totals"]["outstanding"] == 500


async def test_guest_explorer_gets_a_private_sandbox(client):
    g1 = (await client.post("/v1/demo/guest", json={"language": "hi", "types": ["kirana", "logistics"]})).json()
    g2 = (await client.post("/v1/demo/guest", json={"types": ["kirana"]})).json()
    assert g1["user"]["phone"].startswith("0") and g1["user"]["phone"] != g2["user"]["phone"]
    assert {b["type"] for b in g1["businesses"]} == {"kirana", "logistics"} and g1["user"]["preferred_language"] == "hi"
    ids1 = {b["id"] for b in g1["businesses"]}
    assert not ids1 & {b["id"] for b in g2["businesses"]}
    m = (await client.get("/v1/meta")).json()
    assert m["sign_in"]["code_on_screen"] and not m["sign_in"]["sms"]
