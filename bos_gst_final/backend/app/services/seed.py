"""Seed a business with its industry catalogue and 30 days of believable history,
so dashboards, collections and forecasts are alive from the first demo minute."""
from __future__ import annotations

import random
import uuid
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal

from sqlalchemy.ext.asyncio import AsyncSession

from app import audit
from app.i18n.lexicon import ALIAS_INDEX, GOODS
from app.models import (
    Business,
    Delivery,
    Item,
    LedgerEntry,
    Order,
    OrderLine,
    Party,
    ProductionLog,
    ProductionOrder,
    StockMovement,
    Transaction,
    TransactionLine,
    Trip,
    Vehicle,
)
from app.services.catalog import BUSINESS_TYPES
from app.services.timeutil import IST, now_ist, today_ist

D = Decimal


def _aliases_for(name: str, extra: list[str]) -> list[str]:
    canonical = ALIAS_INDEX.get(name.lower())
    base = list(GOODS.get(canonical, {}).get("aliases", [])) if canonical else []
    return sorted({a.lower() for a in base + extra})


def _ts(d: date, rng: random.Random, latest: datetime | None = None) -> datetime:
    hour = rng.randint(9, 20)
    dt = datetime.combine(d, time(hour, rng.randint(0, 59)), tzinfo=IST)
    if latest and dt > latest:
        dt = latest - timedelta(minutes=rng.randint(5, 90))
    return dt.astimezone(timezone.utc)


def _qty_for(unit: str, rng: random.Random, btype: str) -> Decimal:
    if unit in ("kg", "l"):
        return D(rng.choice([1, 1, 2, 2, 3, 5, 5, 10]))
    if unit in ("bag",):
        return D(rng.choice([10, 20, 25, 50, 100] if btype == "construction" else [2, 5, 10]))
    if unit in ("crate", "carton"):
        return D(rng.choice([2, 5, 10, 15, 20]))
    if unit == "ton":
        return D(rng.choice([2, 3, 5, 8]))
    if unit == "m":
        return D(rng.choice([100, 200, 400, 600]))
    if unit == "strip":
        return D(rng.choice([10, 20, 30, 50, 100]))
    if unit == "trip" or unit == "job":
        return D(1)
    if btype == "manufacturing" and unit == "pcs":
        return D(rng.choice([100, 150, 200, 300]))   # factory dispatches go out by the hundred
    if btype == "construction" and unit == "pcs":
        return D(rng.choice([1000, 2000, 5000]))
    return D(rng.choice([1, 2, 3, 4, 6, 12]))


