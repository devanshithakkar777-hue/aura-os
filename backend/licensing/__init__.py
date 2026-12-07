"""Commercial seams (stubs in v0.1): editions and feature entitlements.

No licensing server exists yet. The 'personal' edition (default) unlocks everything. Later a
licence manager will set the edition from a signed licence file; callers already ask
`entitlements.allows(feature)` so plan-specific capabilities need no refactor.
"""
from __future__ import annotations

ALL = "*"

EDITIONS: dict[str, set[str]] = {
    "personal": {ALL},  # Devanshi's own build
    "starter": {"chat", "tasks", "approvals", "voice.ptt", "agents.core"},
    "plus": {"chat", "tasks", "approvals", "voice.ptt", "voice.wake", "agents.core", "agents.specialist"},
    "professional": {ALL},
}

# Agents included in the Starter plan; everything else is a specialist agent.
CORE_AGENTS = {"personal", "executive", "productivity", "knowledge", "communication", "security"}


class Entitlements:
    def __init__(self, edition: str = "personal") -> None:
        self.edition = edition if edition in EDITIONS else "personal"

    def allows(self, feature: str) -> bool:
        feats = EDITIONS[self.edition]
        return ALL in feats or feature in feats

    def allows_agent(self, agent_id: str) -> bool:
        return self.allows("agents.core" if agent_id in CORE_AGENTS else "agents.specialist")

    def describe(self) -> dict:
        return {"edition": self.edition, "features": sorted(EDITIONS[self.edition]), "licensed": False,
                "note": "Licensing is not implemented in v0.1; the personal edition unlocks all features."}
