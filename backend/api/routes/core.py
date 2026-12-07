"""Health, agents, models, chat, conversations, activity."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from backend import __version__
from backend.orchestrator.state import TurnInput, TurnResult
from backend.tools import catalogue
from backend import health as health_monitor
from backend.contracts import (ActivityOut, AgentOut, ComponentsHealthOut, ConversationOut, HealthOut,
                               MessageOut)

router = APIRouter()


def c(request: Request):
    return request.app.state.container


@router.get("/health", response_model=HealthOut)
def health(request: Request):
    ct = c(request)
    return {"status": "ok", "version": __version__, "agents": len(ct.registry),
            "model": ct.router.status()["active"], "stats": ct.db.stats()}


@router.get("/health/components", response_model=ComponentsHealthOut)
def health_components(request: Request):
    return health_monitor.check(c(request))


@router.get("/agents", response_model=list[AgentOut])
def agents(request: Request):
    ct = c(request)
    counts: dict[str, int] = {}
    for a in ct.db.list_activity(limit=1000):
        if a["agent_id"]:
            counts[a["agent_id"]] = counts.get(a["agent_id"], 0) + 1
    return [{**a.summary(), "activity_count": counts.get(a.id, 0)} for a in ct.registry.all()]


@router.get("/agents/{agent_id}")
def agent(agent_id: str, request: Request):
    a = c(request).registry.maybe_get(agent_id)
    if not a:
        raise HTTPException(404, "agent not found")
    return {**a.summary(), "system_prompt": a.build_system_prompt()}


@router.get("/tools")
def tools():
    return catalogue()


@router.get("/models/status")
def models_status(request: Request):
    return c(request).router.status()


@router.post("/chat", response_model=TurnResult)
def chat(turn: TurnInput, request: Request):
    ct = c(request)
    if turn.conversation_id and not ct.db.get_conversation(turn.conversation_id):
        raise HTTPException(404, "conversation not found")
    return ct.supervisor.handle(turn)


@router.get("/conversations", response_model=list[ConversationOut])
def conversations(request: Request):
    return c(request).db.list_conversations()


@router.get("/conversations/{conv_id}/messages", response_model=list[MessageOut])
def messages(conv_id: str, request: Request):
    ct = c(request)
    if not ct.db.get_conversation(conv_id):
        raise HTTPException(404, "conversation not found")
    return ct.db.list_messages(conv_id)


class Rename(BaseModel):
    title: str


@router.patch("/conversations/{conv_id}", response_model=ConversationOut)
def rename(conv_id: str, body: Rename, request: Request):
    ct = c(request)
    if not ct.db.get_conversation(conv_id):
        raise HTTPException(404, "conversation not found")
    ct.db.rename_conversation(conv_id, body.title)
    return ct.db.get_conversation(conv_id)


@router.delete("/conversations/{conv_id}")
def delete_conversation(conv_id: str, request: Request):
    ct = c(request)
    ct.db.delete_conversation(conv_id)
    ct.db.log_activity("conversation.deleted", "You deleted a conversation", detail={"conversation_id": conv_id})
    return {"ok": True}


@router.get("/activity", response_model=list[ActivityOut])
def activity(request: Request, limit: int = 200, agent_id: str | None = None):
    return c(request).db.list_activity(min(limit, 1000), agent_id)


class MemoryIn(BaseModel):
    content: str
    namespace: str = "user:profile"


@router.get("/memories")
def memories(request: Request, namespace: str | None = None):
    return c(request).db.list_memories(namespace)


@router.post("/memories")
def add_memory(body: MemoryIn, request: Request):
    ct = c(request)
    m = ct.db.add_memory(body.namespace, body.content.strip())
    ct.db.log_activity("memory.saved", f"Saved to memory: {body.content[:80]}", agent_id="knowledge")
    return m
