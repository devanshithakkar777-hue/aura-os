"""Samarthya on AURA's shared foundations (docs/SHARED_FOUNDATIONS.md).

* Content lives in the shared Evidence & Source layer (`container.evidence`, scope "samarthya").
  Each Samarthya Item is one `ev_items` row: kind = Samarthya kind, title, body = JSON
  {"slug", "data", "origin", "claimed_last_verified"}; its source is an `ev_sources` row.
* Personal-data scopes are checked by the shared consent model (`container.consent`).

Samarthya's stricter rules run here BEFORE the shared store is called (workflow.transition): an AI
can't submit, placeholder or non-https sources are refused, and the per-kind checks (lesson body,
library licence basis, opportunity deadline, helpline phone, role tiers, credential issuer, scenario
graph) must pass. The shared store then adds its own rules (named, different, non-agent reviewer;
source + last_verified required) and keeps the one audit log.
"""
from __future__ import annotations

import json
import re
from dataclasses import replace
from datetime import date
from typing import Any

from backend.samarthya import catalogue
from backend.samarthya.workflow import Actor, Item, Source, WorkflowError, transition

SCOPE = "samarthya"
# Samarthya source kinds -> shared kinds (the original is kept in the source's meta)
KIND_MAP = {"official": "official", "third_party": "third_party", "open_data": "other", "licensed": "other"}

# Consent scopes. Non-sensitive ones live under "samarthya." so deleting the domain revokes them;
# the journal sits under "wellness." so the shared model treats it as sensitive (never default, never wildcard).
PERSONAL_SCOPES = {
    "samarthya.profile": "Education, qualifications, interests and skills",
    "samarthya.resume": "Resumes, versions and portfolio",
    "samarthya.applications": "Opportunity applications and reminders",
    "samarthya.practice": "Interview, defence, assessment and practice history",
    "samarthya.learning": "Learning plans, study items, notes, decks and capability profile",
    "samarthya.growth": "Private growth log, plans, KPIs/OKRs, leadership log",
    "samarthya.ventures": "Venture tracker",
    "wellness.samarthya_journal": "Wellness journal and mood (sensitive)",
}
AGENTS = ("career", "learning", "opportunity", "research", "founder", "personal")


def _row_source(ev, row: dict) -> Source | None:
    s = ev.source(row["source_id"]) if row.get("source_id") else None
    if not s:
        return None
    kind = (s.get("meta") or {}).get("samarthya_kind") or s.get("kind", "other")
    pub = s.get("published_on")
    return Source(url=s["url"], title=s.get("title") or "", publisher=s.get("publisher") or "", kind=kind,
                  published_on=date.fromisoformat(pub[:10]) if pub else None)


def to_item(ev, row: dict) -> Item:
    body = json.loads(row["body"] or "{}")
    lv = row.get("last_verified") or body.get("claimed_last_verified")
    status = row["status"] if row["status"] in ("draft", "in_review", "published") else "draft"
    return Item(kind=row["kind"], slug=body.get("slug", row["id"]), data=body.get("data", {}), source=_row_source(ev, row),
                last_verified=date.fromisoformat(lv[:10]) if lv else None, status=status,  # type: ignore[arg-type]
                created_by=row["created_by"], reviewed_by=row.get("reviewed_by"), reviewed_at=row.get("reviewed_at"),
                origin=body.get("origin", ""))


