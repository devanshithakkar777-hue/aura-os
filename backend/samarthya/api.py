"""Samarthya domain API under /api/v1/samarthya.

Increment 1: deterministic tools (calculators, scam checker), strict sourced Ask, the read-only
draft catalogue and the honest capability matrix. Nothing here stores personal data, sends anything
outside the machine, or shows a draft as a fact.
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Body, HTTPException, Query, Request
from pydantic import BaseModel, Field

from backend.samarthya import ask as ask_engine
from backend.samarthya import calc, catalogue, parity, scam
from backend.samarthya.ports import AGGREGATE_MIN_K, SCOPES, SENSITIVE, DenyAll, NoEvidenceYet

router = APIRouter(prefix="/samarthya", tags=["samarthya"])
DOMAIN = "samarthya"

_CALCS = {"emi": calc.emi, "growth": calc.compound, "inflation": calc.real_value, "budget": calc.budget,
          "goal": calc.savings_goal, "ctc": calc.ctc, "offers": calc.offer_compare}

PRINCIPLES = [
    "Every factual career and education claim has a source and a date.",
    "Fit stays four separate answers (degree, interests, readiness, hiring pages), never one score.",
    "Requirement tiers: required, commonly preferred, recommended, stand-out.",
    "Nothing is published without a second person's review; an AI can never be that reviewer.",
    "Application links go to official hiring pages only.",
    "No public leaderboards and no manipulative streaks.",
    "Personal data is private by default; export and deletion are always available.",
    "Institution and pay aggregates need explicit consent and a group of at least 10.",
    "Internal badges are not accredited qualifications.",
    "No automated verdict that someone is or is not qualified; no invented salaries, guarantees or placement promises.",
    "Wellness tools never diagnose and never act as a therapist.",
    "Reduced-motion and accessible 2D paths for everything 3D.",
]


def _evidence(request: Request):
    return getattr(request.app.state, "samarthya_evidence", None) or NoEvidenceYet()


def _consent(request: Request):
    return getattr(request.app.state, "samarthya_consent", None) or DenyAll()


@router.get("")
def overview(request: Request) -> dict[str, Any]:
    published = len(_evidence(request).items(DOMAIN))
    return {
        "name": "Samarthya", "motto": "Every potential deserves an opportunity",
        "destinations": [{"key": k, "name": v} for k, v in parity.DESTINATIONS.items() if k != "core"],
        "principles": PRINCIPLES,
        "published_items": published,
        "storage": "shared AURA Evidence layer" if published else "waiting for AURA's shared Evidence & Source layer",
        "parity": parity.summary(),
        "catalogue": catalogue.summary(),
    }


@router.get("/capabilities")
def capabilities(destination: str | None = None, integration: str | None = None) -> dict[str, Any]:
    rows = [f.as_dict() for f in parity.FEATURES
            if (destination is None or f.destination == destination) and (integration is None or f.integration == integration)]
    return {"summary": parity.summary(), "features": rows,
            "legend": {"integration": "none / partial (part ported + tested; see each note) / integrated (none yet)",
                       "verified_windows": "false for all until the laptop checks run", "release_ready": "false for all"}}


@router.post("/calc/{name}")
def calculate(name: str, body: dict = Body(...)) -> dict[str, Any]:
    fn = _CALCS.get(name)
    if fn is None:
        raise HTTPException(404, "Unknown calculator")
    try:
        out = fn(**body)
    except (ValueError, TypeError) as e:
        raise HTTPException(422, str(e) if isinstance(e, ValueError) else "Some values are missing or not numbers") from e
    return {**out, "disclaimer": "Arithmetic with stated assumptions. Not tax, legal or financial advice."}


class ScamIn(BaseModel):
    text: str = Field(min_length=10, max_length=5000)


@router.post("/scam-check")
def scam_check(body: ScamIn) -> dict[str, Any]:
    return scam.check(body.text)  # nothing pasted is stored or logged


class AskIn(BaseModel):
    question: str = Field(min_length=3, max_length=300)


@router.post("/ask")
def ask(body: AskIn, request: Request) -> dict[str, Any]:
    ev = _evidence(request)
    out = ask_engine.answer(ev.items(DOMAIN), body.question)
    if not out["answered"] and out.get("reason") in ("no_match", "weak_match", "gap"):
        ev.record_unanswered(DOMAIN, ask_engine.normalize_unanswered(body.question), body.question[:300])
    out["label"] = "Samarthya sourced answer: published, reviewed content only"
    return out


@router.get("/catalogue")
def catalogue_summary() -> dict[str, Any]:
    return catalogue.summary()


@router.get("/catalogue/{kind}")
def catalogue_items(kind: str, q: str = Query("", max_length=100), limit: int = Query(50, ge=1, le=200),
                    offset: int = Query(0, ge=0)) -> dict[str, Any]:
    items = catalogue.by_kind(kind)
    if not items:
        raise HTTPException(404, "Unknown content type")
    if q.strip():
        words = q.lower().split()
        items = [i for i in items if all(w in (catalogue.item_view(i)["title"] + " " + i.slug).lower() for w in words)]
    page = items[offset: offset + limit]
    return {"kind": kind, "total": len(items), "notice": "Editorial view of unreviewed drafts. Not facts; do not rely on them.",
            "items": [catalogue.item_view(i) for i in page]}


@router.get("/privacy")
def privacy(request: Request) -> dict[str, Any]:
    gate = _consent(request)
    from backend.samarthya.shared import AGENTS
    return {"scopes": [{"scope": sc, "what": w, "sensitive": sc in SENSITIVE,
                        "shared_with_agents": [a for a in AGENTS if gate.allowed(sc, a)]} for sc, w in SCOPES.items()],
            "aggregate_min_k": AGGREGATE_MIN_K,
            "grant_or_revoke": "POST/DELETE /api/v1/consent/grants (you only; agents can never grant themselves)",
            "stored_personal_data": "on this machine only, in Samarthya records under these scopes; the journal is encrypted",
            "export": "GET /api/v1/samarthya/export", "delete": "POST /api/v1/samarthya/delete"}


def _consent_store(request: Request):
    return getattr(request.app.state.container, "consent", None)


@router.get("/export")
def export(request: Request) -> dict[str, Any]:
    c = _consent_store(request)
    if c is None or DOMAIN not in c.domains():
        return {"domain": DOMAIN, "data": {}, "note": "Shared consent layer not available."}
    return c.export_domain(DOMAIN)


class DeleteIn(BaseModel):
    confirm: str


@router.post("/delete")
def delete(body: DeleteIn, request: Request) -> dict[str, Any]:
    if body.confirm != "DELETE SAMARTHYA":
        raise HTTPException(422, "Type DELETE SAMARTHYA to confirm")
    c = _consent_store(request)
    if c is None or DOMAIN not in c.domains():
        return {"deleted": 0}
    n = c.delete_domain(DOMAIN)
    return {"deleted": n, "note": "All Samarthya content, sources and grants in this AURA profile were removed. "
                                  "Backups taken earlier still hold them until they rotate out (7 daily)."}


# ---- editorial workspace on the shared Evidence layer --------------------------------------------

def _shared(request: Request):
    from backend.samarthya.shared import SharedEvidence
    ev = _evidence(request)
    if not isinstance(ev, SharedEvidence):
        raise HTTPException(503, "The shared Evidence layer is not available")
    return ev


def _wf(fn, *a, **kw):
    from backend.evidence.store import ReviewError
    from backend.samarthya.workflow import WorkflowError
    try:
        return fn(*a, **kw)
    except WorkflowError as e:
        raise HTTPException(e.code, e.message) from e
    except ReviewError as e:
        raise HTTPException(403, str(e)) from e


class PersonIn(BaseModel):
    name: str = Field(min_length=2, max_length=80, description="Your name, or the named reviewer's")
    role: str = Field("editor", pattern="^(editor|reviewer)$")


class ImportIn(BaseModel):
    editor: PersonIn


@router.post("/content/import")
def import_drafts(body: ImportIn, request: Request) -> dict[str, Any]:
    """Copy Samarthya's draft catalogue into the shared Evidence layer, as drafts only. Safe to repeat."""
    ev = _shared(request)
    actor = f"person:{body.editor.name}"
    out = _wf(ev.import_drafts, actor)
    request.app.state.container.db.log_activity("samarthya.import", f"Imported {out['added']} Samarthya drafts",
                                                detail=out)
    return {**out, "status_of_imported": "draft", "note": "Nothing was published. Each item needs a source check, "
            "submission and approval by a different named reviewer."}


