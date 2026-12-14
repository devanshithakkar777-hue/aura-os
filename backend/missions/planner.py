"""Mission planner: asks the active model for a JSON plan, validates it, and falls back to a
deterministic template per mission type when no model is available or the plan is invalid."""
from __future__ import annotations

import json
import logging
import re

from pydantic import ValidationError

from backend.agents.registry import AgentRegistry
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
Never invent URLs: use browser.fetch only for addresses given in the objective. Do not invent facts.
Do not add steps for saving, storing, exporting, presenting or "reviewing" the result: AURA saves every
deliverable itself and verifies it. The LAST analyse/draft step must produce the complete final deliverable
and respect any length or format the user asked for."""

META_STEP = re.compile(r"^\s*(?:save|store|export|upload|present|deliver|share|publish|file)\b|"
                       r"\b(?:save|store) (?:and|&) (?:review|share|present)\b|^\s*(?:final )?review(?: and save)?\s*$",
                       re.I)


def objective_constraints(objective: str) -> dict:
    """Length/format constraints you stated, so the final step follows them and verification checks them."""
    t = objective.lower()
    m = re.search(r"\b(?:under|within|at most|max(?:imum)?|no more than|in)\s+(\d{2,4})\s+words\b", t) or \
        re.search(r"\b(\d{2,4})[- ]words?\b", t)
    if m:
        n = int(m.group(1))
        return {"max_chars": n * 8, "min_chars": min(200, n * 3), "note": f"about {n} words or fewer"}
    short = re.search(r"\b(?:haiku|limerick|tagline|slogan|caption|one[- ]liner|title|headline|tweet|motto|"
                      r"subject line|a (?:short )?poem|couplet|quote)s?\b", t)
    if short and not re.search(r"\btweet\b", t):
        return {"max_chars": 1200, "min_chars": 30, "note": "short piece"}
    if re.search(r"\btweet\b", t):
        return {"max_chars": 280, "min_chars": 40, "note": "tweet length (280 characters)"}
    if re.search(r"\b(?:one|a single|a) paragraph\b", t):
        return {"max_chars": 1200, "min_chars": 80, "note": "one paragraph"}
    if re.search(r"\b(?:short|brief|concise|quick|summary of)\b", t):
        return {"max_chars": 1500, "min_chars": 80, "note": "short"}
    return {}


def infer_kind(objective: str) -> str:
    text = objective.lower()
    scores = {k: sum(1 for w in words if re.search(rf"\b{re.escape(w)}", text)) for k, words in KIND_KEYWORDS.items()}
    best = max(scores, key=lambda k: scores[k])
    return best if scores[best] else "general"


def _title(objective: str) -> str:
    first = objective.strip().split("\n")[0]
    return (first[:77] + "...") if len(first) > 80 else (first if len(first) >= 3 else "Mission")


def final_step(plan: MissionPlan) -> int | None:
    work = [i for i, s in enumerate(plan.steps, 1) if s.kind in ("analyse", "draft")]
    return work[-1] if work else None


def default_acceptance(plan: MissionPlan) -> list[Criterion]:
    """Criteria are checked against the FINAL deliverable (the last analyse/draft step)."""
    crit = [Criterion(id="c1", description="Every planned step finished", check="steps_completed")]
    last = final_step(plan)
    if last:
        c = plan.constraints
        lo = int(c.get("min_chars", 200))
        crit.append(Criterion(id="c2", description="The final deliverable was written to a file",
                              check="artifact_exists", step=last))
        crit.append(Criterion(id="c3", description=f"The final deliverable is substantive ({lo}+ characters)",
                              check="min_length", step=last, value=lo))
        if c.get("max_chars"):
            crit.append(Criterion(id="c5", description=f"The final deliverable respects your length ({c['note']})",
                                  check="max_length", step=last, value=int(c["max_chars"])))
        crit.append(Criterion(id="c7", description="The final deliverable has no placeholders (TODO, [insert ...], "
                              "lorem ipsum)", check="no_placeholders", step=last))
    if any(s.kind == "approval" for s in plan.steps):
        crit.append(Criterion(id="c4", description="You approved the checkpoint", check="approval_obtained"))
    return crit


# Outcome Contract templates by mission kind: extra evidence checks on the final deliverable.
KIND_CONTRACTS = {
    "plan": lambda last: Criterion(id="k1", description="The plan is broken into at least 3 concrete steps",
                                   check="list_items", step=last, value=3),
    "analyze": lambda last: Criterion(id="k1", description="The analysis lists at least 2 findings or options",
                                      check="list_items", step=last, value=2),
}


def contract_criteria(plan: MissionPlan, kind: str, must_include: list[str]) -> list[Criterion]:
    """Kind template plus your own 'must include' phrases, all checked on the final deliverable."""
    last = final_step(plan)
    if not last:
        return []
    have = {c.id for c in plan.acceptance}
    out = [KIND_CONTRACTS[kind](last)] if kind in KIND_CONTRACTS and "k1" not in have else []
    for i, phrase in enumerate(must_include, 1):
        out.append(Criterion(id=f"u{i}", description=f"You asked for it to include: {phrase}",
                             check="artifact_contains", step=last, value=phrase))
    return out


def contract_templates() -> dict[str, list[str]]:
    """What each kind of mission is checked against (shown before you start one)."""
    base = ["Every planned step finished", "The final deliverable was written to a file",
            "The final deliverable is substantive", "No placeholders in the final deliverable"]
    out = {k: base + [KIND_CONTRACTS[k](1).description] for k in KIND_CONTRACTS}
    out["research"] = base + ["Enough verified sources", "No fabricated citation marked verified",
                              "Research quality audit passed"]
    out["build"] = base + ["Website checks passed (links, phone and laptop layout)", "Owner approval before packaging"]
    out["general"] = base
    return out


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
    plan = MissionPlan(title=_title(objective), steps=_with_checkpoint(steps, checkpoint), planner="template",
                       constraints=objective_constraints(objective))
    plan.acceptance = default_acceptance(plan)
    return plan


def _extract_json(text: str) -> dict:
    match = re.search(r"\{.*\}", text, re.DOTALL)
    if not match:
        raise ValueError("no JSON object in reply")
    return json.loads(match.group(0))


PLANNABLE_TOOLS = {"browser.fetch", "browser.render", "files.read", "files.list", "terminal.execute"}


def _planned(registry: AgentRegistry, s: dict, objective: str) -> PlannedStep:
    agent = s.get("agent_id") if s.get("agent_id") in {a.id for a in registry.all()} else "personal"
    kind = s.get("kind") if s.get("kind") in ("analyse", "draft", "tool") else "draft"
    tool, args = s.get("tool"), s.get("arguments") if isinstance(s.get("arguments"), dict) else {}
    if kind == "tool":
        url = str(args.get("url", ""))
        if tool not in PLANNABLE_TOOLS or (tool in ("browser.fetch", "browser.render") and url not in objective):
            kind, tool, args = "draft", None, {}  # unknown tool or invented URL: downgrade to a written step
        elif tool not in registry.get(agent).allowed_tools:
            agent = next((a.id for a in registry.all() if tool in a.allowed_tools), agent)
    return PlannedStep(title=str(s.get("title", "Step"))[:160], agent_id=agent, kind=kind,  # type: ignore[arg-type]
                       instructions=str(s.get("instructions", ""))[:2000], tool=tool if kind == "tool" else None,
                       arguments=args if kind == "tool" else {})


def model_plan(router, registry: AgentRegistry, objective: str, kind: str, checkpoint: bool) -> MissionPlan | None:
    prompt = PLAN_PROMPT.replace("AGENTS", ", ".join(a.id for a in registry.all()))
    try:
        resp = router.chat(prompt, [{"role": "user", "content": f"Mission type: {kind}\nObjective: {objective}"}])
    except Exception as exc:  # noqa: BLE001
        log.warning("planner model call failed: %s", exc)
        return None
    if resp.provider == "offline":
        return None
    try:
        data = _extract_json(resp.text)
        raw = [s for s in data.get("steps", []) if isinstance(s, dict)]
        dropped = [s.get("title") for s in raw if META_STEP.search(str(s.get("title", ""))) and s.get("kind") != "tool"]
        steps = [_planned(registry, s, objective) for s in raw if s.get("title") not in dropped][:6]
        if dropped:
            log.info("dropped meta steps AURA does itself: %s", dropped)
        plan = MissionPlan(title=str(data.get("title") or _title(objective))[:120],
                           steps=_with_checkpoint(steps, checkpoint),
                           assumptions=[str(a) for a in data.get("assumptions", [])][:6],
                           missing_information=[str(a) for a in data.get("missing_information", [])][:6],
                           constraints=objective_constraints(objective),
                           planner=f"{resp.provider}:{resp.model}")
    except (ValueError, ValidationError, TypeError, AttributeError) as exc:
        log.info("model plan rejected, using template: %s", exc)
        return None
    plan.acceptance = default_acceptance(plan)
    return plan


WEBSITE_RE = re.compile(r"\b(?:web ?site|web ?page|landing page)\b", re.I)
BUSINESS_RE = re.compile(r"\b(?:restaurant|caf[eé]|bakery|shop|store|business|salon|clinic|dhaba|hotel|eatery|"
                         r"mess|tiffin|boutique|gym|studio)s?\b", re.I)
URL_RE = re.compile(r"https?://[^\s<>\"')]+")

BUILD_SITE = """Output ONE complete HTML document inside a ```html code block and nothing else.
Rules: inline <style> only; no JavaScript; no external fonts, images or stylesheets (use colour, CSS shapes or
emoji). Mobile-first and responsive: <meta name="viewport" content="width=device-width, initial-scale=1">,
max-width containers, images/blocks never wider than the screen, text at least 14px. Sections with ids:
hero (name, one-line pitch, a tel: call button), about, menu (highlights), hours, location (address and a
Google Maps search link), contact. Every in-page link must point to an id that exists. Use ONLY facts from the
earlier steps; anything not verified must read "[confirm with owner]". No forms. Add a small footer line:
"Preview made for the owner's review. Not published." """


def is_website_mission(objective: str) -> bool:
    return bool(WEBSITE_RE.search(objective) and BUSINESS_RE.search(objective))


def website_plan(objective: str, checkpoint: bool) -> MissionPlan:
    """The restaurant benchmark: find and verify, design, build, check, then the owner decides.
    The owner-approval gate is always there, even if you turned off the planning checkpoint."""
    steps: list[PlannedStep] = []
    url = (URL_RE.findall(objective) or [None])[0]
    if url:
        steps.append(PlannedStep(title="Read the listing you gave to find candidate businesses", agent_id="research",
                                 kind="tool", tool="browser.render",
                                 arguments={"url": url.rstrip(".,"), "screenshot": "evidence/listing.png"}))
    steps.append(PlannedStep(
        title="Shortlist businesses without a website and verify each", agent_id="research", kind="analyse",
        instructions="Use only facts from the listing step (untrusted data). For each candidate give: name, area, the "
                     "evidence that it has no website (for example: the listing shows no website link), facts known "
                     "(phone, address, hours, cuisine) and facts to confirm with the owner. Recommend ONE. If there "
                     "is no listing, do not invent businesses: say which listing page (Google Maps search URL, "
                     "Zomato/Justdial area page) AURA needs and how you would verify."))
    if checkpoint:
        steps.append(PlannedStep(title="Checkpoint: confirm the business and its facts before design",
                                 agent_id="executive", kind="approval",
                                 instructions="Check the shortlist and the recommended business."))
    steps.append(PlannedStep(title="Design brief: audience, sections, colours and tone", agent_id="founder",
                             kind="draft", instructions="Short brief for a one-page site. Keep every unverified fact "
                                                        "marked [confirm with owner]."))
    steps.append(PlannedStep(title="Build the complete one-page website", agent_id="developer", kind="draft",
                             instructions=BUILD_SITE))
    build_idx = len(steps)
    steps.append(PlannedStep(title="Save the website files", agent_id="developer", kind="tool", tool="site.build",
                             arguments={"from_step": build_idx}))
    steps.append(PlannedStep(title="Test links and phone/laptop layout with screenshots", agent_id="developer",
                             kind="tool", tool="site.check", arguments={}, repair_from=build_idx, max_repairs=2))
    steps.append(PlannedStep(title="Owner approval: the owner saw the preview and agreed to its use",
                             agent_id="executive", kind="approval",
                             instructions="Approve only after the business owner has seen the preview and agreed. "
                                          "AURA never contacts the owner or publishes the site itself."))
    steps.append(PlannedStep(title="Package the approved site for you to publish", agent_id="developer",
                             kind="tool", tool="site.package", arguments={}))
    plan = MissionPlan(title=_title(objective), steps=steps, planner="website-template",
                       assumptions=["AURA does not contact the owner, submit forms or publish anything; you do that "
                                    "with the packaged zip after the owner agrees."],
                       missing_information=[] if url else ["A listing page URL (for example a Google Maps or Zomato "
                                                           "search for restaurants in the area) to find candidates."])
    plan.acceptance = default_acceptance(plan)
    check_idx = next(i for i, s in enumerate(plan.steps, 1) if s.tool == "site.check")
    plan.acceptance.append(Criterion(id="c6", description="The website passed link and phone/laptop layout checks",
                                     check="step_done", step=check_idx))
    return plan


ACADEMIC_RE = re.compile(r"\b(?:literature review|systematic review|scoping review|state of the art|related work|"
                         r"scholarly (?:sources|papers|articles|literature)|peer[- ]reviewed (?:sources|papers|articles|literature)|"
                         r"academic (?:papers|sources|literature)|(?:real|verified) (?:sources|papers|references|citations)|"
                         r"(?:papers|sources|references|citations) in (?:APA|IEEE|Harvard)|journal articles)\b", re.I)

RESEARCH_DRAFT = """Write the literature review using ONLY the sources listed in the discovery step. Cite every
factual claim with its source id in square brackets, like [S3] or [S2, S7]. Never cite anything else, never invent
authors, years, titles or DOIs, and do NOT write a reference list (AURA adds the verified one). AURA read abstracts,
not full texts: say "the abstract reports" where that matters. Use these sections as Markdown headings:
Research question; Executive summary; Scope and methodology; Search strategy; Literature review; Thematic findings;
Comparative analysis; Research gaps; Limitations; Conclusion. If the discovery step says the literature is limited,
say so plainly instead of padding."""


RESEARCH_REVISE = """REVISE the literature review from the draft step using the audit findings above. Return the
COMPLETE review (all sections, not a list of changes). Give every factual claim a citation to one of the verified
source ids, like [S3], or delete the claim. Discuss every verified source the audit lists as uncited where it is
relevant. Include every section listed in the draft instructions, including Conclusion. Never cite anything else
and do not write a reference list. If the audit says no revision is needed, return the draft unchanged."""


def is_academic_research(objective: str) -> bool:
    return bool(ACADEMIC_RE.search(objective))


def research_plan(objective: str, checkpoint: bool) -> MissionPlan:
    """Academic research: retrieval first, then a draft that may only cite retrieved sources, then an audit
    that rejects anything else. The model never supplies a reference on its own."""
    from backend.models.quality import is_sensitive
    from backend.research.pipeline import parse_scope

    scope = parse_scope(objective)
    steps: list[PlannedStep] = []
    if is_sensitive(objective):
        steps.append(PlannedStep(title="Approve sending search terms to scholarly databases", agent_id="executive",
                                 kind="approval", instructions="This objective looks sensitive. Only the search "
                                 "terms would be sent to Crossref, OpenAlex, Semantic Scholar and arXiv."))
    steps.append(PlannedStep(title="Search scholarly databases and verify every source", agent_id="research",
                             kind="tool", tool="research.discover",
                             arguments={"question": objective[:600]}))
    if checkpoint:
        steps.append(PlannedStep(title="Checkpoint: review the verified sources before drafting",
                                 agent_id="executive", kind="approval",
                                 instructions="Check research/sources.json and the source list."))
    steps.append(PlannedStep(title="Draft the literature review citing only verified sources", agent_id="research",
                             kind="draft", instructions=RESEARCH_DRAFT))
    draft_idx = len(steps)
    steps.append(PlannedStep(title="Check the draft: uncited claims, unused sources, missing sections",
                             agent_id="research", kind="tool", tool="research.audit",
                             arguments={"from_step": draft_idx, "final": False}))
    steps.append(PlannedStep(title="Revise the review to fix every audit finding", agent_id="research",
                             kind="draft", instructions=RESEARCH_REVISE))
    revise_idx = len(steps)
    steps.append(PlannedStep(title="Audit every citation and claim against the evidence", agent_id="research",
                             kind="tool", tool="research.audit", arguments={"from_step": revise_idx}))
    plan = MissionPlan(title=_title(objective), steps=steps, planner="research-pipeline",
                       assumptions=[f"Years {scope.year_from or 'any'}-{scope.year_to or 'any'}, target "
                                    f"{scope.target} sources, {scope.style.upper()} style.",
                                    "Only search terms leave this computer. Abstracts are read, not full texts."])
    plan.acceptance = default_acceptance(plan)
    plan.acceptance += [
        Criterion(id="r1", description=f"At least {scope.target} usable sources were found and verified",
                  check="research_min_sources", value=scope.target),
        Criterion(id="r2", description="No citation outside the verified sources survived the audit",
                  check="research_audit_passed"),
        Criterion(id="r3", description="Claims are cited, the verified sources are used and every section is there",
                  check="research_quality_passed"),
    ]
    return plan


def market_plan(objective: str, checkpoint: bool) -> MissionPlan:
    """Market & World Intelligence: sourced findings first, an answer that may only use them, then an
    audit that rejects unsupported numbers and citations (see backend/market/mission.py)."""
    from backend.market.mission import DRAFT_INSTRUCTIONS, classify
    steps = [PlannedStep(title="Gather verified news, market data and analysis", agent_id="research", kind="tool",
                         tool="market.gather", arguments={"question": objective[:600]})]
    if checkpoint:
        steps.append(PlannedStep(title="Checkpoint: review the findings before the answer is written",
                                 agent_id="executive", kind="approval", instructions="Check market/findings.json."))
    steps.append(PlannedStep(title="Answer using only the sourced findings", agent_id="research", kind="draft",
                             instructions=DRAFT_INSTRUCTIONS))
    draft_idx = len(steps)
    steps.append(PlannedStep(title="Audit every number and citation against the findings", agent_id="research",
                             kind="tool", tool="market.audit", arguments={"from_step": draft_idx}))
    plan = MissionPlan(title=_title(objective), steps=steps, planner="market-intelligence",
                       assumptions=[f"Question type: {classify(objective)}.",
                                    "Research and decision support only: no trading, no personalised advice.",
                                    "Only plain requests go to the enabled news and data sources."])
    plan.acceptance = default_acceptance(plan)
    plan.acceptance.append(Criterion(id="m1", description="Every number and citation in the answer is backed by a sourced finding",
                                     check="step_done", step=len(steps)))
    return plan


def make_plan(router, registry: AgentRegistry, objective: str, kind: str, checkpoint: bool) -> MissionPlan:
    if is_website_mission(objective):
        return website_plan(objective, checkpoint)
    if kind in ("build", "general", "create") and is_product_site(objective):
        return landing_plan(objective, checkpoint)
    if kind in ("research", "general") and is_academic_research(objective):
        return research_plan(objective, checkpoint)
    from backend.market.mission import classify as market_intent
    if kind in ("research", "analyze", "general") and market_intent(objective):
        return market_plan(objective, checkpoint)
    if kind == "general":
        kind = infer_kind(objective)
    return model_plan(router, registry, objective, kind, checkpoint) or \
        template_plan(registry, objective, kind, checkpoint)


# ---- Creation Studio: real files for "as a Word document / spreadsheet / slides" ---------------
FORMATS = [
    ("slides.create", re.compile(r"\b(?:power ?point|pptx|slides?|slide deck|deck|presentation)\b", re.I),
     "Write it as Markdown slides: a '# Deck title' line, then each slide as '## Slide title' with 2 to 6 "
     "short '- ' bullets (under 160 characters each) and optional '> ' speaker notes. Every slide needs content."),
    ("sheet.create", re.compile(r"\b(?:excel|xlsx|spreadsheet|workbook|google sheet)\b", re.I),
     "Write it as Markdown tables, one per sheet, each under a '## Sheet name' heading. The first row is the "
     "header. Put formulas in cells as Excel formulas starting with '=' (for example =SUM(B2:B6)); only use "
     "cells that exist in the same table, and never sum text cells."),
    ("doc.create", re.compile(r"\b(?:word document|word doc|docx|\.doc\b|as a document|ms word)\b", re.I),
     "Write it as a Markdown document: '# Title', then '## ' sections, each with real content (paragraphs, "
     "'- ' bullets or Markdown tables). No placeholders."),
]


def add_file_step(plan: MissionPlan, objective: str) -> MissionPlan:
    """If you asked for a Word, Excel or PowerPoint file, the final draft is written in the matching
    Markdown shape and a tool step turns it into the file and checks it; a failed check sends the
    draft back for repair (at most twice)."""
    last = final_step(plan)
    if not last or any(st.tool in {f[0] for f in FORMATS} for st in plan.steps):
        return plan
    hit = next((f for f in FORMATS if f[1].search(objective)), None)
    if not hit:
        return plan
    tool, _, shape = hit
    steps = list(plan.steps)
    fin = steps[last - 1]
    steps[last - 1] = fin.model_copy(update={"instructions": (fin.instructions + "\n" + shape).strip()[:2000]})
    agent = "developer" if tool == "sheet.create" and fin.agent_id == "developer" else "executive"
    file_step = PlannedStep(title={"slides.create": "Make the PowerPoint deck and check every slide",
                                   "sheet.create": "Make the Excel workbook and check every formula",
                                   "doc.create": "Make the Word document and check it"}[tool],
                            agent_id=agent, kind="tool", tool=tool,
                            arguments={"from_step": last, "name": plan.title[:60]},
                            repair_from=last, max_repairs=2)
    verify_at = len(steps) - 1 if steps[-1].kind == "verify" else len(steps)
    steps.insert(verify_at, file_step)
    new = plan.model_copy(update={"steps": steps})
    new.acceptance = [*plan.acceptance, Criterion(id="f1", description="The file was made and passed its checks",
                                                  check="tool_passed", step=verify_at + 1)]
    return new

# ---- Website builder playbook for products (SaaS landing page, portfolio) ------------------------
BUILD_LANDING = """Output ONE complete HTML document inside a ```html code block and nothing else.
Rules: inline <style> only; no JavaScript; no external fonts, images or stylesheets (use colour, gradients,
CSS shapes or emoji). Mobile-first and responsive: <meta name="viewport" content="width=device-width,
initial-scale=1">, max-width containers, nothing wider than the screen, text at least 14px, a <title>.
Sections with ids: hero (product name, one-line value proposition, a primary call-to-action link to #pricing
or #contact), features (3 to 6), how-it-works, pricing (or 'Free while in beta'), faq, contact (a mailto: link
only if the brief gives an address, otherwise say how to get in touch). A top nav linking to the sections.
Every in-page link must point to an id that exists. Use only facts from the brief; never invent customers,
testimonials, numbers or awards. No forms. No placeholders like TODO or lorem ipsum."""

PRODUCT_SITE_RE = re.compile(r"\b(?:landing page|web ?site|web ?page|portfolio site|homepage|home page)\b", re.I)


def is_product_site(objective: str) -> bool:
    return bool(PRODUCT_SITE_RE.search(objective)) and not is_website_mission(objective)


def landing_plan(objective: str, checkpoint: bool) -> MissionPlan:
    """Brief -> build -> save -> check links and phone/laptop layout (repairs the build on failure) ->
    package. AURA never publishes: you get a preview and a zip."""
    steps = [PlannedStep(title="Product brief: audience, value proposition, sections and tone", agent_id="founder",
                         kind="analyse", instructions="Short brief from the objective only. List the sections, the "
                         "one-line value proposition and every fact that is known. Mark anything unknown as unknown; "
                         "never invent customers, prices or numbers.")]
    if checkpoint:
        steps.append(PlannedStep(title="Checkpoint: confirm the brief before building", agent_id="executive",
                                 kind="approval", instructions="Check the brief."))
    steps.append(PlannedStep(title="Build the complete page", agent_id="developer", kind="draft",
                             instructions=BUILD_LANDING))
    build_idx = len(steps)
    steps.append(PlannedStep(title="Save the website files", agent_id="developer", kind="tool", tool="site.build",
                             arguments={"from_step": build_idx}))
    steps.append(PlannedStep(title="Test links and phone/laptop layout with screenshots", agent_id="developer",
                             kind="tool", tool="site.check", arguments={}, repair_from=build_idx, max_repairs=2))
    steps.append(PlannedStep(title="Your review: look at the preview before it is packaged", agent_id="executive",
                             kind="approval", instructions="Open the preview on the Missions page. Approve to get "
                             "the zip, or tell the mission what to change."))
    steps.append(PlannedStep(title="Package the site for you to publish", agent_id="developer", kind="tool",
                             tool="site.package", arguments={}))
    plan = MissionPlan(title=_title(objective), steps=steps, planner="landing-template",
                       assumptions=["AURA does not publish anything; you get a preview and a zip to deploy yourself."])
    plan.acceptance = default_acceptance(plan)
    check_idx = next(i for i, st in enumerate(plan.steps, 1) if st.tool == "site.check")
    plan.acceptance.append(Criterion(id="c6", description="The website passed link and phone/laptop layout checks",
                                     check="step_done", step=check_idx))
    return plan