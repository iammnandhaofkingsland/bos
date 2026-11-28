"""Read a UPI payment out of a bank SMS or a merchant-app notification.

Only money coming IN is read. Everything else returns None and is never stored: OTPs, debits, balances,
promotions, personal messages. The text is masked before it is kept (account numbers, phone numbers and
balances removed), so BOS holds only what a payment needs: amount, who paid, the UPI reference, time.

Formats differ by bank and change over time, so the parser works on patterns, not on fixed templates:
amount after ₹/Rs/INR, a credit word, a payer after "from/by/trf from" or inside "UPI/…/NAME", a 10-16 digit
reference. tests/test_payments.py holds samples from the common Indian banks and merchant apps."""
from __future__ import annotations

import hashlib
import re
from dataclasses import asdict, dataclass

# words that mean money came in / went out
CREDIT = re.compile(r"\b(credited|credit(?:ed)? of|received|deposited|added to|has paid|paid you|sent you|cr\.?)\b|\bcredit\b", re.I)
DEBIT = re.compile(r"\b(debited|debit(?:ed)? of|spent|withdrawn|paid to|sent to|transferred to|dr\.?)\b", re.I)
NEVER = re.compile(r"\b(otp|one[- ]time password|verification code|do not share|don't share|cvv|pin\b|password|"
                   r"request(?:ed)? (?:money|payment)|collect request|is requesting|due date|emi|bill (?:of|for)|"
                   r"loan|offer|cashback offer|win|lottery|reward points)\b", re.I)
AMOUNT = re.compile(r"(?:₹|\brs\.?|\binr)\s*([0-9][0-9,]*(?:\.[0-9]{1,2})?)", re.I)
BALANCE = re.compile(r"(?:avl\.?|available|avail\.?|clear|closing|total|a/c)?\s*bal(?:ance)?\.?\s*(?:is|:|-)?\s*(?:₹|rs\.?|inr)?\s*[0-9][0-9,]*(?:\.[0-9]{1,2})?", re.I)
REF = re.compile(r"(?:upi\s*(?:ref|txn|transaction)?\s*(?:no|id|number)?|ref(?:erence)?\s*(?:no|number|id)?|refno|rrn|utr|txn\s*(?:id|no)?|transaction\s*id)"
                 r"[\s:.#-]*([0-9]{10,16})", re.I)
REF_ANY = re.compile(r"(?<![0-9])([0-9]{12})(?![0-9])")
VPA = re.compile(r"\b([a-z0-9._-]{2,64}@[a-z][a-z0-9]{1,30})\b", re.I)
ACCT = re.compile(r"(?:a/?c|acct|account|ac)\.?\s*(?:no\.?|number)?\s*[:\-]?\s*[x*.\s]*([0-9]{3,6})\b", re.I)
PHONE = re.compile(r"(?<![0-9])(?:\+?91[\s-]?)?[6-9][0-9]{9}(?![0-9])")
NAME = r"([A-Za-z][A-Za-z.'&]*(?:\s+[A-Za-z][A-Za-z.'&]*){0,4})"
PAYER_PATTERNS = [
    re.compile(r"UPI/(?:P2[AM]|CR|DR)?/?[0-9]{6,}/" + NAME + r"(?=/|\s|$|\.)", re.I),                  # Axis, IDFC: UPI/P2M/433.../RAMESH KUMAR/
    re.compile(r"trf\s+from\s+" + NAME + r"(?=\s+(?:ref|refno|upi|on|via)\b|[.,;]|$)", re.I),            # SBI
    re.compile(r"[;:]\s*" + NAME + r"\s+credited\b", re.I),                                               # ICICI: ...; RAMESH KUMAR credited
    re.compile(r"(?:received|paid|got)\s+(?:₹|rs\.?|inr)\s*[0-9][0-9,.]*\s+from\s+" + NAME +              # merchant apps
               r"(?=\s+(?:via|on|through|to|in|at|for|using|upi|ref)\b|[.,!;(]|$)", re.I),
    re.compile(r"\b" + NAME + r"\s+(?:has\s+)?(?:paid|sent)\s+(?:you\s+)?(?:₹|rs\.?|inr)", re.I),          # "Ramesh paid you ₹500"
    re.compile(r"\bfrom\s+(?!a/?c\b|vpa\b|upi\b|your\b|account\b|bank\b)" + NAME +
               r"(?=\s+(?:via|on|through|to|in|at|ref|upi|vpa|a/c)\b|[.,;(]|$)", re.I),
    re.compile(r"\bby\s+(?!upi\b|a/?c\b|vpa\b|imps\b|neft\b|cash\b|transfer\b|rs\b)" + NAME +
               r"(?=\s+(?:via|on|through|ref|upi)\b|[.,;(]|$)", re.I),
]
NOT_NAMES = {"upi", "imps", "neft", "rtgs", "vpa", "a/c", "your", "bank", "account", "the", "via", "ref", "you", "us", "merchant",
             "paytm", "phonepe", "google pay", "gpay", "bharatpe", "qr", "customer", "a customer", "linked", "rs", "inr", "on"}
