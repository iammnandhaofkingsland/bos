"""Business analytics computed straight from the books: no separate warehouse to drift out of sync.

Every number here is derived from transactions, ledger entries and stock movements, so what the
dashboard shows and what the voice agent says always agree."""
from __future__ import annotations

import math
import uuid
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import and_, case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app import cache
from app.i18n.replies import fmt_inr
from app.models import (
    Delivery,
    Item,
    LedgerEntry,
    Order,
    Party,
    ProductionLog,
    ProductionOrder,
    StockMovement,
    Transaction,
    TransactionLine,
    Trip,
    Vehicle,
)
from app.services.timeutil import day_bounds, ist_date, today_ist

KPI_TTL = 20


def f(x) -> float:
    return round(float(x or 0), 2)


def _posted(bid: uuid.UUID):
    return and_(Transaction.business_id == bid, Transaction.status == "posted")


async def invalidate(business_id: uuid.UUID) -> None:
    await cache.get_cache().delete(f"kpi:summary:{business_id}")


# --------------------------------------------------------------------------- per-day money
async def day_totals(session: AsyncSession, bid: uuid.UUID, d: date) -> dict:
    start, end = day_bounds(d)
    rows = (await session.execute(
        select(Transaction.kind, Transaction.mode, func.sum(case((Transaction.total >= 0, 1), else_=0)),
               func.sum(Transaction.total), func.sum(Transaction.paid), func.sum(Transaction.cost_total))
        .where(_posted(bid), Transaction.created_at >= start, Transaction.created_at < end)
        .group_by(Transaction.kind, Transaction.mode)
    )).all()
    out = {"sales": 0.0, "bills": 0, "cogs": 0.0, "expenses": 0.0, "purchases": 0.0, "collections": 0.0,
           "payments_out": 0.0, "credit_sales": 0.0, "cash_in": 0.0, "cash_out": 0.0}
    for kind, mode, n, total, paid, cost in rows:
        total, paid, cost = f(total), f(paid), f(cost)
        if kind == "sale":
            out["sales"] += total; out["bills"] += int(n or 0); out["cogs"] += cost      # a return is not a bill
            out["cash_in"] += paid
            if mode == "credit":
                out["credit_sales"] += total - paid
        elif kind == "expense":
            out["expenses"] += total; out["cash_out"] += paid
        elif kind == "purchase":
            out["purchases"] += total; out["cash_out"] += paid
        elif kind == "payment_in":
            out["collections"] += total; out["cash_in"] += total
        elif kind == "payment_out":
            out["payments_out"] += total; out["cash_out"] += total
    out["profit"] = round(out["sales"] - out["cogs"] - out["expenses"], 2)
    return {k: round(v, 2) if isinstance(v, float) else v for k, v in out.items()}


async def series(session: AsyncSession, bid: uuid.UUID, days: int = 30) -> list[dict]:
    today = today_ist()
    start, _ = day_bounds(today - timedelta(days=days - 1))
    rows = (await session.execute(
        select(Transaction.kind, Transaction.mode, Transaction.created_at, Transaction.total, Transaction.paid, Transaction.cost_total)
        .where(_posted(bid), Transaction.created_at >= start)
    )).all()
    buckets: dict[date, dict] = {today - timedelta(days=i): defaultdict(float) for i in range(days)}
    for kind, _mode, ts, total, paid, cost in rows:
        d = ist_date(ts)
        if d not in buckets:
            continue
        b = buckets[d]
        total, paid, cost = f(total), f(paid), f(cost)
        if kind == "sale":
            b["sales"] += total; b["cogs"] += cost; b["cash_in"] += paid
        elif kind == "expense":
            b["expenses"] += total; b["cash_out"] += paid
        elif kind == "purchase":
            b["purchases"] += total; b["cash_out"] += paid
        elif kind == "payment_in":
            b["collections"] += total; b["cash_in"] += total
        elif kind == "payment_out":
            b["cash_out"] += total
    out = []
    for d in sorted(buckets):
        b = buckets[d]
        out.append({"date": d.isoformat(), "sales": round(b["sales"], 2), "collections": round(b["collections"], 2),
                    "expenses": round(b["expenses"], 2), "purchases": round(b["purchases"], 2),
                    "profit": round(b["sales"] - b["cogs"] - b["expenses"], 2),
                    "cash_in": round(b["cash_in"], 2), "cash_out": round(b["cash_out"], 2),
                    "net_cash": round(b["cash_in"] - b["cash_out"], 2)})
    return out


