"""Research Intelligence 2.0 eval cases (fixture world; the live run is scripts/eval_research.py).

Acceptance rule: a mission fails if any fabricated citation is marked verified."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from backend.api.deps import build_container
from backend.config.secrets import SecretStore
from backend.missions.models import MissionIn
from backend.models.base import ModelResponse
from backend.research import cite
from backend.research.models import PARTIAL, UNVERIFIED, VERIFIED, Record
from backend.research.pipeline import Scope, audit, brief, discover, parse_scope
from backend.research.sources import Arxiv, Crossref, OpenAlex, SemanticScholar, default_sources
from backend.research.verify import dedupe, verify_citation, verify_record
from tests.m10.research_fixtures import FakeScholarly

Q = "2020-2026 literature review of explainable MARL for personalised financial advisory, 20 real verified sources in APA"


@pytest.fixture(autouse=True)
def no_backoff_sleep(monkeypatch):
    slept = []
    monkeypatch.setattr("backend.research.sources.SLEEP", slept.append)
    return slept


@pytest.fixture
def world():
    return FakeScholarly()


def regs(f):
    return [Crossref(f), OpenAlex(f)]


def run(f, question=Q, target=None):
    scope = parse_scope(question)
    if target:
        scope.target = target
    return scope, discover(scope, default_sources(f), regs(f))


# ---- adapters parse each provider's documented shape -----------------------------------------
def test_adapters_parse_documented_shapes(world):
    cr = Crossref(world).search("explainable multi-agent advisory", 2020, 2026, 10)
    assert cr and all(r.doi and r.year for r in cr)
    assert any(r.retracted for r in cr)  # Crossref update-to: retraction
    oa = OpenAlex(world).search("explainable multi-agent advisory", 2020, 2026, 10)
    assert oa[0].abstract.startswith(("We propose", "An interpretable", "Explainable"))  # inverted index rebuilt
    s2 = SemanticScholar(world).search("explainable advisory", 2020, 2026, 10)
    assert any(not r.doi for r in s2)  # arXiv-only work has no DOI
    ax = Arxiv(world).search("financial advisory", 2020, 2026, 10)
    assert ax and ax[0].venue == "arXiv preprint" and "/pdf/" in ax[0].oa_url


def test_only_search_terms_leave_the_computer(world):
    run(world)
    for u in world.urls:
        assert "devanshi" not in u.lower() and "mailto" not in u and "@" not in u


# ---- 1. a real paper -----------------------------------------------------------------------
def test_real_paper_is_verified(world):
    rec = Record(title="Explainable multi-agent reinforcement learning for personalised financial advisory",
                 authors=["Asha Rao"], year=2022, doi="10.1000/xmarl.2022.1", found_in=["semanticscholar"])
    out = verify_record(rec, regs(world))
    assert out.status == VERIFIED and out.checks["doi"] == "resolves" and out.checks["title_similarity"] > 0.95


# ---- 2. a wrong DOI (real DOI of a different paper) ------------------------------------------
def test_wrong_doi_is_unverified(world):
    claimed = Record(title="Explainable multi-agent reinforcement learning for personalised financial advisory",
                     authors=["Asha Rao"], year=2022, doi="10.1000/robo.2021.7")
    out = verify_citation(claimed, regs(world), default_sources(world))
    assert out.status == UNVERIFIED
    assert out.checks["doi"] == "belongs to a different work"


# ---- 3. a fabricated citation ---------------------------------------------------------------
def test_fabricated_citation_is_never_verified(world):
    claimed = Record(title="Behaviour-aware MARL for advisory: a unified cognitive framework",
                     authors=["Made Up"], year=2024, doi="10.9999/fake.1")
    out = verify_citation(claimed, regs(world), default_sources(world))
    assert out.status == UNVERIFIED
    claimed2 = Record(title="Quantum behavioural agents for wealth nudging", authors=["Nobody"], year=2023)
    assert verify_citation(claimed2, regs(world), default_sources(world)).status == UNVERIFIED


# ---- 4. similar titles stay separate ---------------------------------------------------------
def test_title_match_rules():
    from backend.research.verify import title_match
    assert title_match("Personalised advice with MARL", "Personalized advice with MARL")
    assert title_match("Explainable agents for advisory systems in retail finance",
                       "Explainable agents for advisory systems in retail finance: a survey")
    assert not title_match("Explainable multi-agent reinforcement learning for personalised financial advisory",
                           "Explainable multi-agent reinforcement learning for personalised financial planning")


def test_similar_titles_are_not_merged_or_confused(world):
    _, res = run(world)
    titles = [r.title for r in res["candidates"]]
    assert "Explainable multi-agent reinforcement learning for personalised financial advisory" in titles
    assert "Explainable multi-agent reinforcement learning for personalised financial planning" in titles
    claimed = Record(title="Explainable multi-agent reinforcement learning for personalised financial planning",
                     authors=["Asha Rao"], year=2022, doi="10.1000/xmarl.2022.1")
    assert verify_citation(claimed, regs(world), default_sources(world)).status == UNVERIFIED


# ---- 5. conflicting authors ------------------------------------------------------------------
def test_conflicting_authors_are_partial_and_explained(world):
    _, res = run(world)
    rec = next(r for r in res["checked"] if r.doi == "10.1000/conf.2022.3")
    assert rec.status == PARTIAL and rec.checks["first_author"] is False
    assert rec.checks["registry_authors"][0] == "Dana Iyer"


# ---- 6/7. abstract-only and inaccessible full text are labelled honestly ----------------------
def test_access_level_is_reported(world):
    scope, res = run(world)
    assert all(r.access in ("abstract", "metadata only") for r in res["chosen"])
    b = brief(scope, res)
    assert "Access: abstract" in b and "never full text" in b
    nometa = Record(title="x", found_in=["crossref"])
    assert nometa.access == "metadata only"


# ---- 8. duplicates across databases -----------------------------------------------------------
def test_duplicates_across_databases_are_merged(world):
    _, res = run(world)
    hits = [r for r in res["candidates"] if r.doi == "10.1000/xmarl.2022.1"]
    assert len(hits) == 1 and set(hits[0].found_in) == {"crossref", "openalex", "semanticscholar"}
    assert res["duplicates_merged"] > 0
    a = Record(title="Same Paper", year=2024, found_in=["arxiv"])
    b = Record(title="Same paper.", year=2024, found_in=["semanticscholar"])
    merged, n = dedupe([a, b])
    assert len(merged) == 1 and n == 1 and merged[0].found_in == ["arxiv", "semanticscholar"]


def test_no_doi_needs_two_databases_to_be_verified(world):
    _, res = run(world)
    two = next(r for r in res["checked"] if r.title.startswith("Shapley explanations"))
    one = next(r for r in res["checked"] if r.title.startswith("Counterfactual explanations"))
    assert two.status == VERIFIED and one.status == PARTIAL


# ---- 9. a retraction ------------------------------------------------------------------------
def test_retracted_paper_is_excluded(world):
    _, res = run(world)
    assert all(not r.retracted for r in res["chosen"])
    assert res["retracted_excluded"] == 1
    assert any(r.retracted and r.checks.get("retracted") for r in res["checked"])


# ---- 10. limited literature -------------------------------------------------------------------
def test_limited_literature_is_reported_not_padded(world):
    scope, res = run(world)
    assert scope.target == 20 and len(res["chosen"]) < 20
    assert "LIMITED LITERATURE" in brief(scope, res)
    assert all(r.status in (VERIFIED, PARTIAL) for r in res["chosen"])


def test_unreachable_databases_are_logged_not_hidden():
    f = FakeScholarly(down={"crossref", "openalex", "semanticscholar", "arxiv"})
    _, res = run(f)
    assert res["reachable"] == [] and res["chosen"] == []
    assert all("error" in e for e in res["log"])


# ---- evidence auditor --------------------------------------------------------------------------
DRAFT = """## Research question
How is explainable MARL used for personalised financial advisory?

