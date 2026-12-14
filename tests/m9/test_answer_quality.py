"""Answer quality: routing (local / cloud / sensitive), rate-limit fallback, prompt contents,
Hinglish, history and memory hygiene, output cleanup, Ollama request options."""
from __future__ import annotations

import json

import httpx

from backend.config.secrets import SecretStore
from backend.models import quality
from backend.models.base import ModelResponse, ProviderError
from backend.models.router import ModelRouter, Routing


class FakeLocal:
    name, model, preferred, num_ctx = "ollama", "qwen3:8b", "qwen3:8b", 8192

    def __init__(self, ok=True):
        self.ok, self.calls = ok, []

    def available(self):
        return self.ok

    def status(self):
        return {"reachable": self.ok, "models": ["qwen3:8b"], "active_model": "qwen3:8b"}

    def chat(self, system, messages):
        self.calls.append(system)
        return ModelResponse(text="<think>hmm</think>Local answer.", provider="ollama", model="qwen3:8b")


def cloud_transport(log, status=200, retry_after="30"):
    def handler(req: httpx.Request):
        body = json.loads(req.content)
        log.append((req.url.host, body))
        if status != 200:
            return httpx.Response(status, headers={"retry-after": retry_after}, json={"error": "limit"})
        if "anthropic" in req.url.host:
            return httpx.Response(200, json={"content": [{"type": "text", "text": "Claude answer."}], "model": body["model"]})
        return httpx.Response(200, json={"choices": [{"message": {"content": "Cloud answer."}}], "model": body["model"]})
    return httpx.MockTransport(handler)


def router_with(settings, keys=(), local_ok=True, status=200):
    secrets = SecretStore("t", use_keyring=False)
    for k in keys:
        secrets.set(k, "key-" + k)
    r = ModelRouter(settings, secrets)
    r.ollama = FakeLocal(local_ok)
    log: list = []
    for p in r.cloud.values():
        p.transport = cloud_transport(log, status)
    return r, log


HARD = [{"role": "user", "content": "Compare three strategies to plan my thesis and exams this month"}]
EASY = [{"role": "user", "content": "hi, how are you"}]


def test_local_first_for_simple_and_cleanup(settings):
    r, log = router_with(settings, keys=["GEMINI_API_KEY"])
    resp = r.chat("sys", EASY)
    assert resp.provider == "ollama" and resp.text == "Local answer." and not log  # thinking text removed


def test_hard_goes_to_cloud_with_private_prompt(settings):
    r, log = router_with(settings, keys=["GROQ_API_KEY"])
    resp = r.chat("sys + PRIVATE PROFILE", HARD, cloud_system="sys only")
    assert resp.provider == "groq" and resp.meta["level"] == "hard" and resp.meta["free_tier"]
    host, body = log[0]
    assert host == "api.groq.com" and body["model"] == "openai/gpt-oss-120b"
    assert body["messages"][0]["content"] == "sys only"  # no personal facts to the cloud by default
    r.set_routing(Routing(share_context=True))
    r.chat("sys + PRIVATE PROFILE", HARD, cloud_system="sys only")
    assert log[-1][1]["messages"][0]["content"] == "sys + PRIVATE PROFILE"


def test_claude_preferred_when_key_set_and_uses_current_model(settings):
    r, log = router_with(settings, keys=["GEMINI_API_KEY", "ANTHROPIC_API_KEY"])
    resp = r.chat("sys", HARD)
    assert resp.provider == "claude" and log[0][1]["model"] == "claude-sonnet-5-5"
    r.set_routing(Routing(cloud="gemini"))
    assert r.chat("sys", HARD).provider == "gemini"
    assert "generativelanguage.googleapis.com" == log[-1][0] and log[-1][1]["model"] == "gemini-flash-latest"


def test_sensitive_never_leaves_the_pc(settings):
    r, log = router_with(settings, keys=["ANTHROPIC_API_KEY"])
    msg = [{"role": "user", "content": "Analyse my bank account statement and my Aadhaar details, compare plans"}]
    assert r.chat("sys", msg).provider == "ollama" and not log
    r2, log2 = router_with(settings, keys=["ANTHROPIC_API_KEY"], local_ok=False)
    assert r2.chat("sys", msg).provider == "offline" and not log2  # even with no local model


def test_rate_limit_falls_back_to_local_and_cools_down(settings):
    r, log = router_with(settings, keys=["OPENROUTER_API_KEY"], status=429)
    resp = r.chat("sys", HARD)
    assert resp.provider == "ollama" and "rate limit" in resp.meta["fallback_errors"][0]
    n = len(log)
    r.chat("sys", HARD)
    assert len(log) == n  # cooling down: not retried immediately
    assert r.routing_status()["providers"][3]["cooling_down"]


