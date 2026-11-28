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
