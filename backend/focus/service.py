"""Focus kit for an ADHD-friendly AURA (Devanshi asked for it on 9 December).

- next_action(): ONE thing to do now, with a one-line reason and a first step of about 2 minutes.
- breakdown(): a task as 5 to 15 minute steps (local model if available, else a fixed template; never cloud,
  because tasks can be personal).
- focus sessions: one task, a timer she sets, background notifications held until it ends, and a gentle
  check-in at the end. Wording is kind: no streaks, no guilt, snoozing is fine.

Everything here is computed from her own tasks and missions. Nothing is invented: if there is nothing to do,
it says so."""
from __future__ import annotations

import json
import re
from datetime import date, datetime, timedelta, timezone
from typing import Any, Callable

from backend.memory.store import Database, new_id, now_iso

PRIORITY = {"high": 30, "medium": 15, "low": 5}
MIN_STEP, MAX_STEP = 2, 15

TEMPLATE = [
    ("Open everything you need for \"{t}\" and close what you don't", 2),
    ("Write one line on what \"done\" looks like", 5),
    ("Do the first small part, only that", 15),
    ("Look at what you did and pick the next small part", 5),
]

BREAKDOWN_PROMPT = """Break this task into small steps for someone with ADHD. Each step must be concrete, start with
a verb, and take 2 to 15 minutes. 3 to 8 steps. The first step must be tiny (about 2 minutes) and easy to start.
Reply with JSON only: {"steps": [{"title": "...", "minutes": 5}, ...]}"""


def _today(now: datetime | None) -> date:
    return (now or datetime.now()).date()


def _due(d: str | None) -> date | None:
    if not d:
        return None
    try:
        return date.fromisoformat(d[:10])
    except ValueError:
        return None