## Executive summary
Explainable multi-agent reinforcement learning has been applied to personalised advisory with Shapley values [S1].

## Scope and methodology
We searched four databases.

## Literature review
Interpretable reinforcement learning robo-advisors adapt portfolios to client risk profiles [S2].
A unified behavioural MARL framework achieved 40 percent higher client trust [S99].
Graph neural agents dominate the recent advisory literature according to many surveys and reviews.
See also https://doi.org/10.9999/fake.1 for a definitive treatment of behavioural agents.

## Thematic findings
Shapley value explanations recur across cooperative multi-agent advisory systems in the literature [S1, S3].

## Research gaps
Few studies evaluate explanations with real clients.

## Limitations
Abstracts only.

## Conclusion
The field is young.

## References
Smith, J. (2023). A paper that does not exist. Journal of Nothing. https://doi.org/10.9999/fake.2
"""


REVISED = """## Research question
How is explainable MARL used for personalised financial advisory?

## Executive summary
Explainable multi-agent reinforcement learning has been applied to personalised advisory with Shapley values [S1].

## Scope and methodology
We searched four databases.

## Literature review
Interpretable reinforcement learning robo-advisors adapt portfolios to client risk profiles [S2].
Cooperative agents with Shapley explanations are a recurring design in the advisory literature [S3].
Further work studies explanation quality for personalised financial recommendations by learning agents [S4].

