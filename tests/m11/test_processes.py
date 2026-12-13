from __future__ import annotations

import json
import sys

import pytest

from backend.tools import processes
from backend.tools.processes import detect
from backend.tools.runtime import run_tool


def test_detect_profiles(tmp_path):
    (tmp_path / "package.json").write_text(json.dumps({"scripts": {"dev": "vite", "build": "vite build"}}))
    d = detect(tmp_path)
    assert d["profiles"]["install"] == ["npm", "install"] and d["profiles"]["dev"] == ["npm", "run", "dev"]
    assert "test" not in d["profiles"]
    (tmp_path / "package-lock.json").write_text("{}")
    assert detect(tmp_path)["profiles"]["install"] == ["npm", "ci"]


def test_run_preview_server_logs_and_stop(container, tmp_path, monkeypatch):
    site = container.settings.documents_dir / "site"
    site.mkdir()
    (site / "index.html").write_text("<h1>hi</h1>")
    # use this interpreter for "python" so the test does not depend on PATH
    monkeypatch.setattr(processes.shutil, "which", lambda name: sys.executable if name == "python" else None)
    ctx = container.tools.context("developer")
    r = run_tool("project.run", {"cwd": str(site), "profile": "preview"}, ctx)
    assert r.ok, r.error
    assert r.data["running"] and r.data["url"] and r.data["url"].startswith("http://127.0.0.1:")
    pid = r.data["id"]
    import httpx
    assert "hi" in httpx.get(r.data["url"].rstrip("/") + "/index.html", timeout=5, trust_env=False).text
    assert run_tool("project.logs", {"process_id": pid}, ctx).ok
    s = run_tool("project.stop", {"process_id": pid}, ctx)
    assert s.ok and not s.data["running"]
    assert not run_tool("project.stop", {"process_id": "prc_nope"}, ctx).ok


def test_run_needs_approval_and_custom_agents_cannot(container):
    out = container.tools.request("developer", "project.run", {"cwd": ".", "profile": "test"})
    assert out["status"] == "queued"
    from backend.studio.agents import FORBIDDEN_FOR_CUSTOM
    assert "project.run" in FORBIDDEN_FOR_CUSTOM


def test_unknown_profile_is_refused(container):
    d = container.settings.documents_dir / "empty"
    d.mkdir()
    r = run_tool("project.run", {"cwd": str(d), "profile": "dev"}, container.tools.context("developer"))
    assert not r.ok and "no 'dev' profile" in r.error


BUGGY = """<!doctype html><html><head><title>t</title></head><body>
<h1>Shop</h1><img src="missing.png" alt="x"><button id="buy" onclick="doesNotExist()">Buy</button>
<input id="q"><p id="out"></p>
<script>console.error("planted console error"); document.getElementById('q').oninput=e=>{
document.getElementById('out').textContent='You typed '+e.target.value}</script></body></html>"""


def test_browser_test_finds_planted_bugs(container, monkeypatch):
    pytest.importorskip("playwright")
    from pathlib import Path
    if Path("/opt/pw-browsers/chromium").exists():
        monkeypatch.setenv("AURA_BROWSER_EXECUTABLE", "/opt/pw-browsers/chromium")
    site = container.settings.documents_dir / "buggy"
    site.mkdir()
    (site / "index.html").write_text(BUGGY)
    monkeypatch.setattr(processes.shutil, "which", lambda name: sys.executable if name == "python" else None)
    ctx = container.tools.context("developer")
    srv = run_tool("project.run", {"cwd": str(site), "profile": "preview"}, ctx)
    assert srv.ok
    url = srv.data["url"].rstrip("/") + "/index.html"
    try:
        r = run_tool("browser.test", {"url": url, "steps": [
            {"action": "fill", "selector": "#q", "text": "tea"},
            {"action": "expect_text", "selector": "#out", "text": "You typed tea"},
            {"action": "click", "selector": "#buy"},
            {"action": "expect_text", "text": "Thank you"}]}, ctx)
        assert not r.ok and "console" in r.data, r.error
        assert any("planted console error" in c for c in r.data["console"])
        assert any("doesNotExist" in e for e in r.data["page_errors"])
        assert any("missing.png" in f for f in r.data["failed_requests"])
        steps = {s["step"]: s["passed"] for s in r.data["steps"]}
        assert steps[2] is True and steps[4] is False
        bad = run_tool("browser.test", {"url": "https://example.com"}, ctx)
        assert not bad.ok and "only opens servers AURA started" in bad.error
    finally:
        run_tool("project.stop", {"process_id": srv.data["id"]}, ctx)
