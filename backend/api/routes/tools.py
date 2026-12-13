"""Tools: catalogue, requests (broker-checked), run history, and the folders you allow."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

router = APIRouter()


class ToolRequest(BaseModel):
    agent_id: str = "personal"
    arguments: dict[str, Any] = Field(default_factory=dict)
    summary: str = ""
    conversation_id: str | None = None


class Folders(BaseModel):
    folders: list[str]


@router.post("/tools/{tool}/request")
def request_tool(tool: str, body: ToolRequest, request: Request):
    """Ask for a tool on behalf of an agent. Automatic tools run now; others become an approval."""
    ct = request.app.state.container
    if body.agent_id not in {a.id for a in ct.registry.all()}:
        raise HTTPException(404, "unknown agent")
    return ct.tools.request(body.agent_id, tool, body.arguments, body.summary, body.conversation_id)


@router.get("/tools/runs")
def tool_runs(request: Request, limit: int = 100):
    return request.app.state.container.db._all("SELECT * FROM tool_runs ORDER BY created_at DESC, rowid DESC LIMIT ?",
                                               (min(limit, 500),))


@router.get("/system/folders")
def get_folders(request: Request):
    ct = request.app.state.container
    return {"folders": ct.tools.folders(), "documents_dir": str(ct.settings.documents_dir)}


@router.put("/system/folders")
def put_folders(body: Folders, request: Request):
    """Only you can change this (from Settings). Agents have no tool that edits it."""
    ct = request.app.state.container
    try:
        return {"folders": ct.tools.set_folders(body.folders), "documents_dir": str(ct.settings.documents_dir)}
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.get("/processes")
def processes():
    """Processes AURA started (dev servers, builds, tests), with their local URL and log."""
    from backend.tools import processes as p
    return p.MANAGER.list() if p.MANAGER else []


@router.post("/processes/{pid}/stop")
def stop_process(pid: str):
    from backend.tools import processes as p
    from backend.tools.runtime import ToolError
    if not p.MANAGER:
        raise HTTPException(404, "no processes")
    try:
        return p.MANAGER.stop(pid)
    except ToolError as exc:
        raise HTTPException(404, str(exc)) from exc