async def top_items(session: AsyncSession, bid: uuid.UUID, days: int = 7, limit: int = 6) -> list[dict]:
    """Best sellers by value over the last few days (returns are netted off)."""
    start, _ = day_bounds(today_ist() - timedelta(days=days - 1))
    rows = (await session.execute(
        select(TransactionLine.description, func.sum(TransactionLine.amount), func.sum(TransactionLine.qty))
        .join(Transaction, Transaction.id == TransactionLine.transaction_id)
        .where(_posted(bid), Transaction.kind == "sale", Transaction.created_at >= start)
        .group_by(TransactionLine.description).order_by(func.sum(TransactionLine.amount).desc()).limit(limit))).all()
    return [{"name": n, "amount": f(a), "qty": float(q or 0)} for n, a, q in rows if n and f(a) > 0]


def forecast(points: list[float], horizon: int = 7) -> list[float]:
    """Least-squares trend over the last 14 days, floored at zero. Honest and explainable."""
    ys = points[-14:]
    n = len(ys)
    if n < 3:
        return [round(sum(ys) / max(n, 1), 2)] * horizon
    xs = list(range(n))
    mx, my = sum(xs) / n, sum(ys) / n
    var = sum((x - mx) ** 2 for x in xs) or 1
    slope = sum((x - mx) * (y - my) for x, y in zip(xs, ys, strict=True)) / var
    return [round(max(0.0, my + slope * (n - 1 - mx + h)), 2) for h in range(1, horizon + 1)]


# --------------------------------------------------------------------------- stock
async def stock_view(session: AsyncSession, bid: uuid.UUID) -> list[dict]:
    items = (await session.execute(select(Item).where(Item.business_id == bid).order_by(Item.name))).scalars().all()
    since = datetime.now(timezone.utc) - timedelta(days=14)
    usage_rows = (await session.execute(
        select(StockMovement.item_id, func.sum(StockMovement.qty_delta))
        .where(StockMovement.business_id == bid, StockMovement.created_at >= since,
               StockMovement.kind.in_(["sale", "delivery"]))
        .group_by(StockMovement.item_id)
    )).all()
    usage = {iid: abs(float(q or 0)) / 14 for iid, q in usage_rows}
    today = today_ist()
    out = []
    for it in items:
        if (it.meta or {}).get("hidden"):
            continue
        service = bool((it.meta or {}).get("service"))
        stock = float(it.stock_qty or 0)
        reserved = float(it.reserved_qty or 0)
        available = stock - reserved
        reorder = float(it.reorder_level or 0)
        per_day = round(usage.get(it.id, 0.0), 2)
        cover = round(available / per_day, 1) if per_day > 0 and available > 0 else (0.0 if per_day > 0 else None)
        status = "service" if service else ("out" if available <= 0 else ("low" if (available <= reorder or (cover is not None and cover < 3)) else "ok"))
        suggest = 0.0
        if status in ("low", "out"):
            want = max(per_day * 10, reorder * 2)
            pack = float(it.pack_size or 1) or 1
            suggest = max(0.0, math.ceil(max(want - available, pack) / pack) * pack)
        expiry = (it.meta or {}).get("expiry")
        days_to_expiry = (date.fromisoformat(expiry) - today).days if expiry else None
        out.append({"id": str(it.id), "name": it.name, "unit": it.unit, "category": it.category, "stock": round(stock, 3),
                    "reserved": round(reserved, 3), "available": round(available, 3), "reorder_level": reorder,
                    "sale_price": f(it.sale_price), "cost_price": f(it.cost_price), "daily_usage": per_day,
                    "days_of_cover": cover, "status": status, "suggested_reorder": suggest,
                    "stock_value": round(max(stock, 0) * f(it.cost_price), 2), "expiry": expiry, "days_to_expiry": days_to_expiry,
                    "service": service, "below_zero": available < 0, "aliases": list(it.aliases or [])[:6]})
    return out


