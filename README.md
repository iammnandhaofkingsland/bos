# BOS — Bharat VoiceOS

**Run your business by talking.** A shop owner says one sentence, in any of eight Indian languages or a mix of
them, and BOS keeps the books: sale or purchase, khata, stock, dues, orders, production, trucks, and a reply spoken
back in the same language. Built for the Scaler × Wispr Flow *India Runs on Voice* hackathon.

```
"Ramesh ko 10 kilo chawal aur 5 litre tel udhaar diya"
  → Voice → Resolver → Guardrail → Ledger → Inventory → Collections → Analytics → reply (Hindi, spoken)
  → "Ramesh Kumar को 10 किलो चावल, 5 लीटर तेल, ₹1,295 उधार में दर्ज। अब Ramesh Kumar पर कुल ₹5,495 बाकी है।"
```

| | |
|---|---|
| Languages | English, हिन्दी, ಕನ್ನಡ, தமிழ், తెలుగు, മലയാളം, मराठी, বাংলা, including Hinglish and other code-mixing |
| Industries | Kirana, construction materials, wholesale, manufacturing, logistics, medical, textile, retail, services |
| Agents | Voice, Resolver, Guardrail, Orders, Production, Logistics, Ledger, Inventory, Collections, Analytics |
| Voice in | Wispr Flow (Android bubble, Mac/Windows hotkey), the phone's or browser's recogniser, or Sarvam on the server |
| Understanding | Claude (structured output) when a key is set; an offline rules engine for all eight scripts otherwise |
| Safety | Holds anything over ₹1 lakh, unknown names, overselling and unclear sentences; undo for 30 minutes; hash-chained audit log |
| Stack | FastAPI, LangGraph, PostgreSQL, Redis, Flutter, Google Cloud Run + Cloud SQL, GitHub Actions, Antigravity |

## Run it

Windows, macOS or Linux, with Python 3.12+ and PostgreSQL 16 installed (the build guide walks through both):

```bash
python bos.py doctor     # what is installed and what is missing, in plain English
python bos.py setup      # .venv, libraries, backend/.env, databases, tables
python bos.py check all  # plain-English PASS/FAIL for every part
python bos.py test       # 109 tests
python bos.py run        # http://localhost:8080  → sign in 99999 00001, code 123456
```

`make` targets and `docker compose up --build` still work on Linux and in Cloud Shell.

# Demo Script (3 Minutes — Target 2:50)

## Setup Before Recording
- Open the live deployment (`https://bos-api-byy25zje5a-el.a.run.app/app`) or local server (`http://localhost:8080/app`) in a wide desktop browser window (e.g., **Microsoft Edge**, which has reply voices for all 8 Indian languages) so the phone console **and** the **"Behind the scenes"** agent trace panel are visible side-by-side.
- Choose **English** → **Explore the demo** (or **Shared demo numbers**: `99999 00001`, code `123456`) so **Lakshmi Kirana Stores** is open on Home.
- Open **Settings (⚙)** and ensure **Speak replies aloud** is **ON**.
- Use **Wispr Flow** (Windows: `Ctrl + Win`, Mac: `Fn`, Android: Flow Bubble) so inputs show `● Wispr Flow`, or use the in-app mic / command bar.

---

## Timed Runbook