def test_cloud_off_and_fallback_modes(settings):
    r, log = router_with(settings, keys=["GEMINI_API_KEY"])
    r.set_routing(Routing(cloud="off"))
    assert r.chat("sys", HARD).provider == "ollama"
    r.set_routing(Routing(cloud_for="fallback"))
    assert r.chat("sys", HARD).provider == "ollama"
    r.ollama.ok = False
    r._ollama_cache = (0.0, False)
    assert r.chat("sys", EASY).provider == "gemini"  # no local model: cloud is the fallback


def test_routing_persists_and_api(settings):
    from fastapi.testclient import TestClient

    from backend.api.deps import build_container
    from backend.api.main import create_app
    client = TestClient(create_app(build_container(settings, secrets=SecretStore("t", use_keyring=False))))
    st = client.get("/api/v1/models/routing").json()
    assert {p["id"] for p in st["providers"]} == {"claude", "gemini", "groq", "openrouter", "gateway", "openai"}
    assert "Free tiers" in st["free_tier_notice"]
    assert client.put("/api/v1/models/routing", json={"cloud": "nope"}).status_code == 400
    out = client.put("/api/v1/models/routing", json={"cloud": "groq", "models": {"groq": "llama-3.3-70b-versatile"}}).json()
    assert out["routing"]["cloud"] == "groq" and next(p for p in out["providers"] if p["id"] == "groq")["model"] == "llama-3.3-70b-versatile"
    assert json.loads((settings.profile_dir / "models.json").read_text())["cloud"] == "groq"
    assert client.post("/api/v1/system/secrets", json={"name": "GEMINI_API_KEY", "value": "x"}).status_code == 200


def test_quality_helpers():
    assert quality.is_hinglish("yaar mujhe kal ka exam ke liye plan chahiye")
    assert quality.is_hinglish("kya haal hai")
    assert not quality.is_hinglish("Please plan my week for exams")
    assert not quality.is_hinglish("मुझे मदद चाहिए")
    assert quality.difficulty("hi") == "simple" and quality.difficulty("Write a cover letter for Google") == "hard"
    assert quality.is_sensitive("my UPI PIN is 1234") and not quality.is_sensitive("plan my week")
    assert quality.clean_response("<think>long\nreasoning</think>\n\nAnswer: Paris.") == "Paris."
    assert quality.clean_response("reasoning here</think>Real answer") == "Real answer"
    assert quality.clean_response("As your Academic Agent, here is the plan.\n\nLet me know if you need anything else!") \
        == "Here is the plan."


def test_prompt_has_date_persona_hinglish_and_private_split(client, container, fake_router):
    client.put("/api/v1/profile", json={"display_name": "Devanshi", "goals": ["Finish thesis"], "onboarding_complete": True})
    client.post("/api/v1/chat", json={"message": "yaar mujhe aaj kya padhna chahiye?"})
    system = fake_router.calls[-1][0]
    assert "You are AURA" in system and "Current date and time" in system and "Hinglish" in system
    assert "Agent here" not in system
    sys_prompt, cloud_prompt, _ = container.supervisor._system_prompt("academic", __import__(
        "backend.orchestrator.state", fromlist=["RouteDecision"]).RouteDecision(primary="academic", reason="t"),
        "en", "text", [], "thesis", "c1")
    assert "Finish thesis" in sys_prompt and "Finish thesis" not in cloud_prompt and "Devanshi" in cloud_prompt


def test_history_drops_offline_notices(container):
    from backend.memory.short_term import conversation_window
    db = container.db
    conv = db.create_conversation("t")
    db.add_message(conv["id"], "user", "first question")
    db.add_message(conv["id"], "assistant", "I'm running in offline mode", provider="offline")
    db.add_message(conv["id"], "user", "second question")
    w = conversation_window(db, conv["id"])
    assert [m["role"] for m in w] == ["user"] and "first question" in w[0]["content"] and "second" in w[0]["content"]


def test_ollama_request_options(monkeypatch):
    from backend.models import ollama as ol
    sent = {}

    class R:
        status_code, text = 200, ""

        def raise_for_status(self):
            pass

        def json(self):
            return {"message": {"content": "<think>x</think>Hello"}}

    monkeypatch.setattr(ol.httpx, "post", lambda url, json, timeout: sent.update(json) or R())
    p = ol.OllamaProvider("http://h", "qwen3:8b", num_ctx=8192)
    assert p.chat("s", [{"role": "user", "content": "hi"}]).text == "Hello"
    assert sent["think"] is False and sent["options"]["num_ctx"] == 8192 and sent["keep_alive"]