# --------------------------------------------------------------------------- collections
async def receivables(session: AsyncSession, bid: uuid.UUID) -> list[dict]:
    parties = (await session.execute(
        select(Party).where(Party.business_id == bid, Party.balance > 0).order_by(Party.balance.desc())
    )).scalars().all()
    if not parties:
        return []
    ids = [p.id for p in parties]
    entries = (await session.execute(
        select(LedgerEntry.party_id, LedgerEntry.direction, LedgerEntry.balance_after, LedgerEntry.created_at)
        .where(LedgerEntry.party_id.in_(ids)).order_by(LedgerEntry.party_id, LedgerEntry.created_at)
    )).all()
    since: dict[uuid.UUID, datetime] = {}
    last_payment: dict[uuid.UUID, datetime] = {}
    for pid, direction, bal_after, ts in entries:
        if float(bal_after) <= 0:
            since.pop(pid, None)
        elif direction == "debit" and pid not in since:
            since[pid] = ts
        if direction == "credit":
            last_payment[pid] = ts
    now = datetime.now(timezone.utc)
    out = []
    for p in parties:
        start = since.get(p.id) or p.last_activity_at or now
        days = max(0, (now - start).days)
        bucket = "overdue" if days > 7 else "due"
        risk = "high" if days > 30 else ("medium" if days > 14 else "low")
        out.append({"party_id": str(p.id), "name": p.name, "phone": p.phone, "balance": f(p.balance), "days": days,
                    "status": bucket, "risk": risk,
                    "last_payment_at": last_payment[p.id].isoformat() if p.id in last_payment else None,
                    "credit_limit": f(p.credit_limit) if p.credit_limit else None,
                    "priority": round(f(p.balance) * (1 + days / 7), 2)})
    out.sort(key=lambda r: r["priority"], reverse=True)
    return out


def reminder_text(lang: str, business_name: str, party: str, amount: float, days: int) -> str:
    amt = fmt_inr(amount)
    msgs = {
        "en": f"Namaste {party}, a friendly reminder from {business_name}: ₹{amt} is pending on your account. You can pay by UPI or cash. Thank you!",
        "hi": f"नमस्ते {party} जी, {business_name} की ओर से याद दिला रहे हैं: आपके खाते में ₹{amt} बाकी है। UPI या नकद से भुगतान कर सकते हैं। धन्यवाद!",
        "kn": f"ನಮಸ್ಕಾರ {party}, {business_name} ಕಡೆಯಿಂದ ನೆನಪು: ನಿಮ್ಮ ಖಾತೆಯಲ್ಲಿ ₹{amt} ಬಾಕಿ ಇದೆ. UPI ಅಥವಾ ನಗದು ಮೂಲಕ ಪಾವತಿಸಬಹುದು. ಧನ್ಯವಾದಗಳು!",
        "ta": f"வணக்கம் {party}, {business_name} சார்பில் நினைவூட்டல்: உங்கள் கணக்கில் ₹{amt} நிலுவை உள்ளது. UPI அல்லது ரொக்கமாக செலுத்தலாம். நன்றி!",
        "te": f"నమస్తే {party}, {business_name} నుండి గుర్తు: మీ ఖాతాలో ₹{amt} బాకీ ఉంది. UPI లేదా నగదుతో చెల్లించవచ్చు. ధన్యవాదాలు!",
        "ml": f"നമസ്കാരം {party}, {business_name}-ൽ നിന്നുള്ള ഓർമ്മപ്പെടുത്തൽ: നിങ്ങളുടെ കണക്കിൽ ₹{amt} ബാക്കിയുണ്ട്. UPI അല്ലെങ്കിൽ പണമായി അടയ്ക്കാം. നന്ദി!",
        "mr": f"नमस्कार {party}, {business_name} कडून आठवण: तुमच्या खात्यात ₹{amt} बाकी आहेत. UPI किंवा रोखीने भरू शकता. धन्यवाद!",
        "bn": f"নমস্কার {party}, {business_name}-এর পক্ষ থেকে মনে করিয়ে দিচ্ছি: আপনার খাতায় ₹{amt} বাকি আছে। UPI বা নগদে দিতে পারেন। ধন্যবাদ!",
    }
    return msgs.get(lang, msgs["en"])


def whatsapp_link(phone: str | None, text: str) -> str | None:
    if not phone:
        return None
    from urllib.parse import quote
    digits = "".join(c for c in phone if c.isdigit())[-10:]
    return f"https://wa.me/91{digits}?text={quote(text)}"


