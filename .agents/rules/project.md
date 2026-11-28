---
trigger: always_on
description: Ground rules for every change in the BOS repository
---
- Python 3.12, FastAPI, SQLAlchemy 2 async, LangGraph. Keep functions small and typed.
- Money is `Decimal` in the database and Indian-grouped (₹1,26,000) in every reply. Never use float for stored money.
- Any change that writes data goes through an agent node and records an effect so `undo` can reverse it.
- Writes above ₹1,00,000, low-confidence understanding, unknown parties and overselling must stop at the Guardrail
  node and ask; do not bypass `gate_node`.
- New user-facing text: add the key to `backend/app/i18n/replies.py` (server replies) or `shared/ui_strings.json`
  (UI), in all eight languages: en, hi, kn, ta, te, ml, mr, bn. Copy `shared/ui_strings.json` to
  `backend/app/web/i18n.json` and `mobile/assets/i18n.json` after editing.
- Run `python bos.py test` and `python bos.py lint` before saying a task is done. Do not weaken or delete a failing test to pass.
- Never write secrets into files. Use `.env` locally (git-ignored) and Secret Manager in Google Cloud.
