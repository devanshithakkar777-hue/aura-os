"""Background watch (acceptance test 4): keep an eye on sources you authorised and tell you only
about changes that matter.

Sources: only accounts you connected in Integrations, and only the ones you switch on here.
- GitHub: new issues and pull requests in the repositories you listed.
- Inbox (off by default): new mail from senders you mark as important, or with a subject that
  looks urgent (interview, deadline, offer, urgent...). Headers only, read-only, never marked read.

Every read goes through the approval broker as a normal CONNECTION tool run, so it is logged and
stops when you disconnect the account or press emergency stop.

No spam:
- The first check of a source only records what is already there (no alerts for old items).
- Each item is reported once (fingerprinted).
- Only important items notify (labels like bug/blocker/security/urgent, or the rules above);
  everything else goes into one quiet daily digest suggestion.
- Quiet hours and a daily limit: during quiet hours or past the limit, findings are still saved
  as suggestions, just without a desktop notification.
Every finding carries its evidence: the link or the sender, subject and date."""
from __future__ import annotations

import json
import logging
import re
import threading
from datetime import datetime
from email.utils import parseaddr
from typing import Any

from pydantic import BaseModel, Field

from backend.dream.engine import _fp
from backend.memory.store import Database, now_iso

log = logging.getLogger("aura.watch")
CONF_KEY, SEEN_KEY = "watch_config", "watch_seen"
IMPORTANT_LABELS = {"bug", "blocker", "critical", "security", "urgent", "p0", "p1", "regression", "crash"}
IMPORTANT_WORDS = re.compile(r"\b(?:crash|security|vulnerab\w*|urgent|blocker|data loss|broken|outage|regression)\b", re.I)
URGENT_MAIL = re.compile(r"\b(?:interview|deadline|offer|urgent|asap|action required|shortlisted|scholarship|"
                         r"admission|due (?:today|tomorrow))\b", re.I)


class WatchConfig(BaseModel):
    github: bool = True
    email: bool = False
    important_senders: list[str] = Field(default_factory=list, max_length=50)
    quiet_start: int = Field(22, ge=0, le=23)  # local hour
    quiet_end: int = Field(7, ge=0, le=23)
    daily_limit: int = Field(5, ge=0, le=50)
    interval_minutes: int = Field(30, ge=10, le=1440)


