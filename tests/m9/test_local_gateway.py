"""Optional local OpenAI-compatible LLM gateway (FreeLLMAPI, OmniRoute...): loopback address only,
treated as a cloud model (never sensitive, private prompt), falls back to local when it is down."""
from __future__ import annotations

import json

import httpx
import pytest

from backend.models.providers import is_loopback_url
from backend.models.router import Routing
from tests.m9.test_answer_quality import HARD, router_with


def test_loopback_check():
    assert is_loopback_url("http://127.0.0.1:3001/v1") and is_loopback_url("http://localhost:20128/v1")
    assert is_loopback_url("http://[::1]:3001/v1")
    for bad in ("http://192.168.1.5:3001/v1", "https://evil.example/v1", "http://127.0.0.1.evil.com/v1",
                "http://user:pw@127.0.0.1:3001/v1", "file:///etc/passwd", "ftp://localhost/"):
        assert not is_loopback_url(bad), bad


def test_routing_rejects_remote_gateway_address():
    with pytest.raises(ValueError):
        Routing(gateway_url="https://some-host.example/v1")
    assert Routing(gateway_url="").gateway_url == "http://127.0.0.1:3001/v1"


def test_gateway_used_like_cloud_with_private_prompt(settings):
    r, log = router_with(settings, keys=["LOCAL_GATEWAY_API_KEY"])
    r.set_routing(Routing(cloud="gateway", gateway_url="http://localhost:20128/v1", models={"gateway": "auto"}))
    resp = r.chat("sys + PRIVATE PROFILE", HARD, cloud_system="sys only")
    assert resp.provider == "gateway" and resp.meta["via_gateway"] and resp.meta["free_tier"]
    host, body = log[-1]
    assert host == "localhost" and body["messages"][0]["content"] == "sys only" and body["model"] == "auto"


def test_gateway_never_gets_sensitive_requests(settings):
    r, log = router_with(settings, keys=["LOCAL_GATEWAY_API_KEY"])
    r.set_routing(Routing(cloud="gateway", cloud_for="all"))
    msg = [{"role": "user", "content": "Summarise my bank account statement and my Aadhaar details"}]
    assert r.chat("sys", msg).provider == "ollama" and not log


def test_gateway_down_falls_back_to_local_and_cools_down(settings):
    r, _ = router_with(settings, keys=["LOCAL_GATEWAY_API_KEY"])
    calls = []

    def refuse(req):
        calls.append(req)
        raise httpx.ConnectError("refused", request=req)
    r.cloud["gateway"].transport = httpx.MockTransport(refuse)
    r.set_routing(Routing(cloud="gateway"))
    resp = r.chat("sys", HARD)
    assert resp.provider == "ollama" and "unreachable" in resp.meta["fallback_errors"][0]
    r.chat("sys", HARD)
    assert len(calls) == 1  # not retried every turn while it is off


def test_gateway_off_without_key_and_api_status(settings):
    from fastapi.testclient import TestClient

    from backend.api.deps import build_container
    from backend.api.main import create_app
    from backend.config.secrets import SecretStore
    r, log = router_with(settings)
    r.set_routing(Routing(cloud="gateway"))
    assert r.chat("sys", HARD).provider == "ollama" and not log
    client = TestClient(create_app(build_container(settings, secrets=SecretStore("t2", use_keyring=False))))
    st = client.get("/api/v1/models/routing").json()
    gw = next(p for p in st["providers"] if p["id"] == "gateway")
    assert gw["base_url"] == "http://127.0.0.1:3001/v1" and gw["free"] and "local gateway" in st["free_tier_notice"]
    assert client.put("/api/v1/models/routing", json={"gateway_url": "http://10.0.0.2:3001/v1"}).status_code == 400
    out = client.put("/api/v1/models/routing", json={"gateway_url": "http://127.0.0.1:20128/v1"}).json()
    assert next(p for p in out["providers"] if p["id"] == "gateway")["base_url"] == "http://127.0.0.1:20128/v1"
    assert json.loads((settings.profile_dir / "models.json").read_text())["gateway_url"].endswith(":20128/v1")
    assert client.post("/api/v1/system/secrets", json={"name": "LOCAL_GATEWAY_API_KEY", "value": "x"}).status_code == 200
