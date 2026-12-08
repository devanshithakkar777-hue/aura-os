"""Computer Use (Phase 1): app registry, project aliases, open-and-verify.
GET  /desktop/apps                 discovered + your apps
POST /desktop/apps/refresh         re-scan Start Menu, App Paths and PATH
POST /desktop/apps                 add or correct an app {name, target, mechanism?}
GET  /desktop/projects             your project aliases
POST /desktop/projects             {alias, path, repo_url?}
DELETE /desktop/projects/{alias}
POST /desktop/open                 {target, app?} -> verified | attempted_not_verified | failed
Opening goes through the approval broker (desktop.launch, low risk) and the activity log."""
from __future__ import annotations

from dataclasses import asdict

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from backend.desktop.registry import Ambiguous, NotFound

router = APIRouter(prefix="/desktop", tags=["desktop"])


class AppIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    target: str = Field(min_length=1, max_length=500)
    mechanism: str | None = None


class ProjectIn(BaseModel):
    alias: str = Field(min_length=1, max_length=60)
    path: str = Field(min_length=1, max_length=500)
    repo_url: str = Field("", max_length=300)


class OpenIn(BaseModel):
    target: str = Field(min_length=1, max_length=120)
    app: str | None = Field(None, max_length=80)


def _ct(request: Request):
    ct = request.app.state.container
    if ct.desktop is None:
        raise HTTPException(409, "desktop control is not available")
    return ct


@router.get("/apps")
def apps(request: Request):
    return [asdict(a) for a in _ct(request).desktop.ensure_apps()]


@router.post("/apps/refresh")
def refresh(request: Request):
    return [asdict(a) for a in _ct(request).desktop.refresh()]


@router.post("/apps")
def add_app(body: AppIn, request: Request):
    try:
        return asdict(_ct(request).desktop.add_app(body.name, body.target, body.mechanism))
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.get("/projects")
def projects(request: Request):
    return [asdict(p) for p in _ct(request).desktop.projects()]


@router.post("/projects")
def add_project(body: ProjectIn, request: Request):
    try:
        return asdict(_ct(request).desktop.add_project(body.alias, body.path, body.repo_url))
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.delete("/projects/{alias}")
def remove_project(alias: str, request: Request):
    if not _ct(request).desktop.remove_project(alias):
        raise HTTPException(404, "no such project")
    return {"ok": True}


@router.post("/open")
def open_target(body: OpenIn, request: Request):
    ct = _ct(request)
    sup = ct.supervisor
    if sup.halted:
        raise HTTPException(409, "emergency stop is active")
    ev = ct.broker.evaluate(ct.registry.get("productivity"), "desktop.launch")
    if ev.decision != "auto":
        raise HTTPException(403, ev.reason)
    try:
        try:
            ct.desktop.find_project(body.target)
            res = sup.desktop.open_project(body.target, body.app)
        except NotFound:
            if body.app:
                raise
            res = sup.desktop.open_app(body.target)
    except Ambiguous as exc:
        raise HTTPException(409, {"message": str(exc), "options": exc.options}) from exc
    except NotFound as exc:
        raise HTTPException(404, str(exc)) from exc
    from backend.desktop.launcher import describe
    ct.db.log_activity("desktop.launch", describe(res), agent_id="productivity", detail=res.as_dict())
    return res.as_dict()
