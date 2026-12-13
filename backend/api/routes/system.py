"""System controls: status and the emergency stop."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from backend import __version__

router = APIRouter(prefix="/system")


@router.get("")
def system(request: Request):
    ct = request.app.state.container
    return {"version": __version__, "halted": ct.supervisor.halted, "data_dir": str(ct.settings.data_dir)}


@router.get("/offline")
def offline(request: Request):
    """Which features work right now without internet (status bar badge)."""
    return request.app.state.container.offline.report()


@router.post("/emergency-stop")
def emergency_stop(request: Request):
    """Pause all actions: cancel every pending approval and refuse new tasks/approvals until resumed."""
    ct = request.app.state.container
    ct.supervisor.halted = True
    paused = ct.missions.emergency_pause()
    cancelled = 0
    for a in ct.broker.list("pending"):
        ct.broker.cancel(a["id"], via="emergency stop")
        cancelled += 1
    ct.db.log_activity("system.emergency_stop", f"Emergency stop: {cancelled} pending approvals cancelled",
                       agent_id="security")
    return {"halted": True, "cancelled": cancelled, "missions_paused": paused}


@router.post("/resume")
def resume(request: Request):
    ct = request.app.state.container
    ct.supervisor.halted = False
    resumed = ct.missions.resume_paused()
    ct.db.log_activity("system.resume", "Actions resumed", agent_id="security")
    return {"halted": False, "missions_resumed": len(resumed)}


@router.get("/profile")
def profile(request: Request):
    ct = request.app.state.container
    return {"profile_id": ct.settings.profile_id, "profile_dir": str(ct.settings.profile_dir),
            "entitlements": ct.entitlements.describe(), "secrets": ct.secrets.status()}


class SecretIn(BaseModel):
    name: str
    value: str = ""


@router.post("/secrets")
def set_secret(body: SecretIn, request: Request):
    """Store an API key in Windows Credential Manager. Values are never returned by the API."""
    ct = request.app.state.container
    try:
        ct.secrets.set(body.name, body.value.strip())
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    ct.db.log_activity("secret.updated", f"{'Saved' if body.value else 'Removed'} {body.name}", agent_id="security")
    return ct.secrets.status()


@router.get("/metrics")
def metrics(request: Request):
    from backend import system_metrics
    return system_metrics.snapshot(request.app.state.container.settings.data_dir)
