"""Builds a GST return from what BOS has recorded, and lists what must be fixed before it can be filed.

Every figure comes from posted sales (spoken, typed, or added from UPI messages) and purchases in the period.
The payload is in the GST system's JSON layout (the same layout the GST offline tool and GSP APIs use), so the
numbers the owner approves are exactly the numbers that are sent.

Tax on each line: prices in BOS include GST unless the owner says otherwise, so
    taxable = amount × 100 / (100 + rate), tax = amount − taxable.
Inside the state the tax splits equally into CGST and SGST; to another state it is IGST.
The rate and HSN of each sale line are frozen when the sale is made; older lines fall back to the item's
current values, and sales without items use the default rate and HSN the owner set (each flagged)."""
from __future__ import annotations

import hashlib
import json
import uuid
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.gst import rules
from app.gst.gstin import validate
from app.models import Business, GstReturn, Item, Party, Transaction, VoiceCommand
from app.services.timeutil import day_bounds

Z = Decimal("0")
C = Decimal("0.01")


def r2(x: Decimal) -> Decimal:
    return x.quantize(C, rounding=ROUND_HALF_UP)


def f(x: Decimal) -> float:
    return float(r2(x))


@dataclass
class Line:
    txn: Transaction
    amount: Decimal
    qty: Decimal
    unit: str | None
    hsn: str | None
    rate: Decimal | None
    desc: str
    item_id: uuid.UUID | None
    assumed: str | None = None          # "item" (item's current rate) or "default" (owner's default)
    taxable: Decimal = Z
    igst: Decimal = Z
    cgst: Decimal = Z
    sgst: Decimal = Z


@dataclass
class Sale:
    txn: Transaction
    party: Party | None
    gstin: str | None
    pos: str
    inter: bool
    lines: list[Line] = field(default_factory=list)

    @property
    def value(self) -> Decimal:
        return sum((ln.amount for ln in self.lines), Z)


def profile_of(business: Business) -> dict:
    p = dict((business.settings or {}).get("gst") or {})
    p.setdefault("registered", False)
    p.setdefault("scheme", "regular")
    p.setdefault("frequency", "monthly")
    p.setdefault("prices_include_tax", True)
    p.setdefault("aato", "upto5cr")
    p.setdefault("comp_type", "trader")
    p.setdefault("auto_prepare", True)
    return p


def split(amount: Decimal, rate: Decimal, inclusive: bool, inter: bool) -> tuple[Decimal, Decimal, Decimal, Decimal]:
    if rate <= 0:
        return r2(amount), Z, Z, Z
    if inclusive:
        taxable = r2(amount * 100 / (100 + rate))
        tax = r2(amount) - taxable
    else:
        taxable = r2(amount)
        tax = r2(amount * rate / 100)
    if inter:
        return taxable, tax, Z, Z
    c = r2(tax / 2)
    return taxable, Z, c, tax - c


async def _bounds(period: str):
    start, end = rules.bounds(period)
    return day_bounds(start)[0], day_bounds(end)[0], start, end


