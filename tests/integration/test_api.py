from pathlib import Path
import pytest
import io
import struct
import wave

from backend.models.router import ModelRouter


def _wav(seconds=1.0, rate=16000):
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(rate)
        w.writeframes(struct.pack("<h", 0) * int(rate * seconds))
    return buf.getvalue()


def test_health_and_tools(client):
    h = client.get("/api/v1/health").json()
    assert h["status"] == "ok" and h["agents"] == 15
    assert any(t["name"] == "email.send" and t["permission"] == "approval" for t in client.get("/api/v1/tools").json())


def test_tasks_crud(client):
    t = client.post("/api/v1/tasks", json={"title": "Read LangGraph docs", "priority": "high"}).json()
    assert client.patch(f"/api/v1/tasks/{t['id']}", json={"status": "done"}).json()["status"] == "done"
    assert client.patch(f"/api/v1/tasks/{t['id']}", json={"status": "bogus"}).status_code == 422
    assert client.delete(f"/api/v1/tasks/{t['id']}").json() == {"ok": True}
    assert client.get("/api/v1/tasks").json() == []


def test_conversations_list_rename_delete(client):
    cid = client.post("/api/v1/chat", json={"message": "hello"}).json()["conversation_id"]
    assert client.get("/api/v1/conversations").json()[0]["message_count"] == 2
    assert client.patch(f"/api/v1/conversations/{cid}", json={"title": "Greeting"}).json()["title"] == "Greeting"
    client.delete(f"/api/v1/conversations/{cid}")
    assert client.get(f"/api/v1/conversations/{cid}/messages").status_code == 404


def test_memories_feed_prompt(client, fake_router):
    client.post("/api/v1/memories", json={"content": "Devanshi studies at MIT-WPU"})
    client.post("/api/v1/chat", json={"message": "plan my semester"})
    assert "MIT-WPU" in fake_router.calls[-1][0]


def test_router_offline_fallback(settings):
    router = ModelRouter(settings)  # Ollama unreachable, no API keys
    resp = router.chat("You are the Academic Agent inside AURA", [{"role": "user", "content": "hi"}])
    assert resp.provider == "offline" and "offline mode" in resp.text and "hi" in resp.text
    assert router.status()["active"] == "offline"


def test_voice_status_and_tts_fallback(client):
    st = client.get("/api/v1/voice/status").json()
    assert st["wake"]["phrase"] == "Hey AURA"
    assert st["wake_word"] is False  # no hey_aura.onnx shipped; never substituted
    r = client.post("/api/v1/voice/speak", json={"text": "Hello", "language": "fr"})
    assert r.status_code == 204 and r.headers["X-AURA-Fallback"] == "system-voice"


def test_wake_socket_reports_unavailable_without_model(client):
    pytest.importorskip("openwakeword")  # optional voice extra
    with client.websocket_connect("/api/v1/voice/wake") as ws:
        msg = ws.receive_json()
        assert msg["event"] == "unavailable" and "hey_aura.onnx" in msg["reason"]


def test_voice_converse_uses_same_pipeline(client, container, monkeypatch):
    monkeypatch.setattr(type(container.voice.stt), "installed", staticmethod(lambda: True))
    monkeypatch.setattr(container.voice.stt, "transcribe",
                        lambda wav, lang=None: {"text": "Remind me to submit the DBMS assignment",
                                                "language": "en", "probability": 0.98, "duration": 1.0})
    r = client.post("/api/v1/voice/converse", content=_wav(), headers={"Content-Type": "audio/wav"}).json()
    assert r["transcript"]["text"].startswith("Remind me")
    res = r["result"]
    assert len(res["tasks_created"]) == 1
    msgs = client.get(f"/api/v1/conversations/{res['conversation_id']}/messages").json()
    assert msgs[0]["meta"]["source"] == "voice"  # transcript saved in the same history


def test_voice_disabled(client, container):
    container.settings.voice_enabled = False
    assert client.post("/api/v1/voice/speak", json={"text": "hi"}).status_code == 503


def test_wav_decode_resamples():
    pytest.importorskip("numpy")  # optional voice extra
    from backend.voice.audio import wav_to_float32
    samples, dur = wav_to_float32(_wav(0.5, rate=48000))
    assert abs(dur - 0.5) < 0.01 and samples.dtype.name == "float32"


def test_filesystem_search_is_scoped(settings):
    from backend.tools.filesystem import search_documents
    (settings.documents_dir / "notes.md").write_text("LangGraph supervisor design notes", encoding="utf-8")
    hits = search_documents(settings.documents_dir, "supervisor")
    assert hits and hits[0]["path"] == "notes.md"


def test_emergency_stop_blocks_actions(client, container):
    container.broker.propose(container.registry.get("communication"), "email.send", "Send it")
    r = client.post("/api/v1/system/emergency-stop").json()
    assert r == {"halted": True, "cancelled": 1, "missions_paused": 0}
    body = client.post("/api/v1/chat", json={"message": "Remind me to buy the course"}).json()
    assert body["tasks_created"] == [] and body["approvals_requested"] == []
    assert any("emergency stop" in b for b in body["blocked"])
    assert client.post("/api/v1/system/resume").json() == {"halted": False, "missions_resumed": 0}
    assert client.get("/api/v1/system").json()["halted"] is False


def test_profile_scoping_entitlements_and_secrets(client, settings):
    p = client.get("/api/v1/system/profile").json()
    assert p["profile_id"] == "default" and Path(p["profile_dir"]).parts[-2:] == ("profiles", "default")
    assert settings.db_path.is_relative_to(settings.profile_dir)
    assert p["entitlements"]["edition"] == "personal"
    r = client.post("/api/v1/system/secrets", json={"name": "OPENAI_API_KEY", "value": "sk-test"}).json()
    assert r["configured"]["OPENAI_API_KEY"] is True
    assert "sk-test" not in str(client.get("/api/v1/system/profile").json())
    assert client.post("/api/v1/system/secrets", json={"name": "EVIL", "value": "x"}).status_code == 400


def test_versioned_api_header(client):
    r = client.get("/api/v1/health")
    assert r.headers["X-AURA-API-Version"] == "1"
    assert client.get("/api/health").status_code == 404


def test_starter_edition_limits_specialist_agents(container):
    from backend.licensing import Entitlements
    from backend.orchestrator.state import TurnInput
    container.supervisor.entitlements = Entitlements("starter")
    res = container.supervisor.handle(TurnInput(message="Debug my Python API error"))
    assert res.route.primary == "personal"


def test_ollama_falls_back_to_installed_model():
    from backend.models.ollama import pick_model
    assert pick_model("qwen3:4b", ["qwen3:4b", "llama3:8b"]) == "qwen3:4b"
    assert pick_model("qwen3:4b", ["nomic-embed-text:latest", "qwen2.5-coder:7b"]) == "qwen2.5-coder:7b"
    assert pick_model("qwen3:4b", ["nomic-embed-text:latest"]) is None
    assert pick_model("qwen3", ["qwen3:8b"]) == "qwen3:8b"