# --------------------------------------------------------------------------- operations
async def operations(session: AsyncSession, bid: uuid.UUID) -> dict:
    out: dict = {}
    pend = (await session.execute(
        select(Order, Delivery.status, Party.name).join(Delivery, Delivery.order_id == Order.id)
        .outerjoin(Party, Party.id == Order.party_id)
        .where(Order.business_id == bid, Delivery.status != "delivered").order_by(Order.created_at)
    )).all()
    out["orders_pending"] = [{"id": str(o.id), "number": o.number, "invoice": o.invoice_number, "party": pname,
                              "total": f(o.total), "status": dstatus, "created_at": o.created_at.isoformat(),
                              "lines": [{"name": ln.description, "qty": float(ln.qty), "unit": ln.unit, "short": float(ln.short_qty or 0)} for ln in o.lines]}
                             for o, dstatus, pname in pend]
    pos = (await session.execute(
        select(ProductionOrder, Item.name, Item.unit).outerjoin(Item, Item.id == ProductionOrder.item_id)
        .where(ProductionOrder.business_id == bid).order_by(ProductionOrder.due_date)
    )).all()
    today_start, today_end = day_bounds(today_ist())
    today_logs = dict((await session.execute(
        select(ProductionLog.production_order_id, func.sum(ProductionLog.qty))
        .where(ProductionLog.business_id == bid, ProductionLog.created_at >= today_start, ProductionLog.created_at < today_end)
        .group_by(ProductionLog.production_order_id)
    )).all())
    out["production"] = []
    for po, iname, unit in pos:
        target, done = float(po.target_qty or 0), float(po.completed_qty or 0)
        days_left = (po.due_date - today_ist()).days if po.due_date else None
        need_per_day = round((target - done) / days_left, 1) if days_left and days_left > 0 and target > done else None
        out["production"].append({"id": str(po.id), "reference": po.reference, "item": iname, "unit": unit,
                                  "target": target, "done": done, "pct": round(100 * done / target, 1) if target else None,
                                  "today": float(today_logs.get(po.id, 0)), "daily_target": float(po.daily_target or 0),
                                  "due_date": po.due_date.isoformat() if po.due_date else None, "days_left": days_left,
                                  "needed_per_day": need_per_day, "status": po.status,
                                  "on_track": (need_per_day is None) or (float(po.daily_target or 0) >= need_per_day)})
    vehicles = (await session.execute(select(Vehicle).where(Vehicle.business_id == bid))).scalars().all()
    if vehicles:
        trips = (await session.execute(
            select(Trip, Vehicle.reg_no, Party.name).join(Vehicle, Vehicle.id == Trip.vehicle_id)
            .outerjoin(Party, Party.id == Trip.party_id)
            .where(Trip.business_id == bid, (Trip.status == "in_transit") | (Trip.completed_at >= today_start))
        )).all()
        active = {t.vehicle_id for t, _, _ in trips if t.status == "in_transit"}
        done_today = [t for t, _, _ in trips if t.status == "delivered" and t.completed_at and t.completed_at >= today_start]
        busy = active | {t.vehicle_id for t in done_today}
        out["fleet"] = {"vehicles": len(vehicles), "on_road": len(active), "trips_today": len(done_today),
                        "utilization": round(100 * len(busy) / len(vehicles)),
                        "trips": [{"id": str(t.id), "vehicle": reg, "origin": t.origin, "destination": t.destination,
                                   "party": pname, "status": t.status, "freight": f(t.freight),
                                   "completed_at": t.completed_at.isoformat() if t.completed_at else None}
                                  for t, reg, pname in trips],
                        "idle": [v.reg_no for v in vehicles if v.id not in busy]}
    # service businesses: the jobs done in the last week, newest first
    service_ids = [i for i, m in (await session.execute(select(Item.id, Item.meta).where(Item.business_id == bid))).all()
                   if (m or {}).get("service")]
    if service_ids:
        since = datetime.now(timezone.utc) - timedelta(days=7)
        rows = (await session.execute(
            select(Transaction, TransactionLine.description, Party.name)
            .join(TransactionLine, TransactionLine.transaction_id == Transaction.id)
            .outerjoin(Party, Party.id == Transaction.party_id)
            .where(Transaction.business_id == bid, Transaction.kind == "sale", Transaction.status != "void",
                   Transaction.created_at >= since, TransactionLine.item_id.in_(service_ids))
            .order_by(Transaction.created_at.desc()).limit(40))).all()
        out["jobs"] = [{"id": str(t.id), "job": desc, "party": pname, "amount": f(t.total), "paid": f(t.paid),
                        "mode": t.mode, "created_at": t.created_at.isoformat(),
                        "today": t.created_at >= today_start} for t, desc, pname in rows]
    return out


