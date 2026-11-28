"""The Claude path, with the network stubbed: valid structured output is used; any failure falls back to rules."""
import json
from types import SimpleNamespace

import pytest

from app.agents.context import Vocabulary
from app.config import Settings
from app.nlu import llm, understand


class FakeMessages:
    def __init__(self, payload=None, exc=None):
        self.payload, self.exc, self.kwargs = payload, exc, None

    async def create(self, **kwargs):
        self.kwargs = kwargs
        if self.exc:
            raise self.exc
        return SimpleNamespace(stop_reason="end_turn", content=[SimpleNamespace(type="text", text=json.dumps(self.payload))],
                               usage=SimpleNamespace(input_tokens=900, output_tokens=120))


def vocab():
    return Vocabulary("Lakshmi Kirana", "kirana", "Kirana Store", "Bengaluru",
                      parties=[{"name": "Ramesh Kumar", "kind": "customer", "aliases": ["ramesh"]}],
                      items=[{"name": "Rice", "unit": "kg", "aliases": ["chawal"]}])


ACTION = {"type": "sale", "party": "Ramesh Kumar", "items": [{"name": "Rice", "qty": 10, "unit": "kg", "unit_price": None, "amount": None}],
          "amount": None, "paid_amount": None, "payment_mode": "credit", "category": None, "reference": None, "vehicle": None,
          "location": None, "status": None, "direction": None, "metric": None, "subject": None, "confidence": 0.96}


async def test_claude_structured_output_used(monkeypatch):
    fake = FakeMessages({"language": "ta", "actions": [ACTION], "notes": None})
    monkeypatch.setattr(llm, "_get_client", lambda s: SimpleNamespace(messages=fake))
    s = Settings(anthropic_api_key="sk-test", anthropic_model="claude-sonnet-5-5")
    u, info = await understand.understand("ரமேஷுக்கு பத்து கிலோ அரிசி கடன்", vocab(), "ta", s)
    assert info["engine"] == "claude" and u.actions[0].party == "Ramesh Kumar" and u.language == "ta"
    fmt = fake.kwargs["output_config"]["format"]
    assert fmt["type"] == "json_schema" and fmt["schema"]["additionalProperties"] is False
    assert "tool_choice" not in fake.kwargs          # 5.5 models reject forced tool use
    assert "Ramesh Kumar" in fake.kwargs["system"]   # grounded in the business's own names


@pytest.mark.parametrize("exc", [TimeoutError("slow"), RuntimeError("401")])
async def test_claude_failure_falls_back_to_rules(monkeypatch, exc):
    monkeypatch.setattr(llm, "_get_client", lambda s: SimpleNamespace(messages=FakeMessages(exc=exc)))
    s = Settings(anthropic_api_key="sk-test")
    u, info = await understand.understand("Ramesh took 10 kg rice on credit", vocab(), "en", s)
    assert info["engine"] == "rules" and info["fallback_reason"] and u.actions[0].type == "sale"


async def test_no_key_means_rules():
    u, info = await understand.understand("Suresh paid 2000 by UPI", vocab(), "en", Settings(anthropic_api_key=""))
    assert info["engine"] == "rules" and u.actions[0].type == "payment_in"
