"""Health, agents, models, chat, conversations, activity."""
from __future__ import annotations

from datetime import date
from typing import Any

from backend.overview import OverviewOut, build as build_overview

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from backend import __version__
from backend.orchestrator.state import TurnInput, TurnResult
from backend.tools import catalogue
from backend import health as health_monitor
from backend.contracts import (ActivityOut, AgentOut, ComponentsHealthOut, ConversationOut, HealthOut,
                               MemoryOut, MessageOut)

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


@router.get("/models/routing")
def models_routing(request: Request):
    r = c(request).router
    return r.routing_status() if hasattr(r, "routing_status") else {"routing": None, "providers": []}


@router.put("/models/routing")
def set_models_routing(body: dict, request: Request):
    from pydantic import ValidationError

    from backend.models.router import Routing
    ct = c(request)
    if not hasattr(ct.router, "set_routing"):
        raise HTTPException(409, "this model router has no routing settings")
    try:
        routing = Routing(**body)
    except ValidationError as exc:
        raise HTTPException(400, "; ".join(e["msg"] for e in exc.errors())) from exc
    out = ct.router.set_routing(routing)
    ct.db.log_activity("models.routing", f"Model routing changed: cloud={routing.cloud}, for={routing.cloud_for}",
                       agent_id="security", detail=routing.model_dump())
    return out


@router.post("/chat", response_model=TurnResult)
def chat(turn: TurnInput, request: Request):
    ct = c(request)
    if turn.conversation_id and not ct.db.get_conversation(turn.conversation_id):
        raise HTTPException(404, "conversation not found")
    return ct.supervisor.handle(turn)


_STREAMS: dict[str, Any] = {}


@router.post("/chat/stream")
def chat_stream(turn: TurnInput, request: Request):
    """Server-sent events: {"type":"start","stream_id"}, {"type":"delta","text"} ..., then
    {"type":"done","result":TurnResult} or {"type":"error","message"}. POST /chat/stream/{id}/stop stops it."""
    import json as _json
    import queue
    import threading

    from fastapi.responses import StreamingResponse

    from backend.memory.store import new_id
    ct = c(request)
    if turn.conversation_id and not ct.db.get_conversation(turn.conversation_id):
        raise HTTPException(404, "conversation not found")
    sid, stop, q = new_id("str"), threading.Event(), queue.Queue()
    _STREAMS[sid] = stop

    def work() -> None:
        try:
            r = ct.supervisor.handle(turn, on_delta=lambda t: q.put({"type": "delta", "text": t}), stop=stop)
            q.put({"type": "done", "result": TurnResult.model_validate(r).model_dump(mode="json")})
        except Exception as exc:  # noqa: BLE001
            q.put({"type": "error", "message": str(exc)[:300]})
        finally:
            q.put(None)

    threading.Thread(target=work, name=f"chat-{sid}", daemon=True).start()

    def events():
        try:
            yield f"data: {_json.dumps({'type': 'start', 'stream_id': sid})}\n\n"
            while (ev := q.get()) is not None:
                yield f"data: {_json.dumps(ev)}\n\n"
        finally:
            _STREAMS.pop(sid, None)

    return StreamingResponse(events(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@router.post("/chat/stream/{sid}/stop")
def chat_stream_stop(sid: str):
    ev = _STREAMS.get(sid)
    if ev is None:
        return {"ok": False, "detail": "not streaming"}
    ev.set()
    return {"ok": True}


@router.get("/conversations", response_model=list[ConversationOut])
def conversations(request: Request, workspace_id: str | None = None):
    return c(request).db.list_conversations(workspace_id=workspace_id)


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
    if ct.attachments is not None:
        ct.attachments.delete_for_conversation(conv_id)  # your files go with the conversation
    ct.db.delete_conversation(conv_id)
    ct.db.log_activity("conversation.deleted", "You deleted a conversation", detail={"conversation_id": conv_id})
    return {"ok": True}


@router.get("/activity", response_model=list[ActivityOut])
def activity(request: Request, limit: int = 200, agent_id: str | None = None, kind: str | None = None):
    rows = c(request).db.list_activity(min(limit, 1000) if not kind else 1000, agent_id)
    if kind:  # prefix filter, e.g. kind=approval. or kind=system.
        rows = [r for r in rows if r["kind"].startswith(kind)][:limit]
    return rows


class MemoryIn(BaseModel):
    content: str = Field(min_length=1, max_length=4000)
    namespace: str = "user:profile"
    expires_at: str | None = None


class MemoryPatch(BaseModel):
    content: str | None = Field(None, min_length=1, max_length=4000)
    namespace: str | None = None
    expires_at: str | None = None  # "" clears expiry


@router.get("/memories", response_model=list[MemoryOut])
def memories(request: Request, namespace: str | None = None, q: str | None = None, include_expired: bool = False):
    return c(request).db.list_memories(namespace, q, include_expired)


@router.post("/memories", response_model=MemoryOut)
def add_memory(body: MemoryIn, request: Request):
    ct = c(request)
    m = ct.db.add_memory(body.namespace, body.content.strip(), expires_at=body.expires_at)
    ct.db.log_activity("memory.saved", f"Saved to memory: {body.content[:80]}", agent_id="knowledge")
    return m


@router.patch("/memories/{memory_id}", response_model=MemoryOut)
def edit_memory(memory_id: str, body: MemoryPatch, request: Request):
    ct = c(request)
    if not ct.db.get_memory(memory_id):
        raise HTTPException(404, "memory not found")
    m = ct.db.update_memory(memory_id, body.content, body.expires_at, body.namespace)
    ct.db.log_activity("memory.corrected", f"You corrected a memory: {(body.content or '')[:80]}", agent_id="knowledge")
    return m


@router.delete("/memories/{memory_id}")
def delete_memory(memory_id: str, request: Request):
    ct = c(request)
    if not ct.db.get_memory(memory_id):
        raise HTTPException(404, "memory not found")
    ct.db.delete_memory(memory_id)
    ct.db.log_activity("memory.deleted", "You deleted a memory", agent_id="knowledge")
    return {"ok": True}


@router.get("/overview", response_model=OverviewOut)
def overview(request: Request, today: date | None = None):
    """Command Centre insights and the Your World graph (today = your local date, YYYY-MM-DD)."""
    return build_overview(c(request), today)


@router.get("/search")
def search(request: Request, q: str):
    """Search past conversations (Memory Explorer)."""
    from backend.memory.embeddings import tokenize
    terms = tokenize(q)[:8] or [q.strip().lower()]
    return c(request).db.search_messages(terms, limit=50)
