"""Samarthya on the shared Evidence and consent layers: import, four-eyes review, Ask, audit, export, delete."""
from __future__ import annotations

import json

C = "/api/v1/samarthya"
ED = {"name": "Devanshi", "role": "editor"}
RV = {"name": "Faculty Mentor", "role": "reviewer"}


def _import(client):
    r = client.post(f"{C}/content/import", json={"editor": ED})
    assert r.status_code == 200, r.text
    return r.json()


def _find(client, kind, q):
    items = client.get(f"{C}/content", params={"kind": kind, "q": q}).json()["items"]
    assert items, (kind, q)
    return items[0]


def test_import_is_draft_only_and_idempotent(client, container):
    first = _import(client)
    assert first["added"] == 906 and first["status_of_imported"] == "draft"
    assert _import(client) == {**first, "added": 0, "already_present": 906}
    assert {r["status"] for r in container.evidence.items("samarthya")} == {"draft"}
    assert container.evidence.published("samarthya") == []
    assert client.get(f"{C}/content", params={"status": "draft"}).json()["total"] == 906


def test_four_eyes_review_then_ask_cites_the_published_item(client, container):
    _import(client)
    sec = _find(client, "sector", "mining")
    assert sec["label"] == "Draft, not reviewed"
    # Ask refuses while it is a draft
    q = {"question": "Tell me about the Mining and quarrying sector"}
    assert client.post(f"{C}/ask", json=q).json()["answered"] is False
    # an AI can neither submit nor review
    assert client.post(f"{C}/content/{sec['id']}/submit", json={"editor": {"name": "Claude"}}).status_code == 403
    r = client.post(f"{C}/content/{sec['id']}/submit", json={"editor": ED})
    assert r.status_code == 200 and r.json()["status"] == "in_review"
    assert client.post(f"{C}/content/{sec['id']}/approve", json={"reviewer": {"name": "AURA", "role": "reviewer"}}).status_code == 403
    assert client.post(f"{C}/content/{sec['id']}/approve", json={"reviewer": ED}).status_code == 403  # editor role
    self_review = client.post(f"{C}/content/{sec['id']}/approve", json={"reviewer": {"name": "devanshi", "role": "reviewer"}})
    assert self_review.status_code == 403 and "different" in self_review.json()["detail"]
    pub = client.post(f"{C}/content/{sec['id']}/approve", json={"reviewer": RV})
    assert pub.status_code == 200 and pub.json()["status"] == "published"
    out = client.post(f"{C}/ask", json=q).json()
    assert out["answered"] is True and out["citations"][0]["source"]["publisher"]
    assert "ISIC" in out["answer"]
    client.post(f"{C}/ask", json={"question": "What is quantum chromodynamics?"})
    client.post(f"{C}/ask", json={"question": "what is quantum chromodynamics"})
    qs = [q for q in client.get(f"{C}/unanswered").json()["questions"] if "chromodynamics" in q["normalized"]]
    assert len(qs) == 1 and qs[0]["times_asked"] == 2 and "person" not in json.dumps(qs[0]).lower()
    actions = [a["action"] for a in client.get(f"{C}/content/{sec['id']}/audit").json()["audit"]]
    assert actions == ["item.created", "item.submitted", "item.published"]
    assert client.get(C).json()["published_items"] == 1


def test_placeholder_sources_and_kind_checks_block_submission(client):
    _import(client)
    brief = next(i for i in client.get(f"{C}/content", params={"kind": "qualification", "limit": 200}).json()["items"]
                 if "samarthya.example" in (i["provenance"]["source"] or {}).get("url", ""))
    r = client.post(f"{C}/content/{brief['id']}/submit", json={"editor": ED})
    assert r.status_code == 409 and "placeholder" in r.json()["detail"]
    opp = _find(client, "opportunity", "scholarship")
    r = client.post(f"{C}/content/{opp['id']}/submit", json={"editor": ED})
    assert r.status_code == 409 and "deadline" in r.json()["detail"]  # no invented deadlines, so it can't publish yet


