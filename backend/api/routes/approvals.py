from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from backend.approvals.broker import ApprovalError
from backend.approvals.policies import POLICIES

from backend.contracts import ApprovalOut

router = APIRouter(prefix="/approvals")


class Decision(BaseModel):
    reason: str = ""


class Edit(BaseModel):
    summary: str | None = None
    arguments: dict[str, Any] | None = None


def _broker(request: Request):
    return request.app.state.container.broker


@router.get("", response_model=list[ApprovalOut])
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


class Rules(BaseModel):
    rules: dict[str, str]


@router.get("/rules")
def get_rules(request: Request):
    """Approval rules by action type, with which ones you may relax."""
    from backend.approvals.policies import ACTION_CLASSES, CLASS_LABEL, RELAXABLE, POLICIES, action_class
    rules = _broker(request).rules()
    return [{"action_class": c, "label": CLASS_LABEL[c], "rule": rules[c],
             "options": (["ask", "auto", "block"] if c in RELAXABLE else ["ask"] if c == "checkpoint" else
                         ["ask", "block"]),
             "tools": sorted(t for t in POLICIES if action_class(t) == c)} for c in ACTION_CLASSES]


@router.put("/rules")
def put_rules(body: Rules, request: Request):
    try:
        _broker(request).set_rules(body.rules)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    return get_rules(request)


@router.post("/{approval_id}/approve", response_model=ApprovalOut)
def approve(approval_id: str, request: Request):
    return _run(lambda: _broker(request).approve(approval_id))


@router.post("/{approval_id}/reject", response_model=ApprovalOut)
def reject(approval_id: str, body: Decision, request: Request):
    return _run(lambda: _broker(request).reject(approval_id, body.reason))


@router.post("/{approval_id}/cancel", response_model=ApprovalOut)
def cancel(approval_id: str, request: Request):
    return _run(lambda: _broker(request).cancel(approval_id))


@router.patch("/{approval_id}", response_model=ApprovalOut)
def edit(approval_id: str, body: Edit, request: Request):
    return _run(lambda: _broker(request).edit(approval_id, body.summary, body.arguments))
