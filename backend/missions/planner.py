"""Mission planner: asks the active model for a JSON plan, validates it, and falls back to a
deterministic template per mission type when no model is available or the plan is invalid."""
from __future__ import annotations

import json
import logging
import re

from pydantic import ValidationError

from backend.agents.registry import AGENT_IDS, AgentRegistry
from backend.missions.models import Criterion, MissionPlan, PlannedStep
from backend.orchestrator.planner import plan_route

log = logging.getLogger("aura.missions")

KIND_KEYWORDS = {
    "research": ["research", "find out", "investigate", "compare", "look into", "survey"],
    "build": ["build", "code", "develop", "implement", "app", "website", "prototype"],
    "create": ["write", "create", "draft", "design", "compose", "essay", "post"],
    "automate": ["automate", "every day", "every week", "recurring", "workflow"],
    "analyze": ["analyse", "analyze", "evaluate", "review", "audit", "assess"],
    "plan": ["plan", "roadmap", "schedule", "strategy", "organise", "organize"],
    "learn": ["learn", "study", "understand", "course", "teach me", "explain"],
    "execute": ["execute", "carry out", "do it", "get it done", "apply to"],
}

# (title, kind, agent or None = routed specialist)
TEMPLATES: dict[str, list[tuple[str, str, str | None]]] = {
    "research": [("Clarify the research question and scope", "analyse", "research"),
                 ("Gather and compare what is known", "draft", None),
                 ("Write findings with open questions and sources to check", "draft", "research")],
    "build": [("Define requirements and acceptance criteria", "analyse", "developer"),
              ("Design the architecture and file layout", "draft", "developer"),
              ("Draft the implementation plan and first code", "draft", "developer")],
    "create": [("Outline the piece and its audience", "analyse", None),
               ("Write the first full draft", "draft", None),
               ("Edit for clarity and tone", "draft", "communication")],
    "automate": [("Map the current manual process", "analyse", "productivity"),
                 ("Design the automation with triggers and safeguards", "draft", "productivity")],
    "analyze": [("Frame the questions to answer", "analyse", None),
                ("Analyse the situation with options and trade-offs", "draft", None),
                ("Summarise conclusions and recommendations", "draft", "executive")],
    "plan": [("List goals, constraints and deadlines", "analyse", "executive"),
             ("Break the goal into milestones and tasks", "draft", None),
             ("Schedule the milestones and flag risks", "draft", "executive")],
    "learn": [("Assess the topic and prerequisites", "analyse", "learning"),
              ("Build a study plan with resources to check", "draft", "learning"),
              ("Write practice questions to test understanding", "draft", "learning")],
    "execute": [("Break the objective into concrete actions", "analyse", None),
                ("Prepare each action for review", "draft", None)],
    "general": [("Understand the objective and constraints", "analyse", None),
                ("Produce the main deliverable", "draft", None)],
}

PLAN_PROMPT = """You plan missions for AURA, a personal AI operating system. Reply with JSON only, no prose.
Schema: {"title": str, "steps": [{"title": str, "agent_id": str, "kind": "analyse"|"draft"|"tool",
"instructions": str, "tool": str, "arguments": object}], "assumptions": [str], "missing_information": [str]}
Rules: 2 to 6 steps. agent_id must be one of: AGENTS.
Tool steps are optional and only for: browser.fetch {"url"} (read a public page the user named),
files.read {"path"}, files.list {"path"}, terminal.execute {"command"} (tests/builds inside the mission folder).
Tool steps that need approval pause until the user approves. AURA cannot send messages, pay or submit forms.
Never invent URLs: use browser.fetch only for addresses given in the objective. Do not invent facts."""


def infer_kind(objective: str) -> str:
    text = objective.lower()
    scores = {k: sum(1 for w in words if re.search(rf"\b{re.escape(w)}", text)) for k, words in KIND_KEYWORDS.items()}
    best = max(scores, key=lambda k: scores[k])
    return best if scores[best] else "general"


def _title(objective: str) -> str:
    first = objective.strip().split("\n")[0]
    return (first[:77] + "...") if len(first) > 80 else (first if len(first) >= 3 else "Mission")