@router.get("/content")
def content(request: Request, status: str | None = Query(None, pattern="^(draft|in_review|published|unpublished)$"),
            kind: str | None = None, q: str = Query("", max_length=100), limit: int = Query(50, ge=1, le=200),
            offset: int = Query(0, ge=0)) -> dict[str, Any]:
    ev = _shared(request)
    rows = [r for r in ev.rows(status) if kind is None or r["kind"] == kind]
    if q.strip():
        words = q.lower().split()
        rows = [r for r in rows if all(w in r["title"].lower() for w in words)]
    return {"total": len(rows), "items": [ev.view(r) for r in rows[offset: offset + limit]]}


def _actor(p: PersonIn):
    from backend.evidence.store import _is_agent
    from backend.samarthya.workflow import Actor
    name = p.name.strip()
    # "Claude", "AURA", "agent:career"... are agents: they may draft, never submit or review.
    return Actor(id=f"person:{name}", name=f"person:{name}", role=p.role, is_ai=_is_agent(name))  # type: ignore[arg-type]


class SubmitIn(BaseModel):
    editor: PersonIn
    last_verified: str | None = Field(None, pattern=r"^\d{4}-\d{2}-\d{2}$")


class ReviewIn(BaseModel):
    reviewer: PersonIn
    reason: str = Field("", max_length=500)


