"""Skill Forge: turn a mission that worked into a reusable skill.

A skill keeps the mission's proven plan (steps, agents, tools, acceptance criteria) and an
objective template with {placeholders}. Running it starts a normal mission with that plan, so it
still checkpoints, asks for approvals and writes a receipt. Success rates come from real runs."""
from __future__ import annotations

import re
import string
from typing import Any

from pydantic import BaseModel, Field

from backend.contracts import Out
from backend.memory.store import Database, new_id, now_iso


class SkillIn(BaseModel):
    mission_id: str
    name: str = Field(min_length=3, max_length=80)
    description: str = Field("", max_length=500)
    objective_template: str | None = Field(None, max_length=2000)  # default: the mission's objective


class SkillRun(BaseModel):
    values: dict[str, str] = Field(default_factory=dict)
    require_checkpoint_approval: bool = True


class SkillOut(Out):
    id: str
    name: str
    description: str
    kind: str
    objective_template: str
    parameters: list[str]
    plan: dict[str, Any]
    source_mission_id: str | None = None
    runs: int
    successes: int
    created_at: str
    updated_at: str


def placeholders(template: str) -> list[str]:
    names = [f for _, f, _, _ in string.Formatter().parse(template) if f]
    return list(dict.fromkeys(n for n in names if re.fullmatch(r"[a-z_][a-z0-9_]{0,30}", n)))


class SkillForge:
    def __init__(self, db: Database, missions) -> None:
        self.db, self.missions = db, missions

    def list(self) -> list[dict]:
        return self.db._all("SELECT * FROM skills ORDER BY runs DESC, updated_at DESC")

    def get(self, skill_id: str) -> dict | None:
        return self.db._one("SELECT * FROM skills WHERE id = ?", (skill_id,))

    def create(self, s: SkillIn) -> dict:
        m = self.missions.get(s.mission_id)
        if not m:
            raise ValueError("mission not found")
        if m["status"] != "completed":
            raise ValueError("only completed missions can become skills (this one is " + m["status"] + ")")
        template = s.objective_template or m["objective"]
        try:
            template.format(**{p: "x" for p in placeholders(template)})
        except (KeyError, ValueError, IndexError) as exc:
            raise ValueError("placeholders must look like {topic} (letters, digits, underscores)") from exc
        plan = dict(m["plan"])
        plan["steps"] = [st for st in plan.get("steps", []) if st.get("kind") != "approval"]  # re-added per run
        ts = now_iso()
        row = {"id": new_id("skl"), "name": s.name, "description": s.description, "kind": m["kind"],
               "objective_template": template, "parameters": placeholders(template), "plan": plan,
               "source_mission_id": m["id"], "runs": 0, "successes": 0, "created_at": ts, "updated_at": ts}
        self.db._insert("skills", row)
        self.db.log_activity("skill.created", f"Skill saved: {s.name}", detail={"skill_id": row["id"]})
        return self.get(row["id"])  # type: ignore[return-value]

    def delete(self, skill_id: str) -> None:
        with self.db.connect() as conn:
            conn.execute("DELETE FROM skills WHERE id = ?", (skill_id,))

    def run(self, skill_id: str, req: SkillRun, workspace_id: str | None = None) -> dict:
        sk = self.get(skill_id)
        if not sk:
            raise ValueError("skill not found")
        missing = [p for p in sk["parameters"] if not req.values.get(p, "").strip()]
        if missing:
            raise ValueError("fill in: " + ", ".join(missing))
        values = {p: req.values[p].strip()[:300] for p in sk["parameters"]}
        objective = sk["objective_template"].format(**values)
        plan = dict(sk["plan"])
        plan["steps"] = [{**st, "title": _fill(st.get("title", ""), values),
                          "instructions": _fill(st.get("instructions", ""), values)} for st in plan["steps"]]
        plan["planner"] = f"skill:{sk['name']}"
        from backend.missions.models import MissionIn
        mission = self.missions.create(MissionIn(objective=objective, kind=sk["kind"],
                                                 require_checkpoint_approval=req.require_checkpoint_approval),
                                       plan_override=plan, skill_id=skill_id, workspace_id=workspace_id)
        self.db._update("skills", skill_id, {"runs": sk["runs"] + 1, "updated_at": now_iso()})
        return mission

    def record_outcome(self, skill_id: str, status: str) -> None:
        sk = self.get(skill_id)
        if sk and status == "completed":
            self.db._update("skills", skill_id, {"successes": sk["successes"] + 1})


def _fill(text: str, values: dict[str, str]) -> str:
    for k, v in values.items():
        text = text.replace("{" + k + "}", v)
    return text
