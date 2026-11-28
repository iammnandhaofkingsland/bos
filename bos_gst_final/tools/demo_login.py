"""Sign in as the demo owner on a running BOS and open the nine demo businesses.

    BOS_URL=http://localhost:8080 python tools/demo_login.py        (default)
    BOS_URL=https://YOUR-SERVICE.run.app python tools/demo_login.py  (Cloud Shell, after a deploy)
    BOS_PHONE=9999900002 ...                                          (another demo owner, with fresh businesses)
Needs DEMO_MODE=true on that BOS. Safe to run twice: it only adds what is missing.
"""
import json
import os
import sys
import urllib.error
import urllib.request

URL = os.environ.get("BOS_URL", "http://localhost:8080").rstrip("/")
# Each demo number has its own nine businesses: rehearse on 00001, present on 00002, give judges 00003.
PHONE = os.environ.get("BOS_PHONE", "9999900001").replace(" ", "")


def call(path, body=None, token=None):
    req = urllib.request.Request(URL + path, data=None if body is None else json.dumps(body).encode(),
                                 method="GET" if body is None else "POST", headers={"Content-Type": "application/json"})
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.loads(r.read().decode())


def main() -> int:
    try:
        health = call("/readyz")
    except (urllib.error.URLError, OSError) as e:
        print(f"FAIL  BOS is not answering at {URL} ({e}).")
        print("      How to fix: start it first (Procedure P5), wait for 'Application startup complete', then run this again.")
        return 1
    print(f"PASS  BOS answers at {URL}: {health}")
    try:
        call("/v1/auth/otp/request", {"phone": PHONE})
        tok = call("/v1/auth/otp/verify", {"phone": PHONE, "otp": "123456"})["access_token"]
    except urllib.error.HTTPError as e:
        print(f"FAIL  Could not sign in with the demo number ({e.code}).")
        print("      How to fix: DEMO_MODE must be true. Locally it is in backend/.env; on Cloud Run, redeploy with DEMO_MODE=true.")
        return 1
    me = call("/v1/me", token=tok)
    have = {b["type"] for b in me["businesses"]}
    if len(have) < 9:
        made = call("/v1/demo/bootstrap", {}, tok)
        print(f"PASS  Opened {len(made.get('created', []))} demo businesses with 30 days of history each.")
    else:
        print("PASS  The nine demo businesses are already there.")
    me = call("/v1/me", token=tok)
    for b in me["businesses"]:
        print(f"      · {b['name']} ({b['type']})")
    print(f"\nOpen {URL}/app , choose a language, sign in with {PHONE[:5]} {PHONE[5:]} and code 123456.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
