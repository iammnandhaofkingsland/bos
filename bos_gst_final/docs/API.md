# BOS API

Base URL: `http://localhost:8080` locally, your Cloud Run URL in production. Interactive docs: `/docs`.

Every business call needs `Authorization: Bearer <access_token>` and `X-Business-Id: <business id>`.

| Method | Path | What it does |
|---|---|---|
| GET | `/healthz` | Liveness: the process is up |
| GET | `/readyz` | Readiness: database and cache reachable |
| GET | `/v1/analytics` | Series, totals, top items, expenses, health, lending view, forecast |
| GET | `/v1/audit/verify` | Re-check the hash chain of the audit log |
| POST | `/v1/auth/logout` | Revoke a refresh token |
| POST | `/v1/auth/otp/request` | Send a 6-digit code to a phone (demo numbers always get 123456) |
| POST | `/v1/auth/otp/verify` | Exchange phone + code for access and refresh tokens |
| POST | `/v1/auth/refresh` | Rotate tokens (the old refresh token stops working) |
| GET | `/v1/businesses` | List or create businesses (optionally with 30 days of sample data) |
| POST | `/v1/businesses` | List or create businesses (optionally with 30 days of sample data) |
| POST | `/v1/businesses/members` | Add Member |
| GET | `/v1/businesses/{business_id}/examples` | Examples |
| GET | `/v1/collections` | Receivables by priority with WhatsApp reminder links |
| POST | `/v1/collections/{party_id}/remind` | Reminder text and WhatsApp link for one customer |
| GET | `/v1/commands` | Say one sentence (text, channel, language) → agents run → reply / list history |
| POST | `/v1/commands` | Say one sentence (text, channel, language) → agents run → reply / list history |
| GET | `/v1/commands/graph` | The LangGraph agent graph as Mermaid |
| POST | `/v1/commands/undo` | Reverse the last executed command |
| GET | `/v1/commands/{command_id}` | One command with its full trace |
| POST | `/v1/commands/{command_id}/cancel` | Drop a held command |
| POST | `/v1/commands/{command_id}/confirm` | Approve a held command, optionally filling a missing amount or party |
| GET | `/v1/dashboard` | Home screen: today's figures, week, examples, recent commands, operations |
| POST | `/v1/demo/bootstrap` | Create the nine demo businesses for this user |
| GET | `/v1/inventory` | Stock with days of cover, reorder suggestions, expiry |
| POST | `/v1/inventory/items` | Add Item |
| PATCH | `/v1/inventory/items/{item_id}` | Patch Item |
| GET | `/v1/me` | Who I am and my businesses / update language or name |
| PATCH | `/v1/me` | Who I am and my businesses / update language or name |
| GET | `/v1/meta` | Languages, business types, voice capabilities, demo mode |
| GET | `/v1/operations` | Orders queue, production progress, fleet |
| GET | `/v1/parties` | Customers and suppliers |
| POST | `/v1/parties` | Customers and suppliers |
| GET | `/v1/parties/{party_id}` | One party's khata (ledger) |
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
| `confirmation` | When held: `{reason, missing, prompt_key}`; reasons are `missing_amount`, `missing_party`, `insufficient_stock`, `low_confidence`, `high_value`, `ambiguous_party` |
| `kpis` | Fresh dashboard figures after the change |
| `undo_available`, `engine`, `channel`, `latency_ms` | As named |
