"""Missions: create, inspect, cancel, retry; read workspace files and receipts."""
from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
import json

from fastapi.responses import FileResponse, PlainTextResponse
from pydantic import BaseModel, Field

from backend.missions.engine import MissionError
from backend.missions.models import EventOut, MissionIn, MissionOut

router = APIRouter(prefix="/missions")


def _engine(request: Request):
    return request.app.state.container.missions


def _run(fn):
    try:
        return fn()
    except MissionError as exc:
        raise HTTPException(404 if "not found" in str(exc) else 409, str(exc)) from exc


@router.get("", response_model=list[MissionOut])
def list_missions(request: Request, status: str | None = None, limit: int = 50, workspace_id: str | None = None):
    rows = _engine(request).list(status, limit if not workspace_id else 500)
    return [m for m in rows if m.get("workspace_id") == workspace_id][:limit] if workspace_id else rows


@router.post("", response_model=MissionOut, status_code=201)
def create_mission(body: MissionIn, request: Request):
    ws = request.app.state.container.workspaces.active_id()
    return _run(lambda: _engine(request).create(body, workspace_id=ws))


@router.get("/contract-templates")
def contract_templates():
    """What each kind of mission is checked against before it can be 'completed'."""
    from backend.missions.planner import contract_templates as t
    return t()


@router.get("/{mission_id}", response_model=MissionOut)
def get_mission(mission_id: str, request: Request):
    m = _engine(request).get(mission_id)
    if not m:
        raise HTTPException(404, "mission not found")
    return m


@router.get("/{mission_id}/events", response_model=list[EventOut])
def mission_events(mission_id: str, request: Request):
    return _engine(request).events(mission_id)


@router.post("/{mission_id}/cancel", response_model=MissionOut)
def cancel_mission(mission_id: str, request: Request):
    return _run(lambda: _engine(request).cancel(mission_id))


class SteerIn(BaseModel):
    instruction: str = Field(min_length=1, max_length=1000)
    attachment_ids: list[str] = Field(default_factory=list, max_length=5)


@router.post("/{mission_id}/steer", response_model=MissionOut)
def steer_mission(mission_id: str, body: SteerIn, request: Request):
    """Live steering: add an instruction (and files) while a mission runs, or revise a finished one."""
    return _run(lambda: _engine(request).steer(mission_id, body.instruction, body.attachment_ids))


@router.post("/{mission_id}/retry", response_model=MissionOut)
def retry_mission(mission_id: str, request: Request):
    return _run(lambda: _engine(request).retry(mission_id))


@router.get("/{mission_id}/files/{name}", response_class=PlainTextResponse)
def mission_file(mission_id: str, name: str, request: Request):
    m = _engine(request).get(mission_id)
    if not m:
        raise HTTPException(404, "mission not found")
    root = Path(m["workspace_dir"]).resolve()
    path = (root / name).resolve()
    if path.parent != root or not path.is_file() or path.suffix != ".md":
        raise HTTPException(404, "file not found")
    return path.read_text(encoding="utf-8")


@router.get("/{mission_id}/site")
def mission_site(mission_id: str, request: Request):
    """The website a build mission made, for the in-app preview (shown in a sandboxed frame with
    scripts off), plus the latest check results and screenshot names."""
    m = _engine(request).get(mission_id)
    if not m:
        raise HTTPException(404, "mission not found")
    root = Path(m["workspace_dir"])
    index = root / "site" / "index.html"
    if not index.is_file():
        return {"exists": False}
    ev = root / "evidence"
    checks = json.loads((ev / "site-check.json").read_text(encoding="utf-8")) if (ev / "site-check.json").is_file() else []
    return {"exists": True, "html": index.read_text(encoding="utf-8")[:600_000], "path": str(index),
            "checks": checks, "screenshots": sorted(p.name for p in ev.glob("*.png")) if ev.is_dir() else [],
            "package": "site.zip" if (root / "site.zip").is_file() else None}


@router.get("/{mission_id}/evidence/{name}")
def mission_evidence(mission_id: str, name: str, request: Request):
    m = _engine(request).get(mission_id)
    if not m:
        raise HTTPException(404, "mission not found")
    root = (Path(m["workspace_dir"]) / "evidence").resolve()
    path = (root / name).resolve()
    if path.parent != root or not path.is_file() or path.suffix != ".png":
        raise HTTPException(404, "file not found")
    return FileResponse(path, media_type="image/png")
