---
description: Add a new industry (business type) to BOS end to end
---
1. Ask the user for: the type key (e.g. `bakery`), its items with unit, sale price, cost price, opening stock and
   reorder level, 3 customers, 2 suppliers, and two example sentences in English and Hindi.
2. Add the entry to `BUSINESS_TYPES` in `backend/app/services/catalog.py`, following the `kirana` entry.
3. Add `bt_<key>` to `shared/ui_strings.json` in all eight languages; copy the file to the web and mobile folders.
4. Add aliases for any new goods to `GOODS` in `backend/app/i18n/lexicon.py`.
5. Add a test in `backend/tests/test_api.py` that creates the business with sample data and says one example sentence.
6. Run `python bos.py check all`, then the `/test` workflow.
