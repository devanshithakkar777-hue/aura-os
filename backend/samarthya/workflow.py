"""Samarthya editorial rules: Draft -> Submit -> Independent review -> Approve -> Publish.

Pure functions over plain dataclasses, so the same rules hold whichever store keeps the content
(the shared AURA Evidence & Source layer, once it exists; see ports.py). Ported from Samarthya
apps/api/app/services/curation.py (commit 0fb06f0) with these rules kept exactly:

* nothing moves forward without a source and a last-verified date;
* only a reviewer publishes, and never their own work (four-eyes);
* only published items may be shown as facts or used by Ask;
* published items are changed, unpublished or re-verified by a reviewer only;
* an item not re-verified for STALE_DAYS (180) is flagged "may be out of date".

Added for AURA:
* an AI actor (any AURA agent or model) can draft, but can never submit-for-someone, review,
  approve, unpublish or verify. Review is a human act.
* placeholder sources (example domains, non-https links) block submission, so a draft that still
  points at a stand-in cannot drift into review.
"""
from __future__ import annotations

from dataclasses import dataclass, field, replace
from datetime import date, datetime, timedelta, timezone
from typing import Any, Callable, Literal
from urllib.parse import urlparse

from backend.samarthya import vocab

STALE_DAYS = 180
Status = Literal["draft", "in_review", "published"]
ActorRole = Literal["editor", "reviewer", "admin"]
SOURCE_KINDS = {"official", "open_data", "licensed", "third_party"}
PLACEHOLDER_HOSTS = ("example.org", "example.com", "example.net", "samarthya.example", "localhost")


