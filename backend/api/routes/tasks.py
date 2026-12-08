from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from backend.contracts import TaskOut

router = APIRouter(prefix="/tasks")
Status = Literal["todo", "in_progress", "done"]
Priority = Literal["low", "medium", "high"]


class TaskIn(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    notes: str = ""
    priority: Priority = "medium"
    due_date: str | None = None
    agent_id: str | None = None
    conversation_id: str | None = None


class TaskPatch(BaseModel):
    title: str | None = None
    notes: str | None = None
    status: Status | None = None
    priority: Priority | None = None
    due_date: str | None = None


@router.get("", response_model=list[TaskOut])
def list_tasks(request: Request, status: Status | None = None, workspace_id: str | None = None):
    return request.app.state.container.db.list_tasks(status, workspace_id)


@router.post("", response_model=TaskOut)
def create_task(body: TaskIn, request: Request):
    db = request.app.state.container.db
    t = db.create_task(body.title, notes=body.notes, priority=body.priority, due_date=body.due_date,
                       agent_id=body.agent_id, conversation_id=body.conversation_id,
                       workspace_id=request.app.state.container.workspaces.active_id())
    db.log_activity("task.created", f"Task added: {t['title']}", agent_id=body.agent_id or "productivity")
    return t


@router.patch("/{task_id}", response_model=TaskOut)
def update_task(task_id: str, body: TaskPatch, request: Request):
    db = request.app.state.container.db
    if not db.get_task(task_id):
        raise HTTPException(404, "task not found")
    t = db.update_task(task_id, body.model_dump(exclude_none=True))
    if body.status:
        db.log_activity("task.updated", f"Task {body.status.replace('_', ' ')}: {t['title']}", agent_id="productivity")
    return t


@router.delete("/{task_id}")
def delete_task(task_id: str, request: Request):
    db = request.app.state.container.db
    t = db.get_task(task_id)
    if not t:
        raise HTTPException(404, "task not found")
    db.delete_task(task_id)
    db.log_activity("task.deleted", f"Task removed: {t['title']}", agent_id="productivity")
    return {"ok": True}
