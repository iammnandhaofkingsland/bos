# BOS update — 26 Nov 2026 (night): fixes from a full scan, and demos for mentors

## Merging
Same safe steps as before (save point, branch, `python tools/apply_update.py --to <your folder>`, then `--apply`).
No new database migration. Then `python bos.py setup`, `python bos.py test` (446 tests) and `python bos.py run`.
**After updating, reload the app once with Ctrl+F5** (from now on the server tells browsers to check for a newer app
every time, so this is the last time a hard refresh is needed).

## Sale amounts: what was wrong and what changed
| What you saw | Why | Fixed |
|---|---|---|
| "sold 4 biscuits 10 rupees each and 2 tea 50" recorded ₹10 | Prices were read separately from goods; only the first counted | Each price is tied to the good it follows; ₹90 |
| "2 kg sugar 100 and 1 kg dal 120" recorded ₹100 | Same | ₹220 |
| Home showed ₹0 or a part-way number | Count-up animation paused in background tabs / previews | The real figure is always written at the end |
| Home showed an old total for a few seconds | Today's totals were cached for 20 s | Totals are always read fresh |
| App looked old after an update | Browser kept an old app.js | `Cache-Control: no-cache` on the app, `no-store` on live figures |
| Paise lost on screen (₹36.25 shown as ₹36) | Formatter rounded to rupees | Paise shown when present |
| "1 dozen eggs" = 1 egg; "half kg dal" = 0.41 kg; "rs.90" read as an item | Units and words not understood | 12 eggs; 0.5 kg; ₹90 |
| "500 g tea" for tea kept in packets = 500 packets | No unit conversion | Converted (g/kg, ml/l, dozen/pcs, quintal, ton) or worked out from the amount |
| "discount 10 on 2 kg sugar 100" recorded ₹10 | No discounts | ₹90, "Discount of ₹10 applied" |
| "returned 1 kg sugar 50" recorded as a new sale; "Ramesh returned…" raised his dues | No returns | Returns: sales, profit, stock and khata go back; GST credit note (CN/ series, CDNR) |
| "yesterday sold…", "kal … becha" booked today | No dates | Booked on that day ("Recorded for yesterday (25/11)") |
| "gave 300 to Sharma Traders" recorded as money received | Direction rule missed "gave X to Y" | Payment made |
| "2 किलो चीनी वापस" undid the last entry | "वापस" was an undo word | Undo only for short sentences with no figures |
| Zero or minus quantities and ₹0 amounts accepted | No checks | Asked for, or priced from the item |
| "sold 250 g dal" answered in Hindi | "dal" counted as a Hindi word | English sentence stays English |
| Wholesale invoices missing from GSTR-1 | Order invoices booked without their goods | Lines with HSN and rate; invoice numbers |
| Khata statements in demo shops showed odd running balances | Seeded in creation order | Recomputed in date order |
| Every demo shop shared one practice GST cash ledger, and filing never used it | Keyed by the demo GSTIN only | One practice ledger per shop; filing GSTR-3B uses the cash |