# --------------------------------------------------------------------------- headline numbers
async def summary(session: AsyncSession, bid: uuid.UUID, use_cache: bool = False) -> dict:
    """Today's figures. Read fresh by default: a cached copy taken while another request was still saving
    could show an old sales total for up to KPI_TTL seconds."""
    key = f"kpi:summary:{bid}"
    if use_cache:
        cached = await cache.get_json(key)
        if cached:
            return cached
    today = today_ist()
    t = await day_totals(session, bid, today)
    y = await day_totals(session, bid, today - timedelta(days=1))
    recv = await receivables(session, bid)
    stock = await stock_view(session, bid)
    low = [s for s in stock if s["status"] in ("low", "out")]
    expiring = [s for s in stock if s["days_to_expiry"] is not None and s["days_to_expiry"] <= 60]
    payables = (await session.execute(select(func.sum(Party.balance)).where(Party.business_id == bid, Party.balance < 0))).scalar() or 0
    out = {
        "date": today.isoformat(),
        "sales_today": t["sales"], "bills_today": t["bills"], "sales_yesterday": y["sales"],
        "sales_change_pct": round(100 * (t["sales"] - y["sales"]) / y["sales"], 1) if y["sales"] else None,
        "profit_today": t["profit"], "expenses_today": t["expenses"], "collections_today": t["collections"],
        "cash_in_today": t["cash_in"], "cash_out_today": t["cash_out"],
        "outstanding": round(sum(r["balance"] for r in recv), 2), "debtors": len(recv),
        "overdue": round(sum(r["balance"] for r in recv if r["status"] == "overdue"), 2),
        "overdue_count": sum(1 for r in recv if r["status"] == "overdue"),
        "payables": round(abs(float(payables)), 2),
        "low_stock_count": len(low), "out_of_stock_count": sum(1 for s in low if s["status"] == "out"),
        "low_stock": [{"name": s["name"], "available": s["available"], "unit": s["unit"], "status": s["status"]} for s in low[:6]],
        "expiring_count": len(expiring),
        "top_debtor": {"name": recv[0]["name"], "balance": recv[0]["balance"]} if recv else None,
    }
    await cache.set_json(key, out, KPI_TTL)
    return out


async def health_and_lending(session: AsyncSession, bid: uuid.UUID) -> dict:
    s30 = await series(session, bid, 30)
    sales = [d["sales"] for d in s30]
    total_sales = sum(sales)
    credit_sales = (await session.execute(
        select(func.sum(Transaction.total - Transaction.paid)).where(
            _posted(bid), Transaction.kind == "sale", Transaction.created_at >= datetime.now(timezone.utc) - timedelta(days=30))
    )).scalar() or 0
    collections = sum(d["collections"] for d in s30)
    profit = sum(d["profit"] for d in s30)
    last7, prev7 = sum(sales[-7:]), sum(sales[-14:-7])
    stock = await stock_view(session, bid)
    tracked = [s for s in stock if not s["service"]]
    stock_health = 1 - (sum(1 for s in tracked if s["status"] in ("low", "out")) / len(tracked)) if tracked else 1.0
    collection_eff = min(1.0, collections / float(credit_sales)) if float(credit_sales) > 0 else 1.0
    growth = (last7 - prev7) / prev7 if prev7 else 0.0
    margin = profit / total_sales if total_sales else 0.0
    active_days = sum(1 for v in sales if v > 0)
    mean = total_sales / 30 if total_sales else 0
    sd = math.sqrt(sum((v - mean) ** 2 for v in sales) / 30) if total_sales else 0
    stability = max(0.0, 1 - (sd / mean if mean else 1))
    components = {
        "collections": round(100 * collection_eff), "growth": round(max(0, min(100, 50 + growth * 250))),
        "stock": round(100 * stock_health), "margin": round(max(0, min(100, margin * 400))),
        "consistency": round(100 * active_days / 30),
    }
    weights = {"collections": 0.3, "growth": 0.15, "stock": 0.2, "margin": 0.2, "consistency": 0.15}
    score = round(sum(components[k] * w for k, w in weights.items()))
    readiness_score = round(0.4 * components["consistency"] + 0.3 * components["collections"] + 0.3 * round(100 * stability))
    monthly = total_sales
    band = "ready" if readiness_score >= 70 else ("building" if readiness_score >= 45 else "early")
    return {
        "health": {"score": score, "components": components,
                   "label": "Strong" if score >= 75 else ("Stable" if score >= 55 else "Needs attention")},
        "lending": {"score": readiness_score, "band": band, "monthly_revenue": round(monthly, 2),
                    "recorded_days": active_days, "revenue_stability": round(100 * stability),
                    "indicative_working_capital": round(monthly * 0.25 / 1000) * 1000 if band != "early" else 0,
                    "note": "Indicative only, from BOS records. Not a loan offer."},
        "forecast": {"next_7_days": forecast(sales, 7), "basis": "14-day least-squares trend"},
    }