async def collect(session: AsyncSession, business: Business, period: str) -> tuple[list[Sale], dict]:
    prof = profile_of(business)
    home = (prof.get("gstin") or "")[:2]
    inclusive = bool(prof.get("prices_include_tax", True))
    t0, t1, d0, _ = await _bounds(period)
    rows = (await session.execute(select(Transaction).where(
        Transaction.business_id == business.id, Transaction.kind == "sale", Transaction.status == "posted",
        Transaction.created_at >= t0, Transaction.created_at < t1).order_by(Transaction.created_at))).scalars().all()
    if prof.get("registered_from"):                     # sales before the GST registration are not in any return
        rf = day_bounds(date.fromisoformat(prof["registered_from"]))[0]
        rows = [r for r in rows if r.created_at >= rf]
    pids = {r.party_id for r in rows if r.party_id}
    parties = {p.id: p for p in (await session.execute(select(Party).where(Party.id.in_(pids)))).scalars().all()} if pids else {}
    iids = {ln.item_id for r in rows for ln in r.lines if ln.item_id}
    items = {i.id: i for i in (await session.execute(select(Item).where(Item.id.in_(iids)))).scalars().all()} if iids else {}
    d_rate = prof.get("default_rate")
    d_rate = Decimal(str(d_rate)) if d_rate not in (None, "") else None
    d_hsn = prof.get("default_hsn") or None
    sales: list[Sale] = []
    for t in rows:
        party = parties.get(t.party_id) if t.party_id else None
        gstin = party.gstin if party and party.gstin else None
        pos = (gstin[:2] if gstin else None) or (party.state_code if party and party.state_code else None) or home
        sale = Sale(t, party, gstin, pos, inter=bool(home) and pos != home)
        lines = list(t.lines) or []
        if not lines:
            lines = []
            sale.lines.append(Line(t, r2(t.total), Decimal("1"), None, d_hsn, d_rate, "Sale", None, "default"))
        for ln in lines:
            item = items.get(ln.item_id) if ln.item_id else None
            rate, hsn, assumed = ln.gst_rate, ln.hsn, None
            if rate is None and item is not None and item.gst_rate is not None:
                rate, assumed = item.gst_rate, "item"
            if not hsn and item is not None and item.hsn:
                hsn = item.hsn
            if rate is None and item is None:
                rate, hsn, assumed = d_rate, hsn or d_hsn, "default"
            sale.lines.append(Line(t, r2(ln.amount), ln.qty or Decimal("1"), ln.unit or (item.unit if item else None), hsn, rate,
                                   (item.name if item else ln.description)[:30], ln.item_id, assumed))
        for ln in sale.lines:
            if ln.rate is not None:
                ln.taxable, ln.igst, ln.cgst, ln.sgst = split(ln.amount, ln.rate, inclusive, sale.inter)
        sales.append(sale)
    meta = {"items": items, "parties": parties, "home": home, "d0": d0, "inclusive": inclusive, "prof": prof}
    return sales, meta


def _date(t: Transaction) -> str:
    d = t.created_at + timedelta(hours=5, minutes=30)     # invoice date in India time
    return d.strftime("%d-%m-%Y")


