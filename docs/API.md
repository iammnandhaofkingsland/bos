# BOS API

Base URL: `http://localhost:8080` locally (or `docker compose up --build`), or your Cloud Run URL in production. Interactive docs: `/docs`.

Every business call needs `Authorization: Bearer <access_token>` and `X-Business-Id: <business id>`.

| Method | Path | What it does |
|---|---|---|
| GET | `/healthz` | Liveness: the process is up |
| GET | `/readyz` | Readiness: database and cache reachable |
| GET | `/v1/analytics` | Series, totals, top items, expenses, health, lending view, forecast |
| GET | `/v1/audit/verify` | Re-check the hash chain of the audit log |
| POST | `/v1/auth/logout` | Revoke a refresh token |
| POST | `/v1/auth/otp/request` | Send a 6-digit code to a phone (demo numbers always get `123456`) |
| POST | `/v1/auth/otp/verify` | Exchange phone + code for access and refresh tokens |
| POST | `/v1/auth/refresh` | Rotate tokens (the old refresh token stops working) |
| GET / POST | `/v1/businesses` | List or create businesses (`start`: `starter` \| `empty` \| `sample`) |
| POST | `/v1/businesses/members` | Add Member |
| GET | `/v1/businesses/{business_id}/examples` | Language-specific sample sentences for a business |
| GET | `/v1/collections` | Receivables by priority with WhatsApp reminder links |
| POST | `/v1/collections/{party_id}/remind` | Reminder text and WhatsApp link for one customer |
| GET / POST | `/v1/commands` | Say one sentence (`text`, `channel`, `language`) → agents run → reply / list history |
| GET | `/v1/commands/graph` | The LangGraph agent graph as Mermaid |
| POST | `/v1/commands/undo` | Reverse the last executed command |
| GET | `/v1/commands/{command_id}` | One command with its full trace |
| POST | `/v1/commands/{command_id}/cancel` | Drop a held command |
| POST | `/v1/commands/{command_id}/confirm` | Approve a held command, optionally filling a missing amount or party |
| GET | `/v1/dashboard` | Home screen: today's figures, week, examples, recent commands, operations |
| POST | `/v1/demo/bootstrap` | Create the nine demo businesses for this user |
| POST | `/v1/demo/guest` | Create a private guest account with 9 seeded sample businesses |
| POST | `/v1/demo/open` | Open (or create) the user's isolated demo kirana business |
| POST | `/v1/demo/scenario/{name}` | Run a live mentor demo (`bank_sms`, `merchant`, `merchant_bank`, `dues_upi`, `gst_reset`) |
| GET | `/v1/gst` | GST overview: registration profile, upcoming return, alerts |
| PUT | `/v1/gst/profile` | Save GSTIN, legal name, scheme (`regular` \| `composition`), and filing frequency |
| GET | `/v1/gst/check-gstin` | Validate a 15-character GSTIN and extract state code |
| GET | `/v1/gst/hsn` | Search HSN/SAC suggestions and current GST rates |
| GET / PUT | `/v1/gst/items`, `/v1/gst/items/{item_id}` | List items with suggested HSN/rates or update an item's HSN and GST rate |
| GET / PUT | `/v1/gst/parties`, `/v1/gst/parties/{party_id}` | List or update customer/supplier GSTIN and state code |
| GET | `/v1/gst/invoices` | Line-by-line sales invoices for a GST period |
| GET | `/v1/gst/returns/{rid}` | Return summary, tax breakdown, blocking issues, and source totals |
| GET | `/v1/gst/returns/{rid}/json` | Download GSTR-1 / GSTR-3B / CMP-08 JSON payload |
| POST | `/v1/gst/returns/{rid}/approve` | Owner approves return and requests filing OTP |
| POST | `/v1/gst/returns/{rid}/file` | Submit OTP (`575757` in practice mode) and file return for ARN |
| POST | `/v1/gst/returns/{rid}/paid` | Record challan payment (or fund practice ledger in sandbox mode) |
| POST | `/v1/gst/cron` | Monthly Cloud Scheduler trigger (`X-Cron-Key`) to prepare returns |
| GET | `/v1/inventory` | Stock with days of cover, reorder suggestions, expiry |
| POST | `/v1/inventory/items` | Add Item |
| PATCH / DELETE | `/v1/inventory/items/{item_id}` | Update stock/price/name or hide item |
| POST | `/v1/inventory/items/{item_id}/merge` | Merge duplicate item stock and aliases into another item |
| GET / PATCH | `/v1/me` | Who I am and my businesses / update language or name |
| GET | `/v1/meta` | Languages, business types, voice capabilities, demo mode |
| GET | `/v1/operations` | Orders queue, production progress, fleet, service jobs |
| GET / POST | `/v1/parties` | Customers and suppliers |
| GET | `/v1/parties/{party_id}` | One party's khata (ledger) |
| GET | `/v1/payments` | Today's UPI payments, totals by source, and spoken summary |
| GET / PUT | `/v1/payments/settings` | Configure UPI capture (`merchant` \| `bank`, `verify`, `window_min`) |
| POST / DELETE | `/v1/payments/devices` | Link or revoke an Android/iPhone UPI capture inbox link |
| POST | `/v1/payments/inbox/{token}` | Token-authenticated phone webhook for bank SMS / merchant alerts |
| POST | `/v1/payments/signals` | Paste a bank SMS or merchant alert for parsing and matching |
| POST | `/v1/payments/{signal_id}/accept`, `/ignore` | Manually book or ignore a waiting/review UPI signal |
| DELETE | `/v1/payments/{signal_id}` | Erase stored message text while keeping the books entry |
| GET | `/v1/voice/capabilities` | Which speech providers are active |
| POST | `/v1/voice/command` | Audio file → text → command, in one call |
| POST | `/v1/voice/speak` | Text → audio (server TTS) |
| POST | `/v1/voice/transcribe` | Audio file → text (server STT) |

## The command result

`POST /v1/commands` with `{"text": "Ramesh ko 10 kilo chawal udhaar diya", "channel": "wispr", "language": "hi"}` returns:

| Field | Meaning |
|---|---|
| `status` | `executed`, `answered`, `needs_confirmation`, `cancelled`, `undone`, `not_understood`, `failed` |
| `reply` | `{text, language, bcp47}`: what to show and speak |
| `actions` | The structured understanding (type, party, items, amount, mode…) |
| `trace` | One entry per agent: `{agent, title, detail, status, ms}` |
| `cards` | Receipts to show: `{title, subtitle, amount, tone}` |
| `confirmation` | When held: `{reason, missing, prompt_key}`; reasons are `missing_amount`, `missing_party`, `insufficient_stock`, `unknown_item`, `low_confidence`, `high_value`, `ambiguous_party`, `missing_vehicle` |
| `kpis` | Fresh dashboard figures after the change |
| `undo_available`, `engine`, `channel`, `latency_ms` | As named |
