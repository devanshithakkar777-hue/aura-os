"""Samarthya editorial rules (ported from Samarthya tests/test_curation.py) on the pure workflow."""
from __future__ import annotations

from dataclasses import replace
from datetime import date, timedelta

import pytest

from backend.samarthya.workflow import Actor, Item, Source, WorkflowError, edit, is_stale, provenance, published_only, transition

SRC = Source("https://www.ugc.gov.in/page", "UGC specified degrees", "University Grants Commission", "official")
ED = Actor("ed", "Editor One", "editor")
RV = Actor("rv", "Reviewer Two", "reviewer")
AI = Actor("career", "Career agent", "admin", is_ai=True)


def draft(item_kind="sector", data=None):
    return Item(item_kind, "demo", data or {"name": "Demo", "summary": "x"}, SRC, date.today(), "draft", created_by=ED.id)


def test_draft_to_published_needs_a_different_human_reviewer():
    it, ev = transition(draft(), ED, "submit")
    assert it.status == "in_review" and ev.action == "submit"
    with pytest.raises(WorkflowError) as e:
        transition(it, ED, "approve")
    assert e.value.code == 403
    pub, ev = transition(it, RV, "approve")
    assert pub.status == "published" and pub.reviewed_by == "rv" and ev.actor_name == "Reviewer Two"


def test_reviewer_cannot_approve_own_work():
    it = replace(draft(), created_by=RV.id)
    it, _ = transition(it, RV, "submit")
    with pytest.raises(WorkflowError) as e:
        transition(it, RV, "approve")
    assert "different reviewer" in e.value.message


def test_ai_can_never_submit_review_publish_or_verify():
    it = draft()
    with pytest.raises(WorkflowError):
        transition(it, AI, "submit")
    it, _ = transition(it, ED, "submit")
    for action in ("approve", "reject"):
        with pytest.raises(WorkflowError) as e:
            transition(it, AI, action)
        assert e.value.code == 403
    pub, _ = transition(it, RV, "approve")
    for action in ("unpublish", "verify"):
        with pytest.raises(WorkflowError):
            transition(pub, AI, action)


def test_nothing_moves_without_source_and_date_or_with_a_placeholder_source():
    with pytest.raises(WorkflowError, match="source"):
        transition(replace(draft(), source=None), ED, "submit")
    with pytest.raises(WorkflowError, match="last verified"):
        transition(replace(draft(), last_verified=None), ED, "submit")
    fake = Source("https://samarthya.example/briefs/x", "Brief", "Samarthya project team", "third_party")
    with pytest.raises(WorkflowError, match="placeholder"):
        transition(replace(draft(), source=fake), ED, "submit")
    with pytest.raises(WorkflowError, match="https"):
        transition(replace(draft(), source=replace(SRC, url="http://ugc.gov.in")), ED, "submit")


def test_published_content_is_reviewer_only_to_change():
    pub, _ = transition(transition(draft(), ED, "submit")[0], RV, "approve")
    with pytest.raises(WorkflowError):
        edit(pub, ED, {"name": "Hacked"})
    fixed, ev = edit(pub, RV, {"name": "Fixed"})
    assert fixed.data["name"] == "Fixed" and ev.detail == {"fields": ["name"]}
    back, _ = transition(pub, RV, "unpublish")
    assert back.status == "draft" and back.reviewed_by is None


def test_stale_after_180_days_and_reviewer_verify():
    pub, _ = transition(transition(draft(), ED, "submit")[0], RV, "approve")
    old = replace(pub, last_verified=date.today() - timedelta(days=181))
    assert is_stale(old) and not is_stale(replace(pub, last_verified=date.today() - timedelta(days=179)))
    with pytest.raises(WorkflowError):
        transition(old, ED, "verify")
    fresh, _ = transition(old, RV, "verify")
    assert provenance(fresh)["stale"] is False


def test_only_published_reviewed_sourced_items_are_facts():
    d = draft()
    pub, _ = transition(transition(d, ED, "submit")[0], RV, "approve")
    sneaky = replace(d, status="published")  # published flag without a reviewer
    assert published_only([d, pub, sneaky]) == [pub]


@pytest.mark.parametrize("kind,data,msg", [
    ("lesson", {"title": "t", "body": "short"}, "100 characters"),
    ("library_item", {"title": "t", "access_url": "https://x.org", "licence_status": "unverified"}, "legal basis"),
    ("library_item", {"title": "t", "access_url": "https://x.org", "licence_status": "open_access"}, "licence note"),
    ("opportunity", {"title": "t", "apply_url": "https://gov.in"}, "deadline"),
    ("opportunity", {"title": "t", "apply_url": "http://gov.in", "rolling": True}, "https"),
    ("wellness_resource", {"title": "t", "kind": "helpline"}, "phone"),
    ("question", {"stem": "s", "kind": "mcq", "options": ["a"], "difficulty": 1}, "2 to 6"),
    ("role", {"title": "t"}, "requirements"),
    ("role", {"title": "t", "requirements": [{"label": "x", "tier": "nice"}]}, "tier"),
    ("assessment", {"title": "t", "credential_type": "accredited"}, "issuer"),
    ("scenario", {"title": "t", "nodes": [], "dimensions": []}, "Scenario problems"),
    ("country", {"name": "India", "iso_numeric": "IN"}, "3 digits"),
])
def test_per_kind_publish_checks(kind, data, msg):
    with pytest.raises(WorkflowError, match=msg):
        transition(draft(kind, data), ED, "submit")


def test_unknown_kind_and_action():
    with pytest.raises(WorkflowError) as e:
        transition(draft("nonsense"), ED, "submit")
    assert e.value.code == 404
    with pytest.raises(WorkflowError):
        transition(draft(), ED, "publish-now")
