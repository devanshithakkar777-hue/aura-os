"""Mission contracts: plans, steps, acceptance criteria (Outcome Contracts) and receipts."""
from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

from backend.contracts import Out

MissionKind = Literal["research", "build", "create", "automate", "analyze", "plan", "execute", "learn", "general"]
MissionStatus = Literal["planning", "running", "awaiting_approval", "paused", "completed", "partial", "blocked",
                        "failed", "cancelled"]
StepKind = Literal["analyse", "draft", "tool", "approval", "verify"]
StepStatus = Literal["pending", "running", "waiting", "done", "failed", "blocked", "skipped"]
CheckType = Literal["steps_completed", "artifact_exists", "artifact_contains", "approval_obtained", "min_length",
                    "max_length", "step_done", "research_min_sources",
                    "research_audit_passed", "research_quality_passed", "no_placeholders", "list_items",
                    "tool_passed"]

TERMINAL = {"completed", "partial", "blocked", "failed", "cancelled"}


class Criterion(BaseModel):
    id: str
    description: str
    check: CheckType
    step: int | None = None  # 1-based step index the check refers to
    value: str | int | None = None


class PlannedStep(BaseModel):
    title: str = Field(min_length=3, max_length=160)
    agent_id: str
    kind: StepKind = "draft"
    instructions: str = Field("", max_length=2000)
    tool: str | None = None  # for kind == "tool"
    arguments: dict[str, Any] = Field(default_factory=dict)
    # Act-observe-repair: when this tool step fails (a check, a test run, a build), the engine
    # sends the failure back to step `repair_from` (1-based) and runs from there again, at most
    # `max_repairs` times for this step. Only tool steps can trigger a repair.
    repair_from: int | None = Field(None, ge=1, le=12)
    max_repairs: int = Field(2, ge=0, le=5)


class MissionPlan(BaseModel):
    title: str = Field(min_length=3, max_length=120)
    steps: list[PlannedStep] = Field(min_length=1, max_length=12)
    acceptance: list[Criterion] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)
    missing_information: list[str] = Field(default_factory=list)
    constraints: dict[str, Any] = Field(default_factory=dict)  # e.g. {"max_chars": 1500, "note": "short"}
    planner: str = "template"

    @field_validator("steps")
    @classmethod
    def last_step_verifies(cls, steps: list[PlannedStep]) -> list[PlannedStep]:
        if steps[-1].kind != "verify":
            steps = [*steps, PlannedStep(title="Verify the outcome against its acceptance criteria",
                                         agent_id="security", kind="verify")]
        for i, st in enumerate(steps, 1):
            if st.repair_from is not None and (st.kind != "tool" or st.repair_from >= i):
                raise ValueError(f"step {i}: repair_from must point to an earlier step and only tool steps repair")
        return steps


class MissionIn(BaseModel):
    objective: str = Field(min_length=5, max_length=4000)
    kind: MissionKind = "general"
    conversation_id: str | None = None
    require_checkpoint_approval: bool = True
    # Your own Outcome Contract additions: phrases the final deliverable must contain.
    contract: list[str] = Field(default_factory=list, max_length=8)

    @field_validator("contract")
    @classmethod
    def _contract(cls, v: list[str]) -> list[str]:
        out = [x.strip()[:120] for x in v if x and x.strip()]
        return out


class StepOut(Out):
    id: str
    mission_id: str
    idx: int
    title: str
    agent_id: str
    kind: StepKind
    instructions: str
    status: StepStatus
    attempts: int
    output: str
    artifact: str | None = None
    approval_id: str | None = None
    error: str
    provider: str | None = None
    started_at: str | None = None
    finished_at: str | None = None


class EventOut(Out):
    id: str
    mission_id: str
    step_id: str | None = None
    kind: str
    message: str
    created_at: str


class MissionOut(Out):
    id: str
    title: str
    objective: str
    kind: MissionKind
    status: MissionStatus
    conversation_id: str | None = None
    workspace_dir: str
    plan: dict[str, Any]
    progress: float
    error: str
    receipt: dict[str, Any]
    workspace_id: str | None = None
    skill_id: str | None = None
    created_at: str
    updated_at: str
    started_at: str | None = None
    finished_at: str | None = None
    steps: list[StepOut] = Field(default_factory=list)
