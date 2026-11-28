"""Resolver: ground what was understood in this business's real data.

'Ramesh' -> Ramesh Kumar (customer #…), 'cement' -> UltraTech Cement 50kg at ₹420/bag,
'KA 01 AB 1234' -> vehicle + its open trip, 'export order' -> production order PO-…
Nothing is written here; new parties/items are only *proposed* and created at execution time."""
from __future__ import annotations

import re
import uuid

from rapidfuzz import fuzz
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.i18n.lexicon import ALIAS_INDEX, UNITS
from app.models import Item, Party, ProductionOrder, Trip, Vehicle
from app.nlu.schema import ParsedAction
from app.nlu.translit import name_to_latin

WRITE_TYPES = {"sale", "purchase", "expense", "payment_in", "payment_out", "order", "production", "shipment", "stock_adjust"}
B2B_TYPES = {"construction", "wholesale", "medical", "textile", "manufacturing", "logistics", "services"}


def match_key(s: str) -> str:
    s = name_to_latin(s) if any(ord(c) >= 0x0900 for c in s) else s
    s = s.lower().replace("&", " and ")
    s = re.sub(r"[^a-z0-9 ]+", " ", s)
    s = s.replace("aa", "a").replace("ee", "i").replace("oo", "u")
    return re.sub(r"\s+", " ", s).strip()


# Words that say what kind of business a party is, not which one. "Prakash Constructions" and
# "Sri Sai Constructions" share a word but are different firms, so these never count as a match.
GENERIC = {"construction", "constructions", "builders", "trader", "traders", "trading", "enterprise", "enterprises",
           "store", "stores", "distributor", "distributors", "agency", "agencies", "industries", "industry", "pvt", "ltd",
           "private", "limited", "and", "co", "company", "brothers", "bros", "sons", "export", "exports", "mart",
           "medical", "medicals", "pharma", "textile", "textiles", "logistics", "transport", "roadways", "steel",
           "hardware", "kirana", "general", "the", "shop", "center", "centre", "works", "infra", "group"}


def phonetic(k: str) -> str:
    """Tamil writes Gupta as குப்தா (Kupta) and Traders as டிரேடர்ஸ் (Tiretars): compare names by sound."""
    # English spelling vs the way an Indian script writes the sound: Life ~ ലൈഫ് (Laiph), Care ~ കെയർ (Keyar)
    k = " ".join(w[:-1] if len(w) > 3 and w.endswith("e") and not w.endswith("ee") else w for w in k.split())
    k = re.sub(r"(.)\1+", r"\1", k)
    for a, b in (("gh", "k"), ("kh", "k"), ("g", "k"), ("dh", "t"), ("th", "t"), ("d", "t"), ("bh", "p"), ("ph", "p"), ("f", "p"),
                 ("b", "p"), ("v", "w"), ("sh", "s"), ("z", "s"), ("j", "ch"), ("ch", "\x00"), ("c", "k"), ("\x00", "ch"),
                 ("ai", "i"), ("ay", "i"), ("e", "i"), ("o", "u"), ("y", "i")):
        k = k.replace(a, b)
    return re.sub(r"(.)\1+", r"\1", k)


def _core(k: str) -> str:
    return " ".join(w for w in k.split() if w not in GENERIC)


def _score(spoken: str, name: str, aliases: list[str]) -> float:
    k, nk = match_key(spoken), match_key(name)
    if not k:
        return 0.0
    if k == nk or k in {match_key(a) for a in aliases or []}:
        return 100.0
    score = max(fuzz.ratio(k, nk), fuzz.token_sort_ratio(k, nk))
    pk, pn = phonetic(k), phonetic(nk)
    if pk == pn:
        score = max(score, 96.0)
    elif set(pk.split()) and set(pk.split()) <= set(pn.split()):
        score = max(score, 88.0)
    else:
        score = max(score, fuzz.token_sort_ratio(pk, pn) - 4)
    kt, nt = set(k.split()), set(nk.split())
    if kt and kt <= nt:
        score = max(score, 90.0)
    for a in aliases or []:
        ak = match_key(a)
        if ak and fuzz.ratio(k, ak) >= 90:
            score = max(score, 92.0)
    ck, cn = _core(k), _core(nk)
    if ck and cn and not set(ck.split()) <= set(cn.split()) and max(fuzz.ratio(ck, cn), fuzz.partial_ratio(ck, cn) if min(len(ck), len(cn)) >= 4 else 0) < 75:
        score = min(score, 60.0)       # the distinctive part of the name differs: a different party
    elif not ck and cn:
        score = min(score, 80.0)       # only "Constructions" was said: ask which one
    return float(score)


