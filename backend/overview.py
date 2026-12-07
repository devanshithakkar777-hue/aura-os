"""Command Centre overview: insights and the "Your World" graph, computed from real local data.

Nothing here is sample data. Every insight is derived from tasks, approvals, missions, memory and
component health; every graph node is a real record or count. Integrations that are not
connected are reported as such (connected = false) so the UI can draw them dim."""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from typing import Any, Literal

from backend import profile as profile_store
from backend.contracts import Out


class Insight(Out):
    id: str
    severity: Literal["info", "warn", "action"]
    title: str
    detail: str
    target: str  # desktop screen to open


class WorldNode(Out):
    id: str
    label: str
    type: Literal["you", "project", "goal", "tasks", "missions", "memories", "conversations", "agents",
                  "integration"]
    count: int | None = None
    connected: bool = True


class WorldEdge(Out):
    source: str
    target: str


class OverviewOut(Out):
    display_name: str
    today: str
    insights: list[Insight]
    nodes: list[WorldNode]
    edges: list[WorldEdge]
    counts: dict[str, int]



def _mentions(name: str, text: str) -> bool:
    n = name.strip().lower()
    return len(n) >= 3 and n in text.lower()


def build(ct, today: date | None = None) -> OverviewOut:
    db = ct.db
    today = today or date.today()
    iso = today.isoformat()
    prof = profile_store.load(db)
    tasks = [t for t in db.list_tasks() if t["status"] != "done"]
    overdue = [t for t in tasks if t["due_date"] and t["due_date"] < iso]
    due_today = [t for t in tasks if t["due_date"] == iso]
    approvals = ct.broker.list("pending")
    missions = ct.missions.list(limit=200)
    active = [m for m in missions if m["status"] in ("running", "planning", "awaiting_approval", "paused")]
    since = (datetime.now(timezone.utc) - timedelta(hours=24)).isoformat()
    recent_done = [m for m in missions if m["status"] == "completed" and (m["finished_at"] or "") >= since]
    troubled = [m for m in missions if m["status"] in ("failed", "blocked", "partial")
                and (m["finished_at"] or "") >= since]
    stats = db.stats()
    memories = db.list_memories(None)

    ins: list[Insight] = []
    if overdue:
        ins.append(Insight(id="tasks.overdue", severity="warn", target="command",
                           title=f"{len(overdue)} overdue task{'s' * (len(overdue) > 1)}",
                           detail=", ".join(t["title"] for t in overdue[:3])))
    if due_today:
        ins.append(Insight(id="tasks.today", severity="info", target="command",
                           title=f"{len(due_today)} task{'s' * (len(due_today) > 1)} due today",
                           detail=", ".join(t["title"] for t in due_today[:3])))
    if approvals:
        ins.append(Insight(id="approvals.pending", severity="action", target="security",
                           title=f"{len(approvals)} approval{'s' * (len(approvals) > 1)} waiting for you",
                           detail=approvals[0]["summary"][:140]))
    for m in troubled[:2]:
        ins.append(Insight(id=f"mission.{m['id']}", severity="warn", target="missions",
                           title=f"Mission {m['status']}: {m['title'][:60]}",
                           detail=(m["receipt"].get("failures") or [m["error"] or "See the receipt"])[0][:160]))
    if recent_done:
        ins.append(Insight(id="missions.done", severity="info", target="missions",
                           title=f"{len(recent_done)} mission{'s' * (len(recent_done) > 1)} completed today",
                           detail=", ".join(m["title"][:50] for m in recent_done[:2])))
    model = ct.router.status()
    if model.get("active") == "offline":
        ins.append(Insight(id="model.offline", severity="action", target="system",
                           title="No language model connected",
                           detail=f"Install Ollama and run: ollama pull {ct.settings.ollama_model}. "
                                  "Missions stay blocked until a model is available."))
    if not prof.onboarding_complete:
        ins.append(Insight(id="profile.setup", severity="info", target="profile",
                           title="Finish your profile", detail="Goals and projects make AURA's answers personal."))
    if not ins:
        ins.append(Insight(id="all.clear", severity="info", target="command", title="All clear",
                           detail="No overdue tasks, approvals or blocked missions."))

    nodes = [WorldNode(id="you", label=prof.display_name or "You", type="you")]
    edges: list[WorldEdge] = []
    texts = [t["title"] + " " + (t["notes"] or "") for t in tasks] + [m["objective"] for m in missions]
    for i, p in enumerate(prof.projects[:8]):
        nid = f"project:{i}"
        nodes.append(WorldNode(id=nid, label=p, type="project", count=sum(_mentions(p, x) for x in texts)))
        edges.append(WorldEdge(source="you", target=nid))
    for i, g in enumerate(prof.goals[:6]):
        nid = f"goal:{i}"
        nodes.append(WorldNode(id=nid, label=g, type="goal"))
        edges.append(WorldEdge(source="you", target=nid))
        for j, p in enumerate(prof.projects[:8]):
            if _mentions(p, g):
                edges.append(WorldEdge(source=nid, target=f"project:{j}"))
    hubs = [("tasks", "Tasks", len(tasks)), ("missions", "Missions", len(missions)),
            ("memories", "Memories", len(memories)), ("conversations", "Conversations", stats["conversations"]),
            ("agents", "Agents", len(ct.registry.all()))]
    for nid, label, count in hubs:
        nodes.append(WorldNode(id=nid, label=label, type=nid, count=count))  # type: ignore[arg-type]
        edges.append(WorldEdge(source="you", target=nid))
    for i, p in enumerate(prof.projects[:8]):
        if any(_mentions(p, t["title"] + " " + (t["notes"] or "")) for t in tasks):
            edges.append(WorldEdge(source=f"project:{i}", target="tasks"))
        if any(_mentions(p, m["objective"]) for m in missions):
            edges.append(WorldEdge(source=f"project:{i}", target="missions"))
    for nid, label in (("calendar", "Calendar"), ("email", "Email"), ("github", "GitHub")):
        nodes.append(WorldNode(id=f"integration:{nid}", label=label, type="integration", connected=False))

    counts = {"open_tasks": len(tasks), "overdue": len(overdue), "due_today": len(due_today),
              "approvals": len(approvals), "missions_active": len(active), "missions_total": len(missions),
              "memories": len(memories), "conversations": stats["conversations"]}
    return OverviewOut(display_name=prof.display_name, today=iso, insights=ins, nodes=nodes, edges=edges,
                       counts=counts)
