"""Shared foundations: Evidence & Source layer, consent model, eval dashboard."""
from __future__ import annotations

from datetime import date, timedelta

import pytest

from backend.consent import ConsentError
from backend.evidence import ReviewError, SourceIn, canonical_url

API = "/api/v1"


# ---- evidence -------------------------------------------------------------------------------------
def test_sources_are_canonical_and_idempotent(container):
    ev = container.evidence
    a = ev.add_source(SourceIn(scope="market", url="https://www.RBI.org.in/press/?utm_source=x&id=7#top",
                               publisher="RBI", kind="official"))
    b = ev.add_source(SourceIn(scope="market", url="https://rbi.org.in/press?id=7", title="Policy"))
    assert a["id"] == b["id"] and a["url"] == "https://rbi.org.in/press?id=7" and b["title"] == "Policy"
    assert canonical_url("HTTPS://Example.com/a/") == "https://example.com/a"
    # same URL in another domain is a separate record (each domain owns its sources)
    c = ev.add_source(SourceIn(scope="research", url="https://rbi.org.in/press?id=7"))
    assert c["id"] != a["id"]


def test_claims_count_independent_owner_groups(container):
    ev = container.evidence
    s1 = ev.add_source(SourceIn(scope="market", url="https://a.example/1", publisher="Times A", owner_group="Group X"))
    s2 = ev.add_source(SourceIn(scope="market", url="https://b.example/1", publisher="Times B", owner_group="Group X"))
    s3 = ev.add_source(SourceIn(scope="market", url="https://c.example/1", publisher="Other", owner_group="Group Y"))
    cl = ev.add_claim("market", "Repo rate unchanged", [s1["id"], s2["id"], s3["id"]], "corroborated", "market.verify")
    assert ev.independent_sources(cl["id"]) == 2 and len(cl["source_ids"]) == 3
    with pytest.raises(ValueError):
        ev.add_claim("market", "x", [], "corroborated", "market.verify")  # needs a source
    with pytest.raises(ValueError):
        ev.add_claim("market", "x", [], "probably", "market.verify")  # unknown status
    r = ev.recheck(cl["id"], "conflicting", "market.verify")
    assert r["status"] == "conflicting" and [a["action"] for a in ev.audit_log(cl["id"])] == \
        ["claim.checked", "claim.rechecked"]


def test_review_workflow_rules(container):
    ev = container.evidence
    item = ev.create_item("samarthya", "Scholarship X", "Apply by March.", created_by="editor:Asha")
    with pytest.raises(ReviewError, match="source"):
        ev.submit(item["id"], "editor:Asha", "2026-12-01")
    src = ev.add_source(SourceIn(scope="samarthya", url="https://scholarships.gov.in/x", kind="official"))
    ev.edit(item["id"], "editor:Asha", source_id=src["id"])
    ev.submit(item["id"], "editor:Asha", date.today().isoformat())
    assert ev.published("samarthya") == []  # in review is not retrievable
    for bad in ("Asha", "editor:asha", "AURA", "agent:research", "claude", ""):
        with pytest.raises(ReviewError):
            ev.publish(item["id"], bad)
    pub = ev.publish(item["id"], "Ravi Kulkarni")
    assert pub["status"] == "published" and pub["reviewed_by"] == "Ravi Kulkarni"
    assert [i["id"] for i in ev.published("samarthya")] == [item["id"]]
    # editing published content sends it back to draft
    assert ev.edit(item["id"], "editor:Asha", body="Apply by April.")["status"] == "draft"
    assert ev.published("samarthya") == []
    actions = [a["action"] for a in ev.audit_log(item["id"])]
    assert actions == ["item.created", "item.edited", "item.submitted", "item.published", "item.edited"]


def test_items_go_stale_per_scope(container):
    ev = container.evidence
    src = ev.add_source(SourceIn(scope="samarthya", url="https://x.gov.in/a", kind="official"))
    item = ev.create_item("samarthya", "Old", "", created_by="Asha", source_id=src["id"])
    old = (date.today() - timedelta(days=200)).isoformat()
    ev.submit(item["id"], "Asha", old)
    ev.publish(item["id"], "Ravi")
    assert ev.published("samarthya") == [] and len(ev.published("samarthya", include_stale=True)) == 1
    ev.reverify(item["id"], "Ravi", date.today().isoformat())
    assert len(ev.published("samarthya")) == 1
    with pytest.raises(ReviewError):
        ev.reverify(item["id"], "Asha", date.today().isoformat())  # only a different reviewer