class SharedEvidence:
    """Implements ports.EvidenceStore on the shared EvidenceStore."""

    def __init__(self, ev) -> None:
        self.ev = ev

    # -- reading --------------------------------------------------------------------------------
    def items(self, domain: str = SCOPE, kind: str | None = None) -> list[Item]:
        """Published items only. Samarthya keeps stale items visible with a 'may be out of date' flag
        (its original behaviour), so stale ones are included and flagged by provenance()."""
        rows = self.ev.published(SCOPE, include_stale=True)
        return [to_item(self.ev, r) for r in rows if kind is None or r["kind"] == kind]

    def rows(self, status: str | None = None) -> list[dict]:
        return self.ev.items(SCOPE, status)

    def view(self, row: dict) -> dict[str, Any]:
        it = to_item(self.ev, row)
        out = catalogue.item_view(it)
        out.update(id=row["id"], status=row["status"], label={"draft": "Draft, not reviewed", "in_review": "In review",
                                                              "published": "Published (reviewed)",
                                                              "unpublished": "Unpublished"}[row["status"]])
        return out

    def save(self, domain: str, item: Item, event) -> None:  # pragma: no cover - writes go through the methods below
        raise NotImplementedError("use import_drafts / submit / approve")

    def record_unanswered(self, domain: str, normalized: str, example: str) -> None:
        try:  # identity-free list in the shared layer (redacted text, counts only): the editors' to-do list
            self.ev.record_unanswered(SCOPE, example)
        except ValueError:
            pass

    def unanswered(self, status: str = "open") -> list[dict]:
        return self.ev.unanswered(SCOPE, status)

    # -- writing ----------------------------------------------------------------------------------
    def import_drafts(self, actor: str) -> dict[str, int]:
        """Copy the Samarthya draft catalogue in as drafts. Idempotent on (kind, slug); never touches a
        row that already exists (so reviewed or edited content is never overwritten)."""
        existing = {(r["kind"], json.loads(r["body"] or "{}").get("slug")) for r in self.ev.items(SCOPE)}
        added = skipped = 0
        for it in catalogue.load():
            if (it.kind, it.slug) in existing:
                skipped += 1
                continue
            sid = None
            if it.source is not None:
                from backend.evidence import SourceIn

                src = self.ev.add_source(SourceIn(scope=SCOPE, url=it.source.url, title=it.source.title,
                                                  publisher=it.source.publisher, kind=KIND_MAP.get(it.source.kind, "other"),
                                                  meta={"samarthya_kind": it.source.kind}), actor=actor)
                sid = src["id"]
            body = {"slug": it.slug, "data": it.data, "origin": it.origin,
                    "claimed_last_verified": it.last_verified.isoformat() if it.last_verified else None}
            from backend.samarthya.workflow import title_of

            self.ev.create_item(SCOPE, title_of(it)[:500], json.dumps(body, ensure_ascii=False), created_by=actor,
                                source_id=sid, kind=it.kind)
            added += 1
        return {"added": added, "already_present": skipped}

    def _need(self, item_id: str) -> dict:
        row = self.ev.item(item_id)
        if row is None or row["scope"] != SCOPE:
            raise WorkflowError(404, "Not found")
        return row

    def submit(self, item_id: str, actor: Actor, last_verified: date | None = None) -> dict:
        row = self._need(item_id)
        it = to_item(self.ev, row)
        if last_verified:
            it = replace(it, last_verified=last_verified)
        transition(it, actor, "submit")  # Samarthya rules; raises WorkflowError
        return self.ev.submit(item_id, actor.name, it.last_verified.isoformat())  # type: ignore[union-attr]

    def approve(self, item_id: str, reviewer: Actor) -> dict:
        row = self._need(item_id)
        it = to_item(self.ev, row)
        # The shared store compares reviewer and editor by name; Samarthya also compares ids.
        transition(it, reviewer, "approve")
        return self.ev.publish(item_id, reviewer.name)

    def reject(self, item_id: str, reviewer: Actor, reason: str) -> dict:
        row = self._need(item_id)
        transition(to_item(self.ev, row), reviewer, "reject")
        return self.ev.reject(item_id, reviewer.name, reason)

    def unpublish(self, item_id: str, reviewer: Actor, reason: str) -> dict:
        row = self._need(item_id)
        transition(to_item(self.ev, row), reviewer, "unpublish")
        return self.ev.unpublish(item_id, reviewer.name, reason)

    def verify(self, item_id: str, reviewer: Actor, on: date | None = None) -> dict:
        row = self._need(item_id)
        transition(to_item(self.ev, row), reviewer, "verify")
        return self.ev.reverify(item_id, reviewer.name, (on or date.today()).isoformat())

    def audit(self, item_id: str) -> list[dict]:
        self._need(item_id)
        return self.ev.audit_log(item_id)

    def stale(self) -> list[dict]:
        return [self.view(r) for r in self.ev.published(SCOPE, include_stale=True) if r["stale"]]


