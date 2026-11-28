#!/usr/bin/env python3
"""BOS task runner: one command for everything you do on your laptop.

You never type these yourself: Antigravity's agent runs them for you after you approve.
Run from the repository root (the folder that holds bos.py and AGENTS.md):

    python bos.py doctor        what is installed and what is missing, in plain English
    python bos.py setup         private Python folder (.venv), libraries, settings file, databases, tables
    python bos.py test          every automated test
    python bos.py lint          the style checker
    python bos.py check STAGE   plain-English PASS/FAIL for one build stage:
                                foundation, language, understanding, agents, api, console, all
    python bos.py run           start BOS at http://localhost:8080 (keeps running)
    python bos.py demo          sign in as the demo owner and open the nine demo businesses (BOS must be running)
    python bos.py library       send the 65 test sentences to the running BOS and print every reply
    python bos.py reset         wipe the local data and rebuild empty tables (asks nothing; local only)
    python NEW/tools/apply_update.py --to .   copy a newer BOS package over this folder (see the update guide)
    python bos.py tidy          find misheard duplicate items (like "ச் அரிசியும்" next to Rice); add --apply to merge them

Works the same on Windows, macOS and Linux. Needs Python 3.12 or newer and a PostgreSQL server
(installed in Phase 1 of the guide). Everything else is installed by "setup" into .venv.
"""
from __future__ import annotations

import os
import secrets
import subprocess
import sys
import venv
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BACKEND = ROOT / "backend"
VENV = ROOT / ".venv"
ENV_FILE = BACKEND / ".env"
IS_WIN = os.name == "nt"
PLACEHOLDER = "PUT-YOUR-POSTGRES-PASSWORD-HERE"
VPY = VENV / ("Scripts/python.exe" if IS_WIN else "bin/python")

GREEN, RED, AMBER, DIM, END = ("", "", "", "", "") if IS_WIN and not os.environ.get("WT_SESSION") else \
    ("\033[32m", "\033[31m", "\033[33m", "\033[2m", "\033[0m")


def say(msg: str = "") -> None:
    print(msg, flush=True)


def ok(msg: str) -> None:
    say(f"{GREEN}PASS{END}  {msg}")


def bad(msg: str, fix: str = "") -> None:
    say(f"{RED}FAIL{END}  {msg}")
    if fix:
        say(f"      {DIM}How to fix:{END} {fix}")


def warn(msg: str) -> None:
    say(f"{AMBER}NOTE{END}  {msg}")


# --------------------------------------------------------------------------------------------- settings file
def read_env() -> dict[str, str]:
    env: dict[str, str] = {}
    if ENV_FILE.exists():
        for line in ENV_FILE.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                env[k.strip()] = v.strip().strip('"').strip("'")
    return env


def write_default_env() -> None:
    """Create backend/.env from .env.example with a fresh random signing secret. Never overwrites."""
    if ENV_FILE.exists():
        return
    text = (ROOT / ".env.example").read_text(encoding="utf-8")
    text = text.replace("JWT_SECRET=replace-with-64-random-characters", f"JWT_SECRET={secrets.token_urlsafe(48)}")
    # a laptop needs no Redis: BOS keeps codes and counters in memory when REDIS_URL is empty
    text = text.replace("REDIS_URL=redis://127.0.0.1:6379/0", "REDIS_URL=")
    if IS_WIN:
        # the Windows installer creates the superuser "postgres" with the password you chose (guide Phase 1)
        text = text.replace("postgresql+asyncpg://bos:bos@127.0.0.1:5432/bos",
                            f"postgresql+asyncpg://postgres:{PLACEHOLDER}@127.0.0.1:5432/bos")
    ENV_FILE.write_text(text, encoding="utf-8")
    say(f"Created {ENV_FILE.relative_to(ROOT)} (your local settings file; git never saves it).")


def child_env(database: str | None = None) -> dict[str, str]:
    env = dict(os.environ)
    env.update(read_env())
    env.setdefault("DATABASE_URL", "postgresql+asyncpg://bos:bos@127.0.0.1:5432/bos")
    env.setdefault("DEMO_MODE", "true")
    if database:
        base, _, _ = env["DATABASE_URL"].rpartition("/")
        env["DATABASE_URL"] = f"{base}/{database}"
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUTF8"] = "1"
    return env


# --------------------------------------------------------------------------------------------- the private Python folder
def in_venv() -> bool:
    return Path(sys.executable).resolve() == VPY.resolve() if VPY.exists() else False


def ensure_venv_python() -> None:
    """Re-run this same command with the .venv Python, so every library is the one setup installed."""
    if not VPY.exists():
        bad("The private Python folder (.venv) does not exist yet.", "run: python bos.py setup")
        sys.exit(1)
    if not in_venv():
        sys.exit(subprocess.call([str(VPY), str(ROOT / "bos.py"), *sys.argv[1:]]))


def run(cmd: list[str], cwd: Path = BACKEND, env: dict[str, str] | None = None) -> int:
    say(f"{DIM}> {' '.join(cmd)}{END}")
    return subprocess.call(cmd, cwd=str(cwd), env=env or child_env())


