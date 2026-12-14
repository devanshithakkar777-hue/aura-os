"""Finance Agent: Personal budgeting, expense analysis and financial education."""
from backend.agents.base import AgentProfile

PROFILE = AgentProfile(
    id='finance',
    name='Finance Agent',
    category='Entrepreneurship',
    description='Personal budgeting, expense analysis and financial education.',
    keywords=["budget", "expense", "expenses", "money", "spend", "spending", "saving", "savings", "invest", "investment", "finance", "financial", "salary", "stipend", "rupees", "inr", "bill", "purchase", "buy"],
    capabilities=["Build budgets", "Analyse expenses", "Explain financial concepts"],
    allowed_tools=["tasks.create_draft", "payments.purchase", "doc.create", "sheet.create", "slides.create"],
)
