import os

os.environ.setdefault("DATABASE_URL", "postgresql+asyncpg://bos:bos@127.0.0.1:5432/bos_test")
os.environ["ANTHROPIC_API_KEY"] = ""
os.environ["REDIS_URL"] = ""
os.environ["DEMO_MODE"] = "true"
os.environ["ENV"] = "test"

import httpx  # noqa: E402
import pytest  # noqa: E402

from app.cache import reset_cache_for_tests  # noqa: E402
from app.db import Base, engine  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
async def _schema():
    async with engine.begin() as c:
        await c.run_sync(Base.metadata.drop_all)
        await c.run_sync(Base.metadata.create_all)
    yield
    await engine.dispose()


@pytest.fixture()
async def client():
    reset_cache_for_tests()
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://bos.test") as c:
        yield c


async def login(client, phone="9999900001", language="en"):
    r = await client.post("/v1/auth/otp/request", json={"phone": phone})
    assert r.status_code == 200, r.text
    code = r.json()["dev_otp"]
    r = await client.post("/v1/auth/otp/verify", json={"phone": phone, "otp": code, "language": language, "name": "Test Owner"})
    assert r.status_code == 200, r.text
    return r.json()


async def business(client, token, btype="kirana", name=None, sample=True):
    r = await client.post("/v1/businesses", json={"name": name or f"Test {btype}", "type": btype, "sample_data": sample},
                          headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200, r.text
    bid = r.json()["business"]["id"]
    return {"Authorization": f"Bearer {token}", "X-Business-Id": bid}


async def say(client, headers, text, language=None, channel="wispr"):
    body = {"text": text, "channel": channel, **({"language": language} if language else {})}
    r = await client.post("/v1/commands", json=body, headers=headers)
    assert r.status_code == 200, r.text
    return r.json()
