# BOS — Bharat VoiceOS · Scaler × Wispr Flow Round 2 Guide

> **Theme:** Livelihoods and small business · **Live Demo:** https://bos-api-byy25zje5a-el.a.run.app/app  
> **Pitch Deck (Text-First HTML for PDF export):** [`BOS_Round2_Pitch_Deck.html`](./BOS_Round2_Pitch_Deck.html) · **3-Minute Demo Script:** [`DEMO_SCRIPT.md`](./DEMO_SCRIPT.md) · **API Reference:** [`API.md`](./API.md)

---

## 1. Quick Start for Reviewers (Zero API Keys Required)

### Option A — One-Command Docker Start (from repo root)
```bash
docker compose up --build
```
- Opens **http://localhost:8080** (`/` redirects to `/app/`, serving the BOS web console).
- Starts **without a `.env` file** and **without any external AI or voice API keys** (`ANTHROPIC_API_KEY`, `SARVAM_API_KEY`, `GOOGLE_TTS_API_KEY` are all optional).
- Database migrations (`alembic upgrade head`) run automatically on container startup.

### Option B — Try the Live Cloud Run Deployment
- Open **https://bos-api-byy25zje5a-el.a.run.app/app**
- Choose your language → click **Explore the demo** (creates a private guest session with 9 pre-seeded Indian MSME businesses—no phone number or OTP needed), **or** choose **Shared demo numbers** (`99999 00001`, OTP `123456`).

---

## 2. Core End-to-End Voice Flows

| Flow | Example Voice / Wispr Flow Sentence | What BOS Does |
|---|---|---|
| **Add Sale** | `"Sold 2 packets milk and 1 kg sugar for cash"` | Resolves catalog items, posts `sale` transaction + GST invoice number, deducts stock, updates **Today's BOS analysis** (`sales_today`, profit, bills), and speaks back confirmation. |
| **Add Credit + Guardrail** | `"Ramesh ko 10 kilo chawal aur 5 litre tel udhaar diya"` | Understands Hindi/Hinglish code-mixing, matches *Ramesh Kumar*, debits khata (`+₹1,295`), prepares a WhatsApp reminder, and replies aloud in Hindi. High-value sales (`≥ ₹1,00,000`), unknown items, and overselling stop at the **Guardrail Agent** for confirmation. |
| **Add Stock** | `"Bought 50 kg sugar from Gupta Wholesale for 2100 on credit"` | Records purchase + `StockMovement` (`+50 kg`), updates supplier payable balance, and clears low-stock reorder alerts. |
| **Add / Collect Dues** | `"Anita paid 500 cash"` | Credits customer khata (`payment_in`), lowers **To collect**, and updates ledger history. Incoming UPI QR SMS/notifications automatically settle dues first and record the remainder as a UPI sale. |
| **GST Filing** | `"Is mahine ka GST kitna hai?"` + **GST returns** screen | Aggregates all spoken & UPI sales into GSTR-1 / GSTR-3B / CMP-08 drafts, suggests missing HSN codes & GST rates in one tap, validates blockers, and files via owner approval + OTP (`575757` in practice mode) to issue an ARN. |
| **Exact Undo** | `"galat ho gaya"` or `"undo"` | Reverses every recorded `effect` (`void_txn`, `ledger`, `stock`, `reserve`, `order`, `production_log`, `trip`) inside one PostgreSQL transaction within 30 minutes. |

---

## 3. Pitch Deck Summary (All 4 Round 2 Criteria)

Full 7-slide text-selectable deck: [`docs/BOS_Round2_Pitch_Deck.html`](./BOS_Round2_Pitch_Deck.html) (export via browser **Print → Save as PDF**, Landscape, Margins: None, Background graphics: On).

1. **Problem & Solution:** Indian MSMEs operate verbally in regional languages during counter rush hours while software forces multi-screen English form filling. BOS turns one spoken sentence (in 8 Indian languages + Hinglish) into balanced books, khata, stock, UPI tracking, and GST returns with guardrails and exact undo.
2. **Who It Is For:** India's ~6.3 Cr+ MSMEs across 9 tailored trade modes (Kirana, Retail, Medical, Construction, Wholesale, Manufacturing, Textile, Logistics, Services), including ~1.3 Cr+ kirana/retail shops and ~1.4 Cr+ GST-registered taxpayers.
3. **Dependencies & Failure/Cost Resilience:**
   - **Voice In:** Wispr Flow (Windows/Mac hotkey, Android bubble) or optional Sarvam STT → falls back to browser Web Speech API / Android native recognizer / typed command bar.
   - **NLU:** Optional Anthropic Claude structured extraction → automatically falls back to a deterministic **offline rules engine** (`backend/app/nlu/rules.py`) across all 8 Indian scripts whenever Claude is absent, costly, or fails.
   - **Voice Out:** Free on-device `speechSynthesis` first (Microsoft Edge has all 8 languages natively) → optional Google Cloud TTS / Sarvam TTS.
   - **GST Portal:** Practice/sandbox provider works offline with zero credentials; real filing plugs into any GSP while keeping downloadable GSTR-1/3B JSON files locally.
   - **Cache:** Redis when configured (`REDIS_URL`), in-process memory cache otherwise.
4. **Launch Plan:**
   - *Phase 1 (First 50 shops):* Direct market onboarding in local retail/medical/hardware hubs with preloaded trade catalogs.
   - *Phase 2 (Organic loops):* WhatsApp khata reminder viral loop to neighboring shops/suppliers + automatic UPI SMS/notification tracking as a zero-effort hook + 8-language short-video demos.
   - *Phase 3 (Scale):* CA/GST practitioner channel for clean HSN-tagged GSTR-1/3B JSON exports; freemium core ledger with paid cloud AI/TTS, automated GSP filing, and multi-staff roles.
