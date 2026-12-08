"""Shared agent registry. Each agent folder exposes a PROFILE; the registry loads all of them."""
from __future__ import annotations

import importlib

from backend.agents.base import AgentProfile

AGENT_IDS: tuple[str, ...] = (
    "academic", "research", "learning",
    "career", "networking",
    "developer", "founder", "finance",
    "executive", "communication", "productivity", "knowledge", "personal",
    "opportunity", "security",
)

DEFAULT_AGENT_ID = "personal"


class AgentRegistry:
    def __init__(self) -> None:
        self._agents: dict[str, AgentProfile] = {}
        for agent_id in AGENT_IDS:
            module = importlib.import_module(f"backend.agents.{agent_id}")
            profile: AgentProfile = module.PROFILE
            if profile.id != agent_id:
                raise ValueError(f"Agent folder {agent_id} declares id {profile.id}")
            self._agents[agent_id] = profile

    def register_custom(self, profile: AgentProfile) -> None:
        if profile.id in AGENT_IDS:
            raise ValueError("custom agents cannot replace a built-in agent")
        self._agents[profile.id] = profile

    def remove_custom(self, agent_id: str) -> None:
        if agent_id in AGENT_IDS:
            raise ValueError("built-in agents cannot be removed")
        self._agents.pop(agent_id, None)

    def is_custom(self, agent_id: str) -> bool:
        return agent_id in self._agents and agent_id not in AGENT_IDS

    def get(self, agent_id: str) -> AgentProfile:
        return self._agents[agent_id]

    def maybe_get(self, agent_id: str | None) -> AgentProfile | None:
        return self._agents.get(agent_id or "")

    def all(self) -> list[AgentProfile]:
        return list(self._agents.values())

    def default(self) -> AgentProfile:
        return self._agents[DEFAULT_AGENT_ID]

    def __len__(self) -> int:
        return len(self._agents)


_registry: AgentRegistry | None = None


def get_registry() -> AgentRegistry:
    global _registry
    if _registry is None:
        _registry = AgentRegistry()
    return _registry
