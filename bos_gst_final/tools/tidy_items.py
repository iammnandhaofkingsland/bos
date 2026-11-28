"""Fold misheard duplicate items into the real ones, in every business on this BOS.

    python bos.py tidy            show what would change
    python bos.py tidy --apply    change it

Before the Indian-language fixes, "50 கிலோ அரிசியும்" could create an item called "ச் அரிசியும்" next to Rice.
This finds every item whose name, read the way BOS now reads it, is another item, and merges it: stock adds up
(a sale booked against the duplicate is taken off the real item), the odd name becomes an alias, and the duplicate
leaves the list. Bills keep their lines. Nothing is deleted.
"""
import asyncio
import sys
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from sqlalchemy import select  # noqa: E402

from app.db import SessionLocal  # noqa: E402
from app.i18n.lexicon import ALIAS_INDEX  # noqa: E402
from app.models import Business, Item  # noqa: E402
from app.nlu.indic import canonicalize  # noqa: E402
from app.nlu.numbers import normalize_numbers  # noqa: E402
from app.services import kpis  # noqa: E402


def target_for(item: Item, by_name: dict[str, Item], catalog: dict[str, str]) -> Item | None:
    read = normalize_numbers(canonicalize(item.name, catalog)).strip()
    words = [w for w in read.split() if w.lower() not in ("and",)]
    for cand in (" ".join(words), *words):
        name = catalog.get(cand.lower()) or ALIAS_INDEX.get(cand.lower()) or cand
        real = by_name.get(name.lower())
        if real is not None and real.id != item.id:
            return real
    return None


async def main(apply: bool) -> int:
    changed = 0
    async with SessionLocal() as session:
        for biz in (await session.execute(select(Business))).scalars().all():
            items = [i for i in (await session.execute(select(Item).where(Item.business_id == biz.id))).scalars().all()
                     if not (i.meta or {}).get("hidden")]
            by_name = {i.name.lower(): i for i in items}
            catalog = {}
            for i in items:
                catalog[i.name.lower()] = i.name
                for a in i.aliases or []:
                    catalog.setdefault(a.lower(), i.name)
            for it in items:
                if it.name.isascii():
                    continue                     # only names written in an Indian script can be misreadings
                real = target_for(it, by_name, catalog)
                if not real:
                    continue
                changed += 1
                print(f"{biz.name}: '{it.name}' ({float(it.stock_qty):g} {it.unit}) -> {real.name} ({float(real.stock_qty):g} {real.unit})")
                if apply:
                    real.stock_qty = (real.stock_qty or Decimal(0)) + (it.stock_qty or Decimal(0))
                    real.aliases = list(dict.fromkeys([*(real.aliases or []), it.name.lower()]))[:40]
                    it.meta = {**(it.meta or {}), "hidden": True, "merged_into": str(real.id)}
                    it.stock_qty = Decimal(0); it.reserved_qty = Decimal(0)
                    await kpis.invalidate(biz.id)
        if apply:
            await session.commit()
    if not changed:
        print("Nothing to tidy: every item name is its own item.")
    elif not apply:
        print(f"\n{changed} item(s) would be merged. Run again with --apply to do it.")
    else:
        print(f"\nMerged {changed} item(s). Refresh the BOS page.")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main("--apply" in sys.argv)))
