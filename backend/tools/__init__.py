"""Tool catalogue. Tools describe what an agent may do; the approval broker decides whether it may."""
from __future__ import annotations

from dataclasses import asdict, dataclass

from backend.approvals.policies import get_policy


@dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str
    implemented: bool

    def describe(self) -> dict:
        from backend.tools.runtime import EXECUTORS, executable
        p = get_policy(self.name)
        d = asdict(self)
        if self.name in EXECUTORS or self.name in ("email.send", "github.modify", "calendar.create_event"):
            d["implemented"] = executable(self.name) or d["implemented"]
        return {**d, "label": p.label, "permission": p.permission.value, "risk": p.risk}


TOOLS: list[ToolSpec] = [
    ToolSpec("filesystem.search", "Search files in AURA's documents folder and folders you added.", True),
    ToolSpec("files.read", "Read a text file inside an allowed folder.", True),
    ToolSpec("files.list", "List a folder inside an allowed folder.", True),
    ToolSpec("files.write", "Write a file inside an allowed folder (after approval; old copy kept in trash).", True),
    ToolSpec("files.delete", "Move a file to AURA's trash (after approval; recoverable).", True),
    ToolSpec("terminal.execute", "Run an allowlisted command (python, node, npm test, git status...) in an allowed "
             "folder, after approval. No shell, no installs, no push.", True),
    ToolSpec("browser.fetch", "Read a public web page (after approval). Content is untrusted data.", True),
    ToolSpec("browser.render", "Open a page in AURA's private Chromium with JavaScript and read it (after "
             "approval). Fresh profile, no logins, local addresses blocked. Needs scripts\\setup_browser.ps1.", True),
    ToolSpec("site.build", "Turn a drafted page into site/index.html in the mission folder (scripts removed).", True),
    ToolSpec("site.check", "Check a website offline: links, alt text, viewport, and phone/laptop layout with "
             "screenshots.", True),
    ToolSpec("site.package", "Zip a website after the owner-approval checkpoint, for you to publish.", True),
    ToolSpec("project.detect", "See how a project in an allowed folder is installed, run, built and tested.", True),
    ToolSpec("project.run", "Run a project profile (install, dev, build, test, preview) after approval; dev servers "
             "keep running with their output logged.", True),
    ToolSpec("browser.test", "Click, type and check text in your own app (a server AURA started) and report console "
             "errors, page errors and failed requests.", True),
    ToolSpec("doc.create", "Turn a drafted step into a Word document and check it.", True),
    ToolSpec("sheet.create", "Turn drafted tables into an Excel workbook and check every formula.", True),
    ToolSpec("slides.create", "Turn a drafted outline into a PowerPoint deck and check every slide.", True),
    ToolSpec("project.logs", "Read the output of a process AURA started.", True),
    ToolSpec("project.stop", "Stop a process AURA started.", True),
    ToolSpec("desktop.open", "Open a file or link with your default app (after approval).", True),
    ToolSpec("memory.search", "Search past conversations and saved memories.", True),
    ToolSpec("tasks.create_draft", "Create a task in AURA's local task list.", True),
    ToolSpec("email.create_draft", "Write an email draft inside the conversation (never sent).", True),
    ToolSpec("code.generate_sandbox", "Generate code as text.", True),
    ToolSpec("audit.read", "Read AURA's activity log.", True),
    ToolSpec("mission.checkpoint", "Pause a mission for your approval.", True),
    ToolSpec("documents.summarise", "Summarise a local document.", False),
    ToolSpec("browser.search", "Web search engine connector (not connected).", False),
    ToolSpec("calendar.read", "Read Google Calendar (not connected).", False),
    ToolSpec("calendar.create_event", "Create a calendar event as an .ics file opened in your calendar app "
             "(after approval).", True),
    ToolSpec("email.send", "Send an email from your connected mailbox (after approval, exact content shown).", True),
    ToolSpec("email.read", "Read your connected inbox (read-only; content is untrusted).", True),
    ToolSpec("github.read", "Read issues and pull requests in repositories you listed.", True),
    ToolSpec("github.modify", "Open, comment on or close issues in repositories you listed (after approval). "
             "Never pushes or merges.", True),
    ToolSpec("forms.submit", "Submit an application form (no executor: approval is recorded only).", False),
    ToolSpec("payments.purchase", "Make a purchase (never automated).", False),
]


def catalogue() -> list[dict]:
    return [t.describe() for t in TOOLS]
