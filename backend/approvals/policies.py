"""Permission classification for every action an agent can propose.

AUTOMATIC  - runs without asking (scoped, local, reversible).
APPROVAL   - goes to the approval queue and runs only after you approve. Email and GitHub run
             only once you connected them yourself (Milestone 6); forms and payments have no
             executor, so approving them records the decision only.
RESTRICTED - approval plus a high-risk flag (terminal commands).
CONNECTION - read access to an account: blocked until you connect it, then automatic (read-only).
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class Permission(str, Enum):
    AUTOMATIC = "automatic"
    APPROVAL = "approval"
    RESTRICTED = "restricted"
    CONNECTION = "connection"


@dataclass(frozen=True)
class ActionPolicy:
    tool: str
    label: str
    permission: Permission
    risk: str  # low | medium | high


POLICIES: dict[str, ActionPolicy] = {p.tool: p for p in [
    ActionPolicy("filesystem.search", "Search local files", Permission.AUTOMATIC, "low"),
    ActionPolicy("memory.search", "Search AURA memory", Permission.AUTOMATIC, "low"),
    ActionPolicy("documents.summarise", "Summarise documents", Permission.AUTOMATIC, "low"),
    ActionPolicy("code.generate_sandbox", "Generate code in sandbox", Permission.AUTOMATIC, "low"),
    ActionPolicy("tasks.create_draft", "Create task", Permission.AUTOMATIC, "low"),
    ActionPolicy("email.create_draft", "Create email draft", Permission.AUTOMATIC, "low"),
    ActionPolicy("audit.read", "Read audit log", Permission.AUTOMATIC, "low"),
    ActionPolicy("browser.search", "Web research", Permission.CONNECTION, "low"),
    ActionPolicy("calendar.read", "Read calendar", Permission.CONNECTION, "low"),
    ActionPolicy("email.read", "Read your inbox (read-only)", Permission.CONNECTION, "low"),
    ActionPolicy("github.read", "Read GitHub issues and pull requests", Permission.CONNECTION, "low"),
    ActionPolicy("calendar.create_event", "Create calendar event", Permission.APPROVAL, "medium"),
    ActionPolicy("email.send", "Send email", Permission.APPROVAL, "high"),
    ActionPolicy("forms.submit", "Submit application", Permission.APPROVAL, "high"),
    ActionPolicy("github.modify", "Open, comment on or close a GitHub issue", Permission.APPROVAL, "high"),
    ActionPolicy("files.delete", "Move files to AURA's trash", Permission.APPROVAL, "high"),
    ActionPolicy("payments.purchase", "Make a purchase", Permission.APPROVAL, "high"),
    ActionPolicy("terminal.execute", "Execute terminal command", Permission.RESTRICTED, "high"),
    ActionPolicy("accounts.access", "Access private account", Permission.CONNECTION, "high"),
    ActionPolicy("mission.checkpoint", "Approve mission checkpoint", Permission.APPROVAL, "medium"),
    ActionPolicy("files.read", "Read a local file", Permission.AUTOMATIC, "low"),
    ActionPolicy("files.list", "List a local folder", Permission.AUTOMATIC, "low"),
    ActionPolicy("files.write", "Write a local file", Permission.APPROVAL, "medium"),
    ActionPolicy("browser.fetch", "Open a web page (read-only)", Permission.APPROVAL, "low"),
    ActionPolicy("browser.render", "Open a web page in AURA's private browser with JavaScript (read-only)",
                 Permission.APPROVAL, "low"),
    # Sends only search terms to free scholarly indexes (Crossref, OpenAlex, Semantic Scholar, arXiv).
    # Requested by Devanshi (Research Intelligence 2.0). Sensitive objectives are refused by the planner.
    ActionPolicy("research.discover", "Search scholarly databases and verify sources (search terms only)",
                 Permission.AUTOMATIC, "low"),
    ActionPolicy("research.audit", "Check a research draft against its verified sources (offline)",
                 Permission.AUTOMATIC, "low"),
    # Market & World Intelligence (Devanshi, 2026-12-09): read-only news/market research; the enabled
    # news feeds receive only plain requests. No trading or brokerage tool exists.
    ActionPolicy("market.gather", "Gather verified market news and analysis for a question (read-only)",
                 Permission.AUTOMATIC, "low"),
    ActionPolicy("market.audit", "Check a market answer against its sourced findings (offline)",
                 Permission.AUTOMATIC, "low"),
    ActionPolicy("site.build", "Build a website inside the mission folder", Permission.AUTOMATIC, "low"),
    ActionPolicy("site.check", "Check a website (links, phone and laptop layout) offline", Permission.AUTOMATIC, "low"),
    ActionPolicy("site.package", "Zip an approved website for you to publish", Permission.AUTOMATIC, "low"),
    ActionPolicy("desktop.open", "Open a file or link on your desktop", Permission.APPROVAL, "medium"),
    # Her risk tiers (2026-12-08): opening apps and known project folders is low risk and automatic.
    # Typing into apps, clicking and anything consequential will be separate tools that need approval.
    # P2-2: fixed project profiles only (install, dev, build, test, preview), never free text.
    ActionPolicy("project.detect", "See how a project is run (read package.json)", Permission.AUTOMATIC, "low"),
    ActionPolicy("project.run", "Run a project command (install, dev server, build, test, preview)",
                 Permission.RESTRICTED, "high"),
    ActionPolicy("project.logs", "Read the output of a process AURA started", Permission.AUTOMATIC, "low"),
    ActionPolicy("browser.test", "Test your own app in AURA's browser (only servers AURA started)",
                 Permission.AUTOMATIC, "low"),
    ActionPolicy("doc.create", "Make a Word document in the mission folder", Permission.AUTOMATIC, "low"),
    ActionPolicy("sheet.create", "Make an Excel workbook in the mission folder (formulas checked)",
                 Permission.AUTOMATIC, "low"),
    ActionPolicy("slides.create", "Make a PowerPoint deck in the mission folder", Permission.AUTOMATIC, "low"),
    ActionPolicy("project.stop", "Stop a process AURA started", Permission.AUTOMATIC, "low"),
    ActionPolicy("desktop.launch", "Open an app, or a registered project folder in an app", Permission.AUTOMATIC, "low"),
]}


def get_policy(tool: str) -> ActionPolicy:
    """Unknown tools are treated as restricted: deny by default, never auto-run."""
    return POLICIES.get(tool) or ActionPolicy(tool, tool, Permission.RESTRICTED, "high")


def requires_approval(tool: str) -> bool:
    return get_policy(tool).permission in (Permission.APPROVAL, Permission.RESTRICTED)


# ---- approvals by action type -------------------------------------------------------------
# Every tool belongs to one action class. You can set a rule per class in Security Centre:
# "ask" (default), "auto" (only for read and write, and never for high-risk tools) or "block".
# send, publish, purchase, delete and privileged can never be set to run without asking.
ACTION_CLASSES = ("read", "write", "send", "publish", "purchase", "delete", "privileged", "checkpoint")
RELAXABLE = {"read", "write"}
_CLASS: dict[str, str] = {
    "files.write": "write", "site.build": "write", "doc.create": "write", "sheet.create": "write",
    "slides.create": "write", "site.package": "write", "tasks.create_draft": "write",
    "email.create_draft": "write", "code.generate_sandbox": "write", "calendar.create_event": "write",
    "email.send": "send", "forms.submit": "send",
    "github.modify": "publish",
    "payments.purchase": "purchase",
    "files.delete": "delete",
    "terminal.execute": "privileged", "project.run": "privileged", "project.stop": "write", "desktop.open": "privileged", "desktop.launch": "privileged",
    "accounts.access": "privileged",
    "mission.checkpoint": "checkpoint",
}
CLASS_LABEL = {"read": "Read (look, never change)", "write": "Write (create or change your files; undoable)",
               "send": "Send (email, forms: leaves your computer)", "publish": "Publish (public or shared posts)",
               "purchase": "Purchase (spends money)", "delete": "Delete (moves to trash)",
               "privileged": "Privileged (commands, opening apps, account access)",
               "checkpoint": "Mission checkpoints"}


def action_class(tool: str) -> str:
    if tool in _CLASS:
        return _CLASS[tool]
    if tool in POLICIES:
        return "read"
    return "privileged"  # unknown tools: strictest class