async def resolve_party(session: AsyncSession, bid: uuid.UUID, spoken: str | None, prefer_kind: str,
                        native: str | None = None) -> dict | None:
    if not spoken or not spoken.strip():
        return None
    name = name_to_latin(spoken.strip())
    parties = (await session.execute(select(Party).where(Party.business_id == bid))).scalars().all()
    best, best_score = None, 0.0
    for p in parties:
        s = _score(name, p.name, p.aliases)
        if p.kind == prefer_kind:
            s += 2
        if s > best_score:
            best, best_score = p, s
    if best and best_score >= 88:
        return {"id": str(best.id), "name": best.name, "spoken": name, "new": False, "kind": best.kind,
                "balance": float(best.balance or 0), "phone": best.phone, "score": round(best_score)}
    if best and best_score >= 76:
        return {"id": str(best.id), "name": best.name, "spoken": name, "new": False, "kind": best.kind,
                "balance": float(best.balance or 0), "phone": best.phone, "score": round(best_score), "ambiguous": True}
    if native:                                # matched by its own spelling next time, too
        for p in parties:
            if native.lower() in [a.lower() for a in (p.aliases or [])] or p.name == native:
                return {"id": str(p.id), "name": p.name, "spoken": name, "new": False, "kind": p.kind,
                        "balance": float(p.balance or 0), "phone": p.phone, "score": 100}
    pretty = " ".join(w if w.isupper() else w[:1].upper() + w[1:] for w in name.split())
    return {"id": None, "name": native or pretty, "spoken": name, "new": True, "kind": prefer_kind, "balance": 0.0, "score": 0,
            "native": native}


async def resolve_item(items: list[Item], spoken: str, unit: str | None) -> tuple[Item | None, float]:
    canonical = ALIAS_INDEX.get(spoken.lower().strip())
    best, best_score = None, 0.0
    for it in items:
        s = _score(spoken, it.name, it.aliases)
        if canonical:
            s = max(s, _score(canonical, it.name, it.aliases))
        if unit and it.unit == unit:
            s += 3
        if s > best_score:
            best, best_score = it, s
    if best and best_score >= 78:
        return best, best_score
    # Indian scripts glue endings onto a word ("ச் அரிசியும்"): an item whose name or alias sits inside
    # what was said is that item, as long as only one item fits
    if any(ord(c) >= 0x0900 for c in spoken):
        hits = []
        for it in items:
            names = [it.name, *(it.aliases or [])]
            if canonical:
                names.append(canonical)
            if any(len(n) >= 3 and not n.isascii() and n in spoken for n in names) or \
                    (canonical and canonical.lower() == it.name.lower()):
                hits.append(it)
        if len(hits) == 1:
            return hits[0], 85.0
    return None, best_score


def norm_unit(u: str | None) -> str | None:
    if not u:
        return None
    return UNITS.get(u.lower(), u.lower())


# how many of the item's unit one spoken unit makes: "1 dozen eggs" with eggs kept in pieces is 12 pieces
UNIT_FACTOR = {("dozen", "pcs"): 12.0, ("pcs", "dozen"): 1 / 12, ("g", "kg"): 0.001, ("kg", "g"): 1000.0,
               ("ml", "l"): 0.001, ("l", "ml"): 1000.0, ("quintal", "kg"): 100.0, ("kg", "quintal"): 0.01,
               ("ton", "kg"): 1000.0, ("kg", "ton"): 0.001, ("ton", "quintal"): 10.0, ("quintal", "ton"): 0.1}


MEASURES = {"g", "kg", "ml", "l", "quintal", "ton", "m"}


def convert_qty(qty: float | None, spoken: str | None, item_unit: str | None) -> float | None:
    if qty is None or not spoken or not item_unit or spoken == item_unit:
        return qty
    f = UNIT_FACTOR.get((spoken, item_unit))
    return round(qty * f, 3) if f else qty


