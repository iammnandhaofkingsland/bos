"""GST facts BOS relies on, kept in one place so they are easy to update when the law changes.
Sources and dates are in the GST guide (BOS_GST_Filing_Guide.docx, references)."""
from __future__ import annotations

import calendar
from datetime import date, timedelta
from decimal import Decimal

from app.gst.gstin import QRMP_22

RATE_CHANGE = date(2025, 9, 22)           # GST 2.0: 12% and 28% slabs removed; 5%, 18% and 40% remain
RATES_NOW = (Decimal("0"), Decimal("0.25"), Decimal("3"), Decimal("5"), Decimal("18"), Decimal("40"))
RATES_BEFORE = (Decimal("0"), Decimal("0.25"), Decimal("3"), Decimal("5"), Decimal("12"), Decimal("18"), Decimal("28"))
B2CL_LIMIT = Decimal("100000")            # inter-state sale to an unregistered buyer above this is reported invoice-wise
COMPOSITION = {"trader": Decimal("1"), "manufacturer": Decimal("1"), "restaurant": Decimal("5"), "service": Decimal("6")}


def allowed_rates(on: date) -> tuple[Decimal, ...]:
    return RATES_NOW if on >= RATE_CHANGE else RATES_BEFORE


def hsn_digits(aato: str) -> int:
    """Minimum HSN length in GSTR-1 Table 12: 4 digits up to ₹5 crore turnover, 6 above."""
    return 6 if aato == "above5cr" else 4


# A starting point for common items. BOS shows these as suggestions only: the owner (or their accountant)
# confirms the HSN and rate for the exact product, because rates depend on packing, price band and brand.
HSN_SUGGEST = [
    ("onion", "0703", 0, "Onions, fresh"),
    ("potato", "0701", 0, "Potatoes, fresh"),
    ("tomato vegetable vegetables", "0702", 0, "Tomatoes and fresh vegetables"),
    ("egg eggs", "0407", 0, "Eggs"),
    ("salt", "2501", 0, "Salt"),
    ("dal toor moong urad chana pulses", "0713", 5, "Pulses (dal), pre-packed and labelled (loose is 0%)"),
    ("rice", "1006", 5, "Rice, pre-packed and labelled (loose rice is 0%)"),
    ("atta wheat flour", "1101", 5, "Wheat flour (atta), pre-packed and labelled"),
    ("sugar", "1701", 5, "Sugar"),
    ("oil edible sunflower groundnut", "1512", 5, "Edible oil"),
    ("tea", "0902", 5, "Tea"),
    ("coffee", "0901", 5, "Coffee"),
    ("milk", "0401", 0, "Fresh milk"),
    ("ghee butter", "0405", 5, "Ghee, butter"),
    ("biscuit", "1905", 5, "Biscuits"),
    ("namkeen bhujia snacks", "2106", 5, "Namkeen, bhujia"),
    ("chocolate", "1806", 5, "Chocolates"),
    ("soft drink cola aerated", "2202", 40, "Aerated drinks with added sugar"),
    ("soap", "3401", 5, "Toilet soap"),
    ("shampoo hair oil", "3305", 5, "Shampoo, hair oil"),
    ("toothpaste", "3306", 5, "Toothpaste"),
    ("medicine tablet syrup", "3004", 5, "Medicines (most)"),
    ("notebook", "4820", 0, "Exercise books, notebooks"),
    ("shoe footwear chappal", "6403", 5, "Footwear up to ₹2,500 a pair"),
    ("shirt saree garment cloth", "6205", 5, "Garments up to ₹2,500 a piece"),
    ("cement", "2523", 18, "Cement"),
    ("mobile phone", "8517", 18, "Mobile phones"),
    ("tv television", "8528", 18, "Televisions"),
    ("furniture chair table", "9403", 18, "Furniture"),
    ("spare part auto", "8708", 18, "Motor vehicle parts"),
    ("repair service", "9987", 18, "Repair and maintenance services (SAC)"),
    ("restaurant meal food", "9963", 5, "Restaurant service without ITC (SAC)"),
]

