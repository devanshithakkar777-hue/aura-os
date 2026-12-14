"""Developer Agent: Code generation, debugging, tests, documentation and GitHub workflows."""
from backend.agents.base import AgentProfile

PROFILE = AgentProfile(
    id='developer',
    name='Developer Agent',
    category='Engineering',
    description='Code generation, debugging, tests, documentation and GitHub workflows.',
    keywords=["code", "coding", "bug", "debug", "python", "javascript", "typescript", "react", "api", "github", "repo", "repository", "test", "tests", "deploy", "error", "function", "script", "commit", "pull request", "fastapi", "tauri"],
    capabilities=["Write and review code", "Debug errors", "Write tests", "Plan GitHub workflows"],
    allowed_tools=["filesystem.search", "code.generate_sandbox", "github.modify", "github.read", "terminal.execute", "files.read", "files.list", "files.write", "site.build", "site.check", "site.package", "project.detect", "project.run", "project.logs", "project.stop", "browser.test"],
)