def _issues(sales: list[Sale], meta: dict, prof: dict, period: str, form: str) -> list[dict]:
    out: list[dict] = []
    ok, why = validate(prof.get("gstin"))
    if not ok:
        out.append({"code": "gstin", "level": "block", "text": f"Your GSTIN: {why}", "params": {"why": why}, "fix": {"type": "profile"}})
    if not prof.get("api_enabled"):
        out.append({"code": "api", "level": "block", "text": "Turn on API access on the GST portal for BOS's filing partner, then tick it in GST settings.",
                    "fix": {"type": "profile"}})
    _, end = rules.bounds(period)
    from app.services.timeutil import today_ist
    if today_ist() < end:
        out.append({"code": "open", "level": "block", "text": f"{rules.label(period)} has not ended yet. You can review it, but it can be filed from {end.strftime('%d %b')}.",
                    "params": {"date": end.isoformat()},
                    "fix": None})
    if form == "CMP08":
        return out
    need = rules.hsn_digits(prof.get("aato", "upto5cr"))
    no_rate, no_hsn, short_hsn, bad_rate, default_used, item_used = defaultdict(Decimal), defaultdict(Decimal), defaultdict(Decimal), defaultdict(Decimal), Z, Z
    names: dict = {}
    no_default = Z
    for s in sales:
        for ln in s.lines:
            key = ln.item_id or "none"
            names[key] = ln.desc
            if ln.item_id is None and (ln.rate is None or not ln.hsn):
                no_default += ln.amount
                continue
            if not ln.hsn:
                no_hsn[key] += ln.amount
            elif len(ln.hsn) < need or not ln.hsn.isdigit():
                short_hsn[key] += ln.amount
            if ln.rate is None:
                no_rate[key] += ln.amount
                continue
            if ln.rate not in rules.allowed_rates(s.txn.created_at.date()):
                bad_rate[key] += ln.amount
            if ln.assumed == "default":
                default_used += ln.amount
            elif ln.assumed == "item":
                item_used += ln.amount
    def items_issue(code, level, bucket, text):
        if bucket:
            ids = [str(k) for k in bucket if k != "none"]
            out.append({"code": code, "level": level, "count": len(bucket), "amount": f(sum(bucket.values(), Z)),
                        "text": text.format(n=len(bucket), names=", ".join(names[k] for k in list(bucket)[:4])),
                        "params": {"n": len(bucket), "names": ", ".join(names[k] for k in list(bucket)[:4]), "need": need},
                        "fix": {"type": "items", "ids": ids} if ids else {"type": "profile"}})
    if no_default:
        out.append({"code": "no_default", "level": "block", "amount": f(no_default), "params": {"amount": f(no_default)},
                    "text": f"₹{f(no_default):,.0f} of sales have no items (for example UPI payments or a spoken amount). "
                            "Set a default GST rate and HSN for them in GST settings.", "fix": {"type": "profile"}})
    items_issue("rate", "block", no_rate, "{n} item(s) sold without a GST rate: {names}. Add the rate.")
    items_issue("hsn", "block", no_hsn, "{n} item(s) sold without an HSN code: {names}.")
    items_issue("hsn_len", "block", short_hsn, f"HSN must have at least {need} digits for your turnover: {{names}}.")
    items_issue("rate_bad", "block", bad_rate, "{n} item(s) have a rate that is not a GST rate on the sale date: {names}.")
    if default_used:
        out.append({"code": "assumed", "level": "warn", "amount": f(default_used),
                    "params": {"amount": f(default_used), "rate": prof.get("default_rate"), "hsn": prof.get("default_hsn") or "?"},
                    "text": f"₹{f(default_used):,.0f} of sales were recorded without items (for example UPI payments). They are taxed at your default rate "
                            f"{prof.get('default_rate')}% under HSN {prof.get('default_hsn') or '?'}. Check this is right.", "fix": {"type": "profile"}})
    if item_used:
        out.append({"code": "item_rate", "level": "info", "amount": f(item_used), "params": {"amount": f(item_used)},
                    "text": f"₹{f(item_used):,.0f} of older sales used the item's current rate, because the rate was added after the sale."})
    bad_b2b = [s for s in sales if s.party and s.party.gstin and not validate(s.party.gstin)[0]]
    if bad_b2b:
        out.append({"code": "ctin", "level": "block", "count": len(bad_b2b),
                    "params": {"n": len(bad_b2b), "names": ", ".join(sorted({s.party.name for s in bad_b2b}))[:120]},
                    "text": f"{len(bad_b2b)} sale(s) to customers with a wrong GSTIN: {', '.join(sorted({s.party.name for s in bad_b2b}))[:120]}.",
                    "fix": {"type": "parties", "ids": sorted({str(s.party.id) for s in bad_b2b})}})
    b2cl = [s for s in sales if not s.gstin and s.inter and s.value > rules.B2CL_LIMIT]
    if b2cl:
        out.append({"code": "b2cl", "level": "info", "count": len(b2cl), "params": {"n": len(b2cl)},
                    "text": f"{len(b2cl)} sale(s) over ₹1 lakh to another state's unregistered buyer are reported invoice by invoice (B2C large)."})
    return out