def test_evidence_api(client, container):
    ev = container.evidence
    src = ev.add_source(SourceIn(scope="samarthya", url="https://x.gov.in/b", kind="official"))
    item = ev.create_item("samarthya", "T", "", created_by="Asha", source_id=src["id"])
    ev.submit(item["id"], "Asha", date.today().isoformat())
    assert client.post(f"{API}/evidence/items/{item['id']}/publish", json={"reviewer": "Asha"}).status_code == 409
    assert client.post(f"{API}/evidence/items/{item['id']}/publish", json={"reviewer": "Ravi"}).json()["status"] == \
        "published"
    assert client.get(f"{API}/evidence/sources", params={"scope": "samarthya"}).json()[0]["kind"] == "official"


# ---- consent ------------------------------------------------------------------------------------------
def test_consent_defaults_grants_and_revocation(container):
    cs = container.consent
    assert cs.allowed("career", "profile.basic")
    assert not cs.allowed("career", "career.resume")
    with pytest.raises(ConsentError):
        cs.require("career", "career.resume")
    with pytest.raises(ConsentError):
        cs.grant("career", "career.resume", granted_by="agent:career")  # agents can't grant themselves
    cs.grant("career", "career.resume")
    assert cs.allowed("career", "career.resume") and not cs.allowed("research", "career.resume")
    assert cs.revoke("career", "career.resume") == 1 and not cs.allowed("career", "career.resume")
    assert len(cs.grants(include_revoked=True)) == 1 and cs.grants() == []


def test_wildcards_never_cover_sensitive_scopes(container):
    cs = container.consent
    cs.grant("personal", "wellness.*")
    assert not cs.allowed("personal", "wellness.journal")  # sensitive: must be granted by name
    cs.grant("personal", "wellness.journal")
    assert cs.allowed("personal", "wellness.journal")
    cs.grant("career", "career.*")
    assert cs.allowed("career", "career.applications")
    with pytest.raises(ValueError):
        cs.grant("career", "resume")  # malformed scope


def test_aggregates_need_opt_in_and_k10(container):
    cs = container.consent
    assert not cs.aggregate_allowed(50)
    cs.set_aggregate_opt_in(True)
    assert cs.aggregate_allowed(10) and not cs.aggregate_allowed(9)


def test_domain_export_and_delete(client, container):
    container.evidence.add_source(SourceIn(scope="research", url="https://doi.org/10.1/x", kind="academic"))
    assert "research" in client.get(f"{API}/consent/domains").json()
    exp = client.get(f"{API}/consent/domains/research/export").json()
    assert len(exp["data"]["sources"]) == 1
    assert client.post(f"{API}/consent/domains/research/delete", json={"confirm": "yes"}).status_code == 400
    assert client.post(f"{API}/consent/domains/research/delete", json={"confirm": "DELETE"}).json()["deleted"] == 1
    assert container.evidence.sources("research") == []


# ---- eval dashboard ---------------------------------------------------------------------------------------
def test_eval_dashboard_trends_and_providers(client, container):
    ev = container.evals
    ev.record("answer_quality", "rule_score", 0.96, n=30, label="before")
    client.post(f"{API}/evals/results", json={"suite": "answer_quality", "metric": "rule_score", "value": 0.98,
                                               "n": 30, "label": "after"})
    ev.record("market_forecast", "brier", 0.20)
    ev.record("market_forecast", "brier", 0.24, higher_is_better=False)
    ev.register_provider("market_live", lambda: [{"metric": "brier", "value": 0.18, "n": 40, "higher_is_better": False}])
    ev.register_provider("broken", lambda: 1 / 0)
    d = client.get(f"{API}/evals/dashboard").json()
    rq = d["answer_quality"]["rule_score"]
    assert rq["latest"] == 0.98 and rq["previous"] == 0.96 and rq["trend"] == "better"
    assert d["market_forecast"]["brier"]["trend"] == "worse"  # lower is better and it rose
    assert d["market_live"]["brier"]["live"]["value"] == 0.18
    assert d["missions"]["success_rate"]["live"]["n"] == 0
    assert "_error" in d["broken"]


