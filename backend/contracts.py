"""Typed API contracts (Pydantic). These models are the single source of truth for the desktop's
TypeScript types: scripts/export_contracts.py writes packages/contracts/openapi.json and
apps/desktop/src/lib/contracts.gen.ts, and tests fail if either drifts from the code."""
from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class Out(BaseModel):
    """Response model: fields with defaults are still always present, so mark them required in the schema."""

    model_config = ConfigDict(json_schema_serialization_defaults_required=True)

TaskStatus = Literal["todo", "in_progress", "done"]
Priority = Literal["low", "medium", "high"]
ApprovalStatus = Literal["pending", "approved", "rejected", "cancelled", "expired"]
Risk = Literal["low", "medium", "high"]
HealthState = Literal["ok", "degraded", "down"]


class AgentOut(Out):
    id: str
    name: str
    category: str
    description: str
    keywords: list[str]
    capabilities: list[str]
    allowed_tools: list[str]
    memory_namespace: str
    activity_count: int = 0


class MessageOut(Out):
    id: str
    conversation_id: str
    role: Literal["user", "assistant"]
    content: str
    agent_id: str | None = None
    provider: str | None = None
    model: str | None = None
    meta: dict[str, Any] = Field(default_factory=dict)
    created_at: str


class ConversationOut(Out):
    id: str
    title: str
    created_at: str
    updated_at: str
    message_count: int = 0
    workspace_id: str | None = None
    pinned: bool = False
    archived: bool = False
    branched_from: str | None = None


class TaskOut(Out):
    id: str
    title: str
    notes: str
    status: TaskStatus
    priority: Priority
    agent_id: str | None = None
    conversation_id: str | None = None
    due_date: str | None = None
    created_at: str
    updated_at: str
    workspace_id: str | None = None


class ApprovalOut(Out):
    id: str
    agent_id: str
    action_type: str
    tool: str
    summary: str
    arguments: dict[str, Any]
    risk: Risk
    status: ApprovalStatus
    conversation_id: str | None = None
    decision_note: str
    created_at: str
    expires_at: str
    decided_at: str | None = None
    execution_status: Literal["not_executed", "succeeded", "failed", "not_executable"] = "not_executed"
    result: dict[str, Any] = Field(default_factory=dict)
    executed_at: str | None = None
    action_class: str = ""

    @model_validator(mode="before")
    @classmethod
    def _class(cls, data: Any) -> Any:
        if isinstance(data, dict) and not data.get("action_class") and data.get("tool"):
            from backend.approvals.policies import action_class
            data = {**data, "action_class": action_class(data["tool"])}
        return data


class ActivityOut(Out):
    id: str
    kind: str
    agent_id: str | None = None
    summary: str
    detail: dict[str, Any] = Field(default_factory=dict)
    created_at: str
    request_id: str | None = None


class Stats(Out):
    conversations: int
    messages: int
    open_tasks: int
    pending_approvals: int


class HealthOut(Out):
    status: str
    version: str
    agents: int
    model: str
    stats: Stats


class ComponentHealth(Out):
    name: str
    status: HealthState
    detail: str = ""
    data: dict[str, Any] = Field(default_factory=dict)


class ComponentsHealthOut(Out):
    status: HealthState
    version: str
    schema_version: int
    uptime_seconds: float
    components: list[ComponentHealth]


class ErrorBody(Out):
    code: str
    message: str
    request_id: str | None = None


class ErrorOut(Out):
    error: ErrorBody
    detail: str


class MemoryOut(Out):
    id: str
    namespace: str
    kind: str
    content: str
    source: str
    created_at: str
    updated_at: str | None = None
    expires_at: str | None = None
