"""Application container: one instance of each service per backend process."""
from __future__ import annotations

from dataclasses import dataclass

from backend.agents.registry import AgentRegistry, get_registry
from backend.approvals.broker import ApprovalBroker
from backend.config.secrets import SecretStore
from backend.config.settings import Settings, get_settings
from backend.licensing import Entitlements
from backend.memory.embeddings import Embedder
from backend.memory.store import Database
from backend.missions.engine import MissionEngine
from backend.tools.service import ToolService
from backend.models.router import ModelRouter
from backend.orchestrator.supervisor import Supervisor
from backend.voice.service import VoiceService


@dataclass
class Container:
    settings: Settings
    db: Database
    registry: AgentRegistry
    router: ModelRouter
    broker: ApprovalBroker
    supervisor: Supervisor
    voice: VoiceService
    secrets: SecretStore
    entitlements: Entitlements
    missions: MissionEngine
    tools: ToolService


def build_container(settings: Settings | None = None, router: ModelRouter | None = None,
                    secrets: SecretStore | None = None,
                    threaded_missions: bool = True) -> Container:
    settings = settings or get_settings()
    settings.ensure_dirs()
    secrets = secrets or SecretStore(settings.profile_id)
    entitlements = Entitlements(settings.edition)
    db = Database(settings.db_path)
    registry = get_registry()
    router = router or ModelRouter(settings, secrets)
    broker = ApprovalBroker(db, settings.approval_ttl_hours)
    supervisor = Supervisor(db, registry, router, broker, entitlements)
    supervisor.embedder = Embedder(settings.ollama_host, settings.embed_model, db)
    tools = ToolService(db, settings, broker, registry, supervisor)
    missions = MissionEngine(db, registry, router, broker, supervisor, settings.missions_dir,
                             threaded=threaded_missions, tools=tools)
    from backend.missions.models import MissionIn

    supervisor.mission_starter = lambda objective, kind, cid: missions.create(
        MissionIn(objective=objective, kind=kind, conversation_id=cid))
    return Container(settings, db, registry, router, broker, supervisor, VoiceService(settings), secrets,
                     entitlements, missions, tools)