def test_research_mission_fills_the_evidence_layer(settings, monkeypatch):
    from backend.api.deps import build_container
    from backend.config.secrets import SecretStore
    from backend.missions.models import MissionIn
    from tests.m10.research_fixtures import FakeScholarly
    from tests.m10.test_research import DRAFT, ResearchRouter
    monkeypatch.setattr("backend.tools.research_tools.FETCH", FakeScholarly())
    monkeypatch.setattr("backend.research.sources.SLEEP", lambda s: None)
    ct = build_container(settings, router=ResearchRouter(DRAFT), secrets=SecretStore(settings.profile_id, use_keyring=False),
                         threaded_missions=False)
    ct.missions.create(MissionIn(objective="Literature review of explainable MARL for personalised financial "
                                           "advisory, 4 verified sources", kind="research",
                                 require_checkpoint_approval=False))
    srcs = ct.evidence.sources("research")
    assert srcs and all(s["kind"] == "academic" and s["url"].startswith("https://") for s in srcs)
    claims = ct.db._all("SELECT status FROM ev_claims WHERE scope = 'research'")
    assert {c["status"] for c in claims} >= {"unverified"} and len(claims) >= 4


def test_unanswered_questions_are_identity_free_and_counted(client):
    from backend.evidence.store import normalize_question, redact
    assert redact("My name is Priya Shah, email priya@x.com, call +91 98765 43210") == \
        "My name is [name], email [email], call [number]"
    assert normalize_question("How do I apply for a PM-KISAN loan??") == "how do i apply for a pm kisan loan"
    a = client.post("/api/v1/evidence/questions", json={"scope": "samarthya",
                                                        "question": "How do I apply for a PM-KISAN loan? 9876543210"}).json()
    b = client.post("/api/v1/evidence/questions", json={"scope": "samarthya",
                                                        "question": "how do I apply for a pm kisan loan"}).json()
    assert a["id"] == b["id"] and b["times_asked"] == 2 and "9876543210" not in b["example"]
    assert set(b) >= {"normalized", "example", "times_asked", "first_asked", "last_asked"}
    assert not any(k in b for k in ("user_id", "conversation_id", "profile_id"))
    lst = client.get("/api/v1/evidence/questions", params={"scope": "samarthya"}).json()
    assert [q["id"] for q in lst] == [a["id"]]
    assert client.post(f"/api/v1/evidence/questions/{a['id']}/resolve", json={"reviewer": "agent:samarthya"}).status_code == 400
    r = client.post(f"/api/v1/evidence/questions/{a['id']}/resolve", json={"reviewer": "Devanshi"}).json()
    assert r["status"] == "answered" and client.get("/api/v1/evidence/questions", params={"scope": "samarthya"}).json() == []
    assert client.post("/api/v1/evidence/questions", json={"scope": "samarthya", "question": "!!!"}).status_code == 400


def test_attach_sources_to_existing_claim(container):
    from backend.evidence import SourceIn
    ev = container.evidence
    a = ev.add_source(SourceIn(scope="market", url="https://a.example/x", title="A", owner_group="A group"))
    b = ev.add_source(SourceIn(scope="market", url="https://b.example/y", title="B", owner_group="B group"))
    c = ev.add_claim("market", "Repo rate unchanged", [a["id"]], "single_source", "agent:market")
    out = ev.attach_sources(c["id"], [b["id"], a["id"]], "agent:market")
    assert sorted(out["source_ids"]) == sorted([a["id"], b["id"]]) and out["status"] == "single_source"
    assert ev.independent_sources(c["id"]) == 2
    ev.attach_sources(c["id"], [b["id"]], "agent:market")  # idempotent
    assert len(ev.claim(c["id"])["source_ids"]) == 2
    import pytest
    with pytest.raises(ValueError):
        ev.attach_sources(c["id"], ["src_nope"], "agent:market")
    with pytest.raises(KeyError):
        ev.attach_sources("clm_nope", [a["id"]], "agent:market")