class Watcher:
    def __init__(self, db: Database, tools, connectors, dream) -> None:
        self.db, self.tools, self.connectors, self.dream = db, tools, connectors, dream
        self._stop = threading.Event()
        self.now = datetime.now  # tests replace this
        self.focus_active = lambda: False  # set by the container: notifications wait while you focus
        self.reminders = lambda: []        # set by the container: gentle task reminders (focus kit)

    # ---- settings and state -------------------------------------------------------------------
    def _get(self, key: str, default: Any) -> Any:
        row = self.db._one("SELECT value FROM profile WHERE key = ?", (key,))
        return json.loads(row["value"]) if row else default

    def _put(self, key: str, value: Any) -> None:
        with self.db.connect() as conn:
            conn.execute("INSERT INTO profile (key, value, updated_at) VALUES (?, ?, ?) ON CONFLICT(key) DO UPDATE "
                         "SET value = excluded.value, updated_at = excluded.updated_at", (key, json.dumps(value), now_iso()))

    def config(self) -> WatchConfig:
        return WatchConfig(**self._get(CONF_KEY, {}))

    def set_config(self, c: WatchConfig) -> dict:
        c.important_senders = [s.strip().lower() for s in c.important_senders if "@" in s][:50]
        self._put(CONF_KEY, c.model_dump())
        self.db.log_activity("watch.config", "Background watch settings changed", agent_id="security",
                             detail=c.model_dump())
        return self.status()

    def status(self) -> dict:
        c = self.config()
        conn = {s["id"]: s["connected"] for s in self.connectors.status()} if self.connectors else {}
        state = self._get(SEEN_KEY, {})
        return {"config": c.model_dump(), "last_check": state.get("_last_check"),
                "sources": [{"id": "github", "enabled": c.github, "connected": bool(conn.get("github")),
                             "repos": (self.connectors.settings("github") or {}).get("repos", []) if self.connectors else []},
                            {"id": "email", "enabled": c.email, "connected": bool(conn.get("email"))}],
                "notified_today": self._notified_today(), "quiet_now": self._quiet(c)}

    def _quiet(self, c: WatchConfig) -> bool:
        h = self.now().hour
        if c.quiet_start == c.quiet_end:
            return False
        return (h >= c.quiet_start or h < c.quiet_end) if c.quiet_start > c.quiet_end else c.quiet_start <= h < c.quiet_end

    def _notified_today(self) -> int:
        today = self.now().date().isoformat()
        return sum(1 for s in self.db._all("SELECT action, created_at FROM suggestions WHERE kind IN ('watch', 'reminder')")
                   if s["action"].get("notify") and s["action"].get("day") == today)

    # ---- one check ----------------------------------------------------------------------------
    def check(self) -> dict:
        c = self.config()
        state = self._get(SEEN_KEY, {})
        findings: list[dict] = []
        errors: list[str] = []
        if c.github and self.connectors and self.connectors.connected("github"):
            for repo in (self.connectors.settings("github") or {}).get("repos", []):
                for op in ("list_issues", "list_pulls"):
                    out = self.tools.request("developer", "github.read",
                                             {"operation": op, "repo": repo, "state": "open", "limit": 30},
                                             summary=f"Background watch: {op} in {repo}")
                    if out["status"] != "ran" or not out["result"]["ok"]:
                        errors.append(f"{repo} {op}: {out.get('reason') or out.get('result', {}).get('error')}")
                        continue
                    findings += self._diff(state, f"github:{repo}:{op}", [
                        {"key": str(i["number"]), "title": f"{repo}#{i['number']} {i['title']}", "url": i["url"],
                         "important": bool(IMPORTANT_LABELS & {lb.lower() for lb in i.get("labels", [])}
                                           or IMPORTANT_WORDS.search(i["title"])),
                         "why": ("label " + ", ".join(i.get("labels", []))) if IMPORTANT_LABELS &
                                {lb.lower() for lb in i.get("labels", [])} else "new " +
                                ("pull request" if op == "list_pulls" else "issue"),
                         "source": "GitHub"} for i in out["result"]["data"]["items"]])
        if c.email and self.connectors and self.connectors.connected("email"):
            out = self.tools.request("communication", "email.read", {"limit": 20},
                                     summary="Background watch: new mail headers")
            if out["status"] != "ran" or not out["result"]["ok"]:
                errors.append(f"inbox: {out.get('reason') or out.get('result', {}).get('error')}")
            else:
                items = []
                for msg in out["result"]["data"]["messages"]:
                    sender = parseaddr(msg["from"])[1].lower()
                    vip = sender in c.important_senders
                    urgent = bool(URGENT_MAIL.search(msg["subject"]))
                    items.append({"key": msg["message_id"] or f"{sender}|{msg['subject']}|{msg['date']}",
                                  "title": f"{msg['subject'][:100]} (from {sender or msg['from'][:60]})",
                                  "url": None, "important": vip or urgent, "source": "Inbox",
                                  "why": "important sender" if vip else ("urgent subject" if urgent else "new mail"),
                                  "evidence": f"From {msg['from'][:120]}, {msg['date'][:40]}"})
                findings += self._diff(state, "email:INBOX", items)
        state["_last_check"] = now_iso()
        self._put(SEEN_KEY, state)
        report = self._report(c, findings)
        report["reminders"] = self._remind(c)
        return {**report, "errors": errors}

    def _remind(self, c: WatchConfig) -> int:
        """Gentle task reminders: one per task per day, never in quiet hours or during focus (then saved quietly),
        and they share the daily notification limit."""
        try:
            items = self.reminders() or []
        except Exception:  # noqa: BLE001
            log.exception("reminders failed")
            return 0
        quiet = self._quiet(c) or bool(self.focus_active())
        budget = max(0, c.daily_limit - self._notified_today())
        sent = 0
        for r in items:
            notify = not quiet and budget > 0
            ok = self.dream._add("reminder", r["title"], r["detail"], "Gentle reminder from your task list." + (
                "" if notify else " Saved quietly (quiet hours, focus time or daily limit)."),
                {"type": "open", "screen": "tasks", "task_id": r["task_id"], "notify": notify, "day": r["day"],
                 "snooze": True}, _fp("reminder", r["task_id"], r["day"]))
            if ok and notify:
                budget -= 1
                sent += 1
        return sent

    def _diff(self, state: dict, source: str, items: list[dict]) -> list[dict]:
        seen = set(state.get(source, []))
        first = source not in state
        state[source] = sorted(seen | {i["key"] for i in items})[-500:]
        return [] if first else [i for i in items if i["key"] not in seen]

    def _report(self, c: WatchConfig, findings: list[dict]) -> dict:
        day = self.now().date().isoformat()
        quiet = self._quiet(c) or bool(self.focus_active())  # focus mode holds notifications (still saved)
        budget = max(0, c.daily_limit - self._notified_today())
        notified = held = digest = 0
        minor: list[dict] = []
        for f in findings:
            if not f["important"]:
                minor.append(f)
                continue
            notify = not quiet and budget > 0
            budget -= int(notify)
            ok = self.dream._add("watch", f"{f['source']}: {f['title']}"[:160],
                                 f.get("evidence") or (f["url"] or ""),
                                 f"Background watch: {f['why']}." + ("" if notify else
                                                                    " Saved quietly (quiet hours or daily limit)."),
                                 {"type": "open_url" if f["url"] else "open", "url": f["url"], "screen": "integrations",
                                  "notify": notify, "day": day}, _fp("watch", f["source"], f["key"]))
            notified += int(ok and notify)
            held += int(ok and not notify)
        if minor:
            ok = self.dream._add("watch", f"{len(minor)} other new item{'s' * (len(minor) > 1)} in your watched sources",
                                 "; ".join(f"{m['title'][:70]}" for m in minor[:5]),
                                 "Background watch digest: not urgent, so no notification.",
                                 {"type": "open", "screen": "integrations", "notify": False, "day": day,
                                  "items": [{"title": m["title"], "url": m["url"]} for m in minor[:30]]},
                                 _fp("watch-digest", day, *sorted(m["key"] for m in minor)))
            digest = int(ok)
        if findings:
            self.db.log_activity("watch.check", f"Background watch: {len(findings)} new, {notified} notified",
                                 agent_id="executive", detail={"notified": notified, "held": held})
        return {"new": len(findings), "notified": notified, "held": held, "digest": digest, "quiet": quiet}

    # ---- scheduler ----------------------------------------------------------------------------
    def start_scheduler(self) -> None:
        def loop():
            while not self._stop.wait(60 * self.config().interval_minutes):
                try:
                    self.check()
                except Exception:  # noqa: BLE001
                    log.exception("watch check failed")
        threading.Thread(target=loop, name="background-watch", daemon=True).start()

    def stop(self) -> None:
        self._stop.set()