async def build(session: AsyncSession, business: Business, form: str, period: str) -> dict:
    prof = profile_of(business)
    gstin = (prof.get("gstin") or "").upper()
    sales, meta = await collect(session, business, period)
    # invoice numbers for sales made before GST was switched on in BOS, in date order
    from app.gst.service import next_invoice_no
    for s in sales:
        if not s.txn.invoice_no:
            if s.value < 0:
                from app.gst.service import next_credit_note_no
                s.txn.invoice_no = next_credit_note_no(business, s.txn)
            else:
                s.txn.invoice_no = next_invoice_no(business, s.txn, force=True)
    issues = _issues(sales, meta, prof, period, form)
    if form == "CMP08":
        payload, summary = _cmp08(sales, prof, gstin, period)
    else:
        payload, summary = _gstr1(sales, meta, prof, gstin, period, iff=(form == "IFF"))
        neg = [r for r in payload.get("b2cs", []) if r["txval"] < 0]
        if neg:
            issues.append({"code": "b2cs_neg", "level": "block", "params": {"n": len(neg)},
                           "text": f"Goods returned by walk-in customers are more than this month's sales at {len(neg)} rate(s). "
                                   "File those credit notes with your accountant (GSTR-1 Table 9B) or move the return to the month of the sale.",
                           "fix": None})
        if form == "GSTR3B":
            itc = await _itc(session, business, period, meta)
            payload, summary = _gstr3b(sales, summary, itc, gstin, period)
    summary.update(await _sources(session, sales))
    summary.update({"form": form, "period": period, "label": rules.label(period),
                    "due_on": rules.due_date(form, period, gstin[:2]).isoformat()})
    fp = hashlib.sha256(json.dumps(payload, sort_keys=True, default=str).encode()).hexdigest()
    return {"payload": payload, "summary": summary, "issues": issues, "fingerprint": fp}


