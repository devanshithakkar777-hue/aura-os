"""Integration Marketplace discovery catalogue (public-apis). Every entry starts unverified.

GET  /catalogue?q=&category=&verified_only=     GET /catalogue/summary     GET /catalogue/categories
GET  /catalogue/{id}                             POST /catalogue/import (downloads the public-apis list)
POST /catalogue/check {ids?, category?, limit?}  POST /catalogue/{id}/check
POST /catalogue/{id}/review {reviewer, status, note, terms_url}"""
from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

router = APIRouter(tags=["catalogue"])


def _cat(request: Request):
    return request.app.state.container.catalogue


class CheckIn(BaseModel):
    ids: list[str] = Field(default_factory=list, max_length=200)
    category: str = ""
    limit: int = Field(50, ge=1, le=200)


class ReviewIn(BaseModel):
    reviewer: str
    status: str
    note: str = ""
    terms_url: str | None = None


@router.get("/catalogue")
def search(request: Request, q: str = "", category: str = "", verified_only: bool = False,
           include_sponsored: bool = False, limit: int = 200):
    return _cat(request).search(q, category, None, verified_only, include_sponsored, limit)


@router.get("/catalogue/summary")
def summary(request: Request):
    return _cat(request).summary()


@router.get("/catalogue/categories")
def categories(request: Request):
    return _cat(request).categories()


@router.post("/catalogue/import")
def import_public_apis(request: Request):
    try:
        return _cat(request).import_public_apis()
    except RuntimeError as exc:
        raise HTTPException(502, str(exc)) from exc


@router.post("/catalogue/check")
def check_many(body: CheckIn, request: Request):
    return _cat(request).check_many(body.ids or None, body.category, body.limit)


@router.get("/catalogue/{eid}")
def get_entry(eid: str, request: Request):
    e = _cat(request).get(eid)
    if not e:
        raise HTTPException(404, "entry not found")
    return e


@router.post("/catalogue/{eid}/check")
def check_one(eid: str, request: Request):
    try:
        return _cat(request).check(eid)
    except KeyError as exc:
        raise HTTPException(404, "entry not found") from exc


@router.post("/catalogue/{eid}/review")
def review(eid: str, body: ReviewIn, request: Request):
    try:
        return _cat(request).review_terms(eid, body.reviewer, body.status, body.note, body.terms_url)
    except KeyError as exc:
        raise HTTPException(404, "entry not found") from exc
    except PermissionError as exc:
        raise HTTPException(403, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


# ---- Integration Gateway registry (on/off, health, revoke) ---------------------------------
from pydantic import BaseModel as _BM  # noqa: E402


class _Toggle(_BM):
    enabled: bool


@router.get("/integrations")
def integrations(request: Request):
    return request.app.state.container.integrations.list()


@router.patch("/integrations/{iid}")
def toggle_integration(iid: str, body: _Toggle, request: Request):
    try:
        return request.app.state.container.integrations.set_enabled(iid, body.enabled)
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from exc


@router.post("/integrations/{iid}/revoke")
def revoke_integration(iid: str, request: Request):
    """Turn off and remove the stored key. You can connect again later."""
    try:
        return request.app.state.container.integrations.revoke(iid)
    except (ValueError, KeyError) as exc:
        raise HTTPException(404, str(exc)) from exc
