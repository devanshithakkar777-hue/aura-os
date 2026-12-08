"""Simulation Lab: see what a mission would do before it does anything.

A simulation asks the same planner a real mission uses, then walks the plan without running
it: which agent does each step, which tools each step needs and what the approval broker would
decide (automatic, needs your approval, needs an account connection or denied), the checkpoint,
the acceptance criteria, risks, and an estimate of model calls and time taken from your own
past missions. Nothing is written to disk, no tool runs and no approval is created. If you like
the plan, "start this plan" runs exactly it through the mission engine."""
from __future__ import annotations

import statistics
from typing import Any

from pydantic import BaseModel, Field

from backend.approvals.policies import get_policy
from backend.missions.models import MissionKind
from backend.missions.planner import infer_kind, make_plan


class SimulationIn(BaseModel):
    objective: str = Field(min_length=5, max_length=4000)
    kind: MissionKind = "general"
    require_checkpoint_approval: bool = True


class SimulationLab:
    def __init__(self, db, registry, router, broker) -> None:
        self.db, self.registry, self.router, self.broker = db, registry, router, broker

    def _history(self, kind: str) -> dict[str, Any]:
        rows = self.db._all("SELECT receipt FROM missions WHERE kind = ? AND status IN ('completed','partial') "
                            "ORDER BY finished_at DESC LIMIT 20", (kind,))
        durations = [r["receipt"].get("duration_seconds") for r in rows if isinstance(r["receipt"], dict)
                     and r["receipt"].get("duration_seconds") is not None]
        calls = [sum(r["receipt"].get("model_usage", {}).values()) for r in rows if isinstance(r["receipt"], dict)]
        total = self.db._one("SELECT COUNT(*) AS n FROM missions WHERE kind = ? AND status IN "
                             "('completed','partial','failed','blocked')", (kind,))["n"]
        done = self.db._one("SELECT COUNT(*) AS n FROM missions WHERE kind = ? AND status = 'completed'", (kind,))["n"]
        return {"samples": len(durations),
                "median_seconds": int(statistics.median(durations)) if durations else None,
                "median_model_calls": int(statistics.median(calls)) if calls else None,
                "past_success_rate": round(done / total, 2) if total else None}

    def simulate(self, req: SimulationIn) -> dict[str, Any]:
        kind = infer_kind(req.objective) if req.kind == "general" else req.kind
        plan = make_plan(self.router, self.registry, req.objective, kind, req.require_checkpoint_approval)
        steps, risks, approvals = [], [], 0
        model_calls = 0
        for i, s in enumerate(plan.steps, 1):
            agent = self.registry.maybe_get(s.agent_id) or self.registry.default()
            entry: dict[str, Any] = {"idx": i, "title": s.title, "kind": s.kind, "agent_id": agent.id,
                                     "agent": agent.name, "tool": s.tool, "arguments": s.arguments,
                                     "decision": None, "reason": "", "risk": "none"}
            if s.kind in ("analyse", "draft"):
                model_calls += 1
                entry["decision"] = "model"
                entry["reason"] = "one model call, output saved in the mission folder"
            elif s.kind == "approval":
                approvals += 1
                entry["decision"] = "queue"
                entry["reason"] = "AURA pauses here until you approve"
            elif s.kind == "verify":
                entry["decision"] = "auto"
                entry["reason"] = "checks the acceptance criteria, no model call"
            elif s.kind == "tool" and s.tool:
                ev = self.broker.evaluate(agent, s.tool)
                pol = get_policy(s.tool)
                entry.update(decision=ev.decision, reason=ev.reason, risk=pol.risk)
                if ev.decision == "queue":
                    approvals += 1
                if ev.decision in ("denied", "needs_connection"):
                    risks.append(f"Step {i} ({s.tool}) would be blocked: {ev.reason}.")
                if pol.risk == "high":
                    risks.append(f"Step {i} runs {s.tool}, a high-risk tool; you will see the exact arguments first.")
            steps.append(entry)
        if plan.planner == "template":
            risks.append("No model was available to plan, so this uses AURA's template plan for "
                         f"{kind} missions; a real run would also need a model for its writing steps.")
        for m in plan.missing_information:
            risks.append(f"Missing information: {m}")
        hist = self._history(kind)
        return {
            "objective": req.objective, "kind": kind, "plan": plan.model_dump(), "steps": steps,
            "approvals_needed": approvals, "estimated_model_calls": model_calls,
            "estimate": hist, "risks": risks,
            "acceptance": [c.model_dump() for c in plan.acceptance],
            "side_effects": "none: this was a simulation; nothing ran, nothing was saved",
        }
