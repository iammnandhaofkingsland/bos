"""OTP delivery to a real mobile number.

Providers (SMS_PROVIDER):
  console  - no SMS; the code goes to the server log (and to the screen, see OTP_ON_SCREEN). Laptop and demos.
  2factor  - 2Factor.in OTP SMS, DLT-registered in India. Needs TWOFACTOR_API_KEY (and TWOFACTOR_TEMPLATE if you
             registered your own template). The quickest way to send to any Indian number.
  msg91    - MSG91 OTP API, with your own DLT template (MSG91_AUTH_KEY, MSG91_TEMPLATE_ID).
  twilio   - Twilio Messaging (TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN, TWILIO_FROM). For Indian numbers Twilio still
             needs a DLT-registered sender; outside India it works as is.
send_otp returns True only when the provider accepted the message."""
from __future__ import annotations

import logging

import httpx

from app.config import get_settings

log = logging.getLogger("bos.sms")


def provider() -> str:
    """The provider that will really be used: a named provider without its keys counts as console."""
    s = get_settings()
    p = (s.sms_provider or "console").lower()
    if p == "2factor" and s.twofactor_api_key:
        return p
    if p == "msg91" and s.msg91_auth_key and s.msg91_template_id:
        return p
    if p == "twilio" and s.twilio_account_sid and s.twilio_auth_token and s.twilio_from:
        return p
    return "console"


async def send_otp(phone: str, code: str) -> bool:
    s = get_settings()
    p = provider()
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            if p == "2factor":
                url = f"https://2factor.in/API/V1/{s.twofactor_api_key}/SMS/+91{phone}/{code}"
                if s.twofactor_template:
                    url += f"/{s.twofactor_template}"
                r = await client.get(url)
                ok = r.status_code < 300 and (r.json() or {}).get("Status") == "Success"
            elif p == "msg91":
                r = await client.post("https://control.msg91.com/api/v5/otp",
                                      params={"template_id": s.msg91_template_id, "mobile": f"91{phone}", "otp": code},
                                      headers={"authkey": s.msg91_auth_key})
                ok = r.status_code < 300
            elif p == "twilio":
                r = await client.post(f"https://api.twilio.com/2010-04-01/Accounts/{s.twilio_account_sid}/Messages.json",
                                      data={"To": f"+91{phone}", "From": s.twilio_from,
                                            "Body": f"{code} is your BOS sign-in code. It expires in {s.otp_ttl_seconds // 60} minutes."},
                                      auth=(s.twilio_account_sid, s.twilio_auth_token))
                ok = r.status_code < 300
            else:
                shown = "******" if s.is_prod else code
                log.warning("OTP for %s****%s is %s (console provider: no SMS sent)", phone[:2], phone[-2:], shown)
                return False
    except (httpx.HTTPError, ValueError) as e:
        log.error("%s send failed: %s", p, e)
        return False
    if not ok:
        log.error("%s send failed: %s %s", p, r.status_code, r.text[:200])
    return ok