def default_acceptance(plan: MissionPlan) -> list[Criterion]:
    crit = [Criterion(id="c1", description="Every planned step finished", check="steps_completed")]
    work = [i for i, s in enumerate(plan.steps, 1) if s.kind in ("analyse", "draft")]
    if work:
        last = work[-1]
        crit.append(Criterion(id="c2", description=f"Step {last} produced a deliverable file", check="artifact_exists",
                              step=last))
        crit.append(Criterion(id="c3", description=f"Step {last} deliverable is substantive (200+ characters)",
                              check="min_length", step=last, value=200))
    if any(s.kind == "approval" for s in plan.steps):
        crit.append(Criterion(id="c4", description="You approved the checkpoint", check="approval_obtained"))
    return crit


def _with_checkpoint(steps: list[PlannedStep], checkpoint: bool) -> list[PlannedStep]:
    if not checkpoint or len(steps) < 2:
        return steps
    # Pause after the first analysis step so you can check direction before AURA drafts the rest.
    gate = PlannedStep(title="Checkpoint: confirm the direction before drafting", agent_id="executive",
                       kind="approval", instructions="Review step 1 and approve to continue.")
    return [steps[0], gate, *steps[1:]]


def template_plan(registry: AgentRegistry, objective: str, kind: str, checkpoint: bool) -> MissionPlan:
    specialist = plan_route(registry, objective, None).primary
    steps = [PlannedStep(title=t, kind=k, agent_id=a or specialist, instructions="")  # type: ignore[arg-type]
             for t, k, a in TEMPLATES.get(kind, TEMPLATES["general"])]
    plan = MissionPlan(title=_title(objective), steps=_with_checkpoint(steps, checkpoint), planner="template")
    plan.acceptance = default_acceptance(plan)
    return plan


def _extract_json(text: str) -> dict:
    match = re.search(r"\{.*\}", text, re.DOTALL)
    if not match:
        raise ValueError("no JSON object in reply")
    return json.loads(match.group(0))


PLANNABLE_TOOLS = {"browser.fetch", "files.read", "files.list", "terminal.execute"}


def _planned(registry: AgentRegistry, s: dict, objective: str) -> PlannedStep:
    agent = s.get("agent_id") if s.get("agent_id") in AGENT_IDS else "personal"
    kind = s.get("kind") if s.get("kind") in ("analyse", "draft", "tool") else "draft"
    tool, args = s.get("tool"), s.get("arguments") if isinstance(s.get("arguments"), dict) else {}
    if kind == "tool":
        url = str(args.get("url", ""))
        if tool not in PLANNABLE_TOOLS or (tool == "browser.fetch" and url not in objective):
            kind, tool, args = "draft", None, {}  # unknown tool or invented URL: downgrade to a written step
        elif tool not in registry.get(agent).allowed_tools:
            agent = next((a.id for a in registry.all() if tool in a.allowed_tools), agent)
    return PlannedStep(title=str(s.get("title", "Step"))[:160], agent_id=agent, kind=kind,  # type: ignore[arg-type]
                       instructions=str(s.get("instructions", ""))[:2000], tool=tool if kind == "tool" else None,
                       arguments=args if kind == "tool" else {})


def model_plan(router, registry: AgentRegistry, objective: str, kind: str, checkpoint: bool) -> MissionPlan | None:
    prompt = PLAN_PROMPT.replace("AGENTS", ", ".join(AGENT_IDS))
    try:
        resp = router.chat(prompt, [{"role": "user", "content": f"Mission type: {kind}\nObjective: {objective}"}])
    except Exception as exc:  # noqa: BLE001
        log.warning("planner model call failed: %s", exc)
        return None
    if resp.provider == "offline":
        return None
    try:
        data = _extract_json(resp.text)
        steps = [_planned(registry, s, objective) for s in data.get("steps", [])][:6]
        plan = MissionPlan(title=str(data.get("title") or _title(objective))[:120],
                           steps=_with_checkpoint(steps, checkpoint),
                           assumptions=[str(a) for a in data.get("assumptions", [])][:6],
                           missing_information=[str(a) for a in data.get("missing_information", [])][:6],
                           planner=f"{resp.provider}:{resp.model}")
    except (ValueError, ValidationError, TypeError, AttributeError) as exc:
        log.info("model plan rejected, using template: %s", exc)
        return None
    plan.acceptance = default_acceptance(plan)
    return plan


def make_plan(router, registry: AgentRegistry, objective: str, kind: str, checkpoint: bool) -> MissionPlan:
    if kind == "general":
        kind = infer_kind(objective)
    return model_plan(router, registry, objective, kind, checkpoint) or \
        template_plan(registry, objective, kind, checkpoint)