STOP_WORDS = {"via", "on", "through", "to", "in", "at", "for", "using", "from", "by", "with", "and", "is", "has", "was", "credited", "received", "paid", "sent"}
SETTLEMENT = re.compile(r"\b(settle(?:ment|d)?|payout|bulk credit|batch)\b|\b(?:neft|imps)\b.*\b(phonepe|paytm|bharatpe|razorpay|pine ?labs|"
                        r"one97|ezetap|cashfree|google)\b", re.I)
PROVIDERS = [("phonepe", r"phone\s?pe"), ("paytm", r"paytm|one97"), ("gpay", r"google\s?pay|gpay|g pay"), ("bharatpe", r"bharat\s?pe"),
             ("amazonpay", r"amazon\s?pay"), ("razorpay", r"razorpay"), ("pinelabs", r"pine\s?labs"), ("mobikwik", r"mobikwik"),
             ("cred", r"\bcred\b"), ("bhim", r"\bbhim\b")]
BANKS = {"SBI": "SBI", "HDFC": "HDFC Bank", "ICICI": "ICICI Bank", "AXIS": "Axis Bank", "KOTAK": "Kotak Bank", "KOTAKB": "Kotak Bank",
         "CANARA": "Canara Bank", "CANBNK": "Canara Bank", "BOB": "Bank of Baroda", "BOBTXN": "Bank of Baroda", "PNB": "PNB",
         "UNION": "Union Bank", "UBOI": "Union Bank", "INDUS": "IndusInd Bank", "IDFC": "IDFC First Bank", "YES": "Yes Bank",
         "FED": "Federal Bank", "FEDBNK": "Federal Bank", "IOB": "Indian Overseas Bank", "INDBNK": "Indian Bank", "CBI": "Central Bank",
         "BOI": "Bank of India", "AUBANK": "AU Bank", "KVB": "Karur Vysya Bank", "CUB": "City Union Bank", "TMB": "TMB",
         "SIB": "South Indian Bank", "PAYTMB": "Paytm Payments Bank", "AIRBNK": "Airtel Payments Bank", "IPPB": "IPPB",
         "EQUITAS": "Equitas", "UJJIVN": "Ujjivan", "KARNATAKA": "Karnataka Bank", "KBL": "Karnataka Bank"}


@dataclass
class Payment:
    amount: float
    payer_name: str | None
    payer_vpa: str | None
    ref: str | None
    account_last4: str | None
    bank: str | None
    provider: str | None          # phonepe, paytm, … for merchant apps
    kind: str                     # bank | merchant | settlement
    masked: str                   # the message with private numbers removed
    fingerprint: str              # stable id for duplicates

    def to_dict(self) -> dict:
        return asdict(self)


