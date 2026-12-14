"""Application container: one instance of each service per backend process."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from backend.agents.registry import AgentRegistry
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
from backend.connectors.service import ConnectorService
from backend.hardening.backup import BackupService
from backend.hardening.encryption import EncryptionService
from backend.hardening.updates import UpdateService
from backend.dream.engine import DreamEngine
from backend.simulation.lab import SimulationLab
from backend.skills.forge import SkillForge
from backend.skills.recorder import SkillRecorder
from backend.dream.watch import Watcher
from backend.studio.agents import AgentStudio
from backend.workspaces.service import Workspaces
from backend.world.model import WorldModel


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
    world: WorldModel
    skills: SkillForge
    studio: AgentStudio
    workspaces: Workspaces
    dream: DreamEngine
    simulation: SimulationLab
    connectors: ConnectorService
    backups: BackupService
    encryption: EncryptionService
    updates: UpdateService
    recorder: SkillRecorder | None = None
    watch: Watcher | None = None
    desktop: "DesktopRegistry | None" = None
    attachments: "AttachmentStore | None" = None
    evidence: "EvidenceStore | None" = None   # shared Evidence & Source layer (research, market, samarthya)
    consent: "ConsentStore | None" = None     # shared consent model
    evals: "EvalStore | None" = None          # eval history for the dashboard
    catalogue: "ApiCatalogue | None" = None   # Integration Marketplace discovery catalogue (public-apis)
    focus: "FocusService | None" = None       # ADHD-friendly focus kit
    timemachine: "TimeMachine | None" = None  # undo for file changes
    offline: "OfflineStatus | None" = None    # offline-first badge
    integrations: "IntegrationRegistry | None" = None  # Integration Gateway on/off switches
    market: "Any" = None                      # Market & World Intelligence (backend/market, own market.db)
    market_scheduler: "Any" = None


def build_container(settings: Settings | None = None, router: ModelRouter | None = None,
                    secrets: SecretStore | None = None,
                    threaded_missions: bool = True) -> Container:
    settings = settings or get_settings()
    settings.ensure_dirs()
    secrets = secrets or SecretStore(settings.profile_id)
    entitlements = Entitlements(settings.edition)
    from backend.hardening.encryption import startup_key
    db = Database(settings.db_path, key=startup_key(str(settings.db_path), secrets))
    registry = AgentRegistry()  # per container: custom agents belong to this profile's database
    router = router or ModelRouter(settings, secrets)
    broker = ApprovalBroker(db, settings.approval_ttl_hours)
    supervisor = Supervisor(db, registry, router, broker, entitlements)
    supervisor.embedder = Embedder(settings.ollama_host, settings.embed_model, db)
    tools = ToolService(db, settings, broker, registry, supervisor)
    connectors = ConnectorService(db, secrets)
    tools.connectors = connectors
    broker.connected = lambda tool: bool(connectors.tool_ready(tool))
    missions = MissionEngine(db, registry, router, broker, supervisor, settings.missions_dir,
                             threaded=threaded_missions, tools=tools)
    from backend.missions.models import MissionIn

    studio = AgentStudio(db, registry)
    studio.load_all()
    world = WorldModel(db)
    workspaces = Workspaces(db, tools)
    skills = SkillForge(db, missions)
    missions.skill_outcome = skills.record_outcome
    supervisor.world, supervisor.workspaces = world, workspaces
    supervisor.missions = missions
    supervisor.mission_starter = lambda objective, kind, cid: missions.create(
        MissionIn(objective=objective, kind=kind, conversation_id=cid), workspace_id=workspaces.active_id())
    dream = DreamEngine(db, missions, broker, world)
    from backend.desktop.launcher import Launcher
    from backend.desktop.registry import DesktopRegistry
    desktop = DesktopRegistry(db)
    supervisor.desktop = Launcher(desktop)
    from backend.attachments.store import AttachmentStore
    attachments = AttachmentStore(db, settings.profile_dir / "uploads")
    supervisor.attachments = attachments
    from backend.consent import ConsentStore
    from backend.evals import EvalStore
    from backend.evidence import EvidenceStore
    evidence, consent, evals = EvidenceStore(db), ConsentStore(db), EvalStore(db)
    consent.register_domain("research", export=lambda: evidence.export_scope("research"),
                            delete=lambda: evidence.delete_scope("research"))
    from backend.gateway import ApiCatalogue
    catalogue = ApiCatalogue(db)
    from backend.focus import FocusService
    focus = FocusService(db, router)
    supervisor.register_intent("focus", focus.classify, focus.answer)
    watcher = Watcher(db, tools, connectors, dream)
    watcher.focus_active = focus.active
    watcher.reminders = focus.reminder_candidates
    simulation = SimulationLab(db, registry, router, broker)
    from backend.timemachine import TimeMachine
    timemachine = TimeMachine(db, settings.profile_dir / "timemachine")
    tools.timemachine = timemachine
    from backend.system.offline import OfflineStatus
    offline = OfflineStatus(router, connectors.connected)
    from backend.gateway.registry import IntegrationRegistry
    integrations = IntegrationRegistry(db, connectors)
    broker.integration_off = integrations.tool_disabled
    if hasattr(router, "candidates"):
        router.cloud_off = lambda: "cloud_models" in integrations.disabled()  # type: ignore[attr-defined]
    from backend.market.service import MarketScheduler, MarketService
    market = MarketService(settings.profile_dir / "database" / "market.db", secrets=secrets, evidence=evidence)
    consent.register_domain("market", export=lambda: market.export_personal() | {"evidence": evidence.export_scope("market")},
                            delete=lambda: market.delete_personal())
    evals.register_provider("market_forecast", market.eval_metrics)
    import backend.market.mission as market_mission
    market_mission.SERVICE = market
    container = Container(settings, db, registry, router, broker, supervisor, VoiceService(settings), secrets,
                     entitlements, missions, tools, world, skills, studio, workspaces, dream, simulation, connectors,
                     BackupService(db, settings, missions), EncryptionService(db, secrets, missions),
                     UpdateService(db, connectors), SkillRecorder(db, skills, tools, registry, broker),
                     watcher, desktop, attachments, evidence, consent, evals, catalogue, focus, timemachine, offline, integrations)
    container.market, container.market_scheduler = market, MarketScheduler(market)
    supervisor.register_intent("market", market_mission.classify, market_mission.chat_answer)
    return container
