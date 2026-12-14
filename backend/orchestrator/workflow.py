"""Turn workflow helpers: detect tasks, sensitive actions and spoken approval decisions.

Everything detected here is checked by the approval broker before anything happens.
"""
from __future__ import annotations

import re

from backend.orchestrator.state import DetectedAction

WEEKDAYS = "monday|tuesday|wednesday|thursday|friday|saturday|sunday"
DUE = re.compile(rf"\b(?:due|by|before|on)\s+(today|tomorrow|tonight|next week|{WEEKDAYS}|\d{{1,2}}(?:st|nd|rd|th)?\s+\w+|\d{{4}}-\d{{2}}-\d{{2}})\b", re.I)
EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")

TASK_PATTERNS = [
    re.compile(r"\badd\s+(?:a\s+)?task(?:\s+to)?[:\s]+(?P<t>.+)", re.I),
    re.compile(r"\b(?:create|make)\s+a\s+task\s+(?:to\s+|for\s+)?(?P<t>.+)", re.I),
    re.compile(r"\bremind me to\s+(?P<t>.+)", re.I),
    re.compile(r"\b(?:todo|to-do)[:\s]+(?P<t>.+)", re.I),
    re.compile(r"\badd\s+(?P<t>(?!it\b|this\b|that\b).+?)\s+to\s+my\s+(?:tasks|task list|to-?do(?: list)?)", re.I),
]
ADD_IT = re.compile(r"\badd\s+(?:it|this|that)\s+to\s+my\s+(?:tasks|task list|to-?do(?: list)?)", re.I)

NEGATED_SEND = re.compile(r"\b(?:don'?t|do not|not yet|never|without)\s+(?:\w+\s+){0,2}send", re.I)

SENSITIVE = [
    ("email.send", re.compile(r"\bsend\b.*\b(?:email|mail|message|reply)\b|\b(?:email|mail)\b.*\bsend\b|\bsend it\b", re.I),
     "Send an email"),
    ("forms.submit", re.compile(r"\bsubmit\b.*\b(?:application|form)\b|\bapply\s+(?:to|for)\b.*\bfor me\b", re.I),
     "Submit an application"),
    ("github.modify", re.compile(r"\b(?:push|merge|commit|force[- ]push|delete branch)\b.*\b(?:github|repo|repository|branch|main)\b", re.I),
     "Modify a GitHub repository"),
    ("files.delete", re.compile(r"\b(?:delete|remove|erase|wipe)\b.*\b(?:file|files|folder|directory|documents?)\b", re.I),
     "Delete files"),
    ("payments.purchase", re.compile(r"\b(?:buy|purchase|order|pay for|subscribe to)\b", re.I),
     "Make a purchase"),
    ("terminal.execute", re.compile(r"\b(?:run|execute)\b.*\b(?:command|script|terminal|powershell|cmd)\b", re.I),
     "Execute a terminal command"),
    ("browser.fetch", re.compile(r"\b(?:read|open|fetch|look at|summari[sz]e|check)\b.*https?://", re.I),
     "Read a web page"),
    ("calendar.create_event", re.compile(r"\b(?:schedule|book|add)\b.*\b(?:meeting|event|call)\b.*\b(?:calendar|invite)\b", re.I),
     "Create a calendar event"),
]

APPROVE = re.compile(r"^\s*(?:yes[,!.\s]*)?(?:i\s+)?(?:approve|approved|confirm|go ahead|do it)\b", re.I)
REJECT = re.compile(r"^\s*(?:no[,!.\s]*)?(?:i\s+)?(?:reject|rejected|deny|cancel|don'?t do it|stop)\b", re.I)


def _clean(title: str) -> str:
    title = re.split(r"(?<=[.!?])\s", title.strip(), maxsplit=1)[0]
    return title.strip(" .!?\"'")[:200]


def _due(text: str) -> str | None:
    m = DUE.search(text)
    return m.group(1).lower() if m else None


