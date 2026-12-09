"""Shared foundations (Phase 2): Evidence & Source layer, consent, eval dashboard.
GET  /evidence/sources?scope=          GET /evidence/claims/{id}       GET /evidence/items?scope=&status=
GET  /evidence/items/{id}              GET /evidence/items/{id}/audit
POST /evidence/items/{id}/publish {reviewer}   /reject {reviewer, reason}   /unpublish {reviewer, reason}
GET  /consent/grants                   POST /consent/grants {agent_id, scope}   DELETE /consent/grants {agent_id, scope}
PUT  /consent/aggregate {on}           GET /consent/domains            GET /consent/domains/{d}/export
POST /consent/domains/{d}/delete {confirm: "DELETE"}
GET  /evals/dashboard                  POST /evals/results {suite, metric, value, n?, label?, higher_is_better?}"""
from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from backend.evidence import ReviewError

router = APIRouter(tags=["foundations"])


def _ct(request: Request):
    return request.app.state.container


class ReviewIn(BaseModel):
    reviewer: str = Field(min_length=2, max_length=80)
    reason: str = Field("", max_length=500)


class GrantIn(BaseModel):
    agent_id: str = Field(min_length=2, max_length=60)
    scope: str = Field(min_length=3, max_length=80)
    note: str = Field("", max_length=300)


class OptIn(BaseModel):
    on: bool


class ConfirmIn(BaseModel):
    confirm: str


class EvalIn(BaseModel):
    suite: str = Field(min_length=2, max_length=40)
    metric: str = Field(min_length=2, max_length=60)
    value: float
    n: int = 0
    label: str = ""
    higher_is_better: bool = True


# ---- evidence --------------------------------------------------------------------------------------
@router.get("/evidence/sources")
def sources(request: Request, scope: str = "research"):
    return _ct(request).evidence.sources(scope)


@router.get("/evidence/claims/{cid}")
def claim(cid: str, request: Request):
    c = _ct(request).evidence.claim(cid)
    if c is None:
        raise HTTPException(404, "claim not found")
    return {**c, "independent_sources": _ct(request).evidence.independent_sources(cid)}


class QuestionIn(BaseModel):
    scope: str = "research"
    question: str = Field(min_length=1, max_length=2000)


class ResolveIn(BaseModel):
    reviewer: str
    item_id: str | None = None
    dismiss: bool = False


@router.get("/evidence/questions")
def unanswered_questions(request: Request, scope: str = "research", status: str = "open"):
    return _ct(request).evidence.unanswered(scope, status)


@router.post("/evidence/questions")
def record_question(body: QuestionIn, request: Request):
    try:
        return _ct(request).evidence.record_unanswered(body.scope, body.question)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.post("/evidence/questions/{qid}/resolve")
def resolve_question(qid: str, body: ResolveIn, request: Request):
    try:
        return _ct(request).evidence.resolve_question(qid, body.reviewer, body.item_id, body.dismiss)
    except KeyError as exc:
        raise HTTPException(404, "question not found") from exc
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.get("/evidence/items")
def items(request: Request, scope: str = "research", status: str | None = None):
    return _ct(request).evidence.items(scope, status)


@router.get("/evidence/items/{iid}")
def item(iid: str, request: Request):
    it = _ct(request).evidence.item(iid)
    if it is None:
        raise HTTPException(404, "item not found")
    return it


@router.get("/evidence/items/{iid}/audit")
def item_audit(iid: str, request: Request):
    return _ct(request).evidence.audit_log(iid)


def _review(request: Request, fn, *args):
    try:
        return fn(*args)
    except ReviewError as exc:
        raise HTTPException(409, str(exc)) from exc


@router.post("/evidence/items/{iid}/publish")
def publish(iid: str, body: ReviewIn, request: Request):
    return _review(request, _ct(request).evidence.publish, iid, body.reviewer)


@router.post("/evidence/items/{iid}/reject")
def reject(iid: str, body: ReviewIn, request: Request):
    return _review(request, _ct(request).evidence.reject, iid, body.reviewer, body.reason)


@router.post("/evidence/items/{iid}/unpublish")
def unpublish(iid: str, body: ReviewIn, request: Request):
    return _review(request, _ct(request).evidence.unpublish, iid, body.reviewer, body.reason)


# ---- consent -----------------------------------------------------------------------------------------
@router.get("/consent/grants")
def grants(request: Request, include_revoked: bool = False):
    return _ct(request).consent.grants(include_revoked)


@router.post("/consent/grants")
def grant(body: GrantIn, request: Request):
    try:
        return _ct(request).consent.grant(body.agent_id, body.scope, "user", body.note)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@router.delete("/consent/grants")
def revoke(body: GrantIn, request: Request):
    return {"revoked": _ct(request).consent.revoke(body.agent_id, body.scope)}


@router.put("/consent/aggregate")
def aggregate(body: OptIn, request: Request):
    _ct(request).consent.set_aggregate_opt_in(body.on)
    return {"on": body.on}


@router.get("/consent/domains")
def domains(request: Request):
    return _ct(request).consent.domains()


@router.get("/consent/domains/{domain}/export")
def export_domain(domain: str, request: Request):
    try:
        return _ct(request).consent.export_domain(domain)
    except KeyError as exc:
        raise HTTPException(404, "unknown domain") from exc


@router.post("/consent/domains/{domain}/delete")
def delete_domain(domain: str, body: ConfirmIn, request: Request):
    if body.confirm != "DELETE":
        raise HTTPException(400, 'type DELETE to confirm; this permanently removes the data')
    try:
        return {"deleted": _ct(request).consent.delete_domain(domain)}
    except KeyError as exc:
        raise HTTPException(404, "unknown domain") from exc


# ---- evals ---------------------------------------------------------------------------------------------
@router.get("/evals/dashboard")
def dashboard(request: Request):
    return _ct(request).evals.dashboard()


@router.post("/evals/results")
def record(body: EvalIn, request: Request):
    return _ct(request).evals.record(body.suite, body.metric, body.value, body.n, body.label, body.higher_is_better)
