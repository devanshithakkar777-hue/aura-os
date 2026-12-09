"""Typed state passed through one orchestration turn."""
from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

from backend.contracts import ApprovalOut, MessageOut, Out, TaskOut

Source = Literal["text", "voice"]


class TurnInput(BaseModel):
    message: str = Field(min_length=1, max_length=20000)
    conversation_id: str | None = None
    agent_id: str | None = None  # force a specific agent
    source: Source = "text"
    language: str | None = None  # ISO code detected by speech recognition
    attachment_ids: list[str] = Field(default_factory=list, max_length=500)  # files sent with this message


class RouteDecision(Out):
    primary: str
    supporting: list[str] = Field(default_factory=list)
    scores: dict[str, float] = Field(default_factory=dict)
    reason: str = ""


class DetectedAction(BaseModel):
    tool: str
    summary: str
    arguments: dict[str, Any] = Field(default_factory=dict)


class TurnResult(Out):
    conversation_id: str
    user_message: MessageOut
    assistant_message: MessageOut
    route: RouteDecision
    tasks_created: list[TaskOut] = Field(default_factory=list)
    approvals_requested: list[ApprovalOut] = Field(default_factory=list)
    approval_decision: ApprovalOut | None = None
    blocked: list[str] = Field(default_factory=list)
    speak_text: str = ""
    language: str = "en"
