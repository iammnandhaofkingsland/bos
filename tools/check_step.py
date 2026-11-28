"""Plain-English PASS/FAIL for one stage of the build guide.

Run it through the task runner, never directly:   python bos.py check STAGE
Stages, in the order the guide builds them:
    foundation     settings file, private Python folder, both databases, tables
    language       numbers, scripts, transliteration, replies in all eight languages
    understanding  the offline rules engine and the Claude path (with its fallback)
    agents         the eight agents: sales, payments, expenses, stock, orders, guardrails, undo
    api            sign-in, rate limits, the read screens, health and metadata
    console        the web console files, its translations and that the server hands them out
    all            every stage above, one after another
Exit code 0 means every check in the stage passed.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BACKEND = ROOT / "backend"
WEB = BACKEND / "app" / "web"
LANGS = ["en", "hi", "kn", "ta", "te", "ml", "mr", "bn"]

results: list[tuple[bool, str, str]] = []


def record(passed: bool, what: str, fix: str = "") -> bool:
    results.append((passed, what, fix))
    print(("PASS  " if passed else "FAIL  ") + what, flush=True)
    if not passed and fix:
        print("      How to fix: " + fix, flush=True)
    return passed


def pytest(label: str, *args: str, fix: str) -> bool:
    """Run part of the test suite quietly and report it as one line."""
    cmd = [sys.executable, "-m", "pytest", "-q", "--no-header", "-p", "no:cacheprovider", *args]
    out = subprocess.run(cmd, cwd=str(BACKEND), capture_output=True, text=True, encoding="utf-8", errors="replace")
    tail = [ln for ln in out.stdout.strip().splitlines() if ln.strip()]
    summary = tail[-1] if tail else "no output"
    passed = out.returncode == 0
    if not passed:
        failing = [ln for ln in out.stdout.splitlines() if ln.startswith("FAILED") or ln.startswith("ERROR")]
        for ln in failing[:5]:
            print("      " + ln, flush=True)
    return record(passed, f"{label} ({summary.strip('= ')})", fix)


# ------------------------------------------------------------------------------------------------ stages
def foundation() -> None:
    record(sys.version_info >= (3, 12), f"Python {sys.version_info.major}.{sys.version_info.minor} runs BOS",
           "install Python 3.12 (guide Phase 1), then run: python bos.py setup")
    record(".venv" in sys.executable or os.environ.get("VIRTUAL_ENV") is not None or (ROOT / ".venv").exists(),
           "the private Python folder (.venv) is in use", "run: python bos.py setup")
    env_file = BACKEND / ".env"
    if record(env_file.exists(), "the settings file backend/.env exists", "run: python bos.py setup"):
        text = env_file.read_text(encoding="utf-8")
        secret = re.search(r"^JWT_SECRET=(.+)$", text, re.M)
        record(bool(secret) and "replace-with" not in secret.group(1) and len(secret.group(1)) >= 32,
               "the sign-in secret (JWT_SECRET) is a long random value",
               "delete backend/.env and run: python bos.py setup (it writes a fresh one)")
    record(_gitignored("backend/.env"), ".gitignore keeps backend/.env out of GitHub",
           "add the line  backend/.env  to .gitignore")
    for name in ("bos", "bos_test"):
        code = subprocess.call([sys.executable, str(ROOT / "tools" / "db_setup.py"), "exists", name], cwd=str(ROOT),
                               stdout=subprocess.DEVNULL)
        record(code == 0, f"PostgreSQL answers and the {name} database exists",
               "start the PostgreSQL service (Appendix A, 'Database'), then run: python bos.py setup")
    env = dict(os.environ)
    base, _, _ = env.get("DATABASE_URL", "postgresql+asyncpg://bos:bos@127.0.0.1:5432/bos").rpartition("/")
    env["DATABASE_URL"] = base + "/bos"          # the tables you use live in bos, not in the test database
    out = subprocess.run([sys.executable, "-m", "alembic", "current"], cwd=str(BACKEND), capture_output=True, text=True,
                         encoding="utf-8", errors="replace", env=env)
    record(out.returncode == 0 and "(head)" in out.stdout, "the tables are at the newest version (alembic head)",
           "run: python bos.py setup   (or ask the agent to run alembic upgrade head)")


def language() -> None:
    pytest("numbers, Indian grouping, scripts, case suffixes and language detection", "tests/test_language.py",
           fix="read the first FAILED line above; the file named there is in backend/app/i18n or backend/app/nlu")
    replies_ok = True
    try:
        sys.path.insert(0, str(BACKEND))
        from app.i18n import replies  # noqa: E402

        table = getattr(replies, "R", None)
        if isinstance(table, dict):          # R[language][reply key] = sentence
            english = set(table.get("en", {}))
            for lang in LANGS:
                gap = sorted(english - set(table.get(lang, {})))
                if gap:
                    replies_ok = False
                    print(f"      {lang} is missing: {', '.join(gap[:6])}", flush=True)
    except Exception as exc:  # the test above already covers this; never crash the checker
        print(f"      could not open replies.py: {exc}", flush=True)
    record(replies_ok, "every reply exists in all eight languages", "add the missing reply to that language in backend/app/i18n/replies.py")


def understanding() -> None:
    pytest("the offline rules engine understands sales, payments, expenses, stock and questions in 8 scripts",
           "tests/test_rules.py", fix="read the first FAILED line above; the sentence that failed is printed in it")
    pytest("the Claude path is used when a key exists and falls back to rules when it fails", "tests/test_claude_path.py",
           fix="check backend/app/nlu/understand.py and llm.py (Appendix A, 'Understanding')")


def agents() -> None:
    pytest("the eight agents write the books, stock and dues, ask before big amounts, refuse the wrong role and undo exactly",
           "tests/test_api.py", "-k",
           "kirana_story or construction_high_value or wholesale_order or manufacturing_and_logistics or driver_role or expense_without_amount",
           fix="read the first FAILED line above (Appendix A, 'Agents')")


def api() -> None:
    pytest("sign-in, refresh, rate limits, the read screens, health and metadata", "tests/test_api.py", "-k",
           "otp_login or invalid_phone or read_screens or meta_health or demo_numbers",
           fix="read the first FAILED line above (Appendix A, 'API')")


def console() -> None:
    need = ["index.html", "app.css", "motion.css", "app.js", "i18n.json"]
    missing = [n for n in need if not (WEB / n).exists()]
    record(not missing, "the console files are all present (" + ", ".join(need) + ")",
           "missing: " + ", ".join(missing) + " - restore them from the BOS zip")
    if missing:
        return
    html = (WEB / "index.html").read_text(encoding="utf-8")
    record(all(x in html for x in ("app.css", "motion.css", "app.js")), "index.html loads the styles, the motion layer and the script",
           "index.html must link app.css and motion.css and load app.js")
    strings = json.loads((WEB / "i18n.json").read_text(encoding="utf-8"))
    en = set(strings.get("en", {}))
    gaps = {lang: sorted(en - set(strings.get(lang, {}))) for lang in LANGS}
    gaps = {k: v for k, v in gaps.items() if v}
    record(not gaps, f"all {len(en)} screen words exist in all eight languages",
           "missing: " + "; ".join(f"{k}: {', '.join(v[:4])}" for k, v in gaps.items()))
    shared = ROOT / "shared" / "ui_strings.json"
    if shared.exists():
        record(json.loads(shared.read_text(encoding="utf-8")) == strings, "shared/ui_strings.json and the console copy match",
               "copy shared/ui_strings.json over backend/app/web/i18n.json and mobile/assets/i18n.json")
    used = set(re.findall(r"""\bt\(\s*["']([a-z0-9_]+)["']""", (WEB / "app.js").read_text(encoding="utf-8")))
    unknown = sorted(k for k in used - en if not k.endswith("_"))   # "bt_" + type is built at run time
    record(not unknown, "every screen word the console asks for exists", "add these keys to shared/ui_strings.json: " + ", ".join(unknown[:8]))
    css = (WEB / "motion.css").read_text(encoding="utf-8")
    record("prefers-reduced-motion" in css, "the motion layer turns itself off for people who ask for less motion",
           "keep the @media (prefers-reduced-motion: reduce) block at the end of motion.css")
    try:
        sys.path.insert(0, str(BACKEND))
        from fastapi.testclient import TestClient  # noqa: E402

        from app.main import app  # noqa: E402

        client = TestClient(app)
        codes = {p: client.get(p).status_code for p in ("/app/", "/app/app.js", "/app/motion.css", "/app/i18n.json")}
        record(all(c == 200 for c in codes.values()), "the server hands out the console at /app",
               "codes were " + ", ".join(f"{p}={c}" for p, c in codes.items()) + " - check the /app mount in backend/app/main.py")
    except Exception as exc:
        record(False, "the server hands out the console at /app", f"the app did not start: {exc}")


def _gitignored(rel: str) -> bool:
    gi = ROOT / ".gitignore"
    if not gi.exists():
        return False
    lines = [ln.strip() for ln in gi.read_text(encoding="utf-8").splitlines()]
    return any(ln in (rel, ".env", "*.env", "/" + rel, "**/.env") for ln in lines)


STAGES = {"foundation": foundation, "language": language, "understanding": understanding, "agents": agents,
          "api": api, "console": console}


def main() -> int:
    stage = (sys.argv[1] if len(sys.argv) > 1 else "").lower()
    if stage not in (*STAGES, "all"):
        print("Say which stage to check: " + ", ".join([*STAGES, "all"]))
        return 2
    for name in (STAGES if stage == "all" else [stage]):
        print(f"\n--- Stage: {name} ---", flush=True)
        STAGES[name]()
    failed = [r for r in results if not r[0]]
    print("")
    if failed:
        print(f"{len(failed)} of {len(results)} checks failed. Fix the first one, then run the same check again.")
        return 1
    print(f"All {len(results)} checks passed. You can move to the next step.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
