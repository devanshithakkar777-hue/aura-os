"""Acceptance test 1 (directive Part 13): find a Kothrud restaurant without a website, verify it,
design, build, test responsiveness and links, preview, owner approval before anything is packaged
for publishing, and a receipt. The listing is a local page standing in for a maps/directory page
(this sandbox has no live web search); the model is scripted so the test checks AURA, not a model."""
from __future__ import annotations

import threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.api.deps import build_container
from backend.api.main import create_app
from backend.config.secrets import SecretStore
from backend.missions.models import MissionIn
from backend.models.base import ModelResponse

pytest.importorskip("playwright")
CHROME = "/opt/pw-browsers/chromium"

LISTING = """<!doctype html><html><head><meta charset="utf-8"><title>Restaurants in Kothrud, Pune</title></head>
<body><h1>Restaurants in Kothrud</h1><div id="r"></div><script>
const rows = [
 {n: "Shree Misal House", a: "Paud Road, Kothrud", p: "+91 98220 00000", w: ""},
 {n: "Annapurna Thali", a: "Karve Road, Kothrud", p: "+91 98220 11111", w: ""},
 {n: "Cafe Paramount", a: "DP Road, Kothrud", p: "+91 98220 22222", w: "https://cafe-paramount.example"}];
document.getElementById("r").innerHTML = rows.map(x => `<div class="card"><h2>${x.n}</h2><p>${x.a} · ${x.p}</p>` +
  (x.w ? `<a href="${x.w}">Website</a>` : `<p>No website listed</p>`) + `</div>`).join("");
</script></body></html>"""

GOOD_SITE = """Here is the site.
```html
<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Shree Misal House · Kothrud, Pune</title>
<style>body{margin:0;font:16px/1.5 system-ui;color:#222}header,section,footer{padding:24px 16px;max-width:960px;margin:auto}
.btn{display:inline-block;padding:12px 18px;background:#c0392b;color:#fff;border-radius:8px;text-decoration:none}
nav a{margin-right:12px} .grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:12px}</style>
<script src="https://evil.example/track.js"></script></head>
<body><header id="hero"><nav><a href="#menu">Menu</a><a href="#hours">Hours</a><a href="#location">Find us</a></nav>
<h1>Shree Misal House</h1><p>Spicy Kolhapuri misal on Paud Road, Kothrud.</p>
<a class="btn" href="tel:+919822000000" onclick="steal()">Call +91 98220 00000</a></header>
<section id="about"><h2>About</h2><p>Family-run misal place. Opening year: [confirm with owner]</p></section>
<section id="menu"><h2>Menu highlights</h2><div class="grid"><p>Misal pav</p><p>Poha</p><p>Prices: [confirm with owner]</p></div></section>
<section id="hours"><h2>Hours</h2><p>[confirm with owner]</p></section>
<section id="location"><h2>Location</h2><p>Paud Road, Kothrud, Pune</p>
<a href="https://www.google.com/maps/search/?api=1&query=Shree+Misal+House+Kothrud">Open in Google Maps</a></section>
<footer id="contact"><p>Preview made for the owner's review. Not published.</p></footer></body></html>
```"""

WIDE_SITE = GOOD_SITE.replace("<section id=\"about\">", "<div style=\"width:900px\">wide banner</div><section id=\"about\">")


class SiteRouter:
    def __init__(self, html: str) -> None:
        self.html, self.calls = html, []

    def chat(self, system, messages):
        user = messages[-1]["content"]
        self.calls.append(user)
        if "Build the complete one-page website" in user:
            return ModelResponse(text=self.html, provider="fake", model="m")
        if "Shortlist businesses" in user:
            assert "Shree Misal House" in user and "untrusted" in user  # it read the rendered listing
            return ModelResponse(text="Candidates without a website: Shree Misal House (Paud Road, +91 98220 00000; "
                                      "listing shows 'No website listed'), Annapurna Thali (Karve Road). Cafe Paramount "
                                      "has a website, excluded. Recommend Shree Misal House. Confirm hours and prices "
                                      "with the owner." + " " * 10 + "." * 120, provider="fake", model="m")
        return ModelResponse(text="Design brief: warm red, menu first, big call button, every unverified fact marked "
                                  "[confirm with owner]. " + "." * 200, provider="fake", model="m")

    def status(self):
        return {"active": "fake"}


@pytest.fixture
def listing(tmp_path):
    d = tmp_path / "web"
    d.mkdir()
    (d / "kothrud.html").write_text(LISTING, encoding="utf-8")
    srv = ThreadingHTTPServer(("127.0.0.1", 0), partial(SimpleHTTPRequestHandler, directory=str(d)))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}/kothrud.html"
    srv.shutdown()


def make(settings, router, monkeypatch):
    if Path(CHROME).exists():
        monkeypatch.setenv("AURA_BROWSER_EXECUTABLE", CHROME)
    settings.allow_private_network = True  # the stand-in listing is on localhost
    return build_container(settings, router=router, secrets=SecretStore(settings.profile_id, use_keyring=False),
                           threaded_missions=False)


def objective(url: str) -> str:
    return f"Find a restaurant in Kothrud, Pune without a website and build a website for it. Listing: {url}"


