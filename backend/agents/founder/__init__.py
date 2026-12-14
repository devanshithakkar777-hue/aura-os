"""Founder Agent: BizIQ, FinAura and other ventures: business strategy, validation and execution."""
from backend.agents.base import AgentProfile

PROFILE = AgentProfile(
    id='founder',
    name='Founder Agent',
    category='Entrepreneurship',
    description='BizIQ, FinAura and other ventures: business strategy, validation and execution.',
    keywords=["startup", "biziq", "finaura", "udaan", "venture", "founder", "business", "customer", "market", "pitch", "investor", "mvp", "product", "validation", "go-to-market", "gtm", "revenue", "competitor"],
    capabilities=["Shape strategy", "Validate ideas", "Plan launches", "Prepare pitches"],
    allowed_tools=["filesystem.search", "tasks.create_draft", "email.create_draft", "browser.fetch", "browser.render", "files.write", "doc.create", "sheet.create", "slides.create"],
)
