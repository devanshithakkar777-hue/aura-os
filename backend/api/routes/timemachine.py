"""Time Machine: see and undo file changes AURA made.

GET  /timemachine/changes?mission_id=        GET  /missions/{id}/undo/preview
POST /timemachine/changes/{id}/undo          POST /missions/{id}/undo
Undo is a person action from the app; agents and missions never call it."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request

router = APIRouter(tags=["timemachine"])


def _tm(request: Request):
    return request.app.state.container.timemachine


@router.get("/timemachine/changes")
def changes(request: Request, mission_id: str | None = None):
    return _tm(request).changes(mission_id)


@router.post("/timemachine/changes/{cid}/undo")
def undo_change(cid: str, request: Request):
    r = _tm(request).undo_change(cid)
    if r.get("error") == "no such change":
        raise HTTPException(404, "no such change")
    return r


@router.get("/missions/{mid}/undo/preview")
def preview(mid: str, request: Request):
    if not request.app.state.container.missions.get(mid):
        raise HTTPException(404, "mission not found")
    return _tm(request).preview(mid)


@router.post("/missions/{mid}/undo")
def undo_mission(mid: str, request: Request):
    m = request.app.state.container.missions.get(mid)
    if not m:
        raise HTTPException(404, "mission not found")
    if m["status"] in ("running", "planning", "awaiting_approval"):
        raise HTTPException(409, "stop the mission before undoing it")
    return _tm(request).undo_mission(mid)