# --------------------------------------------------------------------------------------------- commands
def cmd_doctor() -> int:
    say("Checking this computer for BOS...\n")
    fails = 0
    v = sys.version_info
    if v >= (3, 12):
        ok(f"Python {v.major}.{v.minor}.{v.micro} is installed (3.12 or newer is needed).")
    else:
        fails += 1
        bad(f"Python {v.major}.{v.minor} is too old.", "install Python 3.12 (guide Step 6).")
    try:
        out = subprocess.run(["git", "--version"], capture_output=True, text=True, timeout=20).stdout.strip()
        ok(f"{out} is installed.")
    except Exception:
        fails += 1
        bad("Git is not installed or not found.", "install Git for Windows (guide Step 5), then restart Antigravity.")
    ok("The private Python folder (.venv) exists.") if VPY.exists() else warn("The private Python folder (.venv) is not made yet: run setup.")
    ok("The settings file backend/.env exists.") if ENV_FILE.exists() else warn("The settings file backend/.env is not made yet: run setup.")
    if VPY.exists() and ENV_FILE.exists():
        r = subprocess.call([str(VPY), str(ROOT / "tools" / "db_setup.py"), "ping"], cwd=str(ROOT), env=child_env())
        fails += r != 0
    say("")
    say("Everything needed is in place." if not fails else f"{fails} problem(s) to fix first (see How to fix above).")
    return 1 if fails else 0


def cmd_setup() -> int:
    if sys.version_info < (3, 12):
        bad(f"Python {sys.version_info.major}.{sys.version_info.minor} is too old for BOS.", "install Python 3.12 (guide Step 6).")
        return 1
    if not VPY.exists():
        say("Creating the private Python folder .venv (one minute)...")
        venv.EnvBuilder(with_pip=True, clear=False).create(VENV)
    say("Installing BOS's Python libraries into .venv (two to five minutes the first time)...")
    if run([str(VPY), "-m", "pip", "install", "--disable-pip-version-check", "-q", "--upgrade", "pip"], cwd=ROOT) != 0:
        bad("Could not update pip.", "check the internet connection and run setup again.")
        return 1
    if run([str(VPY), "-m", "pip", "install", "--disable-pip-version-check", "-q", "-r", "requirements-dev.txt"]) != 0:
        bad("Could not install the libraries.", "check the internet connection and run setup again; see Appendix A, 'Installing'.")
        return 1
    ok("Libraries installed.")
    write_default_env()
    if PLACEHOLDER in read_env().get("DATABASE_URL", ""):
        warn("One thing only you can do: put your PostgreSQL password into the settings file.")
        say("      1. Open backend\\.env in Notepad (File Explorer, right-click, Open with, Notepad).")
        say(f"      2. In the DATABASE_URL line, replace {PLACEHOLDER} with the password you chose")
        say("         when you installed PostgreSQL. Keep everything else exactly as it is.")
        say("      3. Press Ctrl+S, close Notepad, and run setup again:  python bos.py setup")
        return 3
    if subprocess.call([str(VPY), str(ROOT / "tools" / "db_setup.py"), "create"], cwd=str(ROOT), env=child_env()) != 0:
        return 1
    if run([str(VPY), "-m", "alembic", "upgrade", "head"]) != 0:
        bad("Could not create the tables.", "see Appendix A, 'Database'.")
        return 1
    ok("Tables are ready in the bos database.")
    say("\nSetup finished. Next: python bos.py test")
    return 0


def cmd_test() -> int:
    ensure_venv_python()
    return run([str(VPY), "-m", "pytest", "-q"], env=child_env("bos_test"))


def cmd_lint() -> int:
    ensure_venv_python()
    return run([str(VPY), "-m", "ruff", "check", "app", "tests"])


def cmd_check(stage: str) -> int:
    ensure_venv_python()
    return subprocess.call([str(VPY), str(ROOT / "tools" / "check_step.py"), stage], cwd=str(ROOT), env=child_env("bos_test"))


def cmd_run() -> int:
    ensure_venv_python()
    if run([str(VPY), "-m", "alembic", "upgrade", "head"]) != 0:
        return 1
    say(f"\nBOS is starting. Open http://localhost:8080 in Chrome. {DIM}(Stop it by asking the agent to stop the server.){END}\n")
    return run([str(VPY), "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8080", "--reload"])


def cmd_demo() -> int:
    ensure_venv_python()
    return subprocess.call([str(VPY), str(ROOT / "tools" / "demo_login.py")], cwd=str(ROOT), env=child_env())


def cmd_library() -> int:
    ensure_venv_python()
    return subprocess.call([str(VPY), str(ROOT / "tools" / "sentence_library.py")], cwd=str(ROOT), env=child_env())


def cmd_tidy(args: list[str]) -> int:
    ensure_venv_python()
    return subprocess.call([str(VPY), str(ROOT / "tools" / "tidy_items.py"), *args], cwd=str(ROOT), env=child_env())


def cmd_reset() -> int:
    ensure_venv_python()
    if run([str(VPY), "-m", "alembic", "downgrade", "base"]) != 0 or run([str(VPY), "-m", "alembic", "upgrade", "head"]) != 0:
        return 1
    ok("Local data wiped; empty tables are ready. Restart BOS if it is running, then run: python bos.py demo")
    return 0


def main() -> int:
    if len(sys.argv) < 2 or sys.argv[1] in ("-h", "--help", "help"):
        say(__doc__)
        return 0
    name, args = sys.argv[1], sys.argv[2:]
    table = {"doctor": cmd_doctor, "setup": cmd_setup, "test": cmd_test, "lint": cmd_lint, "run": cmd_run,
             "demo": cmd_demo, "library": cmd_library, "reset": cmd_reset}
    if name == "tidy":
        return cmd_tidy(args)
    if name == "check":
        if not args:
            bad("Say which stage to check.", "for example: python bos.py check language")
            return 1
        return cmd_check(args[0])
    if name not in table:
        bad(f"Unknown command '{name}'.", "run: python bos.py help")
        return 1
    return table[name]()


if __name__ == "__main__":
    sys.exit(main())
