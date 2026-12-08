"""Milestone 7: JavaScript-capable private browser (Playwright)."""
from __future__ import annotations

import os
import threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

pytest.importorskip("playwright")
from backend.tools import browser_js  # noqa: E402
from backend.tools.runtime import ToolContext, run_tool  # noqa: E402

CHROME = "/opt/pw-browsers/chromium"

PAGE = """<!doctype html><html><head><meta charset="utf-8"><title>Kothrud eateries</title></head><body>
<div id="list">Loading…</div>
<script>
  const data = [{n: "Shree Misal House", w: ""}, {n: "Cafe Paramount", w: "https://example.org"}];
  document.getElementById("list").innerHTML = data.map(d =>
    `<p>${d.n} — ${d.w ? '<a href="' + d.w + '">website</a>' : 'no website'}</p>`).join("");
  fetch("/secret").catch(() => {});
  window.open("https://example.org/popup");
  alert("hi");
</script></body></html>"""


@pytest.fixture
def site(tmp_path):
    (tmp_path / "index.html").write_text(PAGE, encoding="utf-8")
    (tmp_path / "secret").write_text("router admin", encoding="utf-8")
    srv = ThreadingHTTPServer(("127.0.0.1", 0), partial(SimpleHTTPRequestHandler, directory=str(tmp_path)))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}/index.html"
    srv.shutdown()


@pytest.fixture
def ctx(container, tmp_path, monkeypatch):
    if Path(CHROME).exists():
        monkeypatch.setenv("AURA_BROWSER_EXECUTABLE", CHROME)
    elif not os.environ.get("AURA_BROWSER_EXECUTABLE"):
        pass  # rely on playwright-managed chromium
    return ToolContext(db=container.db, roots=[tmp_path / "docs"], trash_dir=tmp_path / "trash",
                       allow_private_network=True)


def test_renders_javascript_and_wraps_untrusted(site, ctx):
    r = run_tool("browser.render", {"url": site, "wait_ms": 300}, ctx)
    assert r.ok, r.error
    assert "Shree Misal House — no website" in r.output and "Loading" not in r.output
    assert r.output.startswith("[Untrusted web content") and r.data["title"] == "Kothrud eateries"
    assert any(l["href"] == "https://example.org/" for l in r.data["links"])


def test_every_request_is_guarded_and_screenshot_stays_in_folder(site, ctx, monkeypatch):
    real = browser_js._host_allowed
    monkeypatch.setattr(browser_js, "_host_allowed", lambda url, allow: "/secret" not in url and "popup" not in url and real(url, allow))
    r = run_tool("browser.render", {"url": site, "wait_ms": 300, "screenshot": "shot"}, ctx)
    assert r.ok, r.error
    assert any("/secret" in b for b in r.data["blocked_requests"])
    assert Path(r.data["screenshot"]).is_file() and Path(r.data["screenshot"]).parent == ctx.roots[0]
    bad = run_tool("browser.render", {"url": site, "screenshot": "../../outside.png"}, ctx)
    assert not bad.ok and "outside" in bad.error.lower() or "allowed" in bad.error.lower()


def test_local_addresses_blocked_by_default(site, ctx):
    ctx.allow_private_network = False
    r = run_tool("browser.render", {"url": site}, ctx)
    assert not r.ok and "blocked" in r.error
    assert browser_js._host_allowed("http://192.168.1.1/admin", False) is False
    assert browser_js._host_allowed("file:///C:/Windows/win.ini", True) is False


def test_render_needs_approval_and_is_plannable(container):
    agent = container.registry.get("research")
    assert container.broker.evaluate(agent, "browser.render").decision == "queue"
    from backend.missions.planner import PLANNABLE_TOOLS
    assert "browser.render" in PLANNABLE_TOOLS