UQC = {"kg": "KGS", "kgs": "KGS", "g": "GMS", "gm": "GMS", "l": "LTR", "litre": "LTR", "ltr": "LTR", "ml": "MLT",
       "pcs": "PCS", "pc": "PCS", "nos": "NOS", "box": "BOX", "dozen": "DOZ", "doz": "DOZ", "m": "MTR", "metre": "MTR",
       "bag": "BAG", "pack": "PAC", "packet": "PAC", "bottle": "BTL", "ton": "TON", "tonne": "TON", "quintal": "QTL",
       "pair": "PRS", "set": "SET", "roll": "ROL", "bundle": "BDL", "can": "CAN", "trip": "OTH"}


def uqc(unit: str | None) -> str:
    return UQC.get((unit or "").lower(), "OTH")


def suggest(name: str) -> list[dict]:
    words = set((name or "").lower().split())
    out = []
    for keys, hsn, rate, desc in HSN_SUGGEST:
        if words & set(keys.split()) or any(k in (name or "").lower() for k in keys.split() if len(k) > 4):
            out.append({"hsn": hsn, "rate": rate, "desc": desc})
    return out[:3]


# --------------------------------------------------------------------------- periods and due dates
def month_period(d: date) -> str:
    return f"{d.year:04d}-{d.month:02d}"


def quarter_period(d: date) -> str:
    q = (d.month - 1) // 3 + 1
    return f"{d.year:04d}-Q{q}"


def bounds(period: str) -> tuple[date, date]:
    """First day and the day after the last day of a period like 2026-10 or 2026-Q3 (calendar quarters)."""
    y = int(period[:4])
    if "Q" in period:
        q = int(period[-1])
        start = date(y, 3 * (q - 1) + 1, 1)
        end_m = 3 * q
        return start, date(y + (end_m == 12), (end_m % 12) + 1, 1)
    m = int(period[5:7])
    return date(y, m, 1), date(y + (m == 12), m % 12 + 1, 1)


def fp(period: str) -> str:
    """GSTN's return period, MMYYYY (for a quarter: its last month)."""
    start, end = bounds(period)
    last = end - timedelta(days=1)
    return f"{last.month:02d}{last.year:04d}"


def label(period: str) -> str:
    start, end = bounds(period)
    last = end - timedelta(days=1)
    if "Q" in period:
        return f"{calendar.month_abbr[start.month]}–{calendar.month_abbr[last.month]} {last.year}"
    return f"{calendar.month_name[start.month]} {start.year}"


def financial_year(d: date) -> str:
    y = d.year if d.month >= 4 else d.year - 1
    return f"{y % 100:02d}-{(y + 1) % 100:02d}"


def due_date(form: str, period: str, state: str | None) -> date:
    _, end = bounds(period)          # first day of the month after the period
    if form == "GSTR1":
        return end.replace(day=13 if "Q" in period else 11)
    if form == "IFF":
        return end.replace(day=13)
    if form == "GSTR3B":
        if "Q" in period:
            return end.replace(day=22 if (state or "") in QRMP_22 else 24)
        return end.replace(day=20)
    if form == "CMP08":
        return end.replace(day=18)
    return end.replace(day=20)


def due_periods(today: date, frequency: str, scheme: str) -> list[tuple[str, str]]:
    """The returns that fall due for the period that has just ended: [(form, period), ...]."""
    last = today.replace(day=1) - timedelta(days=1)
    if scheme == "composition":
        return [("CMP08", quarter_period(last))] if last.month in (3, 6, 9, 12) else []
    if frequency == "quarterly":
        if last.month in (3, 6, 9, 12):
            p = quarter_period(last)
            return [("GSTR1", p), ("GSTR3B", p)]
        return [("IFF", month_period(last))]
    p = month_period(last)
    return [("GSTR1", p), ("GSTR3B", p)]
