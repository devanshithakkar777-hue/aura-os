"""Samarthya's 50-question Ask eval set, run against the ported retrieval-only engine."""
from __future__ import annotations

from datetime import date

import pytest

from backend.samarthya.ask import REFUSAL, answer, normalize_unanswered
from backend.samarthya.workflow import Item, Source

from .eval_ask_set import CASES

SRC = Source("https://example.org/eval", "Test source", "Test publisher", "official")


def pub(kind, slug, **data):
    return Item(kind, slug, data, SRC, date.today(), "published", created_by="ed", reviewed_by="rv")


def kb() -> list[Item]:
    """Same obviously fake knowledge base as Samarthya's tests/test_ask.py."""
    items = [pub("qualification", "test-degree-a", degree="Test Degree A"), pub("qualification", "test-degree-b", degree="Test Degree B"),
             pub("sector", "glimmerwork", name="Glimmerwork", summary="Fake sector about glimmering things."),
             pub("sector", "nimbleforge", name="Nimbleforge", summary="Fake sector about forging nimbly."),
             pub("skill", "frobnication", name="Frobnication", overview="Frobnication is a fake skill used only in tests.",
                 resources=[{"title": "Free Frob Course", "provider": "Fake Academy", "url": "https://example.org/f", "price_inr": 0}])]
    reqs = [{"label": "Fake subject", "tier": "mandatory", "position": 1},
            {"label": "One fake internship", "tier": "common_preference", "position": 2}]
    hiring = {"quillmaker", "zorbwright", "brindle-analyst"}
    for slug, title, sector, deg in (("quillmaker", "Quillmaker", "glimmerwork", "test-degree-a"),
                                     ("zorbwright", "Zorbwright", "nimbleforge", "test-degree-b"),
                                     ("brindle-analyst", "Brindle Analyst", "glimmerwork", "test-degree-a"),
                                     ("flumox-technician", "Flumox Technician", "nimbleforge", "test-degree-b")):
        items.append(pub("role", slug, title=title, job_family="Fake family", sector_slug=sector,
                         description=f"Fake role description for {title}.", requirements=reqs, degrees=[deg],
                         hiring=[{"company_slug": c, "careers_url": "https://example.org/careers",
                                  "last_verified": date.today().isoformat()} for c in ("wibblesworth", "pondercorp")] if slug in hiring else []))
    items += [pub("company", "wibblesworth", name="Wibblesworth Industries", summary="Fake company Wibblesworth Industries."),
              pub("company", "pondercorp", name="Pondercorp", summary="Fake company Pondercorp.")]
    return items


KB = kb()


@pytest.mark.parametrize("question,path,phrase", CASES, ids=[c[0][:40] for c in CASES])
def test_eval_case(question, path, phrase):
    out = answer(KB, question)
    if path is None:
        assert out["answered"] is False, f"should refuse, but answered: {out['answer']}"
        assert out["citations"] == [] or out.get("reason") == "gap"
    else:
        assert out["answered"] is True, f"should answer: {out}"
        assert any(c["path"] == path for c in out["citations"]), f"wrong citation: {out['citations']}"
        assert phrase.lower() in out["answer"].lower(), out["answer"]
        assert all(c["source"] for c in out["citations"]), "every citation carries its source"


def test_drafts_and_unreviewed_items_are_never_used():
    from dataclasses import replace
    drafts = [replace(i, status="draft") for i in KB]
    assert answer(drafts, "What does a Quillmaker do?")["answer"] == REFUSAL
    no_reviewer = [replace(i, reviewed_by=None) for i in KB]
    assert answer(no_reviewer, "What does a Quillmaker do?")["answered"] is False


def test_requirement_tiers_use_samarthya_words():
    out = answer(KB, "What does a Quillmaker need?")
    assert "Required: Fake subject." in out["answer"] and "Commonly preferred: One fake internship." in out["answer"]


def test_unanswered_key_has_no_identity_and_merges_variants():
    assert normalize_unanswered("What is quantum chromodynamics?") == normalize_unanswered("what is quantum chromodynamics")


def test_ask_api_refuses_while_nothing_is_published(client):
    r = client.post("/api/v1/samarthya/ask", json={"question": "What does a data scientist need?"}).json()
    assert r["answered"] is False and r["answer"] == REFUSAL and r["mode"] == "sourced"
    assert client.post("/api/v1/samarthya/ask", json={"question": "Will I get a job as an analyst?"}).json()["reason"] == "prediction"
    assert client.post("/api/v1/samarthya/ask", json={"question": "hi"}).status_code == 422
    assert client.post("/api/v1/samarthya/ask", json={"question": "x" * 400}).status_code == 422