class SharedConsent:
    """Implements ports.ConsentGate on the shared ConsentStore."""

    def __init__(self, consent) -> None:
        self.c = consent

    def allowed(self, scope: str, grantee: str) -> bool:
        return self.c.allowed(grantee, scope)

    def is_sensitive(self, scope: str) -> bool:
        return self.c.is_sensitive(scope)


def attach(app, container) -> None:
    """Wire Samarthya to the shared layers and register its export/delete with the consent model."""
    ev, consent = getattr(container, "evidence", None), getattr(container, "consent", None)
    if ev is None or consent is None:
        return
    shared = SharedEvidence(ev)
    app.state.samarthya_evidence = shared
    app.state.samarthya_consent = SharedConsent(consent)
    from backend.samarthya.records import Records
    records = Records(container.db, consent, getattr(container, "secrets", None))
    app.state.samarthya_records = records

    def _export() -> dict:
        out = ev.export_scope(SCOPE)
        return {**out, "records": records.export()} if isinstance(out, dict) else {"content": out,
                                                                                   "records": records.export()}

    def _delete() -> int:
        n = ev.delete_scope(SCOPE) + records.delete_all()
        consent_rows = [g for g in consent.grants() if g["scope"] == "wellness.samarthya_journal"]
        for g in consent_rows:  # the journal scope is outside "samarthya.", so revoke it explicitly
            consent.revoke(g["agent_id"], g["scope"])
        return n

    consent.register_domain(SCOPE, export=_export, delete=_delete)

    sup = getattr(container, "supervisor", None)
    if sup is not None and hasattr(sup, "register_intent"):
        classify, answer = chat_hook(shared)
        sup.register_intent(SCOPE, classify, answer)


EXPLICIT = re.compile(r"\b(samarthya|sourced answer|with sources only)\b", re.I)


def chat_hook(shared: SharedEvidence):
    """Samarthya's strict sourced mode inside AURA chat (supervisor.register_intent).

    * "explicit": the message names Samarthya ("Samarthya, what does a data analyst need?"). Samarthya
      answers in strict sourced mode, refusals included; the general model never answers it.
    * "career": an ordinary career or education question. Samarthya answers only when published, reviewed
      content covers it; otherwise it returns None and AURA's general chat answers, labelled as general.
    """
    from backend.samarthya import ask as ask_engine

    def classify(text: str) -> str | None:
        if EXPLICIT.search(text):
            return "explicit"
        items = shared.items()
        if not items:  # nothing published: never claim ordinary chat
            return None
        # only claim an ordinary message when reviewed content really answers it
        return "career" if ask_engine.answer(items, text)["answered"] else None

    def answer(text: str, intent: str, conversation_id: str) -> str | None:
        question = EXPLICIT.sub(" ", text).strip(" ,:;-") or text
        out = ask_engine.answer(shared.items(), question)
        if not out["answered"]:
            if out.get("reason") in ("no_match", "weak_match", "gap"):
                shared.record_unanswered(SCOPE, "", question[:300])
            return f"Samarthya (sourced answers only): {out['answer']}" if intent == "explicit" else None
        cites = "; ".join(f"{c['title']}: {c['source']['publisher'] if c['source'] else 'no source'}, "
                          f"checked {c['last_verified']}{' (may be out of date)' if c['stale'] else ''}"
                          for c in out["citations"])
        return f"Samarthya (sourced answer from reviewed content): {out['answer']}\n\nSources: {cites}"

    return classify, answer
