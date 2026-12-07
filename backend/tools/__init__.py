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
        p = get_policy(self.name)
        return {**asdict(self), "label": p.label, "permission": p.permission.value, "risk": p.risk}


TOOLS: list[ToolSpec] = [
    ToolSpec("filesystem.search", "Search files inside data/documents (scoped).", True),
    ToolSpec("memory.search", "Search past conversations and saved memories.", True),
    ToolSpec("tasks.create_draft", "Create a task in AURA's local task list.", True),
    ToolSpec("email.create_draft", "Write an email draft inside the conversation (never sent).", True),
    ToolSpec("code.generate_sandbox", "Generate code as text; nothing is run.", True),
    ToolSpec("documents.summarise", "Summarise a local document.", False),
    ToolSpec("audit.read", "Read AURA's activity log.", True),
    ToolSpec("browser.search", "Web research (connector arrives in week 7).", False),
    ToolSpec("calendar.read", "Read Google Calendar (connector arrives in week 7).", False),
    ToolSpec("calendar.create_event", "Create a calendar event.", False),
    ToolSpec("email.send", "Send an email via Gmail.", False),
    ToolSpec("forms.submit", "Submit an application form.", False),
    ToolSpec("github.modify", "Push, merge or edit a GitHub repository.", False),
    ToolSpec("files.delete", "Delete local files.", False),
    ToolSpec("payments.purchase", "Make a purchase.", False),
    ToolSpec("terminal.execute", "Run a terminal command.", False),
]


def catalogue() -> list[dict]:
    return [t.describe() for t in TOOLS]
