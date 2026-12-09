"""Research Agent: Literature reviews, research gaps, paper analysis, citations and experiment planning."""
from backend.agents.base import AgentProfile

PROFILE = AgentProfile(
    id='research',
    name='Research Agent',
    category='Education',
    description='Literature reviews, research gaps, paper analysis, citations and experiment planning.',
    keywords=["research", "paper", "papers", "literature", "citation", "journal", "arxiv", "experiment", "hypothesis", "thesis", "publication", "review", "dataset", "methodology", "survey"],
    capabilities=["Summarise papers", "Find research gaps", "Format citations", "Plan experiments"],
    allowed_tools=["filesystem.search", "browser.search", "tasks.create_draft", "browser.fetch", "browser.render", "files.read", "research.discover", "research.audit", "market.gather", "market.audit"],
)
