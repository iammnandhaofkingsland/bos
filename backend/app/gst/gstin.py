"""GSTIN and state codes.

A GSTIN is 15 characters: 2-digit state code, the holder's 10-character PAN, an entity number (1-9, A-Z),
the letter Z, and a check character computed with the Luhn mod-36 algorithm over the first 14."""
from __future__ import annotations

import re

CHARS = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
PATTERN = re.compile(r"^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$")

STATES = {
    "01": "Jammu and Kashmir", "02": "Himachal Pradesh", "03": "Punjab", "04": "Chandigarh", "05": "Uttarakhand",
    "06": "Haryana", "07": "Delhi", "08": "Rajasthan", "09": "Uttar Pradesh", "10": "Bihar", "11": "Sikkim",
    "12": "Arunachal Pradesh", "13": "Nagaland", "14": "Manipur", "15": "Mizoram", "16": "Tripura", "17": "Meghalaya",
    "18": "Assam", "19": "West Bengal", "20": "Jharkhand", "21": "Odisha", "22": "Chhattisgarh", "23": "Madhya Pradesh",
    "24": "Gujarat", "26": "Dadra and Nagar Haveli and Daman and Diu", "27": "Maharashtra", "29": "Karnataka",
    "30": "Goa", "31": "Lakshadweep", "32": "Kerala", "33": "Tamil Nadu", "34": "Puducherry",
    "35": "Andaman and Nicobar Islands", "36": "Telangana", "37": "Andhra Pradesh", "38": "Ladakh", "97": "Other Territory",
}
# Quarterly (QRMP) GSTR-3B falls on the 22nd for these states/UTs and on the 24th for the rest.
QRMP_22 = {"22", "23", "24", "26", "27", "29", "30", "32", "33", "36", "37", "34", "35", "31"}


def check_char(first14: str) -> str:
    factor, total = 2, 0
    for ch in reversed(first14):
        code = CHARS.index(ch) * factor
        factor = 1 if factor == 2 else 2
        total += code // 36 + code % 36
    return CHARS[(36 - total % 36) % 36]


def clean(value: str | None) -> str:
    return re.sub(r"[\s-]", "", (value or "")).upper()


def validate(value: str | None) -> tuple[bool, str]:
    """(ok, reason). Reason is a short English sentence for the screen when not ok."""
    g = clean(value)
    if len(g) != 15:
        return False, "A GSTIN has 15 characters."
    if not PATTERN.match(g):
        return False, "This does not look like a GSTIN (2 digits, 10-character PAN, a number, Z, a check character)."
    if g[:2] not in STATES:
        return False, f"{g[:2]} is not a state code."
    if check_char(g[:14]) != g[14]:
        return False, "The last character does not match. Check for a typing mistake."
    return True, ""


def state_of(value: str | None) -> str | None:
    g = clean(value)
    return g[:2] if len(g) >= 2 and g[:2] in STATES else None
