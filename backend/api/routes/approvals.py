from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from backend.approvals.broker import ApprovalError
from backend.approvals.policies import POLICIES

router = APIRouter(prefix="/approvals")


class Decision(BaseModel):
    reason: str = ""


class Edit(BaseModel):
    summary: str | None = None
    arguments: dict[str, Any] | None = None


def _broker(request: Request):
    return request.app.state.container.broker


@router.get("")
def list_approvals(request: Request, status: str | None = None):
    return _broker(request).list(status)


@router.get("/policies")
def policies():
    return [{"tool": p.tool, "label": p.label, "permission": p.permission.value, "risk": p.risk}
            for p in POLICIES.values()]


def _run(fn):
    try:
        return fn()
    except ApprovalError as exc:
        raise HTTPException(409 if "already" in str(exc) else 404, str(exc)) from exc


@router.post("/{approval_id}/approve")
def approve(approval_id: str, request: Request):
    return _run(lambda: _broker(request).approve(approval_id))


@router.post("/{approval_id}/reject")
def reject(approval_id: str, body: Decision, request: Request):
    return _run(lambda: _broker(request).reject(approval_id, body.reason))


@router.post("/{approval_id}/cancel")
def cancel(approval_id: str, request: Request):
    return _run(lambda: _broker(request).cancel(approval_id))


@router.patch("/{approval_id}")
def edit(approval_id: str, body: Edit, request: Request):
    return _run(lambda: _broker(request).edit(approval_id, body.summary, body.arguments))