class WorkflowError(Exception):
    def __init__(self, code: int, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass(frozen=True)
class Source:
    url: str
    title: str
    publisher: str
    kind: str = "official"
    published_on: date | None = None

    def problems(self) -> list[str]:
        out = []
        host = (urlparse(self.url).hostname or "").lower()
        if not self.url.startswith("https://"):
            out.append("The source link must start with https://")
        if not host or any(host == h or host.endswith("." + h) for h in PLACEHOLDER_HOSTS):
            out.append("The source is a placeholder; replace it with the real page before review")
        if not self.title.strip() or not self.publisher.strip():
            out.append("A source needs a title and a publisher")
        if self.kind not in SOURCE_KINDS:
            out.append(f"Source kind must be one of: {', '.join(sorted(SOURCE_KINDS))}")
        return out


@dataclass(frozen=True)
class Actor:
    id: str
    name: str
    role: ActorRole = "editor"
    is_ai: bool = False

    @property
    def reviewer(self) -> bool:
        return self.role in ("reviewer", "admin") and not self.is_ai


@dataclass(frozen=True)
class Item:
    kind: str
    slug: str
    data: dict[str, Any]
    source: Source | None = None
    last_verified: date | None = None
    status: Status = "draft"
    created_by: str | None = None
    reviewed_by: str | None = None
    reviewed_at: str | None = None
    origin: str = ""  # where a draft came from, e.g. "samarthya:content/imports/qualifications.csv@0fb06f0"


@dataclass(frozen=True)
class AuditEvent:
    at: str
    actor_id: str
    actor_name: str
    action: str
    kind: str
    slug: str
    detail: dict[str, Any] = field(default_factory=dict)


def provenance(item: Item, today: date | None = None, stale_days: int = STALE_DAYS) -> dict[str, Any]:
    """The source and freshness shown beside every fact (same shape as Samarthya's provenance())."""
    today = today or date.today()
    lv = item.last_verified
    s = item.source
    return {
        "source": None if s is None else {"url": s.url, "title": s.title, "publisher": s.publisher, "kind": s.kind,
                                          "published_on": s.published_on.isoformat() if s.published_on else None},
        "last_verified": lv.isoformat() if lv else None,
        "stale": lv is None or (today - lv) > timedelta(days=stale_days),
        "status": item.status,
        "reviewed": item.status == "published" and item.reviewed_by is not None,
    }


def is_stale(item: Item, today: date | None = None, stale_days: int = STALE_DAYS) -> bool:
    return bool(provenance(item, today, stale_days)["stale"])


# ---- per-kind publish checks (ported from curation.PUBLISH_CHECKS) ------------------------------

def _fail(msg: str):
    raise WorkflowError(409, msg)


def _check_lesson(d):
    if len((d.get("body") or "").strip()) < 100:
        _fail("A lesson needs a body of at least 100 characters")


def _check_library(d):
    if not str(d.get("access_url", "")).startswith("https://"):
        _fail("The access link must start with https://")
    if d.get("licence_status") not in vocab.LICENCE_STATUS:
        _fail("State the legal basis for linking this item")
    if not (d.get("licence_note") or "").strip():
        _fail("Say in the licence note why this may be linked (for example the open-access licence or the publisher's page)")


def _check_question(d):
    if d.get("kind") == "mcq":
        opts = d.get("options") or []
        if not 2 <= len(opts) <= 6 or not all(isinstance(x, str) and x.strip() for x in opts):
            _fail("A multiple-choice question needs 2 to 6 non-empty options")
        ci = d.get("correct_index")
        if ci is None or not 0 <= ci < len(opts):
            _fail("Mark which option is correct")
        if not (d.get("explanation") or "").strip():
            _fail("Explain why the answer is correct")
    elif not (d.get("guidance") or "").strip():
        _fail("An open question needs guidance on what a good answer covers")
    if not 1 <= (d.get("difficulty") or 0) <= 3:
        _fail("Difficulty must be 1, 2 or 3")


def _check_opportunity(d):
    if not str(d.get("apply_url", "")).startswith("https://"):
        _fail("The official application link must start with https://")
    if not d.get("rolling") and not d.get("deadline"):
        _fail("Give a deadline, or mark the opportunity as rolling")


def _check_wellness(d):
    if d.get("kind") == "helpline" and not (d.get("phone") or "").strip():
        _fail("A helpline needs a phone number")
    if not (d.get("phone") or d.get("url")):
        _fail("Add a phone number or a link")


def _check_country(d):
    iso = str(d.get("iso_numeric", ""))
    if not (iso.isdigit() and len(iso) == 3):
        _fail("iso_numeric must be 3 digits (for example 356 for India)")


def _check_scenario(d):
    from backend.samarthya.scenario import validate

    errs = validate(d.get("nodes"), d.get("dimensions"))
    if errs:
        _fail("Scenario problems: " + "; ".join(errs[:5]))


def _check_role(d):
    if not d.get("requirements"):
        _fail("Add the role's requirements before publishing")
    for r in d["requirements"]:
        if r.get("tier") not in TIERS:
            _fail(f"Requirement tier must be one of: {', '.join(TIERS)}")


def _check_assessment(d):
    if d.get("credential_type") != "internal" and not (d.get("issuer") and d.get("official_url")):
        _fail("A partner or accredited credential needs the issuer and an official link. An internal badge needs neither.")


# Requirement tiers, in Samarthya's internal names and the words shown to people.
TIERS = {"mandatory": "Required", "common_preference": "Commonly preferred", "recommended": "Recommended",
         "differentiator": "Stand-out extras"}

KIND_TITLE = {"qualification": "degree", "sector": "name", "role": "title", "skill": "name", "company": "name",
              "lesson": "title", "library_item": "title", "question": "stem", "assessment": "title",
              "scenario": "title", "opportunity": "title", "global_brief": "headline", "country": "name",
              "timeline_event": "title", "wellness_resource": "title", "practical_tool": "name",
              "news": "headline"}

PUBLISH_CHECKS: dict[str, Callable[[dict], None]] = {
    "lesson": _check_lesson, "library_item": _check_library, "question": _check_question,
    "opportunity": _check_opportunity, "wellness_resource": _check_wellness, "country": _check_country,
    "scenario": _check_scenario, "role": _check_role, "assessment": _check_assessment,
}


def title_of(item: Item) -> str:
    return str(item.data.get(KIND_TITLE.get(item.kind, "title")) or item.slug)


def _require_provenance(item: Item) -> None:
    if item.source is None:
        raise WorkflowError(409, "Add a source before this can move forward")
    if item.last_verified is None:
        raise WorkflowError(409, "Add the date this was last verified against its source")
    probs = item.source.problems()
    if probs:
        raise WorkflowError(409, probs[0])


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def transition(item: Item, actor: Actor, action: str, *, note: str | None = None, today: date | None = None,
               allow_self_review: bool = False) -> tuple[Item, AuditEvent]:
    """Apply one editorial action. Returns the new item and the audit event to store with it."""
    if item.kind not in KIND_TITLE:
        raise WorkflowError(404, "Unknown content type")
    today = today or date.today()
    s = item.status
    if action == "submit":
        if s != "draft":
            raise WorkflowError(409, "Only drafts can be submitted")
        if actor.is_ai:
            raise WorkflowError(403, "An AI agent can draft but cannot submit content for review; a person must")
        _require_provenance(item)
        check = PUBLISH_CHECKS.get(item.kind)
        if check:
            check(item.data)
        new = replace(item, status="in_review")
    elif action == "approve":
        if not actor.reviewer:
            raise WorkflowError(403, "Only a human reviewer can publish")
        if s != "in_review":
            raise WorkflowError(409, "Only items in review can be published")
        if (item.created_by or "").strip().lower() == actor.id.strip().lower() and not allow_self_review:
            raise WorkflowError(403, "A different reviewer must approve your work")
        _require_provenance(item)
        check = PUBLISH_CHECKS.get(item.kind)
        if check:
            check(item.data)
        new = replace(item, status="published", reviewed_by=actor.id, reviewed_at=_now())
    elif action == "reject":
        if not actor.reviewer or s != "in_review":
            raise WorkflowError(403, "Only a reviewer can send an item in review back")
        new = replace(item, status="draft")
    elif action == "unpublish":
        if not actor.reviewer or s != "published":
            raise WorkflowError(403, "Only a reviewer can unpublish published content")
        new = replace(item, status="draft", reviewed_by=None, reviewed_at=None)
    elif action == "verify":
        if not actor.reviewer or s != "published":
            raise WorkflowError(403, "Only a reviewer can re-verify published content")
        new = replace(item, last_verified=today)
    else:
        raise WorkflowError(404, "Unknown action")
    return new, AuditEvent(_now(), actor.id, actor.name, action, item.kind, item.slug, {"note": note} if note else {})


def edit(item: Item, actor: Actor, changes: dict[str, Any]) -> tuple[Item, AuditEvent]:
    """Change a draft's fields. Published content is reviewer-only; items in review belong to their editor."""
    if item.status == "published" and not actor.reviewer:
        raise WorkflowError(403, "Only a reviewer can change published content")
    if item.status == "in_review" and not actor.reviewer and item.created_by != actor.id:
        raise WorkflowError(403, "This item is in review")
    new = replace(item, data={**item.data, **changes})
    return new, AuditEvent(_now(), actor.id, actor.name, "update", item.kind, item.slug, {"fields": sorted(changes)})


def published_only(items: list[Item]) -> list[Item]:
    """The only items that may be shown as facts, used by Ask, or handed to an AURA agent."""
    return [i for i in items if i.status == "published" and i.reviewed_by is not None and i.source is not None]