def test_reviewer_only_unpublish_and_verify(client):
    _import(client)
    sec = _find(client, "sector", "mining")
    client.post(f"{C}/content/{sec['id']}/submit", json={"editor": ED})
    client.post(f"{C}/content/{sec['id']}/approve", json={"reviewer": RV})
    assert client.post(f"{C}/content/{sec['id']}/verify", json={"reviewer": ED}).status_code == 403
    assert client.post(f"{C}/content/{sec['id']}/verify", json={"reviewer": RV}).status_code == 200
    r = client.post(f"{C}/content/{sec['id']}/unpublish", json={"reviewer": RV, "reason": "recheck"})
    assert r.json()["status"] == "unpublished"
    assert client.post(f"{C}/content/{sec['id']}/nonsense", json={"reviewer": RV}).status_code == 404
    assert client.post(f"{C}/content/evi_missing/submit", json={"editor": ED}).status_code == 404


def test_consent_journal_scope_is_sensitive_and_delete_wipes_domain(client, container):
    c = container.consent
    assert c.is_sensitive("wellness.samarthya_journal")
    c.grant("career", "samarthya.*")
    assert c.allowed("career", "samarthya.resume") and not c.allowed("career", "wellness.samarthya_journal")
    c.grant("personal", "wellness.samarthya_journal")
    p = client.get(f"{C}/privacy").json()
    shared = {s["scope"]: s["shared_with_agents"] for s in p["scopes"]}
    assert "career" in shared["samarthya.resume"] and shared["wellness.samarthya_journal"] == ["personal"]
    _import(client)
    exp = client.get(f"{C}/export").json()
    assert exp["domain"] == "samarthya" and len(exp["data"]["items"]) == 906
    assert any(g["scope"] == "samarthya.*" for g in exp["consent_history"])
    out = client.post(f"{C}/delete", json={"confirm": "DELETE SAMARTHYA"}).json()
    assert out["deleted"] > 906
    assert container.evidence.items("samarthya") == []
    assert not c.allowed("career", "samarthya.resume") and not c.allowed("personal", "wellness.samarthya_journal")
    assert "samarthya" in client.get("/api/v1/consent/domains").json()


def _publish_mining(client):
    _import(client)
    sec = _find(client, "sector", "mining")
    client.post(f"{C}/content/{sec['id']}/submit", json={"editor": ED})
    client.post(f"{C}/content/{sec['id']}/approve", json={"reviewer": RV})


def test_chat_explicit_samarthya_is_strict_and_never_goes_to_the_model(client, fake_router):
    r = client.post("/api/v1/chat", json={"message": "Samarthya, how much will a data analyst earn?"})
    assert r.status_code == 200, r.text
    text = r.json()["assistant_message"]["content"]
    assert text.startswith("Samarthya (sourced answers only):") and "can't predict" in text
    r = client.post("/api/v1/chat", json={"message": "Samarthya: what is quantum chromodynamics?"})
    assert "I do not have a sourced answer" in r.json()["assistant_message"]["content"]
    assert fake_router.calls == []


def test_chat_answers_career_questions_from_published_content_with_sources(client, fake_router):
    # nothing published: ordinary chat is untouched
    client.post("/api/v1/chat", json={"message": "What skills do I need for the mining sector?"})
    assert len(fake_router.calls) == 1
    _publish_mining(client)
    r = client.post("/api/v1/chat", json={"message": "Tell me about the Mining and quarrying sector"})
    msg = r.json()["assistant_message"]
    assert msg["content"].startswith("Samarthya (sourced answer") and "Sources:" in msg["content"]
    assert msg["model"] == "domain:samarthya"
    # a career-shaped question with no sourced answer falls back to general chat
    client.post("/api/v1/chat", json={"message": "What skills do I need to become an astronaut?"})
    assert len(fake_router.calls) == 2
