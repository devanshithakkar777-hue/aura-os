"""Routing planner: chooses the primary agent and supporting agents for a request.

v0.1 uses transparent keyword scoring (fast, offline, testable). v0.2 replaces this with a
LangGraph supervisor that decomposes the request; the RouteDecision contract stays the same.
"""
from __future__ import annotations

import re

from backend.agents.registry import DEFAULT_AGENT_ID, AgentRegistry
from backend.orchestrator.state import RouteDecision

MENTION = re.compile(r"@([a-z]+)")


def _score(text: str, keywords: list[str]) -> float:
    score = 0.0
    for kw in keywords:
        if " " in kw or "-" in kw:
            if kw in text:
                score += 1.5
        elif re.search(rf"\b{re.escape(kw)}(?:s|es)?\b", text):
            score += 1.0
    return score


def plan_route(registry: AgentRegistry, message: str, forced_agent: str | None = None) -> RouteDecision:
    text = message.lower()
    if forced_agent and registry.maybe_get(forced_agent):
        return RouteDecision(primary=forced_agent, reason="selected by you")
    m = MENTION.search(text)
    if m and registry.maybe_get(m.group(1)):
        return RouteDecision(primary=m.group(1), reason=f"@{m.group(1)} mention")

    scores = {a.id: _score(text, a.keywords) for a in registry.all()}
    for aid, sc in scores.items():  # agents you built yourself win when their keywords match
        if sc > 0 and registry.is_custom(aid):
            scores[aid] = sc + 1.5
    # Agent names said out loud ("ask the finance agent") count strongly.
    for a in registry.all():
        if re.search(rf"\b{a.id}\b agent", text):
            scores[a.id] += 3
    ranked = sorted(((s, aid) for aid, s in scores.items() if s > 0), reverse=True)
    if not ranked:
        return RouteDecision(primary=DEFAULT_AGENT_ID, scores={}, reason="no specialist matched; default agent")
    top_score, primary = ranked[0]
    supporting = [aid for s, aid in ranked[1:4] if s >= max(1.0, top_score * 0.5)][:2]
    return RouteDecision(primary=primary, supporting=supporting,
                         scores={aid: s for s, aid in ranked[:6]},
                         reason=f"keyword match ({top_score:g})")