## Demos for mentors (new)
Home now shows **GST returns** right under today's sales (or **Set up GST** if there is no GSTIN) and a
**Demos for mentors** card. Settings also has **Demos for mentors**. Seven demos, each played into the demo shop
(never into a real shop's books) and explained by a panel at the top of the screen:
GST filing · UPI payment from a bank SMS · UPI payment from a merchant app (then the bank SMS → Verified) ·
Customer clears dues by UPI · Several items with their prices · Goods returned · Ask in your language.
New: `backend/app/demo.py`, `backend/app/routers/demo.py` (`POST /v1/demo/scenario/{name}`, `POST /v1/demo/open`),
`tools/demo_strings.py`, `backend/tests/test_amounts.py` (14 tests) and a credit-note test in `test_gst.py`.

---

# BOS update — 26 Nov 2026 (evening): monthly GST filing by the agent

Every sale the owner adds to BOS (spoken, typed, or captured from UPI messages) now flows into the shop's GST
returns. Each month the agent prepares GSTR-1 and GSTR-3B (or CMP-08 for composition shops), checks them,
shows them in a new **GST** section with every sale, and asks the owner to approve. After approval the owner
enters the OTP sent by the GST portal and the agent files the return and stores the acknowledgement (ARN).

## Merging into your existing folder
Same steps as before: save point, branch, `python tools/apply_update.py --to <your folder>` to preview, then
`--apply`. **This update adds database migration 0003** (GST columns on items, customers, sales and sale lines,
plus a new `gst_returns` table). `python bos.py run` applies it; Cloud Run applies it on start.
Then run `python bos.py test` (431 tests, 8 of them new GST tests).

## New settings (all optional; defaults keep everything in practice mode)
| Setting | Where | What it does |
|---|---|---|
| `GST_PROVIDER` | backend/.env or Cloud Run env | `sandbox` (default, practice mode) or `gsp` (real filing through your GSP) |
| `GSP_BASE_URL` | backend/.env or `GSP_BASE_URL=... ./04_deploy.sh` | Your GST Suvidha Provider's API address |
| `GSP_API_KEY`, `GSP_API_SECRET` | backend/.env or Secret Manager (`03_secrets.sh`) | Your GSP credentials. Never in code or chat |
| `CRON_KEY` | backend/.env or Secret Manager (created by `03_secrets.sh`) | Shared secret for `POST /v1/gst/cron` |

Then run `infra/gcp/07_gst_scheduler.sh` once to create the monthly Cloud Scheduler job.

## What changed
- `backend/app/gst/` (new): `gstin.py` (GSTIN checksum, state codes), `rules.py` (rates, HSN suggestions,
  periods, due dates), `build.py` (GSTR-1 / GSTR-3B / CMP-08 JSON and the accuracy checks), `provider.py`
  (practice provider and GSP provider), `service.py` (profile, prepare, approve, OTP, file, challan).
- `backend/app/routers/gst.py` (new): `/v1/gst` endpoints (overview, profile, items, customers, returns,
  approve, file, paid, JSON download, cron).
- Web app: new GST screen (setup, returns by month, return detail with every sale, fix sheets, approval,
  OTP entry, acknowledgement), GST card on Home, GST button in Settings, 12 new issue messages in 8 languages.
- Voice: "is mahine ka GST kitna hai?", "GST return ready?" answers in the owner's language.
- Sales get GST invoice numbers (`BOS/26-27/00001`) once the shop is registered.
- Infra: `03_secrets.sh`, `04_deploy.sh`, `99_teardown.sh` updated; `07_gst_scheduler.sh` added.

## What BOS never does
- It never asks for or stores the GST portal password (username only). The OTP is the owner's approval.
- It never pays tax. When GSTR-3B needs cash, it shows the challan amount; the owner pays from the bank.
- It never files without the owner's approval, and it puts a return back to draft if any sale in that period
  changes after approval.

---

# BOS update — 26 Nov 2026: UPI payments without talking

Customers pay by QR all day, and the owner can't say every one of those payments. BOS now adds them by itself
from the messages the owner already gets, and shows clearly where every entry came from.

## Merging into your existing folder
Same as last time (see BOS_Update_Guide.docx): save point, branch, `apply_update.py --to .` to preview, then
`--apply`. **This update adds a database migration (0002, two new tables).** `python bos.py run` applies it by
itself; Cloud Run applies it on start (`backend/start.sh`). Nothing in `backend/.env` changes.
Then run `python bos.py test` (all tests, including 22 new payment tests).

## What it does
| Set-up | How payments reach BOS | What BOS records |
|---|---|---|
| **Merchant QR** (PhonePe, Paytm, Google Pay, BharatPe) | The merchant app's alert, checked against the bank's own credit SMS for the same money (same UPI reference, or same amount within 30 minutes). A settlement credit verifies every waiting payment it adds up to. | A sale marked **Verified** once both agree. Waiting ones show as "Waiting for bank SMS"; after the window they go to **Needs you** (Add as sale / Not a sale). |
| **Bank's own UPI QR** | The bank's credit SMS. | A sale at once, marked **Bank SMS**. If a merchant alert also arrives it is upgraded to **Verified**, never counted twice. |

- A payer who owes money is credited against their dues first; the rest is a UPI sale. Walk-in payers stay
  walk-in (no customer record is created for every stranger); their name is kept on the entry.
- **Where it came from** is shown everywhere: source chips (You said it, Bank SMS, Merchant app, Verified) on
  Home's recent entries and the Payments list, and a bar of today's money split by source.
- **Read aloud**: the UPI tile on Home and the Payments screen read today's UPI total and each payment, in the
  owner's language. Or ask by voice: "aaj UPI se kitna aaya?", "how much came by UPI today?".
- **Not a sale** reverses an entry that was booked (a family transfer, a refund). **Delete message text** keeps
  the books entry but removes the stored message.
- Only credits are read. OTPs, debits, balance alerts, payment requests, offers and personal messages are
  dropped (on the phone, and again on the server). What is kept is masked: no balance, no full account number,
  no phone number.

## How messages reach BOS
- **Android app**: reads bank SMS (only from bank short codes, never from a person's number) and merchant-app
  alerts, after an in-app notice and Android's own permission. Offline payments are queued on the phone.
- **iPhone**: one Shortcuts automation sends the bank SMS to the owner's private link (Payments → Connect).
- **Anywhere**: paste a message in Payments → Connect to test it or add a missed one.

## New API
- `GET /v1/payments?lang=hi` — today's payments, totals, money in by source, a sentence to read aloud.
- `GET|PUT /v1/payments/settings` — `{enabled, mode: merchant|bank, verify, window_min}`.
- `POST /v1/payments/devices` → a private link `/v1/payments/inbox/<token>` (shown once; only its hash is stored). `DELETE /v1/payments/devices/{id}` stops it at once.
- `POST /v1/payments/inbox/{token}` — for the phone: JSON `{text, sender, source, received_at}` or plain text. No login; rate-limited.
- `POST /v1/payments/signals` — paste a message (logged in). `POST /v1/payments/{id}/accept|ignore`, `DELETE /v1/payments/{id}` (message text only).

## Phone app
The phone app (`mobile/`) is now the BOS web app in a native shell, for Android and iPhone: the phone's own
speech recogniser and voice, the payment capture above, the back button, and an offline screen. The old
all-Flutter app still builds with `flutter run -t lib/main_classic.dart`. See `mobile/README.md` and the guide.

---

# BOS update — 25 Nov 2026

What changed in this version, and what to do after you copy it over your folder.

## Merging into your existing folder
Follow **BOS_Update_Guide.docx**. In short: make a save point and a tag, unzip this package to `C:\bos-work\update`,
make a branch, run `python C:\bos-work\update\bos\tools\apply_update.py --to .` (preview) and then with `--apply`. It backs up
every file it replaces and never touches `backend/.env`. Then test, save, merge into main and deploy. No database migration is needed.

## After you copy the files
1. Stop BOS if it is running (Ctrl+C in its window).
2. Run `python bos.py tidy` to see misheard duplicate items (such as "ச் அரிசியும்" next to Rice). Run `python bos.py tidy --apply` to merge them.
3. Run `python bos.py test`, then `python bos.py run`, and open http://localhost:8080/app/ in **Microsoft Edge** (it has reply voices for all eight languages). In Chrome on Windows, only English and Hindi voices are installed. To give every browser all eight voices, put a Google Cloud Text-to-Speech key in `backend/.env` as `GOOGLE_TTS_API_KEY=...`.

## The fixes you asked for
| Issue | What changed |
|---|---|
| App is the same for every MSME | The fourth tab, quick actions, Home tiles, mesh-card insight and "Try saying" sentences now follow the business: Stock (kirana, retail), Materials (construction), Medicines with expiry (medical), Orders (wholesale), Production with progress rings (manufacturing, textile), Fleet with utilisation (logistics), Jobs and service list (services). |
| Microphone stops too soon | BOS keeps listening through pauses and sends only after the pause you choose in Settings: Short 1.5 s, Normal 2.6 s, Long 4.2 s, or Until I tap Done. A ring around the orb counts the pause down; speaking again cancels it. |
| Language change does not reach speech | Changing the language redraws every screen and changes both what the microphone listens for and the reply voice. |
| 50 kg rice and 50 kg sugar not added in Tamil | Stock-in works in all eight languages. Items are never created from word endings. Stock below zero shows as "Below zero, add stock", not as negative days left. Each item can be renamed, merged into another item, or removed. |
| Reply voice only in English | Each reply is spoken by a voice for its own language (natural or online voices first), then by the BOS cloud voice. BOS never uses another language's voice. Settings shows a voice check for all eight languages, with a Test button for each. |
| Find issues by simulation | 216 new industry sentences across six languages are checked in `tests/test_examples.py`. A browser run covered all nine industries in eight languages. Fixes from that run: Marathi firm names, city names in Indian scripts, Bengali "5টা", a Kannada/Tamil "total dues" question read as a person, a production answer that crashed, a stem cache that could mix businesses, and more. |
| Old design | New dark UI (Plus Jakarta Sans), a mesh-gradient "Today's BOS analysis" card, pastel bento tiles, a coral microphone in the tab bar, an iridescent listening orb and ring gauges. Reduced-motion settings are respected. |

## New API
- `PATCH /v1/inventory/items/{id}` now also takes `name` and `unit`.
- `DELETE /v1/inventory/items/{id}` hides the item. Past bills keep their lines.
- `POST /v1/inventory/items/{id}/merge` with `{"into": "<item id>"}` adds the stock together and keeps the old name as an alias.
- `GET /v1/inventory?lang=ta` returns `label`, `unit_label` and `below_zero` for each item.
- `GET /v1/operations` returns `jobs` for service businesses.

## Live app: a real owner can start from screen 1
- Screen 2 asks **How do you want to start?** The choices are **Start my business** (any live mobile number), **Explore the demo** (a private guest account with nine sample businesses, no number needed), **I already use BOS**, and **Shared demo numbers** (9999900001 to 9999900003).
- Sign-up asks for the owner's name, business name, type and city. The business can start with the usual items for its trade (zero stock, no customers, no sales), with nothing, or with sample data.
- Home shows a **Get started** checklist until the owner has recorded a first sale, added stock, noted who owes money and checked the reply voice.
- Items can be added by hand on the Stock tab. **Add a new business** and **Explore demo businesses** are in the business switcher.
- Sign-in codes go by real SMS when you set `SMS_PROVIDER=2factor` and `TWOFACTOR_API_KEY` (MSG91 and Twilio also work). Without SMS, `OTP_ON_SCREEN=always` is test mode: the code is shown on screen and the screen says so. Cloud Run uses test mode until a `TWOFACTOR_API_KEY` secret exists.
- A new customer said in an Indian script keeps that script's spelling: "கணேஷ்", not a guessed "Kanesh".
- "Gave Ramesh 500 on credit" (no goods named) is now a credit sale in all eight languages. It used to be read as money received.
- New endpoint: `POST /v1/demo/guest`. `POST /v1/businesses` takes `start`: `starter`, `empty` or `sample`. `/v1/meta` returns `sign_in`.
