"""Intent router: what kind of turn is this, so AURA does the right thing.

"If asked to do, do it; if asked how, explain; if a tool is missing, say so." (her mandate, 9 Dec)

  execution - do the work now (write, draft, summarise, plan...). Multi-step products (a website,
              an app, a dashboard) become a build mission with checks and a receipt.
  guidance  - she asked HOW: explain the steps clearly.
  research  - she asked AURA to FIND live facts (jobs, prices, news, openings). Without a web search
              connector AURA says so first and never passes off instructions as results.
  info      - a question to answer directly.
  chat      - greetings and small talk.
Deterministic and local: no model call, so it is fast, testable and never leaks the message."""
from __future__ import annotations

import re
from dataclasses import dataclass

LEAD = r"^\s*(?:hey aura[,!]?\s*)?(?:ok(?:ay)?[,!]?\s*)?(?:please\s+)?(?:can you\s+|could you\s+|would you\s+|i need you to\s+|i want you to\s+)?(?:please\s+)?"

GUIDANCE_RE = re.compile(r"\b(?:how (?:do|can|should|would) (?:i|we|one)|how to|what(?:'s| is| are) the steps|steps to|"
                         r"teach me|walk me through|guide me|explain how|show me how|what should i do to)\b", re.I)
SMALLTALK_RE = re.compile(r"^\s*(?:hi|hello|hey|hey aura|thanks|thank you|good (?:night|evening|afternoon)|"
                          r"how are you|ok(?:ay)?|cool|great|nice)\b[\s!.?]*$", re.I)
FIND_RE = re.compile(LEAD + r"(?:find|search(?: for)?|look up|look for|get me|fetch|pull up|track down|scan|list)\b", re.I)
LIVE_RE = re.compile(r"\b(?:jobs?|internships?|openings?|vacanc(?:y|ies)|hiring|scholarships?|grants?|fellowships?|"
                     r"hackathons?|competitions?|events?|prices?|rates?|news|latest|today|this week|current|"
                     r"deadlines?|available|near me|in (?:pune|mumbai|bangalore|bengaluru|delhi|india)|"
                     r"remote|stock|listings?|flights?|hotels?|restaurants?)\b", re.I)
PRODUCT_RE = re.compile(LEAD + r"(?:build|create|make|develop|code|set up)\s+(?:me\s+)?(?:a|an|the|my)\s+"
                        r"(?:[\w-]+\s+){0,3}?(?:website|web ?site|landing page|web app|webapp|portfolio site|"
                        r"dashboard app|saas page)\b", re.I)
DO_RE = re.compile(LEAD + r"(?:write|draft|compose|create|make|build|generate|prepare|plan|summari[sz]e|translate|"
                   r"rewrite|edit|fix|convert|outline|design|produce|calculate|compare|analy[sz]e|review|"
                   r"organi[sz]e|schedule|turn|give me|send|book|open)\b", re.I)
QUESTION_RE = re.compile(r"\?\s*$|^\s*(?:what|who|when|where|why|which|is|are|does|do|can|should|will|"
                         r"explain|define|tell me)\b", re.I)


@dataclass(frozen=True)
class Intent:
    kind: str                 # execution | guidance | research | info | chat
    reason: str
    mission_kind: str | None = None  # set when the turn should become a mission

    def note(self, search_connected: bool = False) -> str:
        """Instruction added to the prompt so the answer matches the intent."""
        if self.kind == "execution":
            return ("The person asked you to DO something. Produce the finished result itself (the draft, plan, "
                    "code or summary), complete and ready to use. Do not describe how they could do it. If a "
                    "step needs a tool or account AURA does not have, do everything else and name exactly what "
                    "is missing.")
        if self.kind == "guidance":
            return ("The person asked HOW to do something. Explain the steps clearly in order, with the one "
                    "thing to do first at the top.")
        if self.kind == "research" and not search_connected:
            return ("The person asked you to FIND live information (for example current jobs, prices or "
                    "openings). AURA has no web search connected, so you cannot look it up. Say that plainly "
                    "in the first sentence. Then give only what you know that is useful, clearly marked as "
                    "possibly out of date, and never invent listings, companies, links, prices or dates. End "
                    "with what would let AURA do it: a link to read, or connecting a search provider in Settings.")
        if self.kind == "research":
            return "The person asked you to find live information. Use the search results given; cite each one."
        if self.kind == "info":
            return "Answer the question directly first, then any detail."
        return ""


def classify(message: str) -> Intent:
    t = (message or "").strip()
    if not t:
        return Intent("chat", "empty")
    if SMALLTALK_RE.match(t):
        return Intent("chat", "small talk")
    if GUIDANCE_RE.search(t):
        return Intent("guidance", "asked how")
    if PRODUCT_RE.match(t):
        return Intent("execution", "multi-step product", mission_kind="build")
    if FIND_RE.match(t) and LIVE_RE.search(t):
        return Intent("research", "asked to find live information")
    if DO_RE.match(t):
        return Intent("execution", "asked to do it")
    if FIND_RE.match(t):
        return Intent("research", "asked to find something")
    if QUESTION_RE.search(t):
        return Intent("info", "question")
    return Intent("info", "statement")
