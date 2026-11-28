# BOS — Bharat VoiceOS

Voice-first operating system for Indian small businesses. A shop owner says one sentence in any of eight
languages ("Ramesh ko 10 kilo chawal udhaar diya"); BOS understands it, checks it, writes the books, updates
stock, tracks dues and answers back in the same language.

## Map of the repository
- `backend/` FastAPI + LangGraph + PostgreSQL. Entry `app/main.py`. The agent graph is `app/agents/graph.py`;
  each agent is a node in `app/agents/nodes.py`; `app/agents/runner.py` runs a command, confirms, cancels, undoes.
- `backend/app/nlu/` understanding: `rules.py` (offline, all 8 scripts), `llm.py` (Claude with structured output),
  `understand.py` picks Claude first and falls back to rules.
- `backend/app/i18n/` languages, lexicon of goods/units/modes, and every reply in 8 languages (`replies.py`).
- `backend/app/web/` the web console served at `/app` (no build step). `mobile/` Flutter Android app.
- `shared/ui_strings.json` UI strings for both front ends. `infra/gcp/` deploy scripts. `docs/` guides.

## How to work here
The owner of this repository is not a programmer and works on Windows. You (the agent) run every command.
- Use the task runner, never `make`, and never a bare `pip` or `uvicorn`. From the repository root:
  `python bos.py doctor | setup | test | lint | check STAGE | run | demo | library | reset`.
  `check` stages: foundation, language, understanding, agents, api, console, all.
- Before you run any command, show the exact command and wait for the owner to approve it.
- Run `python bos.py test` and `python bos.py lint` before and after every change; report "N passed".
- `python bos.py run` keeps running: start it in its own terminal, then open http://localhost:8080 for the owner.
  The demo sign-in is 99999 00001 with code 123456 (only while DEMO_MODE=true).
- Google Cloud commands (`gcloud`, `infra/gcp/*.sh`) are never run on the laptop: the owner pastes them into Cloud Shell.
- Every write the agents make must append an "effect" so undo can reverse it exactly (see `runner.apply_reversal`).
- Every reply key added to `replies.py` must exist in all 8 languages; `tests/test_language.py` checks this.
- Screen words live in `shared/ui_strings.json`; copy it to `backend/app/web/i18n.json` and `mobile/assets/i18n.json`.
- Motion: every new console animation goes in `backend/app/web/motion.css` and must be switched off inside the
  `prefers-reduced-motion` block. Flutter animations use `mobile/lib/core/motion.dart` and check `Motion.off(context)`.
- Never put secrets in code, Dockerfiles or workflow files. Locally they live in `backend/.env` (git-ignored);
  in Google Cloud they live in Secret Manager (`infra/gcp/03_secrets.sh`). Never `git add backend/.env`.