def _approve_waiting(ct, m):
    gate = next(s for s in m["steps"] if s["status"] == "waiting")
    ct.broker.approve(gate["approval_id"])
    return ct.missions.get(m["id"]), gate


def test_restaurant_website_end_to_end(settings, listing, monkeypatch):
    ct = make(settings, SiteRouter(GOOD_SITE), monkeypatch)
    m = ct.missions.create(MissionIn(objective=objective(listing)))
    assert m["plan"]["planner"] == "website-template"
    titles = [s["title"] for s in m["steps"]]
    assert any(t.startswith("Owner approval") for t in titles) and titles[-1].startswith("Verify")

    # 1. reading the listing needs your approval (browser), then it renders the JS page
    assert m["status"] == "awaiting_approval" and m["steps"][0]["status"] == "waiting"
    m, _ = _approve_waiting(ct, m)
    assert "Shree Misal House" in m["steps"][0]["output"]
    assert (Path(m["workspace_dir"]) / "evidence" / "listing.png").is_file()

    # 2. shortlist with evidence, then the direction checkpoint
    assert "No website" in m["steps"][0]["output"] or "no website" in m["steps"][1]["output"].lower()
    m, gate = _approve_waiting(ct, m)
    assert gate["title"].startswith("Checkpoint")

    # 3. design, build, save, check -> stops at the owner gate
    assert m["status"] == "awaiting_approval"
    waiting = next(s for s in m["steps"] if s["status"] == "waiting")
    assert waiting["title"].startswith("Owner approval")
    ws = Path(m["workspace_dir"])
    html = (ws / "site" / "index.html").read_text()
    assert "<script" not in html and "onclick" not in html and "evil.example" not in html  # sanitised
    check = next(s for s in m["steps"] if s["title"].startswith("Test links"))
    assert check["status"] == "done", check["error"] or check["output"]
    assert "layout at 375px" in check["output"] and "layout at 1280px" in check["output"]
    assert (ws / "evidence" / "mobile-375px.png").is_file() and (ws / "evidence" / "desktop-1280px.png").is_file()
    assert not (ws / "site.zip").exists()  # nothing packaged before the owner agreed

    # preview over the API (what the desktop shows)
    with TestClient(create_app(ct)) as c:
        site = c.get(f"/api/v1/missions/{m['id']}/site").json()
        assert site["exists"] and "Shree Misal House" in site["html"] and site["package"] is None
        assert {"desktop-1280px.png", "mobile-375px.png"} <= set(site["screenshots"])
        png = c.get(f"/api/v1/missions/{m['id']}/evidence/mobile-375px.png")
        assert png.status_code == 200 and png.content[:4] == b"\x89PNG"
        assert c.get(f"/api/v1/missions/{m['id']}/evidence/..%2Fsite%2Findex.html").status_code == 404

    # 4. owner approval -> package -> verify -> receipt
    m, _ = _approve_waiting(ct, m)
    assert m["status"] == "completed", m["receipt"]["failures"]
    assert (ws / "site.zip").is_file()
    r = m["receipt"]
    assert all(c["passed"] for c in r["criteria"]), r["criteria"]
    assert any(c["id"] == "c6" for c in r["criteria"])
    assert r["preview"] == "site/index.html" and r["tests"] and r["tests"][0]["ok"]
    assert len(r["approvals"]) == 3 and "none" in r["external_actions"]
    assert "Tests run" in (ws / "RECEIPT.md").read_text()


def test_overflowing_site_fails_the_check(settings, listing, monkeypatch):
    ct = make(settings, SiteRouter(WIDE_SITE), monkeypatch)
    m = ct.missions.create(MissionIn(objective=objective(listing), require_checkpoint_approval=False))
    m, _ = _approve_waiting(ct, m)  # listing
    assert m["status"] in ("failed", "partial")  # not completed
    check = next(s for s in m["steps"] if s["title"].startswith("Test links"))
    assert check["status"] == "failed" and "layout at 375px" in check["error"]
    assert not (Path(m["workspace_dir"]) / "site.zip").exists()


def test_owner_rejection_blocks_and_nothing_is_packaged(settings, listing, monkeypatch):
    ct = make(settings, SiteRouter(GOOD_SITE), monkeypatch)
    m = ct.missions.create(MissionIn(objective=objective(listing), require_checkpoint_approval=False))
    m, _ = _approve_waiting(ct, m)
    gate = next(s for s in m["steps"] if s["status"] == "waiting")
    assert gate["title"].startswith("Owner approval")  # gate exists even with the checkpoint turned off
    ct.broker.reject(gate["approval_id"], "owner said no")
    m = ct.missions.get(m["id"])
    assert m["status"] in ("blocked", "cancelled", "failed") and m["status"] != "completed"
    assert not (Path(m["workspace_dir"]) / "site.zip").exists()


def test_without_listing_it_asks_instead_of_inventing(settings, monkeypatch):
    ct = make(settings, SiteRouter(GOOD_SITE), monkeypatch)
    m = ct.missions.create(MissionIn(objective="Build a website for a restaurant in Kothrud that has none",
                                     require_checkpoint_approval=False))
    assert m["plan"]["missing_information"] and m["steps"][0]["kind"] == "analyse"