def _clean_name(raw: str | None) -> str | None:
    if not raw:
        return None
    words = []
    for w in re.sub(r"\s+", " ", raw).split():
        lw = w.lower().strip(".,'&-")
        if lw in STOP_WORDS or lw.startswith(("ref", "upi")):
            break                                               # "SURESH BABU via PhonePe" -> "SURESH BABU"
        if lw and lw not in NOT_NAMES:
            words.append(w.strip(".,'&-"))
    name = " ".join(words[:4])
    if len(name) < 2 or name.lower() in NOT_NAMES or re.fullmatch(r"[x*\d\s]+", name, re.I):
        return None
    if name.isupper() or name.islower():                       # "KAVYA RAO" -> "Kavya Rao"
        return " ".join(w.capitalize() for w in name.split())
    return " ".join(w if (w.isupper() and len(w) <= 3) else w[:1].upper() + w[1:] for w in name.split())


def _bank(sender: str | None, text: str) -> str | None:
    s = (sender or "").upper()
    code = s.split("-")[-1] if "-" in s else s
    for k in sorted(BANKS, key=len, reverse=True):
        if k in code:
            return BANKS[k]
    for k, v in BANKS.items():
        if len(k) >= 3 and re.search(rf"\b{k}\b(?:\s+bank)?", text, re.I) and k not in ("YES", "FED", "CUB", "TMB"):
            return v
    m = re.search(r"\b([A-Z][A-Za-z]+(?:\s[A-Z][A-Za-z]+)?\sBank)\b", text)
    return m.group(1) if m else None


def mask(text: str) -> str:
    t = BALANCE.sub("[balance hidden]", text)
    t = re.sub(r"(?:a/?c|acct|account)\.?\s*(?:no\.?)?\s*[:\-]?\s*[x*.\s]*([0-9]{3,6})", lambda m: "a/c XX" + m.group(1)[-4:], t, flags=re.I)
    t = PHONE.sub("[phone]", t)
    t = re.sub(r"(?:call|sms|block|dial)[^.]*\.?", "", t, flags=re.I)        # helpline tails
    return re.sub(r"\s+", " ", t).strip()[:400]


def parse(text: str, sender: str | None = None, source: str | None = None) -> Payment | None:
    """source: 'sms' (bank or merchant SMS), 'notification' (merchant app), or None (pasted)."""
    if not text or len(text) > 1200:
        return None
    t = re.sub(r"\s+", " ", text).strip()
    if NEVER.search(t):
        return None
    credit, debit = CREDIT.search(t), DEBIT.search(t)
    if not credit or (debit and debit.start() < credit.start()):
        return None                                            # a debit, or "debited … credited to someone else"
    body = BALANCE.sub(" ", t)
    amounts = [float(a.replace(",", "")) for a in AMOUNT.findall(body)]
    amounts = [a for a in amounts if 0 < a < 10_000_000]
    if not amounts:
        return None
    amount = amounts[0]
    vpa = next((v for v in VPA.findall(t) if not v.lower().endswith(("@gmail", "@yahoo"))), None)
    payer = None
    for pat in PAYER_PATTERNS:
        m = pat.search(body)
        if m:
            cand = _clean_name(m.group(1))
            if cand and "@" not in cand and not CREDIT.fullmatch(cand.lower()):
                payer = cand
                break
    refm = REF.search(t) or REF_ANY.search(t)
    ref = refm.group(1) if refm else None
    acct = ACCT.search(t)
    low = t.lower()
    provider = next((p for p, rx in PROVIDERS if re.search(rx, low)), None)
    bank = _bank(sender, t)
    if SETTLEMENT.search(t) and (provider or "settle" in low):
        kind = "settlement"
    elif source == "notification" or (provider and not acct and not bank):
        kind = "merchant"
    else:
        kind = "bank"
    if payer and provider and payer.lower().replace(" ", "") in (provider, "phonepe", "paytm", "googlepay", "bharatpe"):
        payer = None
    key = ref or f"{amount:.2f}|{(payer or vpa or '').lower()}|{t[:60].lower()}"
    fp = hashlib.sha256(f"{kind}|{key}".encode()).hexdigest()[:32]
    return Payment(amount=round(amount, 2), payer_name=payer, payer_vpa=vpa.lower() if vpa else None, ref=ref,
                   account_last4=acct.group(1)[-4:] if acct else None, bank=bank, provider=provider, kind=kind,
                   masked=mask(t), fingerprint=fp)
