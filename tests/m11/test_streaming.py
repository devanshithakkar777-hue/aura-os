from __future__ import annotations

import json
import threading

import httpx

from backend.models.base import ModelResponse
from backend.models.ollama import OllamaProvider


def _events(resp_text: str) -> list[dict]:
    return [json.loads(line[6:]) for line in resp_text.splitlines() if line.startswith("data: ")]


def test_stream_endpoint_sends_deltas_then_result(client):
    r = client.post("/api/v1/chat/stream", json={"message": "What is explainable AI?"})
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/event-stream")
    ev = _events(r.text)
    assert ev[0]["type"] == "start" and ev[-1]["type"] == "done"
    deltas = "".join(e["text"] for e in ev if e["type"] == "delta")
    assert deltas and deltas in ev[-1]["result"]["assistant_message"]["content"]


def test_stop_unknown_stream(client):
    assert client.post("/api/v1/chat/stream/str_x/stop").json()["ok"] is False


def test_ollama_stream_and_stop(monkeypatch):
    lines = [json.dumps({"message": {"content": w}, "done": False}) for w in ("Hel", "lo ", "there")]
    lines.append(json.dumps({"message": {"content": ""}, "done": True, "eval_count": 3}))

    def handler(request):
        return httpx.Response(200, text="\n".join(lines))

    client = httpx.Client(transport=httpx.MockTransport(handler))
    monkeypatch.setattr(httpx, "stream", client.stream)
    p = OllamaProvider("http://127.0.0.1:11434", "qwen3:8b")
    got: list[str] = []
    r = p.stream("sys", [{"role": "user", "content": "hi"}], got.append)
    assert "".join(got) == "Hello there" and r.text == "Hello there" and r.meta["streamed"]
    stop = threading.Event()
    got2: list[str] = []

    def on(t):
        got2.append(t)
        stop.set()  # you pressed Stop after the first token

    r = p.stream("sys", [{"role": "user", "content": "hi"}], on, stop)
    assert got2 == ["Hel"] and r.meta.get("stopped") and r.text == "Hel"


def test_supervisor_marks_stopped(container, fake_router):
    from backend.orchestrator.supervisor import TurnInput
    stop = threading.Event()
    stop.set()
    r = container.supervisor.handle(TurnInput(message="Tell me about qwen"), on_delta=lambda t: None, stop=stop)
    assert "Stopped by you" in r.assistant_message.content