def price_lines(lines: list[dict], stated_total: float | None) -> float | None:
    """Fill line amounts from speech or catalogue; reconcile with a stated total."""
    for ln in lines:
        if ln.get("qty") is None:
            ln["amount"] = None
            if ln.get("spoken_amount") is not None and ln.get("service"):
                ln["amount"] = round(ln["spoken_amount"], 2)     # a job is one job: the amount said is its price
                ln["qty"] = 1.0
                ln["unit_price"] = ln["amount"]
            elif ln.get("spoken_amount") is not None and ln.get("catalog_price"):
                ln["amount"] = round(ln["spoken_amount"], 2)
                ln["qty"] = round(ln["amount"] / ln["catalog_price"], 2)
                ln["unit_price"] = ln["catalog_price"]
            continue
        if ln.get("spoken_amount") is not None:
            ln["amount"] = round(ln["spoken_amount"], 2)
            ln["unit_price"] = round(ln["amount"] / ln["qty"], 2) if ln.get("qty") else ln["amount"]
        elif ln.get("spoken_unit_price") is not None:
            ln["unit_price"] = ln["spoken_unit_price"]
            ln["amount"] = round(ln["unit_price"] * (ln.get("qty") or 1), 2)
        elif ln.get("catalog_price"):
            ln["unit_price"] = ln["catalog_price"]
            ln["amount"] = round(ln["unit_price"] * (ln.get("qty") or 1), 2)
        else:
            ln["amount"] = None
    if stated_total is not None and lines:
        known = [ln for ln in lines if ln["amount"] is not None]
        if len(lines) == 1:
            ln = lines[0]
            ln["amount"] = round(stated_total, 2)
            if ln.get("qty") is None and ln.get("service"):   # "AC service 1500": one job at the price said
                ln["qty"] = 1.0
                ln["unit_price"] = round(stated_total, 2)
            elif ln.get("qty") is None:   # "sold rice for 500" -> 500 / ₹52 = 9.62 kg
                ln["qty"] = round(stated_total / ln["catalog_price"], 2) if ln.get("catalog_price") else 1.0
                ln["unit_price"] = ln.get("catalog_price") or stated_total
            else:
                ln["unit_price"] = round(stated_total / ln["qty"], 2) if ln.get("qty") else stated_total
        elif len(known) == len(lines) and sum(ln["amount"] for ln in known) > 0:
            k = stated_total / sum(ln["amount"] for ln in known)
            for ln in lines:
                ln["amount"] = round(ln["amount"] * k, 2)
                ln["unit_price"] = round(ln["amount"] / ln["qty"], 2) if ln.get("qty") else ln["amount"]
        else:
            rest = stated_total - sum(ln["amount"] for ln in known)
            unknown = [ln for ln in lines if ln["amount"] is None]
            for ln in unknown:
                ln["amount"] = round(max(rest, 0) / len(unknown), 2)
                if ln.get("qty") is None:
                    ln["qty"] = round(ln["amount"] / ln["catalog_price"], 2) if ln.get("catalog_price") else 1.0
                ln["unit_price"] = round(ln["amount"] / ln["qty"], 2) if ln.get("qty") else ln["amount"]
        return round(stated_total, 2)
    if lines and all(ln["amount"] is not None for ln in lines):
        return round(sum(ln["amount"] for ln in lines), 2)
    return stated_total


def apply_total(action: dict, total: float) -> None:
    """Used when the user answers 'how much?' after the fact."""
    action["total"] = price_lines(action.get("lines") or [], total)
    if action["total"] is None:
        action["total"] = total
    if action.get("mode") in ("cash", "upi", "bank"):
        action["paid"] = action["total"]
    action["missing"] = [m for m in action.get("missing", []) if m != "amount"]


