"""Dream Engine: a daily review of your data that produces suggestions, never actions.

It looks for overdue tasks, missions that failed and were never retried, goals with no recent
activity, repeated missions that could become a skill, World Model items waiting for review and
approvals left pending. Each suggestion says why it was made. Accepting a suggestion only does
something local and reversible (create a task, start a mission that still checkpoints) or
opens the right screen. Suggestions are not repeated once accepted or dismissed."""
from __future__ import annotations

import hashlib
import json
import logging
import threading
import time
from datetime import date, datetime, time, timedelta, timezone, tzinfo
from typing import Any

from backend import profile as profile_store
from backend.contracts import Out
from backend.memory.store import Database, new_id, now_iso

log = logging.getLogger("aura.dream")
LAST_RUN_KEY = "dream_last_run"


class SuggestionOut(Out):
    id: str
    kind: str
    title: str
    detail: str
    action: dict[str, Any]
    reason: str
    status: str
    created_at: str
    decided_at: str | None = None


def _fp(*parts: str) -> str:
    return hashlib.sha1("|".join(parts).encode()).hexdigest()[:20]


def _words(text: str) -> set[str]:
    return {w for w in "".join(c.lower() if c.isalnum() else " " for c in text).split() if len(w) > 3}


class DreamEngine:
    def __init__(self, db: Database, missions, broker, world) -> None:
        self.db, self.missions, self.broker, self.world = db, missions, broker, world
        self._stop = threading.Event()

    def _add(self, kind: str, title: str, detail: str, reason: str, action: dict, fingerprint: str) -> bool:
        if self.db._one("SELECT id FROM suggestions WHERE fingerprint = ?", (fingerprint,)):
            return False
        self.db._insert("suggestions", {"id": new_id("sug"), "kind": kind, "title": title[:160], "detail": detail[:400],
                                        "action": action, "reason": reason[:300], "status": "pending",
                                        "fingerprint": fingerprint, "created_at": now_iso(), "decided_at": None})
        return True

    def run(self, today: date | None = None) -> dict:
        today = today or date.today()
        week = today.isocalendar()
        wk = f"{week[0]}-W{week[1]}"
        added = 0
        tasks = [t for t in self.db.list_tasks() if t["status"] != "done"]
        for t in tasks:
            if t["due_date"] and t["due_date"] <= (today - timedelta(days=3)).isoformat():
                added += self._add("task", f"Reschedule or drop \"{t['title'][:80]}\"",
                                   f"It was due {t['due_date']}.", "Overdue by more than 3 days.",
                                   {"type": "open", "screen": "tasks"}, _fp("overdue", t["id"], wk))
        since = (datetime.now(timezone.utc) - timedelta(days=7)).isoformat()
        for m in self.missions.list(limit=200):
            if m["status"] in ("failed", "blocked", "partial") and (m["finished_at"] or "") >= since:
                added += self._add("mission", f"Retry \"{m['title'][:70]}\"",
                                   (m["error"] or "See the receipt")[:200], f"Mission ended {m['status']}.",
                                   {"type": "retry_mission", "mission_id": m["id"]}, _fp("retry", m["id"]))
        done = [m for m in self.missions.list("completed", limit=200) if not m.get("skill_id")]
        by_kind: dict[str, list[dict]] = {}
        for m in done:
            by_kind.setdefault(m["kind"], []).append(m)
        has_skill = {r["source_mission_id"] for r in self.db._all("SELECT source_mission_id FROM skills")}
        for kind, ms in by_kind.items():
            if len(ms) >= 2 and not any(x["id"] in has_skill for x in ms):
                added += self._add("skill", f"Save your {kind} missions as a skill",
                                   f"You completed {len(ms)} {kind} missions, e.g. \"{ms[0]['title'][:60]}\".",
                                   "Repeated mission type with no skill yet.",
                                   {"type": "open", "screen": "skills", "mission_id": ms[0]["id"]},
                                   _fp("skill", kind, wk))
        prof = profile_store.load(self.db)
        recent = (datetime.now(timezone.utc) - timedelta(days=14)).isoformat()
        texts = [t["title"] for t in self.db._all("SELECT title FROM tasks WHERE created_at >= ?", (recent,))] + \
                [m["objective"] for m in self.db._all("SELECT objective FROM missions WHERE created_at >= ?", (recent,))]
        for g in prof.goals:
            gw = _words(g)
            if gw and not any(len(gw & _words(x)) >= max(1, min(2, len(gw) // 2)) for x in texts):
                added += self._add("goal", f"Plan the next step for \"{g[:80]}\"",
                                   "No task or mission touched this goal in the last 14 days.",
                                   "Goal from your profile without recent activity.",
                                   {"type": "start_mission", "kind": "plan",
                                    "objective": f"Plan the next three concrete steps for my goal: {g}"},
                                   _fp("goal", g, wk))
        pending_world = [e for e in self.world.list() if not e["confirmed"]]
        if pending_world:
            added += self._add("cleanup", f"Review {len(pending_world)} new World Model items",
                               ", ".join(e["name"] for e in pending_world[:4]),
                               "AURA found these in your conversations; they are unused until you confirm them.",
                               {"type": "open", "screen": "world"}, _fp("world", str(len(pending_world)), wk))
        old = (datetime.now(timezone.utc) - timedelta(hours=24)).isoformat()
        stale = [a for a in self.broker.list("pending") if a["created_at"] < old]
        if stale:
            added += self._add("cleanup", f"Decide {len(stale)} approval{'s' * (len(stale) > 1)} waiting over a day",
                               stale[0]["summary"][:160], "Pending approvals expire after 72 hours.",
                               {"type": "open", "screen": "security"}, _fp("approvals", stale[0]["id"]))
        with self.db.connect() as conn:
            conn.execute("INSERT INTO profile (key, value, updated_at) VALUES (?, ?, ?) ON CONFLICT(key) DO UPDATE "
                         "SET value = excluded.value, updated_at = excluded.updated_at",
                         (LAST_RUN_KEY, json.dumps(now_iso()), now_iso()))
        self.db.log_activity("dream.run", f"Dream Engine reviewed your day: {added} new suggestions",
                             agent_id="executive", detail={"added": added})
        return {"added": added, "last_run": now_iso()}

    def last_run(self) -> str | None:
        row = self.db._one("SELECT value FROM profile WHERE key = ?", (LAST_RUN_KEY,))
        return json.loads(row["value"]) if row else None

    def list(self, status: str | None = "pending") -> list[dict]:
        if status:
            return self.db._all("SELECT * FROM suggestions WHERE status = ? ORDER BY created_at DESC", (status,))
        return self.db._all("SELECT * FROM suggestions ORDER BY created_at DESC LIMIT 200")

    def decide(self, suggestion_id: str, accept: bool) -> dict:
        s = self.db._one("SELECT * FROM suggestions WHERE id = ?", (suggestion_id,))
        if not s:
            raise ValueError("suggestion not found")
        if s["status"] != "pending":
            raise ValueError(f"already {s['status']}")
        result: dict[str, Any] = {"navigate": None}
        if accept:
            a = s["action"]
            if a.get("type") == "retry_mission":
                result["mission"] = self.missions.retry(a["mission_id"])["id"]
                result["navigate"] = "missions"
            elif a.get("type") == "start_mission":
                from backend.missions.models import MissionIn
                result["mission"] = self.missions.create(MissionIn(objective=a["objective"], kind=a.get("kind", "plan"),
                                                                   require_checkpoint_approval=True))["id"]
                result["navigate"] = "missions"
            elif a.get("type") == "open":
                result["navigate"] = a.get("screen")
            elif a.get("type") == "open_url":
                result["url"] = a.get("url")
        self.db._update("suggestions", suggestion_id, {"status": "accepted" if accept else "dismissed",
                                                       "decided_at": now_iso()})
        return {**self.db._one("SELECT * FROM suggestions WHERE id = ?", (suggestion_id,)), "result": result}

    # ---- scheduler: once a day while AURA runs ---------------------------------------------
    def due(self) -> bool:
        last = self.last_run()
        if not last:
            return True
        return datetime.now(timezone.utc) - datetime.fromisoformat(last) > timedelta(hours=20)

    def start_scheduler(self, interval_s: int = 3600) -> None:
        def loop():
            while not self._stop.wait(5 if not hasattr(self, "_ran") else interval_s):
                self._ran = True
                try:
                    if self.due():
                        self.run()
                except Exception:  # noqa: BLE001
                    log.exception("dream run failed")
        threading.Thread(target=loop, name="dream-engine", daemon=True).start()

    def stop(self) -> None:
        self._stop.set()


def _utc_bound(d: date, tz: tzinfo | None = None) -> str:
    """Local midnight of `d` as a UTC timestamp string, comparable with now_iso() values. Records are
    stored in UTC, so comparing them with a bare local date put Monday 00:00-05:30 IST into last week."""
    local = datetime.combine(d, time.min).replace(tzinfo=tz) if tz else datetime.combine(d, time.min).astimezone()
    return local.astimezone(timezone.utc).isoformat(timespec="seconds")


def evolution(db: Database, weeks: int = 8, today: date | None = None, tz: tzinfo | None = None) -> dict:
    """Personal Evolution: weekly trends from real records (no estimates). Weeks run Monday to Monday
    in your local time zone (tz is for tests; by default the computer's zone)."""
    today = today or (datetime.now(tz).date() if tz else date.today())
    start = today - timedelta(days=today.weekday()) - timedelta(weeks=weeks - 1)
    buckets = []
    for i in range(weeks):
        a = start + timedelta(weeks=i)
        b = a + timedelta(weeks=1)
        lo, hi = _utc_bound(a, tz), _utc_bound(b, tz)
        q = lambda sql, *p: db._one(sql, (lo, hi, *p))["n"]  # noqa: E731
        completed = q("SELECT COUNT(*) AS n FROM missions WHERE status='completed' AND finished_at >= ? AND finished_at < ?")
        ended = q("SELECT COUNT(*) AS n FROM missions WHERE status IN ('completed','partial','failed','blocked') "
                  "AND finished_at >= ? AND finished_at < ?")
        buckets.append({
            "week": a.isoformat(),
            "missions_completed": completed,
            "missions_ended": ended,
            "success_rate": round(completed / ended, 2) if ended else None,
            "tasks_created": q("SELECT COUNT(*) AS n FROM tasks WHERE created_at >= ? AND created_at < ?"),
            "tasks_done": q("SELECT COUNT(*) AS n FROM tasks WHERE status='done' AND updated_at >= ? AND updated_at < ?"),
            "approvals": q("SELECT COUNT(*) AS n FROM approvals WHERE decided_at >= ? AND decided_at < ?"),
            "tool_runs": q("SELECT COUNT(*) AS n FROM tool_runs WHERE created_at >= ? AND created_at < ?"),
            "conversations": q("SELECT COUNT(*) AS n FROM conversations WHERE created_at >= ? AND created_at < ?"),
        })
    agents = db._all("SELECT agent_id, COUNT(*) AS n FROM messages WHERE role='assistant' AND agent_id IS NOT NULL "
                     "AND created_at >= ? GROUP BY agent_id ORDER BY n DESC LIMIT 8", (_utc_bound(start, tz),))
    skills = db._all("SELECT name, runs, successes FROM skills ORDER BY runs DESC LIMIT 5")
    return {"weeks": buckets, "agents": agents, "skills": skills}