def _gstr1(sales: list[Sale], meta: dict, prof: dict, gstin: str, period: str, iff: bool = False) -> tuple[dict, dict]:
    b2b: dict[str, list] = defaultdict(list)
    b2cl: dict[str, list] = defaultdict(list)
    cdnr: dict[str, list] = defaultdict(list)       # credit notes to registered buyers (goods returned)
    notes: list[str] = []
    b2cs: dict[tuple, dict] = {}
    nil = defaultdict(Decimal)
    hsn: dict[tuple, dict] = {}
    by_rate: dict[Decimal, dict] = {}
    tot = defaultdict(Decimal)
    nums = []
    for s in sales:
        is_note = s.value < 0
        (notes if is_note else nums).append(s.txn.invoice_no)
        b2b_sale = bool(s.gstin) and validate(s.gstin)[0]
        taxed = [ln for ln in s.lines if ln.rate is not None and ln.rate > 0]
        for ln in s.lines:
            if ln.rate is None:
                continue
            k = (ln.hsn or "", f(ln.rate), rules.uqc(ln.unit), "b2b" if b2b_sale else "b2c")
            h = hsn.setdefault(k, {"hsn_sc": ln.hsn or "", "desc": ln.desc, "uqc": k[2], "qty": Z, "rt": k[1], "txval": Z, "iamt": Z, "camt": Z, "samt": Z})
            h["qty"] += ln.qty
            for a, b in (("txval", ln.taxable), ("iamt", ln.igst), ("camt", ln.cgst), ("samt", ln.sgst)):
                h[a] += b
            br = by_rate.setdefault(ln.rate, {"rate": f(ln.rate), "taxable": Z, "tax": Z, "lines": 0})
            br["taxable"] += ln.taxable
            br["tax"] += ln.igst + ln.cgst + ln.sgst
            br["lines"] += 1
            if ln.rate == 0:
                nil[("INTR" if s.inter else "INTRA") + ("B2B" if b2b_sale else "B2C")] += ln.taxable
                tot["nil"] += ln.taxable
                continue
            tot["taxable"] += ln.taxable
            tot["igst"] += ln.igst
            tot["cgst"] += ln.cgst
            tot["sgst"] += ln.sgst
        if not taxed:
            continue
        itms = _rate_items(taxed, s.inter)
        if is_note and b2b_sale:
            pos_itms = [{"num": i["num"], "itm_det": {k: (abs(v) if isinstance(v, (int, float)) and k != "rt" else v)
                                                       for k, v in i["itm_det"].items()}} for i in itms]
            cdnr[s.gstin].append({"ntty": "C", "nt_num": s.txn.invoice_no or "", "nt_dt": _date(s.txn), "val": abs(f(s.value)),
                                  "pos": s.pos, "rchrg": "N", "inv_typ": "R", "itms": pos_itms, "_name": s.party.name})
            continue
        if is_note:                       # a walk-in customer's return nets off the same rate and state (Table 7)
            for ln in taxed:
                k = ("INTER" if s.inter else "INTRA", s.pos, f(ln.rate))
                row = b2cs.setdefault(k, {"sply_ty": k[0], "pos": k[1], "typ": "OE", "rt": k[2], "txval": Z, "iamt": Z, "camt": Z, "samt": Z, "csamt": 0})
                row["txval"] += ln.taxable
                row["iamt"] += ln.igst
                row["camt"] += ln.cgst
                row["samt"] += ln.sgst
            continue
        if b2b_sale:
            b2b[s.gstin].append({"inum": s.txn.invoice_no, "idt": _date(s.txn), "val": f(s.value), "pos": s.pos, "rchrg": "N",
                                 "inv_typ": "R", "itms": itms, "_name": s.party.name})
        elif s.inter and s.value > rules.B2CL_LIMIT:
            b2cl[s.pos].append({"inum": s.txn.invoice_no, "idt": _date(s.txn), "val": f(s.value),
                                "itms": [{"num": i["num"], "itm_det": {k: v for k, v in i["itm_det"].items() if k in ("txval", "rt", "iamt", "csamt")}} for i in itms]})
        else:
            for ln in taxed:
                k = ("INTER" if s.inter else "INTRA", s.pos, f(ln.rate))
                row = b2cs.setdefault(k, {"sply_ty": k[0], "pos": k[1], "typ": "OE", "rt": k[2], "txval": Z, "iamt": Z, "camt": Z, "samt": Z, "csamt": 0})
                row["txval"] += ln.taxable
                row["iamt"] += ln.igst
                row["camt"] += ln.cgst
                row["samt"] += ln.sgst
    fmt = lambda d: {k: (f(v) if isinstance(v, Decimal) else v) for k, v in d.items()}  # noqa: E731
    payload: dict = {"gstin": gstin, "fp": rules.fp(period),
                     "b2b": [{"ctin": c, "inv": [{k: v for k, v in i.items() if not k.startswith("_")} for i in invs]} for c, invs in sorted(b2b.items())]}
    if cdnr:
        payload["cdnr"] = [{"ctin": c, "nt": [{k: v for k, v in n.items() if not k.startswith("_")} for n in ns]} for c, ns in sorted(cdnr.items())]
    if not iff:
        payload["b2cl"] = [{"pos": p, "inv": invs} for p, invs in sorted(b2cl.items())]
        payload["b2cs"] = [fmt(v) for _, v in sorted(b2cs.items())]
        payload["nil"] = {"inv": [{"sply_ty": k, "expt_amt": 0, "nil_amt": f(v), "ngsup_amt": 0} for k, v in sorted(nil.items())]}
        hb2b = [fmt(v) for k, v in sorted(hsn.items()) if k[3] == "b2b"]
        hb2c = [fmt(v) for k, v in sorted(hsn.items()) if k[3] == "b2c"]
        for lst in (hb2b, hb2c):
            for n, row in enumerate(lst, 1):
                row["num"] = n
                row["qty"] = round(float(row["qty"]), 3)
                row["csamt"] = 0
        payload["hsn"] = {"hsn_b2b": hb2b, "hsn_b2c": hb2c}
        nums = sorted(n for n in nums if n)
        notes = sorted(n for n in notes if n)
        det = []
        if nums:
            det.append({"doc_num": 1, "docs": [{"num": 1, "from": nums[0], "to": nums[-1], "totnum": len(nums), "cancel": 0, "net_issue": len(nums)}]})
        if notes:
            det.append({"doc_num": 5, "docs": [{"num": 1, "from": notes[0], "to": notes[-1], "totnum": len(notes), "cancel": 0, "net_issue": len(notes)}]})
        if det:
            payload["doc_issue"] = {"doc_det": det}
    tax = tot["igst"] + tot["cgst"] + tot["sgst"]
    summary = {"sales_count": len(sales), "invoice_value": f(sum((s.value for s in sales), Z)), "taxable": f(tot["taxable"]),
               "nil": f(tot["nil"]), "igst": f(tot["igst"]), "cgst": f(tot["cgst"]), "sgst": f(tot["sgst"]), "tax": f(tax),
               "by_rate": [{"rate": v["rate"], "taxable": f(v["taxable"]), "tax": f(v["tax"]), "lines": v["lines"]} for _, v in sorted(by_rate.items())],
               "b2b": [{"gstin": c, "name": invs[0]["_name"], "invoices": len(invs), "value": round(sum(i["val"] for i in invs), 2),
                        "tax": round(sum(sum(x["itm_det"].get("iamt", 0) + x["itm_det"].get("camt", 0) + x["itm_det"].get("samt", 0) for x in i["itms"]) for i in invs), 2)}
                       for c, invs in sorted(b2b.items())],
               "b2cl": sum(len(v) for v in b2cl.values()),
               "b2cs": [{"type": v["sply_ty"], "pos": v["pos"], "rate": v["rt"], "taxable": f(v["txval"]), "tax": f(v["iamt"] + v["camt"] + v["samt"])}
                        for _, v in sorted(b2cs.items())],
               "hsn": [{"hsn": v["hsn_sc"], "desc": v["desc"], "rate": v["rt"], "uqc": v["uqc"], "qty": round(float(v["qty"]), 3),
                        "taxable": f(v["txval"]), "tax": f(v["iamt"] + v["camt"] + v["samt"]), "kind": k[3]} for k, v in sorted(hsn.items())],
               "docs": ({"from": nums[0], "to": nums[-1], "count": len(nums)} if nums else None),
               "credit_notes": [{"gstin": c, "name": ns[0]["_name"], "notes": len(ns), "value": round(sum(n["val"] for n in ns), 2)}
                                for c, ns in sorted(cdnr.items())],
               "returns_value": f(-sum((s.value for s in sales if s.value < 0), Z)),
               "inter_unreg": _inter_unreg(sales)}
    return payload, summary


