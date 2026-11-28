"""Who actually talks to the GST system.

An app cannot file returns on the GST portal by itself. Filing goes through a GST Suvidha Provider (GSP), a
company licensed by GSTN to use its APIs. The taxpayer allows it once on gst.gov.in (My Profile → Manage API
Access → Enable API Request: Yes, choose the GSP and a duration). After that every filing works like this:

  1. ask GSTN, through the GSP, to send an OTP to the taxpayer's registered mobile  (session OTP)
  2. the owner reads the OTP to BOS                                                  (this is the approval)
  3. save the return data, submit/proceed, then file with EVC (another OTP)         -> ARN

BOS keeps this behind one small interface so the GSP can be changed without touching the rest of the code.

* SandboxProvider: the default. It does everything except contact the GST system: the OTP is shown on screen
  and the ARN starts with "SBX". Use it for demos and tests. Nothing it "files" is real.
* GspProvider: calls your GSP's REST API. Every GSP names its endpoints differently, so the paths are in one
  table (PATHS) to be filled from your GSP's documentation; the credentials come from backend/.env or Secret Manager.
"""
from __future__ import annotations

import random
import string
from datetime import datetime, timezone

import httpx

from app.config import get_settings


class FilingError(Exception):
    """The GST system or the GSP refused. The message is shown to the owner."""


class WrongCode(FilingError):
    """The OTP was wrong or expired. The owner can try again; the return stays approved."""


class Provider:
    name = "base"
    real = False

    async def request_otp(self, gstin: str, username: str) -> dict: ...
    async def verify_otp(self, gstin: str, username: str, otp: str) -> dict: ...
    async def save(self, gstin: str, form: str, fp: str, payload: dict) -> dict: ...
    async def cash_balance(self, gstin: str) -> dict: ...
    async def request_evc(self, gstin: str, form: str, fp: str) -> dict: ...
    async def file(self, gstin: str, form: str, fp: str, payload: dict, otp: str) -> dict: ...


class SandboxProvider(Provider):
    """Behaves like the real flow, end to end, without leaving BOS. Practice code: 575757."""
    name = "sandbox"
    real = False
    CODE = "575757"

    def __init__(self) -> None:
        self.cash: dict[str, float] = {}

    async def request_otp(self, gstin, username):
        return {"sent": True, "practice_code": self.CODE, "to": "registered mobile (practice)"}

    async def verify_otp(self, gstin, username, otp):
        if otp.strip() != self.CODE:
            raise WrongCode("That code is not right. In practice mode the code is 575757.")
        return {"session": "sbx-" + "".join(random.choices(string.ascii_lowercase, k=8))}

    async def save(self, gstin, form, fp, payload):
        return {"reference": "SBXREF" + "".join(random.choices(string.digits, k=8))}

    async def cash_balance(self, gstin):
        return dict(self.cash.get(gstin) or {"igst": 0.0, "cgst": 0.0, "sgst": 0.0})

    def fund(self, gstin: str, amounts: dict) -> None:
        """Practice only: pretend a challan was paid into the cash ledger."""
        cur = self.cash.setdefault(gstin, {"igst": 0.0, "cgst": 0.0, "sgst": 0.0})
        for k in cur:
            cur[k] = round(cur[k] + float(amounts.get(k, 0)), 2)

    async def request_evc(self, gstin, form, fp):
        return {"sent": True, "practice_code": self.CODE}

    async def file(self, gstin, form, fp, payload, otp):
        if otp.strip() != self.CODE:
            raise WrongCode("That code is not right. In practice mode the code is 575757.")
        now = datetime.now(timezone.utc)
        arn = f"SBX{gstin[:2]}{now:%m%y}" + "".join(random.choices(string.digits + string.ascii_uppercase, k=7))
        return {"arn": arn, "filed_at": now.isoformat()}


class GspProvider(Provider):
    """Your GSP's API. Fill PATHS (and, if needed, the body shapes in _post) from the GSP's documentation."""
    name = "gsp"
    real = True
    PATHS = {
        "otp": "/taxpayer/otp/request",
        "auth": "/taxpayer/otp/verify",
        "save": "/returns/{form}/save",
        "cash": "/ledgers/cash/balance",
        "evc": "/returns/{form}/evc/otp",
        "file": "/returns/{form}/file",
    }

    def __init__(self) -> None:
        s = get_settings()
        if not (s.gsp_base_url and s.gsp_api_key):
            raise FilingError("GST filing partner is not set up (GSP_BASE_URL and GSP_API_KEY).")
        self.base, self.key, self.secret = s.gsp_base_url.rstrip("/"), s.gsp_api_key, s.gsp_api_secret
        self.session: dict[str, str] = {}

    async def _post(self, path: str, body: dict) -> dict:
        headers = {"x-api-key": self.key, "x-api-secret": self.secret or "", "content-type": "application/json"}
        async with httpx.AsyncClient(timeout=60) as c:
            r = await c.post(self.base + path, json=body, headers=headers)
        try:
            data = r.json()
        except ValueError:
            data = {"message": r.text[:300]}
        if r.status_code >= 400 or data.get("status") in ("error", 0, "0"):
            msg = str(data.get("message") or data.get("error") or "")
            if "otp" in msg.lower():
                raise WrongCode(msg)
            raise FilingError(str(data.get("message") or data.get("error") or f"GSP error {r.status_code}"))
        return data

    async def request_otp(self, gstin, username):
        await self._post(self.PATHS["otp"], {"gstin": gstin, "username": username})
        return {"sent": True, "to": "your GST-registered mobile"}

    async def verify_otp(self, gstin, username, otp):
        d = await self._post(self.PATHS["auth"], {"gstin": gstin, "username": username, "otp": otp})
        self.session[gstin] = d.get("session") or d.get("auth_token") or ""
        return d

    async def save(self, gstin, form, fp, payload):
        return await self._post(self.PATHS["save"].format(form=form.lower()), {"gstin": gstin, "ret_period": fp, "data": payload,
                                                                               "session": self.session.get(gstin)})

    async def cash_balance(self, gstin):
        d = await self._post(self.PATHS["cash"], {"gstin": gstin, "session": self.session.get(gstin)})
        return {k: float(d.get(k, 0)) for k in ("igst", "cgst", "sgst")}

    async def request_evc(self, gstin, form, fp):
        await self._post(self.PATHS["evc"].format(form=form.lower()), {"gstin": gstin, "ret_period": fp, "session": self.session.get(gstin)})
        return {"sent": True}

    async def file(self, gstin, form, fp, payload, otp):
        d = await self._post(self.PATHS["file"].format(form=form.lower()), {"gstin": gstin, "ret_period": fp, "evc_otp": otp,
                                                                             "data": payload, "session": self.session.get(gstin)})
        if not d.get("arn"):
            raise FilingError("The GST system did not return an ARN. Check the return on gst.gov.in before trying again.")
        return d


_SANDBOX = SandboxProvider()


def get_provider() -> Provider:
    return GspProvider() if get_settings().gst_provider == "gsp" else _SANDBOX