class FocusService:
    def __init__(self, db: Database, router=None, now: Callable[[], datetime] | None = None) -> None:
        self.db, self.router = db, router
        self.now = now or (lambda: datetime.now())

    # ---- what now -----------------------------------------------------------------------------------
    def _score(self, t: dict, today: date) -> tuple[float, str]:
        s, why = float(PRIORITY.get(t["priority"], 10)), []
        d = _due(t.get("due_date"))
        if d:
            days = (d - today).days
            if days < 0:
                s += 100 + min(-days, 30)
                why.append(f"it was due {'yesterday' if days == -1 else f'{-days} days ago'}")
            elif days == 0:
                s += 80
                why.append("it's due today")
            elif days == 1:
                s += 60
                why.append("it's due tomorrow")
            elif days <= 7:
                s += 40 - days * 3
                why.append(f"it's due in {days} days")
        if t["status"] == "in_progress":
            s += 20
            why.append("you've already started it")
        if t["priority"] == "high" and not why:
            why.append("you marked it high priority")
        return s, (" and ".join(why) or "it's the oldest open task") 

    def ranked(self, energy: str = "normal", skip: list[str] | None = None, limit: int = 3) -> list[dict[str, Any]]:
        """Her open work in the order AURA would suggest it, each with a reason and a first step."""
        skip = set(skip or [])
        today = _today(self.now())
        out: list[dict[str, Any]] = []
        waiting = [m for m in self.db._all("SELECT id, title FROM missions WHERE status = 'awaiting_approval' "
                                           "ORDER BY updated_at DESC") if m["id"] not in skip]
        if waiting:
            m = waiting[0]
            out.append({"kind": "mission_approval", "id": m["id"], "title": f"Check mission \"{m['title']}\"",
                        "reason": "a mission is paused until you approve or reject its checkpoint"
                                  + (f" ({len(waiting) - 1} more waiting)" if len(waiting) > 1 else ""),
                        "first_step": {"title": "Open it in Missions and read the checkpoint (about 2 minutes)",
                                       "minutes": 2}, "steps_left": 1})
        tasks = [t for t in self.db._all("SELECT * FROM tasks WHERE status NOT IN ('done', 'cancelled')")
                 if t["id"] not in skip]
        scored = []
        for t in tasks:
            sc, why = self._score(t, today)
            steps = self.steps(t["id"])
            nxt = next((x for x in steps if not x["done"]), None)
            if energy == "low":  # low energy: favour tasks whose next step is already small
                sc += 15 if (nxt and nxt["minutes"] <= 5) else 0
                sc -= 10 if t["priority"] == "high" and not t.get("due_date") else 0
            scored.append((sc, t["created_at"], t, why, steps, nxt))
        scored.sort(key=lambda x: (-x[0], x[1]))
        for _, _, t, why, steps, nxt in scored:
            first = ({"id": nxt["id"], "title": nxt["title"], "minutes": nxt["minutes"]} if nxt else
                     {"title": f"Spend 2 minutes on \"{t['title']}\": open it and do the very first bit", "minutes": 2})
            out.append({"kind": "task", "id": t["id"], "title": t["title"], "reason": f"Because {why}.",
                        "first_step": first, "steps_left": sum(not x["done"] for x in steps) if steps else None,
                        "due_date": t.get("due_date"), "priority": t["priority"]})
        return out[:limit]

    def next_action(self, energy: str = "normal", skip: list[str] | None = None) -> dict[str, Any]:
        top = self.ranked(energy, skip, 1)
        if top:
            return top[0]
        return {"kind": "none", "title": "Nothing on your list right now",
                "reason": "you have no open tasks or missions waiting on you",
                "first_step": {"title": "Take a short break, or add the next thing on your mind as a task",
                               "minutes": 2}, "steps_left": 0}

    # ---- daily brief --------------------------------------------------------------------------------
    def brief(self) -> dict[str, Any]:
        """Morning brief: her top three first, then the rest. Only facts from her own data."""
        today = _today(self.now())
        top = self.ranked(limit=3)
        open_tasks = self.db._all("SELECT title, due_date FROM tasks WHERE status NOT IN ('done', 'cancelled')")
        week = sorted([t for t in open_tasks if (d := _due(t["due_date"])) and 0 <= (d - today).days <= 7],
                      key=lambda t: t["due_date"])
        overdue = [t for t in open_tasks if (d := _due(t["due_date"])) and d < today]
        approvals = self.db._one("SELECT COUNT(*) AS n FROM approvals WHERE status = 'pending'")["n"]
        running = self.db._all("SELECT title, status FROM missions WHERE status IN ('running', 'planning', "
                               "'awaiting_approval', 'paused')")
        since = (datetime.now(timezone.utc) - timedelta(hours=24)).isoformat()
        finished = self.db._all("SELECT title, status FROM missions WHERE finished_at >= ? AND status IN "
                                "('completed', 'partial', 'failed', 'blocked')", (since,))
        hour = self.now().hour
        greeting = "Good morning" if hour < 12 else "Good afternoon" if hour < 17 else "Good evening"
        return {"date": today.isoformat(), "greeting": greeting, "top_three": top,
                "due_this_week": [{"title": t["title"], "due_date": t["due_date"]} for t in week[:8]],
                "overdue": len(overdue), "approvals_waiting": approvals,
                "missions_running": [m["title"] for m in running][:5],
                "missions_finished": [{"title": m["title"], "status": m["status"]} for m in finished][:5],
                "note": "Only one thing at a time. The top three are a menu, not a to-do list."}

    def brief_text(self) -> str:
        b = self.brief()
        lines = [f"{b['greeting']}! Your top three for today:"]
        if not b["top_three"]:
            lines = [f"{b['greeting']}! Nothing is on your list today. Add the next thing on your mind as a task."]
        for i, a in enumerate(b["top_three"], 1):
            lines.append(f"{i}. **{a['title']}**: {a['reason']} First step ({a['first_step']['minutes']} min): "
                         f"{a['first_step']['title']}")
        extra = []
        if b["overdue"]:
            extra.append(f"{b['overdue']} task{'s' * (b['overdue'] > 1)} past due, no stress, they're in the list")
        if b["approvals_waiting"]:
            extra.append(f"{b['approvals_waiting']} approval{'s' * (b['approvals_waiting'] > 1)} waiting")
        if b["missions_running"]:
            extra.append(f"{len(b['missions_running'])} mission{'s' * (len(b['missions_running']) > 1)} running")
        if b["missions_finished"]:
            extra.append(f"{len(b['missions_finished'])} mission{'s' * (len(b['missions_finished']) > 1)} finished "
                         "since yesterday")
        if extra:
            lines += ["", "Also: " + "; ".join(extra) + "."]
        if b["due_this_week"]:
            lines.append("Due this week: " + ", ".join(f"{t['title']} ({t['due_date']})" for t in b["due_this_week"][:5]) + ".")
        return "\n".join(lines)

    # ---- tiny steps ---------------------------------------------------------------------------------
    def steps(self, task_id: str) -> list[dict]:
        rows = self.db._all("SELECT * FROM task_steps WHERE task_id = ? ORDER BY idx", (task_id,))
        for r in rows:
            r["done"] = bool(r["done"])
        return rows

    def _model_steps(self, title: str, notes: str) -> list[tuple[str, int]] | None:
        if self.router is None:
            return None
        try:
            try:  # sensitive=True keeps it on the local model: tasks can be personal
                resp = self.router.chat(BREAKDOWN_PROMPT, [{"role": "user", "content": f"Task: {title}\n{notes}"}],
                                        sensitive=True, level="simple")
            except TypeError:
                resp = self.router.chat(BREAKDOWN_PROMPT, [{"role": "user", "content": f"Task: {title}\n{notes}"}])
        except Exception:  # noqa: BLE001
            return None
        if getattr(resp, "provider", "") == "offline":
            return None
        m = re.search(r"\{.*\}", resp.text or "", re.S)
        try:
            raw = json.loads(m.group(0))["steps"] if m else None
        except (ValueError, KeyError, TypeError):
            return None
        out = []
        for s in raw or []:
            if not isinstance(s, dict):
                continue
            title_s = str(s.get("title", "")).strip()[:200]
            try:
                mins = int(s.get("minutes", 10))
            except (TypeError, ValueError):
                mins = 10
            if title_s:
                out.append((title_s, max(MIN_STEP, min(MAX_STEP, mins))))
        return out[:8] if len(out) >= 2 else None

    def breakdown(self, task_id: str, replace: bool = False, steps: list[dict] | None = None) -> list[dict]:
        t = self.db._one("SELECT * FROM tasks WHERE id = ?", (task_id,))
        if not t:
            raise KeyError(task_id)
        existing = self.steps(task_id)
        if existing and not replace and steps is None:
            return existing
        if steps is not None:  # her own steps
            plan = [(str(s["title"]).strip()[:200], max(MIN_STEP, min(MAX_STEP, int(s.get("minutes", 10)))))
                    for s in steps if str(s.get("title", "")).strip()]
            source = "you"
        else:
            plan = self._model_steps(t["title"], t.get("notes") or "")
            source = "model"
            if not plan:
                plan = [(a.format(t=t["title"][:80]), b) for a, b in TEMPLATE]
                source = "template"
        with self.db.connect() as conn:
            conn.execute("DELETE FROM task_steps WHERE task_id = ? AND done = 0", (task_id,))
            base = len([s for s in existing if s["done"]])
            for i, (title, mins) in enumerate(plan):
                conn.execute("INSERT INTO task_steps (id, task_id, idx, title, minutes, source, created_at) "
                             "VALUES (?, ?, ?, ?, ?, ?, ?)", (new_id("stp"), task_id, base + i + 1, title, mins,
                                                               source, now_iso()))
        return self.steps(task_id)

    def complete_step(self, step_id: str) -> dict[str, Any]:
        s = self.db._one("SELECT * FROM task_steps WHERE id = ?", (step_id,))
        if not s:
            raise KeyError(step_id)
        self.db._update("task_steps", step_id, {"done": 1, "done_at": now_iso()})
        steps = self.steps(s["task_id"])
        nxt = next((x for x in steps if not x["done"]), None)
        done = sum(x["done"] for x in steps)
        return {"task_id": s["task_id"], "next": nxt, "done": done, "total": len(steps), "all_done": nxt is None,
                "message": ("Nice, that's every step. Mark the task done?" if nxt is None else
                            f"Done. Next, {nxt['minutes']} minutes: {nxt['title']}")}

    # ---- focus sessions -----------------------------------------------------------------------------
    def current(self) -> dict | None:
        s = self.db._one("SELECT * FROM focus_sessions WHERE ended_at IS NULL ORDER BY started_at DESC")
        if not s:
            return None
        ends = datetime.fromisoformat(s["ends_at"])
        now = datetime.now(timezone.utc) if ends.tzinfo else datetime.now()
        s["remaining_seconds"] = max(0, int((ends - now).total_seconds()))
        s["over"] = s["remaining_seconds"] == 0
        return s

    def active(self) -> bool:
        """True during a focus session (background notifications are held, never dropped)."""
        c = self.current()
        return bool(c and not c["over"])

    def start(self, minutes: int = 25, task_id: str | None = None, step_id: str | None = None) -> dict:
        minutes = max(5, min(int(minutes), 120))
        title = "Focus"
        if task_id:
            t = self.db._one("SELECT title FROM tasks WHERE id = ?", (task_id,))
            if not t:
                raise KeyError(task_id)
            title = t["title"]
            self.db.update_task(task_id, {"status": "in_progress"})
        if step_id:
            st = self.db._one("SELECT title FROM task_steps WHERE id = ?", (step_id,))
            title = st["title"] if st else title
        for s in self.db._all("SELECT id FROM focus_sessions WHERE ended_at IS NULL"):
            self.db._update("focus_sessions", s["id"], {"ended_at": now_iso(), "outcome": "stopped"})
        start = datetime.now(timezone.utc)
        sid = new_id("fcs")
        self.db._insert("focus_sessions", {"id": sid, "task_id": task_id, "step_id": step_id, "title": title[:200],
                                           "minutes": minutes, "started_at": start.isoformat(timespec="seconds"),
                                           "ends_at": (start + timedelta(minutes=minutes)).isoformat(timespec="seconds"),
                                           "ended_at": None, "outcome": None})
        self.db.log_activity("focus.start", f"Focus started: {title[:80]} ({minutes} min)", agent_id="productivity")
        return self.current()  # type: ignore[return-value]

    CHECK_IN = {
        "done": "Well done. Take a short break before the next thing.",
        "more_time": "That's fine, some things take longer. Starting another round when you're ready.",
        "smaller": "Good call. Let's make the next step smaller.",
        "stopped": "Stopped. No problem, you can pick it up later.",
    }

    def end(self, session_id: str, outcome: str) -> dict:
        if outcome not in self.CHECK_IN:
            raise ValueError(f"outcome must be one of {sorted(self.CHECK_IN)}")
        s = self.db._one("SELECT * FROM focus_sessions WHERE id = ?", (session_id,))
        if not s:
            raise KeyError(session_id)
        self.db._update("focus_sessions", session_id, {"ended_at": now_iso(), "outcome": outcome})
        if outcome == "done" and s["step_id"]:
            self.complete_step(s["step_id"])
        out: dict[str, Any] = {"message": self.CHECK_IN[outcome], "outcome": outcome}
        if outcome == "smaller" and s["task_id"]:
            out["steps"] = self._split_next(s["task_id"])
        return out

    def _split_next(self, task_id: str) -> list[dict]:
        """Split the next open step into two halves of at most 5 minutes each (no model needed)."""
        steps = self.steps(task_id)
        nxt = next((x for x in steps if not x["done"]), None)
        if not nxt:
            return self.breakdown(task_id)
        with self.db.connect() as conn:
            conn.execute("UPDATE task_steps SET idx = idx + 1 WHERE task_id = ? AND idx > ?", (task_id, nxt["idx"]))
            conn.execute("UPDATE task_steps SET title = ?, minutes = ? WHERE id = ?",
                         (f"Just start: {nxt['title']} (first few minutes only)", min(5, nxt["minutes"]), nxt["id"]))
            conn.execute("INSERT INTO task_steps (id, task_id, idx, title, minutes, source, created_at) VALUES "
                         "(?, ?, ?, ?, ?, 'template', ?)", (new_id("stp"), task_id, nxt["idx"] + 1,
                                                            f"Finish: {nxt['title']}", min(10, nxt["minutes"]), now_iso()))
        return self.steps(task_id)

    # ---- gentle reminders ---------------------------------------------------------------------------
    def reminder_candidates(self) -> list[dict[str, Any]]:
        """Tasks worth a kind nudge today: overdue, due today or due tomorrow, not snoozed. At most one per task
        per day (the caller dedupes by task and day). Wording never shames."""
        now = self.now()
        today = now.date()
        snoozed = {r["task_id"]: r["until"] for r in self.db._all("SELECT * FROM reminder_snooze")}
        out = []
        for t in self.db._all("SELECT * FROM tasks WHERE status NOT IN ('done', 'cancelled') AND due_date IS NOT NULL"):
            d = _due(t["due_date"])
            if d is None or (d - today).days > 1:
                continue
            until = snoozed.get(t["id"])
            if until and until > now.isoformat(timespec="seconds"):
                continue
            days = (d - today).days
            when = "is due today" if days == 0 else "is due tomorrow" if days == 1 else "is still open"
            nxt = next((x for x in self.steps(t["id"]) if not x["done"]), None)
            first = nxt["title"] if nxt else "just open it and do the very first bit"
            out.append({"task_id": t["id"], "day": today.isoformat(), "urgent": days <= 0,
                        "title": f"Gentle reminder: \"{t['title'][:80]}\" {when}",
                        "detail": f"Want to give it 2 minutes? First step: {first}. Snoozing is fine too."})
        out.sort(key=lambda r: not r["urgent"])
        return out

    def snooze(self, task_id: str, hours: float = 3) -> dict:
        if not self.db._one("SELECT id FROM tasks WHERE id = ?", (task_id,)):
            raise KeyError(task_id)
        until = (self.now() + timedelta(hours=max(0.25, min(hours, 72)))).isoformat(timespec="seconds")
        with self.db.connect() as conn:
            conn.execute("INSERT INTO reminder_snooze (task_id, until) VALUES (?, ?) ON CONFLICT (task_id) DO UPDATE "
                         "SET until = excluded.until", (task_id, until))
        return {"task_id": task_id, "until": until, "message": "Snoozed. I'll check back later, no pressure."}

    # ---- chat ---------------------------------------------------------------------------------------
    NOW_RE = re.compile(r"\b(what (should|do|can) i (do|work on|start)( right)? now|what now\b|what('?s| is) next for me|"
                        r"where (do|should) i start|i don'?t know what to do|i'?m stuck)", re.I)

    BRIEF_RE = re.compile(r"^\s*(good morning( aura)?|(give me |show me |what'?s )?(my |the )?(daily |morning )?brief(ing)?|"
                          r"what'?s (on )?(my|the) (day|plan)( today)?|what do i have (planned )?today)\b", re.I)

    def classify(self, text: str) -> str | None:
        if len(text) >= 160:
            return None
        if self.BRIEF_RE.search(text):
            return "brief"
        return "next_action" if self.NOW_RE.search(text) else None

    def answer(self, text: str, intent: str, cid: str) -> str:
        if intent == "brief":
            return self.brief_text()
        low = bool(re.search(r"\b(tired|exhausted|low energy|no energy|drained)\b", text, re.I))
        a = self.next_action("low" if low else "normal")
        if a["kind"] == "none":
            return f"{a['title']}: {a['reason']}. {a['first_step']['title']}."
        return (f"Right now: **{a['title']}**\n{a['reason']}\n\nFirst step ({a['first_step']['minutes']} min): "
                f"{a['first_step']['title']}\n\nSay \"break it down\" on the Right now card for tiny steps, or start "
                "a focus timer.")
