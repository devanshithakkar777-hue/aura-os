from __future__ import annotations

import json
from pathlib import Path

from backend.orchestrator.intent import classify

CASES = json.loads((Path(__file__).resolve().parents[2] / "evals" / "intent_routing.json").read_text())


def test_routing_eval_at_least_28_of_30():
    wrong = [(t, want, classify(t).kind) for t, want in CASES if classify(t).kind != want]
    assert len(CASES) == 30
    assert len(wrong) <= 2, wrong


def test_product_becomes_build_mission():
    assert classify("Build me a landing page for FinAura").mission_kind == "build"
    assert classify("Write a python function to add two numbers").mission_kind is None


def test_supervisor_says_search_is_missing_and_starts_build_missions(container, fake_router):
    from backend.orchestrator.supervisor import TurnInput
    r = container.supervisor.handle(TurnInput(message="Find remote developer jobs in Pune"))
    system = fake_router.calls[-1][0]
    assert "no web search connected" in system and "never invent listings" in system
    assert r.assistant_message.meta["why"]["intent"]["kind"] == "research"
    r = container.supervisor.handle(TurnInput(message="Build me a landing page for FinAura",
                                              conversation_id=r.conversation_id))
    assert r.assistant_message.model == "mission-engine"
    m = container.missions.list()[0]
    assert m["kind"] == "build"
