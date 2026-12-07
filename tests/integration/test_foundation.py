import json
from pathlib import Path

from fastapi.testclient import TestClient

from backend.api.main import create_app

ROOT = Path(__file__).resolve().parents[2]


def test_error_envelope_and_request_id(client):
    r = client.get("/api/v1/agents/nope", headers={"X-Request-ID": "req-123"})
    assert r.status_code == 404
    body = r.json()
    assert body["error"] == {"code": "not_found", "message": "agent not found", "request_id": "req-123"}
    assert body["detail"] == "agent not found"
    assert r.headers["X-Request-ID"] == "req-123"


def test_validation_error_envelope(client):
    r = client.post("/api/v1/tasks", json={"title": ""})
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "validation_error" and r.json()["error"]["fields"]


def test_activity_carries_request_id(client):
    client.post("/api/v1/tasks", json={"title": "trace me"}, headers={"X-Request-ID": "trace-1"})
    rows = [a for a in client.get("/api/v1/activity").json() if a["request_id"] == "trace-1"]
    assert rows and rows[0]["kind"] == "task.created"


def test_component_health(client):
    h = client.get("/api/v1/health/components").json()
    names = {c["name"] for c in h["components"]}
    assert {"database", "data_dir", "disk", "model", "voice"} <= names
    assert h["schema_version"] >= 2 and h["status"] in ("ok", "degraded")
    model = next(c for c in h["components"] if c["name"] == "model")
    assert model["status"] == "ok"  # the fake router reports an active model


def test_api_token_enforced_when_set(container):
    container.settings.api_token = "s3cret"
    with TestClient(create_app(container)) as c:
        assert c.get("/api/v1/health").status_code == 200  # liveness stays open for the shell
        r = c.get("/api/v1/tasks")
        assert r.status_code == 401 and r.json()["error"]["code"] == "unauthorized"
        assert c.get("/api/v1/tasks", headers={"Authorization": "Bearer s3cret"}).status_code == 200
        r = c.options("/api/v1/tasks", headers={"Origin": "http://tauri.localhost", "Access-Control-Request-Method": "GET"})
        assert r.status_code == 200
        with c.websocket_connect("/api/v1/voice/wake?token=s3cret") as ws:
            assert ws.receive_json()["event"] == "unavailable"


def test_contracts_are_up_to_date():
    import sys
    sys.path.insert(0, str(ROOT / "scripts"))
    import export_contracts

    current = export_contracts.build_schema()
    committed = (ROOT / "packages/contracts/openapi.json").read_text(encoding="utf-8")
    assert json.loads(current) == json.loads(committed), "run: python scripts/export_contracts.py"
    ts = (ROOT / "apps/desktop/src/lib/contracts.gen.ts").read_text(encoding="utf-8")
    assert f"schema {export_contracts.schema_hash(committed)}" in ts.splitlines()[0]