async def seed_business(session: AsyncSession, business: Business, days: int = 30, history: bool = True) -> dict:
    spec = BUSINESS_TYPES.get(business.type, BUSINESS_TYPES["kirana"])
    rng = random.Random(f"bos-{business.type}")
    is_service = bool(spec.get("service"))
    today = today_ist()
    now = now_ist()

    # ---------------- catalogue
    items: list[Item] = []
    for name, unit, sale, cost, stock, reorder, cat, extra in spec["items"]:
        meta = {}
        if name in spec.get("expiry_days", {}):
            meta["expiry"] = (today + timedelta(days=spec["expiry_days"][name])).isoformat()
            meta["batch"] = f"B{rng.randint(1000, 9999)}"
        if is_service or unit in ("trip", "job"):
            meta["service"] = True
        it = Item(business_id=business.id, name=name, unit=unit, sale_price=D(str(sale)), cost_price=D(str(cost)),
                  stock_qty=D(str(stock)), reorder_level=D(str(reorder)), category=cat, aliases=_aliases_for(name, extra),
                  meta=meta)
        items.append(it)
    session.add_all(items)

    customers = [Party(business_id=business.id, name=n, phone=p, aliases=[a.lower() for a in al], kind="customer")
                 for n, p, al in spec["customers"]]
    suppliers = [Party(business_id=business.id, name=n, phone=p, aliases=[a.lower() for a in al], kind="supplier")
                 for n, p, al in spec["suppliers"]]
    session.add_all(customers + suppliers)
    await session.flush()

    balances: dict[uuid.UUID, Decimal] = {p.id: D("0") for p in customers + suppliers}
    pending_ledger: list[LedgerEntry] = []   # added after transactions are flushed (FK order)
    last_activity: dict[uuid.UUID, datetime] = {}
    stats = {"transactions": 0}

    def ledger(party: Party, txn: Transaction | None, direction: str, amount: Decimal, ts: datetime, note: str) -> None:
        delta = amount if direction == "debit" else -amount
        balances[party.id] += delta
        pending_ledger.append(LedgerEntry(business_id=business.id, party_id=party.id, transaction_id=txn.id if txn else None,
                                          direction=direction, amount=amount, balance_after=balances[party.id], note=note, created_at=ts))
        last_activity[party.id] = max(last_activity.get(party.id, ts), ts)

    gross = [D("0")]

    def payment_out(ts: datetime, party: Party, amount: Decimal, mode: str) -> None:
        txn = Transaction(id=uuid.uuid4(), business_id=business.id, kind="payment_out", party_id=party.id, total=amount,
                          paid=amount, mode=mode, created_at=ts)
        session.add(txn); stats["transactions"] += 1
        ledger(party, txn, "debit", amount, ts, "Payment made")

    def sale(ts: datetime, party: Party | None, lines: list[tuple[Item, Decimal]], mode: str, note: str | None = None) -> Transaction:
        txn = Transaction(id=uuid.uuid4(), business_id=business.id, kind="sale", party_id=party.id if party else None,
                          mode=mode, created_at=ts, note=note)
        total = cost = D("0")
        for it, q in lines:
            amt = (q * it.sale_price).quantize(D("0.01"))
            c = (q * (it.cost_price or 0)).quantize(D("0.01"))
            total += amt; cost += c
            txn.lines.append(TransactionLine(item_id=it.id, description=it.name, qty=q, unit=it.unit,
                                             unit_price=it.sale_price, amount=amt, cost_amount=c))
            if not it.meta.get("service"):
                session.add(StockMovement(business_id=business.id, item_id=it.id, qty_delta=-q, kind="sale",
                                          transaction_id=txn.id, created_at=ts))
        txn.total, txn.cost_total = total, cost
        gross[0] += total - cost
        txn.paid = D("0") if mode == "credit" else total
        session.add(txn)
        stats["transactions"] += 1
        if party and mode == "credit":
            ledger(party, txn, "debit", total, ts, "Credit sale")
        return txn

    def payment_in(ts: datetime, party: Party, amount: Decimal, mode: str) -> None:
        txn = Transaction(id=uuid.uuid4(), business_id=business.id, kind="payment_in", party_id=party.id, total=amount,
                          paid=amount, mode=mode, created_at=ts)
        session.add(txn); stats["transactions"] += 1
        ledger(party, txn, "credit", amount, ts, "Payment received")

    def expense(ts: datetime, amount: Decimal, category: str, mode: str = "cash") -> None:
        session.add(Transaction(business_id=business.id, kind="expense", total=amount, paid=amount, mode=mode,
                                category=category, created_at=ts))
        stats["transactions"] += 1

    def purchase(ts: datetime, supplier: Party, lines: list[tuple[Item, Decimal]], mode: str) -> None:
        txn = Transaction(id=uuid.uuid4(), business_id=business.id, kind="purchase", party_id=supplier.id, mode=mode, created_at=ts)
        total = D("0")
        for it, q in lines:
            amt = (q * (it.cost_price or 0)).quantize(D("0.01"))
            total += amt
            txn.lines.append(TransactionLine(item_id=it.id, description=it.name, qty=q, unit=it.unit,
                                             unit_price=it.cost_price or 0, amount=amt))
            session.add(StockMovement(business_id=business.id, item_id=it.id, qty_delta=q, kind="purchase",
                                      transaction_id=txn.id, created_at=ts))
        txn.total = total
        txn.paid = D("0") if mode == "credit" else total
        session.add(txn); stats["transactions"] += 1
        if mode == "credit":
            ledger(supplier, txn, "credit", total, ts, "Credit purchase")   # we owe them -> negative balance

    sellable = [i for i in items if i.category not in ("Raw material", "Trims", "Packaging")] or items
    if history:
        lo, hi = spec["daily_sales"]
        for back in range(days, -1, -1):
            d = today - timedelta(days=back)
            is_today = back == 0
            n = rng.randint(lo, hi)
            if is_today:
                frac = max(0.25, min(1.0, (now.hour - 8) / 13))
                n = max(2 if lo else 0, int(n * frac))
            weekday_boost = 1.25 if d.weekday() in (5, 6) else 1.0
            n = int(round(n * weekday_boost))
            for _ in range(n):
                k = 1 if business.type in ("construction", "logistics", "services", "manufacturing", "textile") else rng.randint(1, 3)
                picks = rng.sample(sellable, min(k, len(sellable)))
                lines = [(it, _qty_for(it.unit, rng, business.type)) for it in picks]
                credit = rng.random() < spec["credit_share"]
                party = rng.choice(customers) if (credit or rng.random() < 0.3) else None
                mode = "credit" if (credit and party) else rng.choice(["cash", "upi", "upi"])
                sale(_ts(d, rng, now if is_today else None), party, lines, mode)
            # collections: some debtors pay part of what they owe
            for c in customers:
                if balances[c.id] > 0 and rng.random() < (0.22 if back > 0 else 0.1):
                    amt = (balances[c.id] * D(str(rng.choice([0.3, 0.5, 0.5, 1.0])))).quantize(D("1"))
                    if amt > 0:
                        payment_in(_ts(d, rng, now if is_today else None), c, amt, rng.choice(["cash", "upi", "bank"]))
            # restocking: fast-moving shops twice a week, others weekly
            fast = business.type in ("kirana", "retail", "medical", "wholesale")
            if (d.weekday() in (1, 5) if fast else d.weekday() == 1) and suppliers and not is_service and business.type != "logistics":
                sup = rng.choice(suppliers)
                mult, count = (D("3"), 5) if fast else (D("2"), 3)
                restock = [(it, (it.reorder_level or D("10")) * mult if it.reorder_level else D("50")) for it in rng.sample(items, min(count, len(items)))
                           if not it.meta.get("service")]
                if restock:
                    purchase(_ts(d, rng), sup, restock, rng.choice(["credit", "bank"]))
            # pay suppliers on Fridays: clear part of what we owe them
            if d.weekday() == 4:
                for sup in suppliers:
                    if balances[sup.id] < 0 and rng.random() < 0.7:
                        amt = (-balances[sup.id] * D(str(rng.choice([0.5, 0.75, 1.0])))).quantize(D("1"))
                        if amt > 0:
                            payment_out(_ts(d, rng), sup, amt, rng.choice(["bank", "upi"]))
            # daily small expenses (fixed costs are added after the loop, sized to the business's margin)
            if business.type != "logistics" and rng.random() < 0.6:
                expense(_ts(d, rng, now if is_today else None), D(str(rng.choice([60, 80, 120, 150, 200]))), "tea & snacks", "cash")
        # fixed costs sized to the gross margin, so every demo business ends the month in a believable profit
        monthly_gross = gross[0] / D(str(days + 1)) * D("30")
        r500 = lambda x: max(D("500"), (x / D("500")).quantize(D("1")) * D("500"))
        for back in range(days, -1, -1):
            d = today - timedelta(days=back)
            is_today = back == 0
            if d.day == 1:
                expense(_ts(d, rng), r500(monthly_gross * D("0.18")), "rent", "bank")
            if d.day == 5:
                expense(_ts(d, rng), r500(monthly_gross * D(str(rng.choice([0.05, 0.06, 0.07])))), "electricity", "upi")
            if d.day == 7:
                expense(_ts(d, rng), r500(monthly_gross * D("0.28")), "salary", "bank")
            if business.type == "logistics":
                expense(_ts(d, rng, now if is_today else None), r500(monthly_gross / D("30") * D(str(rng.choice([0.08, 0.1, 0.12])))), "fuel", "upi")

    # ---------------- demo-critical facts (pinned, not random)
    if business.type == "kirana":
        ramesh = customers[0]
        rice = next(i for i in items if i.name == "Rice"); oil = next(i for i in items if i.name == "Cooking Oil")
        dal = next(i for i in items if i.name == "Toor Dal")
        # make Ramesh's balance exactly 4,200 with the oldest unpaid credit 12 days ago
        if balances[ramesh.id] > 0:   # settle history so the pinned story starts clean
            payment_in(datetime.combine(today - timedelta(days=14), time(10, 30), tzinfo=IST).astimezone(timezone.utc),
                       ramesh, balances[ramesh.id], "cash")
        sale(datetime.combine(today - timedelta(days=12), time(18, 20), tzinfo=IST).astimezone(timezone.utc), ramesh,
             [(rice, D("25")), (dal, D("5")), (oil, D("2"))], "credit", "Monthly ration")
        cur = balances[ramesh.id]
        sale(datetime.combine(today - timedelta(days=4), time(19, 5), tzinfo=IST).astimezone(timezone.utc), ramesh,
             [(oil, D("5")), (rice, D("10")), (dal, D("5"))], "credit")
        diff = balances[ramesh.id] - D("4200")
        if diff > 0:
            payment_in(datetime.combine(today - timedelta(days=2), time(11, 0), tzinfo=IST).astimezone(timezone.utc), ramesh, diff, "upi")
        del cur

    # ---------------- industry operations
    if business.type in ("manufacturing", "textile"):
        by_name = {i.name: i for i in items}
        cust = {c.name: c for c in customers}
        for ref, item_name, target, done, daily, due_in, _cust in spec.get("production", []):
            po = ProductionOrder(business_id=business.id, reference=ref, item_id=by_name[item_name].id, target_qty=D(target),
                                 completed_qty=D(done), daily_target=D(daily), due_date=today + timedelta(days=due_in))
            session.add(po); await session.flush()
            remaining = D(done)
            for back in range(10, 0, -1):
                q = min(remaining, D(str(int(daily * rng.uniform(0.75, 1.05)))))
                if q <= 0:
                    break
                d = today - timedelta(days=back)
                session.add(ProductionLog(business_id=business.id, production_order_id=po.id, qty=q, created_at=_ts(d, rng)))
                remaining -= q
            if remaining > 0:
                session.add(ProductionLog(business_id=business.id, production_order_id=po.id, qty=remaining,
                                          created_at=_ts(today - timedelta(days=11), rng)))
        del cust

    if business.type == "logistics":
        vmap = {}
        for reg, kind, driver in spec["vehicles"]:
            v = Vehicle(business_id=business.id, reg_no=reg, kind=kind, driver_name=driver)
            session.add(v); vmap[reg] = v
        await session.flush()
        cmap = {c.name: c for c in customers}
        cities = ["Bengaluru", "Chennai", "Hyderabad", "Hosur", "Mysuru", "Coimbatore", "Vijayawada", "Pune"]
        for back in range(days, 0, -1):
            d = today - timedelta(days=back)
            for _ in range(rng.randint(2, 4)):
                v = rng.choice(list(vmap.values()))
                o, de = rng.sample(cities, 2)
                st = _ts(d, rng) - timedelta(hours=10)
                session.add(Trip(business_id=business.id, vehicle_id=v.id, party_id=rng.choice(customers).id, origin=o,
                                 destination=de, status="delivered", started_at=st, completed_at=st + timedelta(hours=rng.randint(6, 16)),
                                 freight=D(str(rng.randint(15000, 42000)))))
        for reg, o, de, cname, freight in spec["trips"]:
            session.add(Trip(business_id=business.id, vehicle_id=vmap[reg].id, party_id=cmap[cname].id, origin=o, destination=de,
                             status="in_transit", started_at=(now - timedelta(hours=rng.randint(8, 20))).astimezone(timezone.utc),
                             freight=D(freight)))

    if business.type == "wholesale":
        seq = 0
        for back, cust_idx, picks in [(1, 1, [(0, 10), (3, 4)]), (0, 2, [(1, 8), (2, 6)]), (0, 3, [(4, 3), (5, 10)])]:
            cust = customers[cust_idx]
            ts = _ts(today - timedelta(days=back), rng, now)
            seq += 1
            num = f"SO-{(today - timedelta(days=back)).strftime('%y%m%d')}-{seq:03d}"
            order = Order(business_id=business.id, party_id=cust.id, number=num, invoice_number=num.replace("SO", "INV"),
                          status="confirmed", created_at=ts)
            total = D("0")
            for idx, q in picks:
                it = items[idx]
                amt = it.sale_price * q
                total += amt
                order.lines.append(OrderLine(item_id=it.id, description=it.name, qty=D(q), unit=it.unit, unit_price=it.sale_price, amount=amt))
                it.reserved_qty = (it.reserved_qty or 0) + D(q)
            order.total = total
            session.add(order); await session.flush()
            txn = Transaction(id=uuid.uuid4(), business_id=business.id, kind="sale", party_id=cust.id, mode="credit",
                              total=total, paid=D("0"), created_at=ts, note=f"Invoice {order.invoice_number}",
                              cost_total=sum((ln.qty * (items[i].cost_price or 0) for (i, _), ln in zip(picks, order.lines, strict=False)), D("0")))
            for (i, _), ln in zip(picks, order.lines, strict=False):
                txn.lines.append(TransactionLine(item_id=ln.item_id, description=ln.description, qty=ln.qty, unit=ln.unit,
                                                 unit_price=ln.unit_price, amount=ln.amount, cost_amount=ln.qty * (items[i].cost_price or 0)))
            session.add(txn); stats["transactions"] += 1
            ledger(cust, txn, "debit", total, ts, f"Invoice {order.invoice_number}")
            order.transaction_id = txn.id
            session.add(Delivery(business_id=business.id, order_id=order.id, status="queued", sequence=seq, created_at=ts))

    # ---------------- final balances
    await session.flush()
    # running balances in date order: the khata statement reads top to bottom like a real one
    run: dict = {}
    for e in sorted(pending_ledger, key=lambda x: x.created_at):
        run[e.party_id] = run.get(e.party_id, D("0")) + (e.amount if e.direction == "debit" else -e.amount)
        e.balance_after = run[e.party_id]
    session.add_all(pending_ledger)
    for p in customers + suppliers:
        p.balance = balances[p.id]
        p.last_activity_at = last_activity.get(p.id)
    await session.flush()
    await audit.append(session, business.id, None, "business.seeded", "business", str(business.id),
                       {"type": business.type, "items": len(items), "parties": len(customers) + len(suppliers),
                        "transactions": stats["transactions"]})
    return {"items": len(items), "parties": len(customers) + len(suppliers), "transactions": stats["transactions"]}


async def starter_items(session: AsyncSession, business: Business) -> int:
    """A real new business: the usual items for its trade with typical prices and zero stock. No customers,
    no sales, no history: the owner's own words fill the books from the first sentence."""
    spec = BUSINESS_TYPES.get(business.type, BUSINESS_TYPES["kirana"])
    is_service = bool(spec.get("service"))
    n = 0
    for name, unit, sale, cost, _stock, reorder, cat, extra in spec["items"]:
        meta = {"service": True} if is_service or unit in ("trip", "job") else {}
        session.add(Item(business_id=business.id, name=name, unit=unit, sale_price=D(str(sale)), cost_price=D(str(cost)),
                         stock_qty=D("0"), reorder_level=D(str(reorder)), category=cat, aliases=_aliases_for(name, extra), meta=meta))
        n += 1
    await session.flush()
    return n
