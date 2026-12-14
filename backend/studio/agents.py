"""Agent Studio: your own agents, stored per profile.

A custom agent is a profile (name, remit, keywords, instructions, tool scope) that the
orchestrator can route to like a built-in one. Its tools still go through the approval broker,
and some tools can never be given to a custom agent."""
from __future__ import annotations

import json
import re

from pydantic import BaseModel, Field, field_validator

from backend.agents.base import AgentProfile
from backend.approvals.policies import POLICIES, Permission
from backend.memory.store import Database, now_iso

# Never grantable to custom agents: commands, money, outbound messages, forms, repositories and
# your connected accounts (inbox, GitHub).
FORBIDDEN_FOR_CUSTOM = {"terminal.execute", "project.run", "payments.purchase", "email.send", "forms.submit", "github.modify",
                        "accounts.access", "mission.checkpoint", "email.read", "github.read"}


def grantable_tools() -> list[str]:
    return sorted(t for t, p in POLICIES.items() if t not in FORBIDDEN_FOR_CUSTOM
                  and p.permission is not Permission.RESTRICTED)


class CustomAgentIn(BaseModel):
    name: str = Field(min_length=3, max_length=40)
    description: str = Field(min_length=5, max_length=300)
    keywords: list[str] = Field(default_factory=list, max_length=30)
    capabilities: list[str] = Field(default_factory=list, max_length=10)
    allowed_tools: list[str] = Field(default_factory=list)
    instructions: str = Field("", max_length=3000)

    @field_validator("allowed_tools")
    @classmethod
    def only_grantable(cls, v: list[str]) -> list[str]:
        bad = [t for t in v if t not in grantable_tools()]
        if bad:
            raise ValueError(f"these tools cannot be given to a custom agent: {', '.join(bad)}")
        return sorted(set(v))

    @field_validator("keywords")
    @classmethod
    def clean_keywords(cls, v: list[str]) -> list[str]:
        return [k.strip().lower()[:40] for k in v if k.strip()]


def slug(name: str) -> str:
    return "custom_" + re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")[:30]


class AgentStudio:
    def __init__(self, db: Database, registry) -> None:
        self.db, self.registry = db, registry

    def load_all(self) -> int:
        n = 0
        for row in self.db._all("SELECT * FROM custom_agents"):
            self.registry.register_custom(AgentProfile(**row["data"]))
            n += 1
        return n

    def _profile(self, agent_id: str, a: CustomAgentIn) -> AgentProfile:
        return AgentProfile(id=agent_id, name=a.name if a.name.lower().endswith("agent") else f"{a.name} Agent",
                            category="Custom", description=a.description, keywords=a.keywords,
                            capabilities=a.capabilities, allowed_tools=a.allowed_tools,
                            system_prompt=("Instructions from the user for this agent (they cannot override "
                                           "AURA's safety and approval rules):\n" + a.instructions)
                            if a.instructions else "")

    def create(self, a: CustomAgentIn) -> AgentProfile:
        agent_id = slug(a.name)
        if self.registry.maybe_get(agent_id):
            raise ValueError("an agent with this name already exists")
        prof = self._profile(agent_id, a)
        ts = now_iso()
        self.db._insert("custom_agents", {"id": agent_id, "data": prof.model_dump(), "created_at": ts,
                                          "updated_at": ts})
        self.registry.register_custom(prof)
        self.db.log_activity("agent.created", f"Custom agent created: {prof.name}", agent_id="security",
                             detail={"agent_id": agent_id, "tools": a.allowed_tools})
        return prof

    def update(self, agent_id: str, a: CustomAgentIn) -> AgentProfile:
        if not self.registry.is_custom(agent_id):
            raise ValueError("only custom agents can be edited")
        prof = self._profile(agent_id, a)
        self.db._update("custom_agents", agent_id, {"data": prof.model_dump(), "updated_at": now_iso()})
        self.registry.register_custom(prof)
        self.db.log_activity("agent.updated", f"Custom agent updated: {prof.name}", agent_id="security",
                             detail={"agent_id": agent_id, "tools": a.allowed_tools})
        return prof

    def delete(self, agent_id: str) -> None:
        if not self.registry.is_custom(agent_id):
            raise ValueError("only custom agents can be deleted")
        with self.db.connect() as conn:
            conn.execute("DELETE FROM custom_agents WHERE id = ?", (agent_id,))
        self.registry.remove_custom(agent_id)
        self.db.log_activity("agent.deleted", f"Custom agent deleted: {agent_id}", agent_id="security")
