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
