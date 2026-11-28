"""Create (or just reach) the two local databases BOS uses: bos (your data) and bos_test (the tests).

Called by bos.py; runs inside .venv. Reads DATABASE_URL from backend/.env (via the environment).
    python tools/db_setup.py ping     can we reach PostgreSQL with these settings?
    python tools/db_setup.py create   make the bos and bos_test databases if they are missing
    python tools/db_setup.py exists NAME   exit 0 if that database exists (used by bos.py check)
"""
import asyncio
import os
import sys
from urllib.parse import unquote, urlparse

URL = os.environ.get("DATABASE_URL", "postgresql+asyncpg://bos:bos@127.0.0.1:5432/bos")


def parts():
    u = urlparse(URL.replace("postgresql+asyncpg://", "postgresql://").replace("postgres://", "postgresql://"))
    return {"user": unquote(u.username or "postgres"), "password": unquote(u.password or ""),
            "host": u.hostname or "127.0.0.1", "port": u.port or 5432, "database": (u.path or "/bos").lstrip("/") or "bos"}


def explain(e: Exception) -> str:
    text = f"{type(e).__name__}: {e}"
    if "password authentication failed" in text or "InvalidPassword" in text:
        return ("PostgreSQL refused the password. Open backend/.env in Notepad and check the password inside "
                "DATABASE_URL matches the one you chose when installing PostgreSQL (guide Step 8 and Step 29).")
    if "Connect call failed" in text or "ConnectionRefused" in text or "could not connect" in text.lower() or "WinError 1225" in text:
        return ("Nothing is answering on the PostgreSQL port. Is PostgreSQL installed and running? "
                "Windows: Start menu → Services → 'postgresql-x64-16' → Start. See Appendix A, 'Database'.")
    return text


async def main(action: str) -> int:
    import asyncpg
    p = parts()
    try:
        conn = await asyncpg.connect(user=p["user"], password=p["password"], host=p["host"], port=p["port"], database="postgres", timeout=10)
    except Exception as e:  # noqa: BLE001
        print(f"FAIL  Could not reach PostgreSQL at {p['host']}:{p['port']} as user '{p['user']}'.")
        print(f"      How to fix: {explain(e)}")
        return 1
    try:
        version = await conn.fetchval("show server_version")
        if action == "exists":
            name = sys.argv[2] if len(sys.argv) > 2 else p["database"]
            found = await conn.fetchval("select 1 from pg_database where datname = $1", name)
            return 0 if found else 1
        print(f"PASS  PostgreSQL {version} answers at {p['host']}:{p['port']} as user '{p['user']}'.")
        if action == "create":
            for db in (p["database"], "bos_test"):
                exists = await conn.fetchval("select 1 from pg_database where datname = $1", db)
                if exists:
                    print(f"PASS  Database '{db}' already exists.")
                else:
                    await conn.execute(f'create database "{db}"')
                    print(f"PASS  Created database '{db}'.")
        return 0
    finally:
        await conn.close()


if __name__ == "__main__":
    sys.exit(asyncio.run(main(sys.argv[1] if len(sys.argv) > 1 else "ping")))
