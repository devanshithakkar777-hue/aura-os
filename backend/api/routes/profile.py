"""Personal Intelligence Profile, onboarding and hardware-aware model recommendation."""
from __future__ import annotations

from fastapi import APIRouter, Request

from backend import profile as profile_store
from backend import system_metrics
from backend.profile import PersonalProfile

router = APIRouter(prefix="/profile")


@router.get("", response_model=PersonalProfile)
def get_profile(request: Request):
    return profile_store.load(request.app.state.container.db)


@router.put("", response_model=PersonalProfile)
def put_profile(body: PersonalProfile, request: Request):
    ct = request.app.state.container
    saved = profile_store.save(ct.db, body)
    ct.db.log_activity("profile.updated", "You updated your personal profile", agent_id="personal")
    return saved


@router.post("/reset", response_model=PersonalProfile)
def reset_profile(request: Request):
    ct = request.app.state.container
    ct.db.log_activity("profile.reset", "You reset your personal profile", agent_id="personal")
    return profile_store.reset(ct.db)


@router.get("/recommendation")
def recommendation(request: Request):
    """Measured hardware + the local model AURA suggests. Nothing is downloaded automatically."""
    ct = request.app.state.container
    snap = system_metrics.snapshot(ct.settings.data_dir)
    rec = system_metrics.recommend_model(snap["hardware"]["ram_total_gb"], snap["gpus"], snap["disk_free_gb"])
    installed = ct.router.status().get("ollama", {}).get("models", [])
    return {"hardware": snap["hardware"], "gpus": snap["gpus"], "disk_free_gb": snap["disk_free_gb"],
            "recommended": rec, "installed_models": installed,
            "command": f"ollama pull {rec['model']}"}