@router.post("/content/{item_id}/submit")
def submit(item_id: str, body: SubmitIn, request: Request) -> dict[str, Any]:
    from datetime import date
    ev = _shared(request)
    lv = date.fromisoformat(body.last_verified) if body.last_verified else None
    return ev.view(_wf(ev.submit, item_id, _actor(body.editor), lv))


@router.post("/content/{item_id}/{action}")
def review(item_id: str, action: str, body: ReviewIn, request: Request) -> dict[str, Any]:
    ev = _shared(request)
    if body.reviewer.role != "reviewer":
        raise HTTPException(403, "Only a reviewer can do this")
    who = _actor(body.reviewer)
    if action == "approve":
        row = _wf(ev.approve, item_id, who)
    elif action == "reject":
        row = _wf(ev.reject, item_id, who, body.reason or "sent back")
    elif action == "unpublish":
        row = _wf(ev.unpublish, item_id, who, body.reason or "unpublished")
    elif action == "verify":
        row = _wf(ev.verify, item_id, who)
    else:
        raise HTTPException(404, "Unknown action")
    return ev.view(row)


@router.get("/content/{item_id}/audit")
def audit(item_id: str, request: Request) -> dict[str, Any]:
    ev = _shared(request)
    return {"audit": _wf(ev.audit, item_id)}


@router.get("/unanswered")
def unanswered(request: Request, status: str = Query("open", pattern="^(open|answered|dismissed)$")) -> dict[str, Any]:
    """Questions Ask could not answer from published content: text only, no identity. The content to-do list."""
    return {"questions": _shared(request).unanswered(status)}


@router.get("/stale")
def stale(request: Request) -> dict[str, Any]:
    return {"stale_days": 180, "items": _shared(request).stale()}


# ---- Explore: fit engine; My Journey: resume tools (stateless: nothing you send is stored) ----------

class FitIn(BaseModel):
    qualification: str | None = Field(None, pattern=r"^[a-z0-9-]{1,120}$")
    interests: list[str] = Field(default_factory=list, max_length=30)
    skills: list[str] = Field(default_factory=list, max_length=100)
    completed_requirement_ids: list[str | int] = Field(default_factory=list, max_length=500)
    sort: str = Field("eligibility", pattern="^(eligibility|compatibility|readiness|opportunity)$")


@router.post("/fit")
def fit(body: FitIn, request: Request) -> dict[str, Any]:
    from backend.samarthya.fit import compute_fit
    import re as _re
    if any(not _re.fullmatch(r"[a-z0-9-]{1,120}", x) for x in [*body.interests, *body.skills]):
        raise HTTPException(422, "Interests and skills must be slugs")
    results = compute_fit(_evidence(request).items(DOMAIN), body.qualification, body.interests, body.skills,
                          body.completed_requirement_ids, body.sort)
    return {"results": results, "note": "Four separate answers per role, never one score. Only reviewed, published roles appear."}


