"""Test case A (Product Execution Engine): "Build a SaaS landing page" goes from a brief to a
checked site; a broken link fails the check, the repair loop fixes the build, you review the
preview, and only then is a zip made. Nothing is published."""
from __future__ import annotations

import zipfile
from pathlib import Path

from backend.api.deps import build_container
from backend.config.secrets import SecretStore
from backend.missions.models import MissionIn
from backend.models.base import ModelResponse

CHROME = "/opt/pw-browsers/chromium"

PAGE = """```html
<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>LedgerLite: bookkeeping for students</title>
<style>body{margin:0;font:16px/1.5 system-ui}section,header{padding:24px 16px;max-width:960px;margin:auto}</style>
</head><body><header id="hero"><nav><a href="#features">Features</a><a href="#pricing">Pricing</a><a href="#faq">FAQ</a></nav>
<h1>LedgerLite</h1><p>Know where every rupee goes.</p><a href="#pricing">Start free</a></header>
<section id="features"><h2>Features</h2><p>Track spending. Split bills. Monthly summary.</p></section>
<section id="how-it-works"><h2>How it works</h2><p>Add expenses, see the summary.</p></section>
PRICING
<section id="faq"><h2>FAQ</h2><p>Is it free? Yes, while in beta.</p></section>
<section id="contact"><h2>Contact</h2><p>Write to the team from the app.</p></section></body></html>
```"""
BROKEN = PAGE.replace("PRICING", "")  # #pricing link points nowhere
FIXED = PAGE.replace("PRICING", '<section id="pricing"><h2>Pricing</h2><p>Free while in beta.</p></section>')


class LandingRouter:
    def __init__(self) -> None:
        self.builds = 0

    def chat(self, system, messages):
        user = messages[-1]["content"]
        if "You plan missions" in system:
            return ModelResponse(text="no", provider="fake", model="m")
        if "Build the complete page" in user:
            self.builds += 1
            return ModelResponse(text=FIXED if "REPAIR FEEDBACK" in system else BROKEN, provider="fake", model="m")
        return ModelResponse(text="Brief: students, value proposition 'know where every rupee goes', sections hero, "
                                  "features, how it works, pricing (free in beta), faq, contact." + "." * 150,
                             provider="fake", model="m")

    def status(self):
        return {"active": "fake"}


def test_saas_landing_page_end_to_end(settings, monkeypatch):
    if Path(CHROME).exists():
        monkeypatch.setenv("AURA_BROWSER_EXECUTABLE", CHROME)
    router = LandingRouter()
    ct = build_container(settings, router=router, secrets=SecretStore(settings.profile_id, use_keyring=False),
                         threaded_missions=False)
    m = ct.missions.create(MissionIn(objective="Build a SaaS landing page for LedgerLite, a bookkeeping app for students",
                                     require_checkpoint_approval=False))
    assert m["plan"]["planner"] == "landing-template"
    events = [e["kind"] for e in ct.missions.events(m["id"])]
    assert events.count("repair") == 1 and router.builds == 2  # broken link found, build repaired
    assert m["status"] == "awaiting_approval"  # your review of the preview
    ws = Path(m["workspace_dir"])
    assert 'id="pricing"' in (ws / "site" / "index.html").read_text()
    assert not (ws / "site.zip").exists()  # nothing packaged before you approve
    gate = next(s for s in m["steps"] if s["status"] == "waiting")
    ct.broker.approve(gate["approval_id"])
    m = ct.missions.get(m["id"])
    assert m["status"] == "completed", m["receipt"]["criteria"]
    zips = list(ws.glob("*.zip"))
    assert zips and "index.html" in " ".join(zipfile.ZipFile(zips[0]).namelist())