def detect_tasks(message: str) -> list[DetectedAction]:
    found: list[DetectedAction] = []
    if ADD_IT.search(message):
        before = message[: ADD_IT.search(message).start()].strip()  # type: ignore[union-attr]
        sentences = [s for s in re.split(r"(?<=[.!?])\s+", before) if s.strip()]
        if sentences:
            title = sentences[-1].strip(" .!?")
            title = re.sub(r"^(?:i\s+have|i've got|there is|there's)\s+(?:an?\s+)?", "", title, flags=re.I)
            found.append(DetectedAction(tool="tasks.create_draft", summary=title[:1].upper() + title[1:200],
                                        arguments={"due_date": _due(before)}))
        return found
    for pat in TASK_PATTERNS:
        m = pat.search(message)
        if m:
            title = _clean(m.group("t"))
            if title:
                found.append(DetectedAction(tool="tasks.create_draft", summary=title[:1].upper() + title[1:],
                                            arguments={"due_date": _due(message)}))
            break
    return found


QUOTED = re.compile(r"`([^`]{1,500})`|\"([^\"]{1,500})\"")
URL = re.compile(r"https?://[^\s<>\"')]+")
EXECUTABLE_FROM_CHAT = {"terminal.execute", "files.delete", "browser.fetch"}


def _exact_args(tool: str, message: str) -> dict | None:
    """Executable tools need exact arguments from you: a command or path in `backticks` or
    "quotes", or a full link. Without them AURA asks instead of guessing."""
    quoted = next((a or b for a, b in QUOTED.findall(message)), None)
    if tool == "terminal.execute":
        return {"command": quoted} if quoted else None
    if tool == "files.delete":
        return {"path": quoted} if quoted else None
    if tool == "browser.fetch":
        m = URL.search(message)
        return {"url": m.group(0).rstrip(".,")} if m else None
    return {}


def detect_sensitive(message: str) -> list[DetectedAction]:
    found: list[DetectedAction] = []
    for tool, pat, label in SENSITIVE:
        if tool == "email.send" and NEGATED_SEND.search(message):
            continue
        if pat.search(message):
            args: dict = {"request": message[:500]}
            if tool in EXECUTABLE_FROM_CHAT:
                exact = _exact_args(tool, message)
                args = exact if exact is not None else {"request": message[:500], "incomplete": True}
            emails = EMAIL.findall(message)
            if emails and tool == "email.send":
                args["recipients"] = emails
            found.append(DetectedAction(tool=tool, summary=f"{label}: {message[:160]}", arguments=args))
    return found


def detect_approval_reply(message: str) -> str | None:
    """Return 'approve' or 'reject' if the whole message is a short spoken/typed decision."""
    if len(message.split()) > 8:
        return None
    if REJECT.search(message):
        return "reject"
    if APPROVE.search(message):
        return "approve"
    return None


MISSION_RE = re.compile(
    r"^\s*(?:hey aura[,!]?\s*)?(?:please\s+)?(?:start|begin|launch|create|run)\s+(?:a\s+|new\s+|a new\s+)?"
    r"(?:(research|build|create|automate|analy[sz]e|plan|execute|learn)\s+)?mission\s*(?:to|for|:|on|about)?\s+(.{5,})",
    re.I | re.S)


LIT_REVIEW_RE = re.compile(
    r"^\s*(?:hey aura[,!]?\s*)?(?:please\s+)?(?:can you\s+)?(?:write|do|conduct|prepare|produce|create|give me|make)\b"
    r".{0,80}\b(?:literature review|systematic review|scoping review|survey of (?:the )?literature)\b|"
    r"\b\d{1,3}\s+(?:real|verified|peer[- ]reviewed)\s+(?:verified\s+)?(?:sources|papers|references|citations)\b",
    re.I | re.S)


def detect_mission(message: str) -> tuple[str, str] | None:
    """'Start a mission to research X' -> ("research"|"general", objective). Typed and spoken alike.
    A literature-review request is always a research mission: answering it from model memory is how
    fabricated citations happen."""
    m = MISSION_RE.match(message)
    if not m:
        if LIT_REVIEW_RE.search(message) and len(message) < 1200:
            return "research", message.strip().rstrip(".")
        return None
    kind = (m.group(1) or "general").lower().replace("analyse", "analyze")
    return kind, m.group(2).strip().rstrip(".")


# ---- Computer use: open apps and projects (low risk; checked by the broker) -----------------------
OPEN_IN_RE = re.compile(r"^\s*(?:hey aura[,!]?\s*)?(?:please\s+)?(?:can you\s+)?(?:open|launch|start)\s+(?:up\s+)?"
                        r"(?:the\s+|my\s+)?(?P<target>.+?)(?:\s+(?:project|repo|repository|folder))?"
                        r"\s+(?:in|with|using)\s+(?:the\s+|my\s+)?(?P<app>[\w .+-]{2,40}?)\s*[.!]?\s*$", re.I)
