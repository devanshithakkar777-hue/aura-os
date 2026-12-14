"""Fit engine and resume tools, ported with Samarthya's own assertions (tests/test_fit.py, test_more.py)."""
from __future__ import annotations

from dataclasses import replace
from datetime import date

import pytest

from backend.samarthya.fit import compute_fit
from backend.samarthya.journey import Entry
from backend.samarthya.resume import answer_dimensions, defence_questions, gap_analysis
from backend.samarthya.workflow import Item, Source

SRC = Source("https://example.org/source", "Test source", "Test publisher", "official")
TODAY = date.today().isoformat()


def pub(kind, slug, **data):
    return Item(kind, slug, data, SRC, date.today(), "published", created_by="ed", reviewed_by="rv")


def core() -> list[Item]:
    """Same obviously fake data as Samarthya's tests/factories.py seed_core()."""
    return [
        pub("qualification", "test-degree-a", degree="Test Degree A",
            sectors=[{"sector_slug": "test-sector-one", "strength": 3, "reason": "Test Degree A leads directly into Test Sector One."}]),
        pub("qualification", "test-degree-b", degree="Test Degree B"),
        pub("sector", "test-sector-one", name="Test Sector One"), pub("sector", "test-sector-two", name="Test Sector Two"),
        pub("skill", "test-skill", name="Test Skill"),
        pub("role", "test-role-one", title="Test Role One", sector_slug="test-sector-one", degrees=["test-degree-a"],
            requirements=[{"id": 1, "type": "skill", "tier": "mandatory", "label": "Know the test skill", "skill_slug": "test-skill", "skill_name": "Test Skill"},
                          {"id": 2, "type": "internship", "tier": "mandatory", "label": "One internship"},
                          {"id": 3, "type": "certification", "tier": "common_preference", "label": "A certificate"},
                          {"id": 4, "type": "experience", "tier": "differentiator", "label": "A side project"}],
            hiring=[{"company_slug": "test-company", "careers_url": "https://example.org/careers", "last_verified": TODAY}]),
        pub("role", "test-role-two", title="Test Role Two", sector_slug="test-sector-two",
            requirements=[{"id": 5, "type": "skill", "tier": "mandatory", "label": "Another thing"}]),
        pub("company", "test-company", name="Test Company"),
    ]


def fit(items=None, **kw):
    return {x["role"]["slug"]: x for x in compute_fit(items or core(), **kw)}


def test_four_separate_answers_and_no_score():
    item = fit(qualification_slug="test-degree-a", interests=["test-sector-one"])["test-role-one"]
    assert set(item) == {"role", "eligibility", "compatibility", "readiness", "opportunity"}
    assert "score" not in str(item).lower()


def test_eligibility_labels():
    assert fit(qualification_slug="test-degree-a")["test-role-one"]["eligibility"]["label"] == "eligible"
    nl = fit(qualification_slug="test-degree-b")["test-role-one"]["eligibility"]
    assert nl["label"] == "not_listed" and nl["listed_degrees"] == ["Test Degree A"]
    assert fit(qualification_slug="test-degree-a")["test-role-two"]["eligibility"]["label"] == "open"
    assert fit()["test-role-one"]["eligibility"]["label"] == "unknown"


def test_compatibility_uses_interests_skills_and_education():
    strong = fit(qualification_slug="test-degree-a", interests=["test-sector-one"], skills=["test-skill"])
    assert strong["test-role-one"]["compatibility"]["label"] == "strong"
    assert fit(qualification_slug="test-degree-b", interests=["test-sector-one"])["test-role-two"]["compatibility"]["label"] == "low"
    assert fit()["test-role-one"]["compatibility"]["label"] == "unknown"


def test_readiness_counts_by_tier_and_uses_checklist_and_skills():
    base = fit()["test-role-one"]["readiness"]
    assert base["by_tier"]["mandatory"] == {"done": 0, "total": 2} and base["label"] == "substantial_preparation"
    done = fit(skills=["test-skill"], completed=[2, 3])["test-role-one"]["readiness"]
    assert done["by_tier"]["mandatory"]["done"] == 2 and done["label"] == "close" and done["outstanding"] == []


def test_opportunity_links_only():
    res = fit()
    opp = res["test-role-one"]["opportunity"]
    assert opp["label"] == "pages_listed" and opp["hiring_pages"][0]["careers_url"].startswith("https://")
    assert "do not show live openings" in opp["reasons"][0]
    assert res["test-role-two"]["opportunity"]["label"] == "none_listed"


