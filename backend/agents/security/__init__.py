"""Security Agent: Permission checks, risk analysis and audit logs for every sensitive action."""
from backend.agents.base import AgentProfile

PROFILE = AgentProfile(
    id='security',
    name='Security Agent',
    category='Governance',
    description='Permission checks, risk analysis and audit logs for every sensitive action.',
    keywords=["security", "permission", "permissions", "privacy", "risk", "audit", "password", "secret", "access", "safe", "threat", "approve", "approval"],
    capabilities=["Review permissions", "Assess action risk", "Explain audit logs"],
    allowed_tools=["audit.read"],
)
