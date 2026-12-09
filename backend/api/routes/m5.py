"""Milestone 5 routes: World Model, Skill Forge, Agent Studio, Workspaces, Dream Engine,
Personal Evolution and Simulation Lab."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from backend.dream.engine import SuggestionOut, evolution
from backend.dream.watch import WatchConfig
from backend.missions.engine import MissionError
from backend.missions.models import MissionIn, MissionKind, MissionOut
from backend.simulation.lab import SimulationIn
from backend.skills.forge import SkillEdit, SkillIn, SkillOut, SkillRun
from backend.skills.recorder import RecordingIn, SaveIn, TestIn
from backend.studio.agents import CustomAgentIn, grantable_tools
from backend.workspaces.service import WorkspaceIn, WorkspaceOut
from backend.world.model import EntityIn, EntityOut, RelationIn, RelationOut, WorldGraphOut

router = APIRouter()


def c(request: Request):
    return request.app.state.container


def _guard(fn):
    try:
        return fn()
    except MissionError as exc:
        raise HTTPException(409, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(404 if "not found" in str(exc) else 400, str(exc)) from exc


# ---- World Model -----------------------------------------------------------------------------
class EntityPatch(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=120)
    notes: str | None = Field(None, max_length=2000)
    confirmed: bool | None = None


@router.get("/world", response_model=WorldGraphOut)
def world_graph(request: Request):
    return c(request).world.graph()


@router.post("/world/entities", response_model=EntityOut, status_code=201)
def world_add(body: EntityIn, request: Request):
    return c(request).world.upsert(body)


@router.patch("/world/entities/{entity_id}", response_model=EntityOut)
def world_patch(entity_id: str, body: EntityPatch, request: Request):
    w = c(request).world
    if not w.get(entity_id):
        raise HTTPException(404, "entity not found")
    if body.confirmed:
        w.confirm(entity_id)
    return w.update(entity_id, body.model_dump(exclude_none=True, exclude={"confirmed"}))


@router.delete("/world/entities/{entity_id}")
def world_delete(entity_id: str, request: Request):
    c(request).world.delete(entity_id)
    return {"deleted": entity_id}


@router.post("/world/relations", response_model=RelationOut, status_code=201)
def world_relate(body: RelationIn, request: Request):
    return _guard(lambda: c(request).world.relate(body))


@router.delete("/world/relations/{relation_id}")
def world_unrelate(relation_id: str, request: Request):
    c(request).world.unrelate(relation_id)
    return {"deleted": relation_id}


@router.post("/world/sync")
def world_sync(request: Request):
    """Bring profile projects/goals in, then (if a model is connected) review recent messages."""
    ct = c(request)
    synced = ct.world.sync_profile()
    extracted = ct.world.extract(ct.router)
    return {"synced_from_profile": synced, **{f"extracted_{k}": v for k, v in extracted.items()}}


# ---- Skill Forge -----------------------------------------------------------------------------
@router.get("/skills", response_model=list[SkillOut])
def skills(request: Request):
    return c(request).skills.list()


@router.get("/skills/builtin")
def builtin_skills():
    """Skills built into AURA that you call from chat, e.g. "/prompt-master <your idea>"."""
    from backend.skills.builtin import list_public
    return list_public()


@router.post("/skills", response_model=SkillOut, status_code=201)
def skill_create(body: SkillIn, request: Request):
    return _guard(lambda: c(request).skills.create(body))


@router.post("/skills/{skill_id}/run", response_model=MissionOut, status_code=201)
def skill_run(skill_id: str, body: SkillRun, request: Request):
    ct = c(request)
    return _guard(lambda: ct.skills.run(skill_id, body, ct.workspaces.active_id()))


@router.put("/skills/{skill_id}", response_model=SkillOut, status_code=201)
def skill_revise(skill_id: str, body: SkillEdit, request: Request):
    """Saves a new version; the old version stays."""
    return _guard(lambda: c(request).skills.revise(skill_id, body))


# ---- learn a skill by demonstration -----------------------------------------------------------
@router.get("/skill-recordings/active")
def recording_active(request: Request):
    return {"recording": c(request).recorder.active()}


@router.post("/skill-recordings", status_code=201)
def recording_start(body: RecordingIn, request: Request):
    return _guard(lambda: c(request).recorder.start(body))


@router.post("/skill-recordings/{rid}/stop")
def recording_stop(rid: str, request: Request):
    return _guard(lambda: c(request).recorder.stop(rid))


@router.get("/skill-recordings/{rid}")
def recording_draft(rid: str, request: Request):
    return _guard(lambda: c(request).recorder.draft(rid))


@router.post("/skill-recordings/{rid}/test")
def recording_test(rid: str, body: TestIn, request: Request):
    return _guard(lambda: c(request).recorder.test(rid, body.answers))


@router.post("/skill-recordings/{rid}/save", response_model=SkillOut, status_code=201)
def recording_save(rid: str, body: SaveIn, request: Request):
    return _guard(lambda: c(request).recorder.save(rid, body))


@router.post("/skill-recordings/{rid}/discard")
def recording_discard(rid: str, request: Request):
    return _guard(lambda: c(request).recorder.discard(rid))


@router.delete("/skills/{skill_id}")
def skill_delete(skill_id: str, request: Request):
    c(request).skills.delete(skill_id)
    return {"deleted": skill_id}


# ---- Agent Studio ----------------------------------------------------------------------------
@router.get("/studio/tools")
def studio_tools():
    return {"grantable": grantable_tools(),
            "note": "Terminal, payments, email, forms, GitHub and account access can never be given to a custom agent."}


@router.get("/studio/agents")
def studio_agents(request: Request):
    reg = c(request).registry
    return [{**a.summary(), "allowed_tools": a.allowed_tools, "system_prompt": a.system_prompt}
            for a in reg.all() if reg.is_custom(a.id)]


@router.post("/studio/agents", status_code=201)
def studio_create(body: CustomAgentIn, request: Request):
    return _guard(lambda: c(request).studio.create(body).summary())


@router.put("/studio/agents/{agent_id}")
def studio_update(agent_id: str, body: CustomAgentIn, request: Request):
    return _guard(lambda: c(request).studio.update(agent_id, body).summary())


@router.delete("/studio/agents/{agent_id}")
def studio_delete(agent_id: str, request: Request):
    _guard(lambda: c(request).studio.delete(agent_id))
    return {"deleted": agent_id}


# ---- Workspaces ------------------------------------------------------------------------------
class ActiveIn(BaseModel):
    workspace_id: str | None = None


@router.get("/workspaces/active")
def workspace_active(request: Request):
    return {"workspace": c(request).workspaces.active()}


@router.put("/workspaces/active")
def workspace_set_active(body: ActiveIn, request: Request):
    ws = _guard(lambda: c(request).workspaces.set_active(body.workspace_id))
    c(request).db.log_activity("workspace.switched", f"Workspace: {ws['name'] if ws else 'none'}")
    return {"workspace": ws}


@router.get("/workspaces", response_model=list[WorkspaceOut])
def workspaces(request: Request, include_archived: bool = False):
    return c(request).workspaces.list(include_archived)


@router.post("/workspaces", response_model=WorkspaceOut, status_code=201)
def workspace_create(body: WorkspaceIn, request: Request):
    return _guard(lambda: c(request).workspaces.create(body))


@router.put("/workspaces/{workspace_id}", response_model=WorkspaceOut)
def workspace_update(workspace_id: str, body: WorkspaceIn, request: Request):
    return _guard(lambda: c(request).workspaces.update(workspace_id, body))


@router.delete("/workspaces/{workspace_id}")
def workspace_archive(workspace_id: str, request: Request):
    c(request).workspaces.archive(workspace_id)
    return {"archived": workspace_id}


# ---- Dream Engine + Personal Evolution -------------------------------------------------------
class DecideIn(BaseModel):
    accept: bool


@router.get("/dream/suggestions", response_model=list[SuggestionOut])
def suggestions(request: Request, status: str | None = "pending"):
    return c(request).dream.list(status or None)


@router.post("/dream/run")
def dream_run(request: Request):
    return c(request).dream.run()


@router.get("/watch")
def watch_status(request: Request):
    return c(request).watch.status()


@router.put("/watch")
def watch_config(body: WatchConfig, request: Request):
    return c(request).watch.set_config(body)


@router.post("/watch/check")
def watch_check(request: Request):
    return c(request).watch.check()


@router.post("/dream/suggestions/{suggestion_id}/decide")
def dream_decide(suggestion_id: str, body: DecideIn, request: Request) -> dict[str, Any]:
    return _guard(lambda: c(request).dream.decide(suggestion_id, body.accept))


@router.get("/evolution")
def personal_evolution(request: Request, weeks: int = 8):
    return evolution(c(request).db, max(2, min(weeks, 26)))


# ---- Simulation Lab --------------------------------------------------------------------------
class StartPlanIn(BaseModel):
    objective: str = Field(min_length=5, max_length=4000)
    kind: MissionKind = "general"
    plan: dict[str, Any]
    require_checkpoint_approval: bool = True


@router.post("/simulate")
def simulate(body: SimulationIn, request: Request):
    return c(request).simulation.simulate(body)


@router.post("/simulate/start", response_model=MissionOut, status_code=201)
def simulate_start(body: StartPlanIn, request: Request):
    ct = c(request)
    req = MissionIn(objective=body.objective, kind=body.kind,
                    require_checkpoint_approval=body.require_checkpoint_approval)
    plan = {**body.plan, "planner": f"simulated:{body.plan.get('planner', 'template')}"}
    return _guard(lambda: ct.missions.create(req, plan_override=plan, workspace_id=ct.workspaces.active_id()))