def _rate_items(lines: list[Line], inter: bool) -> list[dict]:
    by: dict[Decimal, dict] = {}
    for ln in lines:
        d = by.setdefault(ln.rate, {"txval": Z, "iamt": Z, "camt": Z, "samt": Z})
        d["txval"] += ln.taxable
        d["iamt"] += ln.igst
        d["camt"] += ln.cgst
        d["samt"] += ln.sgst
    out = []
    for n, (rt, d) in enumerate(sorted(by.items()), 1):
        det = {"txval": f(d["txval"]), "rt": f(rt), "csamt": 0}
        if inter:
            det["iamt"] = f(d["iamt"])
        else:
            det["camt"], det["samt"] = f(d["camt"]), f(d["samt"])
        out.append({"num": n, "itm_det": det})
    return out


def _inter_unreg(sales: list[Sale]) -> list[dict]:
    by = defaultdict(lambda: [Z, Z])
    for s in sales:
        if s.inter and not s.gstin:
            for ln in s.lines:
                if ln.rate:
                    by[s.pos][0] += ln.taxable
                    by[s.pos][1] += ln.igst
    return [{"pos": p, "txval": f(v[0]), "iamt": f(v[1])} for p, v in sorted(by.items())]


async def _itc(session: AsyncSession, business: Business, period: str, meta: dict) -> dict:
    """Input tax credit from purchases from registered suppliers in the period. It must also appear in the
    owner's GSTR-2B; BOS claims the lower of the two when the filing partner can fetch GSTR-2B."""
    t0, t1, _, _ = await _bounds(period)
    rows = (await session.execute(select(Transaction).where(
        Transaction.business_id == business.id, Transaction.kind == "purchase", Transaction.status == "posted",
        Transaction.created_at >= t0, Transaction.created_at < t1))).scalars().all()
    pids = {r.party_id for r in rows if r.party_id}
    parties = {p.id: p for p in (await session.execute(select(Party).where(Party.id.in_(pids)))).scalars().all()} if pids else {}
    iids = {ln.item_id for r in rows for ln in r.lines if ln.item_id}
    items = {i.id: i for i in (await session.execute(select(Item).where(Item.id.in_(iids)))).scalars().all()} if iids else {}
    home = meta["home"]
    out = {"igst": Z, "cgst": Z, "sgst": Z, "purchases": 0, "unregistered": 0, "no_rate": 0}
    for t in rows:
        sup = parties.get(t.party_id)
        if not sup or not sup.gstin or not validate(sup.gstin)[0]:
            out["unregistered"] += 1
            continue
        inter = sup.gstin[:2] != home
        counted = False
        for ln in t.lines:
            item = items.get(ln.item_id) if ln.item_id else None
            rate = ln.gst_rate if ln.gst_rate is not None else (item.gst_rate if item else None)
            if rate is None:
                out["no_rate"] += 1
                continue
            _, i, c, s_ = split(r2(ln.amount), rate, meta["inclusive"], inter)
            out["igst"] += i
            out["cgst"] += c
            out["sgst"] += s_
            counted = True
        out["purchases"] += int(counted)
    return out


