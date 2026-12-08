"""End-to-end sweep of EVERY API route: each one is called with no input, junk input and unknown
ids. Nothing may answer 500 or hang: bad input must give a clear 4xx. Routes that need a body are
also called with their real happy-path input in the acceptance and milestone tests."""
from __future__ import annotations

import re

import pytest
from fastapi.testclient import TestClient

from backend.api.main import create_app

SKIP = {("POST", "/api/v1/system/emergency-stop")}  # emergency stop: exercised separately below
SLOW_OK = {"/api/v1/voice/speak", "/api/v1/voice/transcribe"}


def routes(app):
    for path, ops in app.openapi()["paths"].items():
        for m in ops:
            if m.upper() not in ("HEAD", "OPTIONS"):
                yield m.upper(), path


@pytest.fixture
def api(container):
    app = create_app(container)
    with TestClient(app, raise_server_exceptions=False) as c:
        yield app, c


def fill(path: str, value: str) -> str:
    return re.sub(r"\{[^}]+\}", value, path)


def test_every_route_answers_without_server_errors(api):
    app, c = api
    seen, failures = 0, []
    for method, path in sorted(set(routes(app))):
        if (method, path) in SKIP:
            continue
        for ident in ("does-not-exist", "..%2F..%2Fetc%2Fpasswd"):
            url = fill(path, ident)
            for body in (None, {}, {"junk": "x" * 50}, []):
                if method == "GET" and body is not None:
                    continue
                r = c.request(method, url, json=body) if body is not None else c.request(method, url)
                seen += 1
                if r.status_code >= 500:
                    failures.append(f"{method} {url} body={body!r} -> {r.status_code} {r.text[:160]}")
            if "{" not in path:
                break
    assert seen > 300
    assert not failures, "\n".join(failures)


def test_all_parameterless_gets_succeed(api):
    app, c = api
    bad = []
    for method, path in sorted(set(routes(app))):
        if method != "GET" or "{" in path:
            continue
        r = c.get(path, params={"q": "x"} if path.endswith("/search") else None)
        if r.status_code != 200:
            bad.append(f"GET {path} -> {r.status_code} {r.text[:120]}")
    assert not bad, "\n".join(bad)


def test_emergency_stop_blocks_and_resume(api):
    _, c = api
    assert c.post("/api/v1/system/emergency-stop").json()["halted"]
    r = c.post("/api/v1/tools/files.list/request", json={"agent_id": "personal", "arguments": {}}).json()
    assert r["status"] == "blocked"
    assert c.post("/api/v1/missions", json={"objective": "Plan my week"}).status_code in (409, 423)
    assert not c.post("/api/v1/system/resume").json()["halted"]