| Time | Flow | On-Screen Action | Exact Sentence / Narration |
|---|---|---|---|
| **0:00 – 0:18** | **Hook & Home** | Show **Lakshmi Kirana Stores** Home: **Today's BOS analysis**, **GST returns**, **UPI today**, **To collect**, **Stock alerts**, and the 9-business switcher. | *"Indian MSMEs still run on paper notebooks because billing apps take too many taps. Meet **BOS — Bharat VoiceOS**: speak one sentence in 8 Indian languages, and 10 agents update the books, stock, dues, and GST automatically."* |
| **0:18 – 0:45** | **1. Add Sale** | Focus command bar → dictate with Wispr Flow:<br>**`Sold 2 packets milk and 1 kg sugar for cash`**<br>Show `● Wispr Flow`, the agent trace (`Voice → Resolver → Guardrail → Ledger → Inventory → Analytics`), receipt card, and live KPI strip increasing by `₹105`. | *"First, adding a cash sale by voice. BOS resolves the items, writes the bill, deducts stock, updates today's sales live, and speaks the confirmation back."* |
| **0:45 – 1:20** | **2. Add Credit Sale + Guardrail** | Dictate in Hindi/Hinglish:<br>**`Ramesh ko 10 kilo chawal aur 5 litre tel udhaar diya`**<br>Show Hindi spoken reply, `Ramesh Kumar` khata card (`+₹1,295`), and WhatsApp reminder link.<br>Switch to **Sri Balaji Building Materials** and send:<br>**`Sold 300 bags cement to Prakash Constructions for 1 lakh 26 thousand`**<br>Show Guardrail pause above ₹1 lakh → tap **Yes, record it**. | *"Now a **credit sale** in Hindi code-mixing. BOS maps `chawal` to Rice and `tel` to Cooking Oil, updates Ramesh's khata, prepares a WhatsApp reminder, and answers in Hindi. Anything risky—over ₹1 lakh or overselling—stops at the Guardrail Agent for your confirmation."* |
| **1:20 – 1:45** | **3. Add Stock** | Switch back to **Lakshmi Kirana** → open **Stock** tab (show low-stock alerts like `Sugar` / `Tea Powder`). Dictate:<br>**`Bought 50 kg sugar from Gupta Wholesale for 2100 on credit`** *(or **`Added 20 packets milk to stock`**)*<br>Re-open **Stock** to show updated quantity. | *"Next, **adding stock**. BOS highlights low-stock items and days of cover. Speaking a purchase adds 50 kg directly into inventory and tracks what we owe the supplier."* |
| **1:45 – 2:10** | **4. Add / Collect Dues** | Open **Dues** tab → show **Total to collect**, overdue tags, and tap **Khata** on a customer to show debit/credit ledger history. Close sheet and dictate:<br>**`Anita paid 500 cash`**<br>Show **To collect** drop by `₹500`. Briefly point to **UPI today** on Home. | *"On **Dues**, every credit sale updates the customer's khata with overdue risk and WhatsApp reminders. When Anita pays `500 cash`, `To collect` drops immediately—and incoming PhonePe/GPay/Bank SMS alerts also auto-settle dues first."* |
| **2:10 – 2:45** | **5. GST Filing Demo** | From Home, tap **GST returns** card → open the draft **GSTR-1** return.<br>Point out invoice count, **Voice / Bank SMS / Verified** breakdown, CGST/SGST, and HSN summary.<br>If a blocking issue is present, tap **Fix** → pick a suggested **HSN · rate** chip → **Save**.<br>Tap **Approve & Send code** → check **"I checked these figures"** → **Send code** → enter practice OTP **`575757`** → **File return** → show **`Filed · ARN SBX...`**. | *"Finally, **GST filing**. Every spoken sale and UPI payment populates GSTR-1 and GSTR-3B automatically. Missing HSN codes are flagged with one-tap suggestions; the owner reviews, approves, and files via OTP—producing an official ARN without ever storing a portal password."* |
| **2:45 – 2:55** | **Insights & Close** | Open **Insights** from **Today's BOS analysis** (30-day chart, cash flow, 7-day forecast, Business Health score). | *"One sentence in, books and GST done—in eight languages, with a deterministic offline fallback so a shopkeeper's counter never stops."* |


## Look and motion

The console uses the Kennect palette (Parsley Green #144419, Mint Cream #F2FFF2, Lemon Lime #CDF546, Kiwi Green
#A8E665, Cafe Royale #6D460D). `backend/app/web/motion.css` animates every step from the voice recording to the
finished books (recorder, agent pipeline, receipts, counting totals, tab and sheet transitions) and switches itself
off under `prefers-reduced-motion`. The Flutter app mirrors it in `mobile/lib/core/motion.dart`.

## Where things are

`backend/` API, agents, understanding, web console · `mobile/` Flutter app · `infra/gcp/` Cloud deploy scripts ·
`.github/workflows/` CI and keyless deploy · `AGENTS.md` and `.agents/` Antigravity rules and workflows ·
`docs/` API reference and demo script · `tools/sentence_library.py` runs the 65-sentence library against any deployment.

Fonts: Hanken Grotesk and Anek, both SIL Open Font License (`mobile/assets/fonts/OFL.txt`).
