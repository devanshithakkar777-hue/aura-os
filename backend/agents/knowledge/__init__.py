"""Knowledge Agent: Documents, memory, search and retrieval across AURA's local knowledge."""
from backend.agents.base import AgentProfile

PROFILE = AgentProfile(
    id='knowledge',
    name='Knowledge Agent',
    category='Personal operations',
    description="Documents, memory, search and retrieval across AURA's local knowledge.",
    keywords=["document", "documents", "notes", "note", "remember", "memory", "search", "find", "file", "files", "pdf", "knowledge", "recall", "what did i"],
    capabilities=["Search local documents", "Recall past conversations", "Organise notes"],
    allowed_tools=["filesystem.search", "memory.search", "files.delete", "files.read", "files.list", "files.write", "doc.create", "sheet.create", "slides.create"],
)