def test_sorting_by_chosen_answer():
    assert compute_fit(core(), "test-degree-a", sort="eligibility")[0]["role"]["slug"] == "test-role-one"
    with pytest.raises(ValueError):
        compute_fit(core(), sort="score")


def test_drafts_and_unpublished_sectors_never_appear():
    items = [replace(i, status="draft") if i.slug == "test-sector-two" else i for i in core()]
    items.append(Item("role", "draft-role", {"title": "Draft Role", "sector_slug": "test-sector-one"}, SRC, date.today(), "draft"))
    res = fit(items)
    assert "test-role-two" not in res and "draft-role" not in res and "test-role-one" in res


def test_fit_api_validates_and_is_empty_until_content_is_published(client):
    r = client.post("/api/v1/samarthya/fit", json={"interests": ["Not A Slug!"]})
    assert r.status_code == 422
    out = client.post("/api/v1/samarthya/fit", json={}).json()
    assert out["results"] == [] and "never one score" in out["note"]


# ---- resume tools -----------------------------------------------------------------------------

def test_gap_analysis_sorts_terms_by_proof():
    es = [Entry(1, "project", "Dashboard", bullets=["Built a dashboard with python"], tags=["python"]),
          Entry(2, "skill", "kubernetes")]
    d = gap_analysis(es, "We need python and kubernetes and terraform. Python daily. Kubernetes, terraform.")
    st = {i["term"]: i["state"] for i in d["items"]}
    assert st["python"] == "demonstrated" and st["terraform"] == "to_acquire" and st["kubernet"] == "claimed"
    assert "never says you are or are not qualified" in d["note"]


def test_old_proof_is_out_of_date():
    es = [Entry(1, "project", "Old site", bullets=["Built with javascript"], start_date=date(2015, 1, 1), end_date=date(2016, 1, 1))]
    d = gap_analysis(es, "javascript javascript", today=date(2026, 12, 9))
    assert {i["term"]: i["state"] for i in d["items"]}["javascript"] == "out_of_date"


def test_defence_levels_hints_and_dimensions(client):
    body = {"entries": [{"id": 1, "section": "project", "title": "Chatbot", "bullets": ["Cut replies from 5 to 2 minutes"], "tags": ["python"]}]}
    low = client.post("/api/v1/samarthya/resume/defence?level=1&mode=study", json=body).json()
    assert low["questions"] and all(q["level"] == 1 and "hint" in q for q in low["questions"])
    sim = client.post("/api/v1/samarthya/resume/defence?mode=simulation", json=body).json()
    assert sim["time_limit_seconds"] == 120 and all("hint" not in q for q in sim["questions"])
    assert len(sim["levels"]) == 5
    out = client.post("/api/v1/samarthya/resume/defence/check", json={"question": "Why python?", "answer": "ok"}).json()
    assert set(out["dimensions"]) == {"clarity", "depth", "relevance", "practical application", "authenticity", "structure"}
    assert set(out["dimensions"].values()) <= {"shown", "not yet shown"} and out["follow_up"]
    assert not any(isinstance(v, (int, float)) for v in out["dimensions"].values())


def test_defence_questions_come_only_from_what_was_written():
    qs = defence_questions([Entry(1, "skill", "Rust")])
    assert any(q["topic"] == "truth-audit" and "Rust" in q["question"] for q in qs)


def test_answer_dimensions_never_score():
    d = answer_dimensions("I built a tool because the old one failed. As a result we saved 3 hours.", "tool")
    assert "score" not in str(d).lower()


def test_resume_api_rejects_bad_sections_and_stores_nothing(client, container):
    assert client.post("/api/v1/samarthya/resume/gaps", json={"entries": [{"id": 1, "section": "hobby", "title": "x"}]}).status_code == 422
    client.post("/api/v1/samarthya/resume/gaps", json={"entries": [{"id": 1, "section": "project", "title": "UNIQUE-RESUME-4410"}],
                                                       "job_description": "python python"})
    import sqlite3
    conn = sqlite3.connect(container.db.path)
    for (t,) in conn.execute("SELECT name FROM sqlite_master WHERE type='table'"):
        for row in conn.execute(f"SELECT * FROM {t}"):
            assert "UNIQUE-RESUME-4410" not in " ".join(map(str, row)), t
