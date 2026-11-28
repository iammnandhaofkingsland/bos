#!/usr/bin/env python3
"""Run the BOS sentence library (guide Appendix D) against a running API and print every reply.

    BOS_URL=http://localhost:8080 python3 tools/sentence_library.py
    BOS_URL=https://YOUR-SERVICE.run.app python3 tools/sentence_library.py

Signs in with the demo number (needs DEMO_MODE=true), opens the nine demo businesses if they are not there,
sends each sentence, approves anything the Guardrail holds, and writes sentence_results.json.
Run it on a fresh database for the balances in the guide.
"""
import json
import os
import sys
import urllib.request

S = {
 "kirana": [
  ("en","Ramesh took 10 kg rice and 5 litres oil on credit"),("hi","Ramesh ko 10 kilo chawal aur 5 litre tel udhaar diya"),
  ("hi","Suresh ne 2000 UPI se diye"),("en","Anita paid 500 cash"),("en","Sold 2 packets milk and 1 kg sugar for cash"),
  ("hi","aaj kitni bikri hui?"),("en","How much profit today?"),("en","Who owes me the most?"),("hi","Ramesh ka kitna baaki hai?"),
  ("en","Which items are low?"),("en","How much rice is left?"),("en","Paid rent 15000"),("hi","bijli ka bill 1850 diya"),
  ("en","Bought 50 kg sugar from Gupta Wholesale for 2100 on credit"),("en","Added 20 packets milk to stock"),
  ("kn","ರಮೇಶ್‌ಗೆ 5 ಕೆಜಿ ಅಕ್ಕಿ ಸಾಲಕ್ಕೆ ಕೊಟ್ಟೆ"),("kn","ಇಂದು ಎಷ್ಟು ಮಾರಾಟ?"),("kn","ರಮೇಶ್ ಎಷ್ಟು ಬಾಕಿ ಕೊಡಬೇಕು?"),
  ("ta","ரமேஷுக்கு 5 கிலோ அரிசி கடனுக்கு கொடுத்தேன்"),("ta","இன்று எவ்வளவு லாபம்?"),
  ("te","రమేష్‌కు 5 కిలో బియ్యం అప్పుకు ఇచ్చాను"),("te","ఈ రోజు అమ్మకాలు ఎంత?"),
  ("ml","ഇന്ന് എത്ര വിൽപ്പന?"),("mr","आज किती नफा झाला?"),("bn","আজ কত বিক্রি হলো?"),("hi","राजू को 2 किलो चीनी उधार दी"),
 ],
 "construction": [("en","Sold 20 bags cement to Sri Sai Constructions on credit"),("en","Sold 300 bags cement to Prakash Constructions for 1 lakh 26 thousand"),
  ("en","Sri Sai Constructions paid 25000 by bank"),("en","Who owes me the most?"),("en","How much cement is left?"),("hi","aaj ki bikri kitni hai?"),
  ("en","Bought 100 bags cement from Karnataka Cement Agencies on credit"),("kn","ಇಂದು ಎಷ್ಟು ಮಾರಾಟ?")],
 "wholesale": [("en","Order from Sharma Stores for 20 cartons of biscuits"),("en","How many orders are pending?"),("hi","Gupta Kirana ko 10 carton biscuit ka order"),
  ("en","Sharma Stores paid 10000 by UPI"),("en","Which items are low?"),("mr","आज किती विक्री झाली?")],
 "manufacturing": [("hi","Export order ke 500 shirts aaj bane"),("en","How is the export order going?"),("hi","Export order kaisa chal raha hai?"),
  ("en","Domestic order 200 trousers done today"),("en","Bought 500 meters cotton fabric from Arvind Mills on credit"),("ta","இன்று எவ்வளவு லாபம்?")],
 "logistics": [("en","Truck KA01AB1234 delivered to Hyderabad"),("en","How many trucks are on the road?"),("en","Paid diesel 8000"),
  ("te","ఈ రోజు అమ్మకాలు ఎంత?"),("en","Who owes me the most?")],
 "medical": [("en","Which medicines are expiring?"),("en","Sold 10 strips Dolo 650 to Apollo Clinic"),("en","Which medicines are low?"),
  ("en","How much Paracetamol 500 is left?"),("bn","আজ কত বিক্রি হলো?")],
 "textile": [("en","Sold 200 meters cotton fabric to Fashion Hub on credit"),("ta","இன்று எவ்வளவு லாபம்?"),("en","Who owes me the most?")],
 "retail": [("en","Sold 3 notebooks and 2 pens for cash"),("en","How much profit today?"),("en","Which items are low?")],
 "services": [("en","AC service for Mehta 1500 paid by UPI"),("en","Wiring repair for Kumar 3500 on credit"),("en","How much did I earn today?")],
}

URL = os.environ.get("BOS_URL", "http://localhost:8080").rstrip("/")


def call(path, body=None, token=None, biz=None):
    req = urllib.request.Request(URL + path, data=None if body is None else json.dumps(body).encode(),
                                 method="GET" if body is None else "POST", headers={"Content-Type": "application/json"})
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    if biz:
        req.add_header("X-Business-Id", biz)
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read().decode())


def main():
    call("/v1/auth/otp/request", {"phone": "9999900001"})
    tok = call("/v1/auth/otp/verify", {"phone": "9999900001", "otp": "123456"})["access_token"]
    me = call("/v1/me", token=tok)
    if len({b["type"] for b in me["businesses"]}) < 9:
        call("/v1/demo/bootstrap", {}, tok)
        me = call("/v1/me", token=tok)
    biz = {}
    for b in me["businesses"]:
        biz.setdefault(b["type"], b["id"])
    out, bad = [], 0
    for ty, lines in S.items():
        for lang, text in lines:
            d = call("/v1/commands", {"text": text, "channel": "text", "language": lang}, tok, biz[ty])
            if d.get("status") == "needs_confirmation":
                call(f"/v1/commands/{d['command_id']}/confirm", {}, tok, biz[ty])
            bad += d.get("status") in ("not_understood", "failed")
            out.append([ty, lang, text, d.get("status"), d.get("reply", {}).get("text", "")])
            print(f"{ty:13} {lang} {d.get('status'):18} {text}\n{'':33}{d.get('reply', {}).get('text', '')}")
    json.dump(out, open("sentence_results.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"\n{len(out)} sentences, {bad} not understood or failed")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
