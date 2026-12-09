from __future__ import annotations

from pathlib import Path

from backend.api.deps import build_container
from backend.config.secrets import SecretStore
from backend.market import mission as MM
from backend.missions.models import MissionIn
from backend.models.base import ModelResponse
from tests.market import fixtures as X

Q = "What happened in the world today that could affect the Indian stock market?"


class Router:
    def __init__(self, text):
        self.text, self.prompts = text, []

    def chat(self, system, messages):
        self.prompts.append(messages[-1]["content"])
        return ModelResponse(text=self.text, provider="fake", model="m")

    def status(self):
        return {"active": "fake"}


def make(settings, text):
    ct = build_container(settings, router=Router(text), secrets=SecretStore(settings.profile_id, use_keyring=False),  # type: ignore[arg-type]
                         threaded_missions=False)
    ct.market.news.fetch = X.fake_fetch({"rbi.org.in": (200, X.RBI), "economictimes": (200, X.ET), "livemint": (200, X.MINT),
                                         "api.gdeltproject.org": (200, X.GDELT)})
    import backend.market.net as N
    N.SLEEP = lambda _s: None
    return ct


def test_classify_intents():
    assert MM.classify(Q) == "world_today"
    assert MM.classify("Why did TCS rise today?") == "why_moved"
    assert MM.classify("Which companies could benefit from the latest AI developments in the stock market?") == "beneficiaries"
    assert MM.classify("Find stocks showing patterns similar to previous major market rallies") == "rally_patterns"
    assert MM.classify("Analyse the last five years of Infosys alongside relevant news") == "company_analysis"
    assert MM.classify("What sectors could see growth over the next six months in Indian equities?") == "sector_outlook"
    assert MM.classify("Which companies have improving fundamentals but haven't yet seen corresponding price movement in stocks?") == "fundamentals_lag"
    assert MM.classify("Write a go-to-market plan for BizIQ") is None
    assert MM.classify("Draft an email to my professor") is None


def test_market_mission_end_to_end_with_audit(settings):
    ct = make(settings, "RBI kept the repo rate unchanged [F1]. Crude oil prices rose after an OPEC cut, which may weigh on paint makers [F3]. "
                        "Nothing here is certain. The Infosys acquisition is only a rumour so far [F2], and the sector links are commonly cited "
                        "sensitivities rather than measured effects [F4].")
    m = ct.missions.create(MissionIn(objective=Q, kind="general", require_checkpoint_approval=False))
    assert m["plan"]["planner"] == "market-intelligence"
    assert [s["kind"] for s in m["steps"]][:3] == ["tool", "draft", "tool"]
    assert m["status"] == "completed", m["receipt"]
    ws = Path(m["workspace_dir"])
    assert (ws / "market" / "findings.json").is_file()
    d = (ws / "DELIVERABLE.md").read_text()
    assert "## Sources" in d and "investment advice" in d and "economictimes" in d


def test_invented_numbers_fail_the_audit(settings):
    ct = make(settings, "The Sensex will rise 7.5% next week [F1] and ONGC will hit 412 [F2].")
    m = ct.missions.create(MissionIn(objective=Q, kind="general", require_checkpoint_approval=False))
    assert m["status"] != "completed"
    audit = (Path(m["workspace_dir"]) / "market" / "audit.json").read_text()
    assert "7.5%" in audit and "412" in audit


def test_quick_answer_for_chat(settings):
    ct = make(settings, "x")
    ct.market.news.refresh()
    a = MM.quick_answer(Q)
    assert a and a["intent"] == "world_today" and a["findings"] and "investment advice" in a["text"]
    assert MM.quick_answer("Write a go-to-market plan for BizIQ") is None


def test_chat_routes_market_questions_to_sourced_findings(settings):
    from fastapi.testclient import TestClient
    from backend.api.main import create_app
    ct = make(settings, "model should not be used")
    ct.market.news.refresh()
    with TestClient(create_app(ct)) as c:
        r = c.post("/api/v1/chat", json={"message": Q})
        assert r.status_code == 200, r.text
        body = r.json()
        text = body.get("reply") or body.get("message", {}).get("content") or str(body)
        assert "market sources" in text and "investment advice" in text
        r2 = c.post("/api/v1/chat", json={"message": "Write a go-to-market plan for BizIQ"})
        assert "market sources" not in str(r2.json())
