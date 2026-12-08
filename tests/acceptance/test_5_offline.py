"""Acceptance test 5: with no internet and no model, AURA launches, local memory works, cloud
tasks say clearly they are unavailable, and nothing is silently lost. When a local model (Ollama)
is installed, AURA uses it without any internet."""
from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import httpx
from fastapi.testclient import TestClient

from backend.api.deps import build_container
from backend.api.main import create_app
from backend.config.secrets import SecretStore
from backend.connectors import github as gh


def boot(settings):
    # the REAL model router (no fake): Ollama at 127.0.0.1:9 is unreachable, no cloud keys
    ct = build_container(settings, secrets=SecretStore(settings.profile_id, use_keyring=False), threaded_missions=False)
    return ct, TestClient(create_app(ct))


def test_offline_everything_local_still_works(settings, monkeypatch):
    for k in ("ANTHROPIC_API_KEY", "OPENAI_API_KEY", "GITHUB_TOKEN"):
        monkeypatch.delenv(k, raising=False)

    def no_network(req):
        raise httpx.ConnectError("network is unreachable")
    monkeypatch.setattr(gh, "_transport", httpx.MockTransport(no_network))
    ct, client = boot(settings)
    api = "/api/v1"
    with client as c:
        assert c.get(f"{api}/health").json()["status"] == "ok"  # launches
        models = c.get(f"{api}/models/status").json()
        assert models["active"] == "offline" and not models["ollama"]["reachable"]

        # chat answers honestly in offline mode and keeps your message
        r = c.post(f"{api}/chat", json={"message": "My thesis draft is due on 18 December"}).json()
        assert r["assistant_message"]["provider"] == "offline"
        assert "offline mode" in r["assistant_message"]["content"]
        conv = r["conversation_id"]
        msgs = c.get(f"{api}/conversations/{conv}/messages").json()
        assert any("thesis draft" in m["content"] for m in msgs)

        # local memory and tasks
        c.post(f"{api}/memories", json={"namespace": "personal", "content": "Prefers study sessions in the morning"})
        assert any("morning" in m["content"] for m in c.get(f"{api}/memories", params={"q": "morning"}).json())
        assert c.post(f"{api}/tasks", json={"title": "Finish thesis draft", "due_date": "2026-12-18"}).status_code == 200
        assert any("thesis" in h["content"] for h in c.get(f"{api}/search", params={"q": "thesis"}).json())

        # missions refuse to fake work
        m = c.post(f"{api}/missions", json={"objective": "Research thesis formatting rules",
                                             "require_checkpoint_approval": False}).json()
        assert m["status"] in ("blocked", "partial")
        assert any("No language model is connected" in (s["error"] or "") for s in m["steps"])

        # cloud-dependent tasks say they are unavailable
        r = c.post(f"{api}/tools/github.read/request", json={"agent_id": "developer", "arguments":
                   {"operation": "list_issues", "repo": "me/app"}}).json()
        assert r["status"] == "needs_connection" and "connect" in r["reason"]
        r = c.post(f"{api}/tools/browser.fetch/request", json={"agent_id": "research", "arguments":
                   {"url": "https://aura-offline-check.invalid/"}}).json()
        res = c.post(f"{api}/approvals/{r['approval']['id']}/approve").json()["result"]
        assert not res["ok"] and res["error"]  # a clear error, not an empty "success"
        up = c.post(f"{api}/system/updates/check").json()
        assert not up["update_available"] and "GitHub" in up["error"]

    # no silent data loss: restart on the same data folder
    ct2, client2 = boot(settings)
    with client2 as c:
        assert any("thesis draft" in m["content"] for m in c.get(f"{api}/conversations/{conv}/messages").json())
        assert any("morning" in m["content"] for m in c.get(f"{api}/memories").json())
        assert any(t["title"] == "Finish thesis draft" for t in c.get(f"{api}/tasks").json())
        assert any(x["id"] == m["id"] for x in c.get(f"{api}/missions").json())


class FakeOllama(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, obj):
        body = json.dumps(obj).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        self._send({"models": [{"name": "qwen2.5-coder:7b"}]})

    def do_POST(self):
        req = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self._send({"message": {"role": "assistant", "content": f"Local answer from {req['model']}"},
                    "eval_count": 5, "total_duration": 1})


def test_local_model_used_without_internet(settings, monkeypatch):
    for k in ("ANTHROPIC_API_KEY", "OPENAI_API_KEY"):
        monkeypatch.delenv(k, raising=False)
    srv = ThreadingHTTPServer(("127.0.0.1", 0), FakeOllama)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        settings.ollama_host = f"http://127.0.0.1:{srv.server_address[1]}"
        ct, client = boot(settings)
        with client as c:
            st = c.get("/api/v1/models/status").json()
            assert st["active"] == "ollama" and st["ollama"]["model"] == "qwen2.5-coder:7b"  # falls back to installed
            r = c.post("/api/v1/chat", json={"message": "hello"}).json()
            assert "Local answer from qwen2.5-coder:7b" in r["assistant_message"]["content"]
    finally:
        srv.shutdown()
