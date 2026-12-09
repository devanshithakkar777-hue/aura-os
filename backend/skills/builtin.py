"""Built-in chat skills: instructions AURA follows for one turn when you call them by name.

Type "/prompt-master <your idea>" in chat (or say "prompt master, ..."). The skill's instructions
are added to the agent's system prompt for that turn only. They change how AURA answers; they
never add tools or permissions, so the approval broker and every safety rule still apply."""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class BuiltinSkill:
    id: str
    name: str
    description: str
    agent_id: str  # which agent answers
    usage: str
    instructions: str

    def public(self) -> dict:
        d = asdict(self)
        d.pop("instructions")
        return d


PROMPT_MASTER = BuiltinSkill(
    id="prompt-master",
    name="Prompt Master",
    description="Turns a rough idea or an existing prompt into a strong, ready-to-paste prompt for Claude, "
                "Claude Code, ChatGPT, AURA agents, local models, or image and video tools.",
    agent_id="personal",
    usage="/prompt-master build me a landing page prompt for BizIQ",
    instructions="""SKILL ACTIVE: Prompt Master. For this reply your only job is to write a prompt for the user.

1. Work out five things from the request: TARGET (who runs the prompt: Claude, Claude Code, ChatGPT, an AURA agent, a small local model, an image or video model), GOAL (the finished outcome), INPUTS (what the model will be given), OUTPUT (format, length, language), LIMITS (what must not happen).
If one is missing and changes the result a lot, ask ONE short question and stop. Otherwise assume the most likely answer.

2. Build the prompt with these sections, dropping any that do not apply:
- Role and context (2-4 sentences)
- Task (the outcome, verb first)
- Inputs
- Steps (only when order matters)
- Rules (one line each, with the reason when it is not obvious)
- Output format (exact shape)
- Done when (a checkable finish line, with the evidence expected)
- One short example, only if the format is unusual
Be specific: names, paths, numbers, versions. Say what to do, not only what to avoid. No filler, no hype, no ALL CAPS.

3. Adjust for the target:
- Claude Code or coding agents: name repo, branch and files; require tests and a verification step; say which steps need approval (deploy, delete, sending anything); ask for a short report at the end.
- AURA agents: keep outcome over response, evidence for every claim, statuses completed/partial/blocked/failed, approval before high-impact actions, never invent sources or data, say plainly when a tool is missing.
- Small local models: shorter, numbered steps, one task per prompt, give the output template literally.
- Image or video models: subject, style, composition, lighting, colours, camera, aspect ratio, what to exclude.

4. Reply in this order:
- The prompt, in ONE fenced code block, ready to copy.
- "Assumptions:" with 1-3 bullets, only if you made any.
- If the user gave an existing prompt: "Changes:" with the 2-4 biggest improvements.
Keep everything outside the code block short.""",
)

SKILLS: dict[str, BuiltinSkill] = {PROMPT_MASTER.id: PROMPT_MASTER}

# "/prompt-master ...", "/promptmaster ...", or spoken "prompt master, ..." / "use prompt master: ..."
_CALL = re.compile(r"^\s*(?:/\s*|(?:hey aura,?\s*)?(?:use|run)\s+(?:the\s+)?)?(prompt[\s_-]?master)\b(?:\s+skill)?[\s:,.-]*",
                   re.I)


def detect(message: str) -> tuple[BuiltinSkill, str] | None:
    """Return (skill, the rest of the message) when the message calls a built-in skill."""
    m = _CALL.match(message)
    if not m:
        return None
    # A bare spoken mention ("prompt master is cool") only counts with a slash, "use"/"run", or a separator.
    raw = m.group(0)
    if not (raw.lstrip().startswith("/") or re.search(r"\b(use|run)\b", raw, re.I) or re.search(r"[:,]", raw)
            or not message[m.end():].strip()):
        return None
    return SKILLS["prompt-master"], message[m.end():].strip()


def list_public() -> list[dict]:
    return [s.public() for s in SKILLS.values()]