class EntryIn(BaseModel):
    id: int
    section: str
    title: str = Field(min_length=1, max_length=200)
    organisation: str | None = Field(None, max_length=200)
    start_date: str | None = Field(None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    end_date: str | None = Field(None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    current: bool = False
    detail: str | None = Field(None, max_length=2000)
    bullets: list[str] = Field(default_factory=list, max_length=20)
    evidence: list[dict] = Field(default_factory=list, max_length=10)
    tags: list[str] = Field(default_factory=list, max_length=20)
    position: int = 0


class ResumeIn(BaseModel):
    entries: list[EntryIn] = Field(default_factory=list, max_length=200)
    job_description: str | None = Field(None, max_length=20000)
    role_terms: list[str] = Field(default_factory=list, max_length=100)


def _entries(body: ResumeIn):
    from datetime import date as _d
    from backend.samarthya.journey import Entry
    try:
        return [Entry(**{**e.model_dump(), "start_date": _d.fromisoformat(e.start_date) if e.start_date else None,
                         "end_date": _d.fromisoformat(e.end_date) if e.end_date else None}) for e in body.entries]
    except ValueError as ex:
        raise HTTPException(422, str(ex)) from ex


@router.post("/resume/gaps")
def resume_gaps(body: ResumeIn) -> dict[str, Any]:
    from backend.samarthya.resume import gap_analysis
    return gap_analysis(_entries(body), body.job_description, body.role_terms or None)


@router.post("/resume/defence")
def resume_defence(body: ResumeIn, level: int = Query(5, ge=1, le=5),
                   mode: str = Query("practice", pattern="^(study|practice|simulation)$")) -> dict[str, Any]:
    """Same behaviour as Samarthya GET /v1/me/resumes/{id}/defence: hints only in study mode, 120 s in simulation."""
    from backend.samarthya.resume import LEVELS_TEXT, defence_questions
    qs = [q for q in defence_questions(_entries(body)) if q["level"] <= level]
    if mode != "study":
        for q in qs:
            q.pop("hint", None)
    return {"questions": qs, "level": level, "mode": mode, "levels": LEVELS_TEXT,
            "time_limit_seconds": 120 if mode == "simulation" else None,
            "note": "Every question comes from something you wrote. If you cannot answer it honestly, fix the resume, not the answer."}


class AnswerIn(BaseModel):
    question: str = Field("", max_length=1000)
    answer: str = Field(min_length=1, max_length=8000)


@router.post("/resume/defence/check")
def defence_check(body: AnswerIn) -> dict[str, Any]:
    from backend.samarthya.resume import answer_dimensions, answer_feedback
    return {**answer_dimensions(body.answer, body.question), "feedback": answer_feedback(body.answer)}


# ---- personal records (My Journey, Grow, Live, Practise history) --------------------------------------------
# You always see your own records here. Agents read them only through /me/agent-read with a grant you made.

def _records(request: Request):
    r = getattr(request.app.state, "samarthya_records", None)
    if r is None:
        raise HTTPException(503, "Personal records are not available in this build")
    return r


def _rec(fn, *a, **kw):
    from backend.samarthya.records import JournalLocked, RecordConsentError, RecordError
    try:
        return fn(*a, **kw)
    except RecordError as e:
        raise HTTPException(422, str(e)) from e
    except RecordConsentError as e:
        raise HTTPException(403, str(e)) from e
    except JournalLocked as e:
        raise HTTPException(409, str(e)) from e
    except KeyError as e:
        raise HTTPException(404, "Not found") from e


class RecordIn(BaseModel):
    data: dict[str, Any] = Field(default_factory=dict)


class JournalIn(BaseModel):
    text: str = Field("", max_length=10000)
    mood: str | None = None
    on: str | None = None


@router.get("/me")
def me_summary(request: Request) -> dict[str, Any]:
    from backend.samarthya.records import KINDS
    out = _records(request).summary()
    out["kinds"] = {k: {"scope": s, "label": label} for k, (s, label) in KINDS.items()}
    from backend.samarthya.vocab import MASTER_SECTIONS
    out["sections"] = list(MASTER_SECTIONS)
    out["notice"] = ("Private to this AURA profile. No account, no leaderboard, no streaks. "
                     "Agents see a part only after you grant it in Settings > Privacy.")
    return out


@router.get("/me/journal")
def journal_list(request: Request) -> dict[str, Any]:
    r = _records(request)
    from backend.samarthya.records import SUPPORT_NOTE
    return {"entries": _rec(r.journal_list), "status": r.journal.status(), "support": SUPPORT_NOTE}


@router.post("/me/journal")
def journal_add(body: JournalIn, request: Request) -> dict[str, Any]:
    return _rec(_records(request).journal_add, body.text, body.mood, body.on)


@router.delete("/me/journal/{jid}")
def journal_remove(jid: str, request: Request) -> dict[str, Any]:
    _rec(_records(request).journal_remove, jid)
    return {"ok": True}


@router.get("/me/agent-read/{agent}/{scope}")
def agent_read(agent: str, scope: str, request: Request) -> dict[str, Any]:
    """What an agent would get for a scope: refused (403) without your grant. Every attempt is logged."""
    return {"agent": agent, "scope": scope, "records": _rec(_records(request).for_agent, agent, scope)}


@router.get("/me/access-log")
def access_log(request: Request) -> dict[str, Any]:
    return {"log": _records(request).access_log()}


@router.get("/me/applications/{rid}/reminder.ics")
def application_ics(rid: str, request: Request, remind_days: int = Query(3, ge=0, le=30)):
    from fastapi.responses import Response
    ics = _rec(_records(request).application_ics, rid, remind_days)
    return Response(ics, media_type="text/calendar",
                    headers={"Content-Disposition": f'attachment; filename="deadline-{rid}.ics"'})


@router.post("/me/resume/gaps")
def my_resume_gaps(request: Request, body: dict = Body(...)) -> dict[str, Any]:
    """Gap analysis over your saved master entries (nothing leaves the machine)."""
    from backend.samarthya.resume import gap_analysis
    jd = str(body.get("job_description") or "")
    if len(jd.strip()) < 20:
        raise HTTPException(422, "Paste the job description (at least 20 characters)")
    return gap_analysis(_records(request).entries(), jd, body.get("role_terms") or None)


@router.post("/me/fit")
def my_fit(request: Request, sort: str = Query("eligibility")) -> dict[str, Any]:
    """Fit over published roles using your saved profile; still four separate answers, never one score."""
    from backend.samarthya.fit import compute_fit
    profile = (_records(request).list("profile") or [{"data": {}}])[0]["data"]
    if not profile.get("qualification_slug"):
        raise HTTPException(422, "Add your qualification to your profile first")
    try:
        results = compute_fit(_evidence(request).items(DOMAIN), profile["qualification_slug"],
                              profile.get("interests") or [], profile.get("skills") or [],
                              profile.get("completed") or [], sort)
    except ValueError as e:
        raise HTTPException(422, str(e)) from e
    return {"results": results, "note": "Four separate answers per role, never one score. Only reviewed, published roles appear."}


@router.get("/me/{kind}")
def records_list(kind: str, request: Request) -> dict[str, Any]:
    return {"kind": kind, "records": _rec(_records(request).list, kind)}


@router.post("/me/{kind}")
def records_create(kind: str, body: RecordIn, request: Request) -> dict[str, Any]:
    return _rec(_records(request).create, kind, body.data)


@router.patch("/me/{kind}/{rid}")
def records_update(kind: str, rid: str, body: RecordIn, request: Request) -> dict[str, Any]:
    r = _records(request)
    cur = _rec(r.get, rid)
    if cur["kind"] != kind:
        raise HTTPException(404, "Not found")
    return _rec(r.update, rid, body.data)


@router.delete("/me/{kind}/{rid}")
def records_delete(kind: str, rid: str, request: Request) -> dict[str, Any]:
    r = _records(request)
    cur = _rec(r.get, rid)
    if cur["kind"] != kind:
        raise HTTPException(404, "Not found")
    r.remove(rid)
    return {"ok": True}