def _gstr3b(sales: list[Sale], s1: dict, itc: dict, gstin: str, period: str) -> tuple[dict, dict]:
    liab = {"iamt": Decimal(str(s1["igst"])), "camt": Decimal(str(s1["cgst"])), "samt": Decimal(str(s1["sgst"]))}
    cred = {"iamt": itc["igst"], "camt": itc["cgst"], "samt": itc["sgst"]}
    pay = dict(liab)
    # IGST credit: IGST first, then CGST and SGST. CGST credit: CGST, then IGST. SGST credit: SGST, then IGST.
    order = {"iamt": ["iamt", "camt", "samt"], "camt": ["camt", "iamt"], "samt": ["samt", "iamt"]}
    for head in ("iamt", "camt", "samt"):
        left = cred[head]
        for tgt in order[head]:
            use = min(left, pay[tgt])
            pay[tgt] -= use
            left -= use
    payload = {"gstin": gstin, "ret_period": rules.fp(period),
               "sup_details": {"osup_det": {"txval": s1["taxable"], "iamt": s1["igst"], "camt": s1["cgst"], "samt": s1["sgst"], "csamt": 0},
                               "osup_zero": {"txval": 0, "iamt": 0, "csamt": 0},
                               "osup_nil_exmp": {"txval": s1["nil"]},
                               "isup_rev": {"txval": 0, "iamt": 0, "camt": 0, "samt": 0, "csamt": 0},
                               "osup_nongst": {"txval": 0}},
               "inter_sup": {"unreg_details": s1["inter_unreg"], "comp_details": [], "uin_details": []},
               "itc_elg": {"itc_avl": [{"ty": t, "iamt": 0, "camt": 0, "samt": 0, "csamt": 0} for t in ("IMPG", "IMPS", "ISRC", "ISD")]
                           + [{"ty": "OTH", "iamt": f(itc["igst"]), "camt": f(itc["cgst"]), "samt": f(itc["sgst"]), "csamt": 0}],
                           "itc_rev": [{"ty": "RUL", "iamt": 0, "camt": 0, "samt": 0, "csamt": 0}, {"ty": "OTH", "iamt": 0, "camt": 0, "samt": 0, "csamt": 0}],
                           "itc_net": {"iamt": f(itc["igst"]), "camt": f(itc["cgst"]), "samt": f(itc["sgst"]), "csamt": 0},
                           "itc_inelg": [{"ty": "RUL", "iamt": 0, "camt": 0, "samt": 0, "csamt": 0}, {"ty": "OTH", "iamt": 0, "camt": 0, "samt": 0, "csamt": 0}]},
               "inward_sup": {"isup_details": [{"ty": "GST", "inter": 0, "intra": 0}, {"ty": "NONGST", "inter": 0, "intra": 0}]}}
    summary = {k: s1[k] for k in ("sales_count", "invoice_value", "taxable", "nil", "igst", "cgst", "sgst", "tax", "by_rate")}
    summary["itc"] = {"igst": f(itc["igst"]), "cgst": f(itc["cgst"]), "sgst": f(itc["sgst"]), "total": f(itc["igst"] + itc["cgst"] + itc["sgst"]),
                      "purchases": itc["purchases"], "unregistered": itc["unregistered"], "no_rate": itc["no_rate"]}
    summary["payable"] = {"igst": f(pay["iamt"]), "cgst": f(pay["camt"]), "sgst": f(pay["samt"]), "total": f(pay["iamt"] + pay["camt"] + pay["samt"])}
    return payload, summary