## Thematic findings
Shapley value explanations recur across cooperative multi-agent advisory systems in the literature [S1, S3].

## Research gaps
Few of these studies evaluate their explanations with real retail clients in the field [S2, S4].

## Limitations
Abstracts only.

## Conclusion
Explainable multi-agent advisory is promising but still evaluated mostly in simulation so far [S1, S4].
"""


def chosen_records(world):
    _, res = run(world)
    return res["chosen"]


def test_auditor_rejects_fabrications_and_replaces_references(world):
    chosen = chosen_records(world)
    out = audit(DRAFT, chosen, "apa")
    rep, m = out["report"], out["metrics"]
    kinds = {(r["kind"], r["value"]) for r in out["rejected"]}
    assert ("unknown_source", "S99") in kinds
    assert ("unknown_doi", "10.9999/fake.1") in kinds and ("unknown_doi", "10.9999/fake.2") in kinds
    assert "[S99]" not in rep and "10.9999" not in rep and "Smith, J." not in rep
    assert "[citation removed]" in rep and m["model_reference_list_replaced"]
    assert "Rao, A., & Lee, B. (2022)" in rep  # generated APA reference from verified metadata
    assert "(Rao & Lee, 2022)" in rep          # APA in-text citation
    assert m["unsupported_claims"] >= 2 and 0 < m["unsupported_rate"] < 1
    assert m["fabricated_marked_verified"] == 0 and out["integrity_passed"]
    # laptop bug: too many uncited claims must not pass
    assert not out["quality_passed"] and not out["passed"] and any("no citation" in i for i in out["issues"])
    assert m["report_completeness"] >= 0.85
    ev = out["evidence"]
    assert any(e["sources"] == ["S1"] and e["access"] == ["abstract"] for e in ev)
    # a claim that its cited abstract does not talk about is flagged for checking
    assert any("robo-advisors" in e["claim"] and e.get("flag") for e in ev) and m["weak_support"] >= 1


def test_citation_styles(world):
    r = Record(title="Explainable agents.", authors=["Asha Rao", "Ben Lee"], year=2022, venue="J. AI",
               doi="10.1000/x")
    assert cite.apa(r) == "Rao, A., & Lee, B. (2022). Explainable agents. *J. AI*. https://doi.org/10.1000/x"
    assert cite.ieee(r, 1) == '[1] A. Rao, and B. Lee, "Explainable agents," *J. AI*, 2022. doi: 10.1000/x.'
    assert cite.harvard(r) == "Rao, A. and Lee, B. (2022) 'Explainable agents'. *J. AI*. Available at: https://doi.org/10.1000/x."
    chosen = chosen_records(world)
    ieee = audit(DRAFT, chosen, "ieee")["report"]
    assert "[1]" in ieee and "## References\n\n[1]" in ieee


# ---- research as a first-class mission ---------------------------------------------------------
class ResearchRouter:
    def __init__(self, draft: str, revised: str | None = None) -> None:
        self.draft, self.revised, self.prompts = draft, revised or draft, []

    def chat(self, system, messages):
        user = messages[-1]["content"]
        self.prompts.append(user)
        assert "[S1]" in user and "Abstract:" in user  # the draft step saw the verified source brief
        if user.rstrip().endswith("Revise the review to fix every audit finding"):
            assert "REVISION NEEDED" in user and "Uncited claims" in user  # it saw the audit findings
            return ModelResponse(text=self.revised, provider="fake", model="m")
        return ModelResponse(text=self.draft, provider="fake", model="m")

    def status(self):
        return {"active": "fake"}


def make(settings, router, monkeypatch, world):
    monkeypatch.setattr("backend.tools.research_tools.FETCH", world)
    return build_container(settings, router=router, secrets=SecretStore(settings.profile_id, use_keyring=False),
                           threaded_missions=False)


def test_research_mission_end_to_end(settings, monkeypatch, world):
    ct = make(settings, ResearchRouter(DRAFT), monkeypatch, world)
    m = ct.missions.create(MissionIn(objective=Q, kind="research", require_checkpoint_approval=False))
    assert m["plan"]["planner"] == "research-pipeline"
    assert [s["kind"] for s in m["steps"]][:3] == ["tool", "draft", "tool"]
    ws = Path(m["workspace_dir"])
    for f in ("question.md", "search_log.json", "sources.json", "evidence.json", "bibliography.md", "audit.json",
              "report.md"):
        assert (ws / "research" / f).is_file(), f
    deliverable = (ws / "DELIVERABLE.md").read_text()
    assert "S99" not in deliverable and "10.9999" not in deliverable and "Appendix: source verification" in deliverable
    crit = {c["id"]: c for c in m["receipt"]["criteria"]}
    assert crit["r2"]["passed"]                       # nothing fabricated survived
    assert not crit["r1"]["passed"]                   # 20 asked, the fixture world has fewer: honest partial
    assert m["status"] == "partial"
    sources = json.loads((ws / "research" / "sources.json").read_text())
    assert not any(s["status"] == VERIFIED and s["doi"].startswith("10.9999") for s in sources)


def test_research_mission_completes_when_target_is_met(settings, monkeypatch, world):
    ct = make(settings, ResearchRouter(DRAFT, REVISED), monkeypatch, world)
    q = "Literature review of explainable MARL for personalised financial advisory, 4 verified sources, IEEE"
    m = ct.missions.create(MissionIn(objective=q, kind="research", require_checkpoint_approval=False))
    assert m["status"] == "completed", m["receipt"]
    assert "[1]" in (Path(m["workspace_dir"]) / "DELIVERABLE.md").read_text()
    crit = {c["id"]: c for c in m["receipt"]["criteria"]}
    assert crit["r3"]["passed"], crit["r3"]


def test_unrevised_poor_draft_ends_partial_with_the_reason(settings, monkeypatch, world):
    ct = make(settings, ResearchRouter(DRAFT), monkeypatch, world)  # the model ignores the audit findings
    q = "Literature review of explainable MARL for personalised financial advisory, 4 verified sources, IEEE"
    m = ct.missions.create(MissionIn(objective=q, kind="research", require_checkpoint_approval=False))
    crit = {c["id"]: c for c in m["receipt"]["criteria"]}
    assert m["status"] == "partial" and crit["r2"]["passed"] and not crit["r3"]["passed"]
    assert "no citation" in crit["r3"]["detail"]


def test_offline_databases_block_instead_of_writing_from_memory(settings, monkeypatch):
    world = FakeScholarly(down={"crossref", "openalex", "semanticscholar", "arxiv"})
    router = ResearchRouter(DRAFT)
    ct = make(settings, router, monkeypatch, world)
    m = ct.missions.create(MissionIn(objective=Q, kind="research", require_checkpoint_approval=False))
    assert m["status"] in ("failed", "partial", "blocked") and m["status"] != "completed"
    assert router.prompts == []  # the model was never asked to write a review without sources


def test_chat_literature_review_starts_a_research_mission():
    from backend.orchestrator.workflow import detect_mission
    assert detect_mission(Q) == ("research", Q)
    assert detect_mission("What is a literature review?") is None


def test_sensitive_objective_asks_before_sending_terms():
    from backend.missions.planner import research_plan
    p = research_plan("Literature review on treatments for my own medical diagnosis and bank account history", False)
    assert p.steps[0].kind == "approval"


def test_parse_scope():
    s = parse_scope(Q)
    assert (s.year_from, s.year_to, s.target, s.style) == (2020, 2026, 20, "apa")
    assert any("multi-agent reinforcement learning" in q for q in s.queries)
    assert isinstance(Scope("x"), Scope)


def test_rate_limits_and_timeouts_are_retried_with_backoff(world, no_backoff_sleep):
    calls = {"n": 0}

    def flaky(url):
        calls["n"] += 1
        if "semanticscholar" in url and calls["n"] <= 2:
            return 429, ""
        if "openalex" in url and calls["n"] <= 3:
            return 0, "read timeout"
        return world(url)
    assert SemanticScholar(flaky).search("explainable advisory", 2020, 2026, 10)
    assert no_backoff_sleep[:2] == [1.5, 3.0]  # 429 waits longer
    calls["n"] = 2
    assert OpenAlex(flaky).search("explainable advisory", 2020, 2026, 10)


def test_gives_up_after_retries_and_logs_the_error(no_backoff_sleep):
    always = FakeScholarly(down={"semanticscholar"})
    _, res = run(always)
    errs = [e for e in res["log"] if e["database"] == "semanticscholar"]
    assert errs and all("error" in e for e in errs)
    assert len(no_backoff_sleep) == 3 * len(errs)
    assert res["chosen"]  # the other databases still delivered


def test_databases_are_searched_in_parallel():
    import threading
    import time as _t
    world = FakeScholarly()
    active, peak, lock = [0], [0], threading.Lock()

    def slow(url):
        with lock:
            active[0] += 1
            peak[0] = max(peak[0], active[0])
        _t.sleep(0.05)
        try:
            return world(url)
        finally:
            with lock:
                active[0] -= 1
    t0 = _t.monotonic()
    scope = parse_scope(Q)
    discover(scope, default_sources(slow), regs(slow))
    assert peak[0] >= 3  # several databases at once
    serial = len(world.urls) * 0.05
    assert _t.monotonic() - t0 < serial * 0.7