# "Open Claude Code in the AURA project": the app comes first and the project is named as one
APP_IN_PROJECT_RE = re.compile(r"^\s*(?:hey aura[,!]?\s*)?(?:please\s+)?(?:can you\s+)?(?:open|launch|start)\s+(?:up\s+)?"
                               r"(?:the\s+|my\s+)?(?P<app>[\w .+-]{2,40}?)\s+(?:in|for|on|inside)\s+(?:the\s+|my\s+)?"
                               r"(?P<target>[\w .+-]{1,40}?)\s+(?:project|repo|repository|folder)\s*[.!]?\s*$", re.I)
OPEN_RE = re.compile(r"^\s*(?:hey aura[,!]?\s*)?(?:please\s+)?(?:can you\s+)?(?:open|launch|start)\s+(?:up\s+)?"
                     r"(?:the\s+|my\s+)?(?P<target>[\w .+-]{2,40}?)(?:\s+(?:app|application|project|repo|folder))?"
                     r"\s*[.!]?\s*$", re.I)
ALIAS_RE = re.compile(r"^\s*when i say\s+[\"']?(?P<alias>[\w .+-]{1,40}?)[\"']?\s*,?\s+i mean\s+"
                      r"(?:the\s+(?:project|folder)\s+(?:in|at)\s+)?[\"'`]?(?P<path>(?:[A-Za-z]:[\\/]|/|~)[^\"'`]+?)[\"'`]?\s*\.?\s*$",
                      re.I)
NOT_APPS = {"mission", "a mission", "new mission", "a new mission", "a task", "it", "this", "that"}


def detect_desktop(message: str) -> dict | None:
    """'Open AURA in VS Code' -> {'action': 'open', 'target': 'AURA', 'app': 'VS Code'};
    'When I say AURA, I mean C:\\path' -> {'action': 'alias', ...}. Missions and links are left alone."""
    m = ALIAS_RE.match(message)
    if m:
        return {"action": "alias", "alias": m.group("alias").strip(), "path": m.group("path").strip()}
    if re.search(r"https?://|\bmission\b", message, re.I):
        return None
    m = APP_IN_PROJECT_RE.match(message)
    if m and m.group("app").strip().lower() not in NOT_APPS:
        return {"action": "open", "target": m.group("target").strip(), "app": m.group("app").strip()}
    m = OPEN_IN_RE.match(message)
    if m and m.group("target").strip().lower() not in NOT_APPS:
        return {"action": "open", "target": m.group("target").strip(), "app": m.group("app").strip()}
    m = OPEN_RE.match(message)
    if m and m.group("target").strip().lower() not in NOT_APPS:
        return {"action": "open", "target": m.group("target").strip(), "app": None}
    return None


# ---- Steering missions from chat ------------------------------------------------------------------------
MISSION_CONTROL_RE = re.compile(r"^\s*(?:hey aura[,!]?\s*)?(?:please\s+)?(?P<verb>stop|cancel|abort|retry|resume|restart)"
                                r"\s+(?:the\s+|this\s+|my\s+|that\s+)?(?:current\s+|last\s+)?mission\b\s*[.!]?\s*$", re.I)


MISSION_STEER_RE = re.compile(r"^\s*(?:hey aura[,!]?\s*)?(?:please\s+)?(?:(?:tell|update|ask)\s+(?:the\s+|this\s+|my\s+)?"
                              r"mission\s*(?:to\b|:|,)?|mission\s*:|for\s+the\s+mission\s*[:,])\s*(?P<text>\S.*)$",
                              re.I | re.S)


def detect_mission_steer(message: str) -> str | None:
    """'tell the mission to make it darker' / 'mission: use a blue theme' -> the instruction."""
    m = MISSION_STEER_RE.match(message)
    return m.group("text").strip() if m else None


def detect_mission_control(message: str) -> str | None:
    """'stop the mission' -> 'cancel'; 'retry the mission' -> 'retry'."""
    m = MISSION_CONTROL_RE.match(message)
    if not m:
        return None
    return "cancel" if m.group("verb").lower() in ("stop", "cancel", "abort") else "retry"