def _cmp08(sales: list[Sale], prof: dict, gstin: str, period: str) -> tuple[dict, dict]:
    rate = rules.COMPOSITION.get(prof.get("comp_type", "trader"), Decimal("1"))
    turnover = sum((ln.amount for s in sales for ln in s.lines if ln.rate is None or ln.rate > 0), Z)
    exempt = sum((ln.amount for s in sales for ln in s.lines if ln.rate == 0), Z)
    tax = r2(turnover * rate / 100)
    c = r2(tax / 2)
    payload = {"gstin": gstin, "ret_period": rules.fp(period),
               "outward": {"txval": f(turnover), "camt": f(c), "samt": f(tax - c), "iamt": 0, "csamt": 0},
               "rev_charge": {"txval": 0, "camt": 0, "samt": 0, "iamt": 0, "csamt": 0}}
    summary = {"sales_count": len(sales), "invoice_value": f(turnover + exempt), "taxable": f(turnover), "nil": f(exempt),
               "rate": f(rate), "cgst": f(c), "sgst": f(tax - c), "igst": 0.0, "tax": f(tax),
               "payable": {"igst": 0.0, "cgst": f(c), "sgst": f(tax - c), "total": f(tax)}, "by_rate": []}
    return payload, summary


async def _sources(session: AsyncSession, sales: list[Sale]) -> dict:
    """How the period's sales reached BOS: said by the owner, or read from bank / merchant messages."""
    ids = [s.txn.command_id for s in sales if s.txn.command_id]
    ch = {}
    if ids:
        ch = {c.id: c.channel for c in (await session.execute(select(VoiceCommand).where(VoiceCommand.id.in_(ids)))).scalars().all()}
    out = {k: {"amount": 0.0, "count": 0} for k in ("voice", "bank", "merchant", "verified")}
    for s in sales:
        c = ch.get(s.txn.command_id)
        k = c if c in ("bank", "merchant", "verified") else "voice"
        out[k]["amount"] = round(out[k]["amount"] + float(s.value), 2)
        out[k]["count"] += 1
    return {"sources": out}


async def changed_since(session: AsyncSession, business: Business, ret: GstReturn) -> bool:
    fresh = await build(session, business, ret.form, ret.period)
    return fresh["fingerprint"] != (ret.approved_fingerprint or ret.fingerprint)


def period_start(period: str) -> date:
    return rules.bounds(period)[0]