async def build_plan(session: AsyncSession, business, actions: list[ParsedAction]) -> list[dict]:
    bid = business.id
    items = [i for i in (await session.execute(select(Item).where(Item.business_id == bid))).scalars().all()
             if not (i.meta or {}).get("hidden")]          # an item the owner removed is never matched again
    plan: list[dict] = []
    for idx, a in enumerate(actions):
        p: dict = {"idx": idx, "type": a.type, "confidence": round(float(a.confidence or 0), 2), "party": None, "lines": [],
                   "total": None, "paid": 0.0, "mode": a.payment_mode, "category": a.category, "reference": a.reference,
                   "vehicle": None, "location": a.location, "status": a.status, "direction": a.direction,
                   "metric": a.metric, "subject": a.subject, "missing": [], "ctx": {}}
        if a.type in ("sale", "order", "payment_in"):
            p["party"] = await resolve_party(session, bid, a.party, "customer", a.party_native)
        elif a.type in ("purchase", "payment_out"):
            p["party"] = await resolve_party(session, bid, a.party, "supplier", a.party_native)
        # ---- lines
        if a.type in ("sale", "purchase", "order", "stock_adjust", "production"):
            for it in a.items:
                unit = norm_unit(it.unit)
                item, score = await resolve_item(items, it.name, unit)
                canonical = ALIAS_INDEX.get(it.name.lower())
                name = item.name if item else (canonical or " ".join(w[:1].upper() + w[1:] for w in it.name.split()))
                catalog = None
                if item is not None:
                    catalog = float(item.cost_price or 0) if a.type == "purchase" else float(item.sale_price or 0)
                    catalog = catalog or None
                qty = float(it.qty) if it.qty is not None else (None if a.type in ("sale", "purchase") else 1.0)
                spoken_price = it.unit_price
                if item is not None and qty is not None and unit and item.unit and norm_unit(item.unit) != unit:
                    iu = norm_unit(item.unit)
                    if (unit, iu) in UNIT_FACTOR:
                        conv = convert_qty(qty, unit, iu)
                        if spoken_price is not None:
                            spoken_price = round(spoken_price * qty / conv, 4)     # "₹84 a dozen" -> ₹7 a piece
                        qty = conv
                    elif unit in MEASURES or iu in MEASURES:
                        qty, spoken_price = None, None     # "500 g tea" for tea kept in packets: work it out from the amount
                p["lines"].append({
                    "item_id": str(item.id) if item else None, "name": name, "spoken": it.name,
                    "qty": qty,
                    "unit": (item.unit if item else unit) or "pcs",
                    "spoken_unit": unit, "spoken_unit_price": spoken_price, "spoken_amount": it.amount,
                    "catalog_price": catalog, "cost_price": float(item.cost_price or 0) if item else 0.0,
                    "available": float((item.stock_qty or 0) - (item.reserved_qty or 0)) if item else 0.0,
                    "reorder_level": float(item.reorder_level or 0) if item else 0.0,
                    "service": bool((item.meta or {}).get("service")) if item else False,
                    "new_item": item is None, "match_score": round(score),
                })
        if a.type in ("sale", "purchase", "order"):
            p["total"] = price_lines(p["lines"], a.amount)
            if a.discount and p["total"] is not None and a.discount < p["total"]:
                p["discount"] = round(a.discount, 2)
                net = round(p["total"] - a.discount, 2)
                p["total"] = price_lines(p["lines"], net) if p["lines"] else net
            if a.type == "sale" and a.direction == "in":
                p["is_return"] = True          # goods back from a customer: the ledger books it in reverse
        if a.days_ago and a.type in ("sale", "purchase", "expense", "payment_in", "payment_out"):
            p["days_ago"] = max(1, min(int(a.days_ago), 7))
        if a.type in ("expense", "payment_in", "payment_out"):     # "kal bijli bill 500": the amount still counts
            p["total"] = a.amount
        # ---- payment mode and paid amount
        if a.type in ("sale", "purchase", "order"):
            mode = a.payment_mode
            if mode is None:
                if a.paid_amount is not None and p["total"] is not None and a.paid_amount < p["total"]:
                    mode = "credit"
                elif p["party"] and (a.type == "order" or business.type in B2B_TYPES or a.type == "sale"):
                    mode = "credit"          # a named customer taking goods without paying = khata
                else:
                    mode = "cash"
            p["mode"] = mode
            if p["total"] is not None:
                p["paid"] = round(a.paid_amount, 2) if a.paid_amount is not None else (0.0 if mode == "credit" else p["total"])
        elif a.type in ("expense", "payment_in", "payment_out"):
            p["mode"] = a.payment_mode or "cash"
            p["paid"] = p["total"] or 0.0
        # ---- missing information
        if a.type in ("sale", "purchase", "expense", "payment_in", "payment_out", "order") and p["total"] is None:
            p["missing"].append("amount")
        if a.type == "sale" and p["mode"] == "credit" and not p["party"]:
            p["missing"].append("party")
        if a.type in ("payment_in",) and not p["party"]:
            p["missing"].append("party")
        if a.type in ("order",) and not p["party"]:
            p["missing"].append("party")
        # ---- vehicles, trips, production orders
        if a.type == "shipment":
            reg = re.sub(r"[^A-Z0-9]", "", (a.vehicle or "").upper())
            v = (await session.execute(select(Vehicle).where(Vehicle.business_id == bid, Vehicle.reg_no == reg))).scalar_one_or_none()
            trip = None
            if v:
                trip = (await session.execute(select(Trip).where(Trip.vehicle_id == v.id, Trip.status.in_(["in_transit", "scheduled"]))
                                              .order_by(Trip.started_at.desc().nullslast()).limit(1))).scalar_one_or_none()
            p["vehicle"] = {"id": str(v.id) if v else None, "reg_no": reg or (a.vehicle or ""), "new": v is None,
                            "trip_id": str(trip.id) if trip else None,
                            "trip_destination": trip.destination if trip else None}
            if not p["location"] and trip:
                p["location"] = trip.destination
            if not reg:
                p["missing"].append("vehicle")
        if a.type == "production":
            pos = (await session.execute(select(ProductionOrder).where(ProductionOrder.business_id == bid,
                                                                       ProductionOrder.status != "completed"))).scalars().all()
            chosen, score = None, 0.0
            for po in pos:
                s = _score(a.reference, po.reference, []) if a.reference else 0
                if p["lines"] and p["lines"][0]["item_id"] and po.item_id and str(po.item_id) == p["lines"][0]["item_id"]:
                    s = max(s, 80)
                if s > score:
                    chosen, score = po, s
            if chosen and score >= 75:
                p["ctx"]["production_order_id"] = str(chosen.id)
                p["reference"] = chosen.reference
            elif not p["reference"]:
                p["reference"] = "General production"
        plan.append(p)
    return plan
