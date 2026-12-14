"""Focus kit (ADHD-friendly): one next action, tiny steps, focus sessions.

GET  /focus/now?energy=normal|low&skip=id    POST /tasks/{id}/breakdown {replace?, steps?}
GET  /tasks/{id}/steps                       POST /focus/steps/{id}/done
GET  /focus/current     POST /focus/start {minutes, task_id?, step_id?}     POST /focus/{id}/end {outcome}"""
from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel, Field

router = APIRouter(tags=["focus"])


def _f(request: Request):
    return request.app.state.container.focus


class StepIn(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    minutes: int = Field(10, ge=2, le=15)


class BreakdownIn(BaseModel):
    replace: bool = False
    steps: list[StepIn] | None = None


class StartIn(BaseModel):
    minutes: int = Field(25, ge=5, le=120)
    task_id: str | None = None
    step_id: str | None = None


class EndIn(BaseModel):
    outcome: str


@router.get("/focus/now")
def now(request: Request, energy: str = "normal", skip: list[str] = Query(default=[])):
    return _f(request).next_action(energy if energy in ("normal", "low") else "normal", skip)


@router.get("/brief/today")
def brief(request: Request):
    return _f(request).brief()


class SnoozeIn(BaseModel):
    hours: float = Field(3, ge=0.25, le=72)


@router.post("/tasks/{task_id}/snooze")
def snooze(task_id: str, body: SnoozeIn, request: Request):
    try:
        return _f(request).snooze(task_id, body.hours)
    except KeyError as exc:
        raise HTTPException(404, "task not found") from exc


@router.get("/tasks/{task_id}/steps")
def steps(task_id: str, request: Request):
    return _f(request).steps(task_id)


@router.post("/tasks/{task_id}/breakdown")
def breakdown(task_id: str, body: BreakdownIn, request: Request):
    try:
        return _f(request).breakdown(task_id, body.replace, [s.model_dump() for s in body.steps] if body.steps else None)
    except KeyError as exc:
        raise HTTPException(404, "task not found") from exc


@router.post("/focus/steps/{step_id}/done")
def step_done(step_id: str, request: Request):
    try:
        return _f(request).complete_step(step_id)
    except KeyError as exc:
        raise HTTPException(404, "step not found") from exc


@router.get("/focus/current")
def current(request: Request):
    return _f(request).current()


@router.post("/focus/start")
def start(body: StartIn, request: Request):
    try:
        return _f(request).start(body.minutes, body.task_id, body.step_id)
    except KeyError as exc:
        raise HTTPException(404, "task not found") from exc


@router.post("/focus/{session_id}/end")
def end(session_id: str, body: EndIn, request: Request):
    try:
        return _f(request).end(session_id, body.outcome)
    except KeyError as exc:
        raise HTTPException(404, "focus session not found") from exc
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
