"""Samarthya personal records (My Journey, Grow, Live, Practise history) inside AURA.

* Tables are Samarthya's own (``sam_*``) with their own migration ledger ``samarthya_schema_migrations``, so they
  never take a number in AURA's core migration sequence (docs/SHARED_FOUNDATIONS.md allows domain tables).
* Every record belongs to one consent scope from ``shared.PERSONAL_SCOPES``. You (the person at the keyboard)
  always see your own records. An agent reads a scope only with a grant you made (``ConsentStore.allowed``);
  the journal scope ``wellness.samarthya_journal`` is sensitive, so a wildcard grant never covers it.
* Journal entries are encrypted with AES-GCM. The key is random, kept in Windows Credential Manager
  (``SAMARTHYA_JOURNAL_KEY``) and never in the database. Without an OS keychain, writing to the journal is refused,
  because a key kept only in memory would make the entries unreadable after a restart.
* No scores, ranks or streaks are stored or computed; nothing here sends anything off the machine.
"""
from __future__ import annotations

import base64
import json
import os
import re
from datetime import date, datetime, timedelta, timezone
from typing import Any

from backend.memory.store import new_id, now_iso
from backend.samarthya.journey import Entry
from backend.samarthya.vocab import MASTER_SECTIONS

JOURNAL_SCOPE = "wellness.samarthya_journal"
KEY_NAME = "SAMARTHYA_JOURNAL_KEY"

# kind -> (scope, plain-language label)
KINDS: dict[str, tuple[str, str]] = {
    "profile": ("samarthya.profile", "Education, interests and skills"),
    "entry": ("samarthya.resume", "Master profile entry"),
    "resume": ("samarthya.resume", "Resume version"),
    "application": ("samarthya.applications", "Application"),
    "practice": ("samarthya.practice", "Practice session"),
    "learning": ("samarthya.learning", "Learning plan item"),
    "growth": ("samarthya.growth", "Growth log entry"),
    "venture": ("samarthya.ventures", "Venture"),
}
APPLICATION_STATUSES = ("planned", "applied", "interview", "offer", "closed", "withdrawn")
LEARNING_STATUSES = ("planned", "in_progress", "done", "dropped")
MOODS = ("very_low", "low", "okay", "good", "very_good")
PLACEHOLDER_HOSTS = re.compile(r"(^|\.)(example\.(org|com|net)|samarthya\.example|localhost)$", re.I)
SUPPORT_NOTE = ("If you feel unsafe or overwhelmed, please talk to someone you trust or a local helpline. "
                "This journal is private and never diagnoses anything.")

MIGRATIONS: list[tuple[int, str]] = [
    (1, """
    CREATE TABLE IF NOT EXISTS sam_records (
        id TEXT PRIMARY KEY,
        kind TEXT NOT NULL,
        scope TEXT NOT NULL,
        data TEXT NOT NULL,
        position INTEGER NOT NULL DEFAULT 0,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    );
    CREATE INDEX IF NOT EXISTS ix_sam_records_kind ON sam_records(kind, position);
    CREATE TABLE IF NOT EXISTS sam_journal (
        id TEXT PRIMARY KEY,
        entry_date TEXT NOT NULL,
        nonce TEXT NOT NULL,
        ciphertext TEXT NOT NULL,
        created_at TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS sam_access_log (
        id TEXT PRIMARY KEY,
        agent_id TEXT NOT NULL,
        scope TEXT NOT NULL,
        allowed INTEGER NOT NULL,
        at TEXT NOT NULL
    );
    """),
]


class RecordError(ValueError):
    """Invalid input (HTTP 422)."""


class RecordConsentError(PermissionError):
    """An agent asked for a scope it has no grant for (HTTP 403)."""


class JournalLocked(RuntimeError):
    """The journal key is unavailable (HTTP 409)."""


def migrate(db) -> list[int]:
    applied: list[int] = []
    with db.connect() as conn:
        conn.execute("CREATE TABLE IF NOT EXISTS samarthya_schema_migrations (version INTEGER PRIMARY KEY, "
                     "applied_at TEXT NOT NULL)")
        done = {r[0] for r in conn.execute("SELECT version FROM samarthya_schema_migrations").fetchall()}
        for version, sql in MIGRATIONS:
            if version in done:
                continue
            conn.executescript(sql)
            conn.execute("INSERT INTO samarthya_schema_migrations (version, applied_at) VALUES (?, ?)",
                         (version, now_iso()))
            applied.append(version)
    return applied


# ---- validation ---------------------------------------------------------------------------------------------
def _text(d: dict, key: str, *, required: bool = False, limit: int = 2000) -> str | None:
    v = d.get(key)
    if v is None or (isinstance(v, str) and not v.strip()):
        if required:
            raise RecordError(f"{key} is required")
        return None
    if not isinstance(v, str):
        raise RecordError(f"{key} must be text")
    return v.strip()[:limit]


def _date(d: dict, key: str) -> str | None:
    v = d.get(key)
    if not v:
        return None
    try:
        return date.fromisoformat(str(v)[:10]).isoformat()
    except ValueError as exc:
        raise RecordError(f"{key} must be a date like 2027-01-31") from exc


def _list(d: dict, key: str, limit: int = 50) -> list[str]:
    v = d.get(key) or []
    if not isinstance(v, list):
        raise RecordError(f"{key} must be a list")
    return [str(x).strip()[:300] for x in v if str(x).strip()][:limit]


def official_link_problem(url: str | None) -> str | None:
    """Applications link to official hiring pages only: https, a real host, no placeholders or shorteners."""
    if not url:
        return None
    m = re.match(r"^https://([^/\s:?#]+)", url.strip())
    if not m:
        return "Use the official https hiring or admissions page."
    host = m.group(1).lower()
    if PLACEHOLDER_HOSTS.search(host) or "." not in host:
        return "That link is a placeholder, not an official page."
    if host in {"bit.ly", "tinyurl.com", "t.co", "goo.gl", "rb.gy", "cutt.ly", "wa.me", "t.me"}:
        return "Shortened or chat links are not accepted; open the organisation's own careers page and copy that."
    return None


def _clean(kind: str, d: dict) -> dict:
    if not isinstance(d, dict):
        raise RecordError("data must be an object")
    if kind == "profile":
        return {"education_level": _text(d, "education_level", limit=120),
                "qualification_slug": _text(d, "qualification_slug", limit=200),
                "institution": _text(d, "institution", limit=200),
                "interests": _list(d, "interests"), "skills": _list(d, "skills"),
                "completed": _list(d, "completed"), "goals": _text(d, "goals"),
                "display_name": _text(d, "display_name", limit=80)}  # optional: anonymous use is the default
    if kind == "entry":
        section = _text(d, "section", required=True)
        if section not in MASTER_SECTIONS:
            raise RecordError(f"section must be one of: {', '.join(MASTER_SECTIONS)}")
        out = {"section": section, "title": _text(d, "title", required=True, limit=200),
               "organisation": _text(d, "organisation", limit=200), "location": _text(d, "location", limit=120),
               "start_date": _date(d, "start_date"), "end_date": _date(d, "end_date"),
               "current": bool(d.get("current")), "detail": _text(d, "detail"),
               "bullets": _list(d, "bullets", 20), "tags": _list(d, "tags", 20),
               "evidence": [e for e in (d.get("evidence") or []) if isinstance(e, dict)][:20]}
        if out["start_date"] and out["end_date"] and out["end_date"] < out["start_date"]:
            raise RecordError("end_date is before start_date")
        return out
    if kind == "resume":
        return {"name": _text(d, "name", required=True, limit=120), "target_role": _text(d, "target_role", limit=200),
                "entry_ids": _list(d, "entry_ids", 200), "summary": _text(d, "summary")}
    if kind == "application":
        url = _text(d, "official_url", limit=500)
        problem = official_link_problem(url)
        if problem:
            raise RecordError(problem)
        status = _text(d, "status") or "planned"
        if status not in APPLICATION_STATUSES:
            raise RecordError(f"status must be one of: {', '.join(APPLICATION_STATUSES)}")
        return {"title": _text(d, "title", required=True, limit=200),
                "organisation": _text(d, "organisation", required=True, limit=200),
                "official_url": url, "deadline": _date(d, "deadline"), "status": status,
                "notes": _text(d, "notes"), "opportunity_slug": _text(d, "opportunity_slug", limit=200)}
    if kind == "practice":
        return {"activity": _text(d, "activity", required=True, limit=120), "on": _date(d, "on") or date.today().isoformat(),
                "minutes": max(0, min(int(d.get("minutes") or 0), 600)), "reflection": _text(d, "reflection"),
                "next_step": _text(d, "next_step", limit=300)}  # no score, rank or streak is kept
    if kind == "learning":
        status = _text(d, "status") or "planned"
        if status not in LEARNING_STATUSES:
            raise RecordError(f"status must be one of: {', '.join(LEARNING_STATUSES)}")
        return {"title": _text(d, "title", required=True, limit=200), "status": status,
                "target_date": _date(d, "target_date"), "notes": _text(d, "notes"),
                "lesson_slug": _text(d, "lesson_slug", limit=200)}
    if kind == "growth":
        return {"title": _text(d, "title", required=True, limit=200), "on": _date(d, "on") or date.today().isoformat(),
                "kind": _text(d, "kind", limit=40) or "log", "detail": _text(d, "detail")}
    if kind == "venture":
        return {"name": _text(d, "name", required=True, limit=120), "stage": _text(d, "stage", limit=60) or "idea",
                "problem": _text(d, "problem"), "next_step": _text(d, "next_step", limit=300),
                "notes": _text(d, "notes")}
    raise RecordError(f"unknown kind {kind!r}")


# ---- journal encryption --------------------------------------------------------------------------------------
class JournalCipher:
    def __init__(self, secrets, require_keychain: bool = True) -> None:
        self.secrets = secrets
        self.require_keychain = require_keychain

    @property
    def keychain(self) -> bool:
        return getattr(self.secrets, "backend", "environment") != "environment"

    def status(self) -> dict:
        has = bool(self.secrets and self.secrets.get(KEY_NAME, env_fallback=False))
        writable = self.keychain or not self.require_keychain
        return {"encrypted": True, "key_present": has, "writable": writable,
                "key_storage": "Windows Credential Manager" if self.keychain else "unavailable (no OS keychain)",
                "note": None if writable else "The journal needs an OS keychain to keep its key; nothing was stored."}

    def _key(self, create: bool) -> bytes:
        if self.secrets is None or (not self.keychain and self.require_keychain):
            raise JournalLocked("The journal needs Windows Credential Manager to hold its key. Nothing was stored.")
        k = self.secrets.get(KEY_NAME, env_fallback=False)
        if not k:
            if not create:
                raise JournalLocked("The journal key is missing, so existing entries cannot be read.")
            k = base64.b64encode(os.urandom(32)).decode()
            self.secrets.set(KEY_NAME, k)
        return base64.b64decode(k)

    def encrypt(self, payload: dict) -> tuple[str, str]:
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        nonce = os.urandom(12)
        ct = AESGCM(self._key(create=True)).encrypt(nonce, json.dumps(payload).encode(), b"samarthya-journal")
        return base64.b64encode(nonce).decode(), base64.b64encode(ct).decode()

    def decrypt(self, nonce: str, ct: str) -> dict:
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        raw = AESGCM(self._key(create=False)).decrypt(base64.b64decode(nonce), base64.b64decode(ct),
                                                      b"samarthya-journal")
        return json.loads(raw)

    def forget(self) -> None:
        if self.secrets is not None:
            try:
                self.secrets.set(KEY_NAME, "")
            except Exception:  # noqa: BLE001
                pass


# ---- the store ---------------------------------------------------------------------------------------------
class Records:
    def __init__(self, db, consent=None, secrets=None, require_keychain: bool = True) -> None:
        self.db, self.consent = db, consent
        self.journal = JournalCipher(secrets, require_keychain)
        self.applied = migrate(db)

    # -- your own records (the person at the keyboard; no grant needed) --
    def _row(self, r: dict) -> dict:
        return {"id": r["id"], "kind": r["kind"], "scope": r["scope"], "data": r["data"] if isinstance(r["data"], dict) else json.loads(r["data"]),
                "position": r["position"], "created_at": r["created_at"], "updated_at": r["updated_at"]}

    def list(self, kind: str) -> list[dict]:
        if kind not in KINDS:
            raise RecordError(f"unknown kind {kind!r}")
        rows = self.db._all("SELECT * FROM sam_records WHERE kind = ? ORDER BY position, created_at", (kind,))
        return [self._row(r) for r in rows]

    def get(self, rid: str) -> dict:
        r = self.db._one("SELECT * FROM sam_records WHERE id = ?", (rid,))
        if not r:
            raise KeyError(rid)
        return self._row(r)

    def create(self, kind: str, data: dict) -> dict:
        if kind not in KINDS:
            raise RecordError(f"unknown kind {kind!r}")
        clean = _clean(kind, data)
        if kind == "profile" and self.list("profile"):
            return self.update(self.list("profile")[0]["id"], data)  # one profile per AURA profile
        if kind == "resume":
            self._check_entries(clean["entry_ids"])
        pos = (self.db._one("SELECT COALESCE(MAX(position), -1) + 1 AS p FROM sam_records WHERE kind = ?",
                            (kind,)) or {"p": 0})["p"]
        ts = now_iso()
        row = {"id": new_id("sam"), "kind": kind, "scope": KINDS[kind][0], "data": json.dumps(clean),
               "position": pos, "created_at": ts, "updated_at": ts}
        self.db._insert("sam_records", row)
        return self._row(row)

    def update(self, rid: str, data: dict) -> dict:
        cur = self.get(rid)
        merged = {**cur["data"], **(data or {})}
        clean = _clean(cur["kind"], merged)
        if cur["kind"] == "resume":
            self._check_entries(clean["entry_ids"])
        with self.db.connect() as conn:
            conn.execute("UPDATE sam_records SET data = ?, updated_at = ? WHERE id = ?",
                         (json.dumps(clean), now_iso(), rid))
        return self.get(rid)

    def remove(self, rid: str) -> None:
        self.get(rid)
        with self.db.connect() as conn:
            conn.execute("DELETE FROM sam_records WHERE id = ?", (rid,))

    def _check_entries(self, ids: list[str]) -> None:
        known = {r["id"] for r in self.list("entry")}
        missing = [i for i in ids if i not in known]
        if missing:
            raise RecordError(f"unknown master entries: {', '.join(missing[:5])}")

    def entries(self) -> list[Entry]:
        """Master entries as journey.Entry objects for the ported resume logic."""
        out = []
        for i, r in enumerate(self.list("entry")):
            d = r["data"]
            out.append(Entry(id=i + 1, section=d["section"], title=d["title"], organisation=d.get("organisation"),
                             location=d.get("location"),
                             start_date=date.fromisoformat(d["start_date"]) if d.get("start_date") else None,
                             end_date=date.fromisoformat(d["end_date"]) if d.get("end_date") else None,
                             current=bool(d.get("current")), detail=d.get("detail"), bullets=d.get("bullets") or [],
                             evidence=d.get("evidence") or [], tags=d.get("tags") or [], position=r["position"]))
        return out

    # -- applications: deadline reminders as .ics (no account, nothing sent) --
    def application_ics(self, rid: str, remind_days: int = 3) -> str:
        r = self.get(rid)
        if r["kind"] != "application":
            raise RecordError("not an application")
        d = r["data"]
        if not d.get("deadline"):
            raise RecordError("this application has no deadline")
        day = date.fromisoformat(d["deadline"])
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")

        def esc(s: str) -> str:
            return s.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")

        desc = f"Deadline for {d['title']} at {d['organisation']}."
        if d.get("official_url"):
            desc += f" Official page: {d['official_url']}"
        lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//AURA//Samarthya//EN", "CALSCALE:GREGORIAN",
                 "BEGIN:VEVENT", f"UID:{rid}@aura.local", f"DTSTAMP:{stamp}",
                 f"DTSTART;VALUE=DATE:{day.strftime('%Y%m%d')}",
                 f"DTEND;VALUE=DATE:{(day + timedelta(days=1)).strftime('%Y%m%d')}",
                 f"SUMMARY:{esc('Deadline: ' + d['title'] + ' (' + d['organisation'] + ')')}",
                 f"DESCRIPTION:{esc(desc)}"]
        if d.get("official_url"):
            lines.append(f"URL:{d['official_url']}")
        lines += ["BEGIN:VALARM", "ACTION:DISPLAY", f"DESCRIPTION:{esc('Deadline soon: ' + d['title'])}",
                  f"TRIGGER:-P{max(0, min(remind_days, 30))}D", "END:VALARM", "END:VEVENT", "END:VCALENDAR"]
        return "\r\n".join(lines) + "\r\n"

    # -- wellness journal (sensitive, encrypted) --
    def journal_add(self, text: str, mood: str | None = None, on: str | None = None) -> dict:
        text = (text or "").strip()
        if not text and not mood:
            raise RecordError("write something or choose a mood")
        if mood and mood not in MOODS:
            raise RecordError(f"mood must be one of: {', '.join(MOODS)}")
        day = _date({"on": on}, "on") or date.today().isoformat()
        nonce, ct = self.journal.encrypt({"text": text[:10000], "mood": mood})
        row = {"id": new_id("sjr"), "entry_date": day, "nonce": nonce, "ciphertext": ct, "created_at": now_iso()}
        self.db._insert("sam_journal", row)
        return {"id": row["id"], "entry_date": day, "text": text[:10000], "mood": mood, "created_at": row["created_at"],
                "support": SUPPORT_NOTE}

    def journal_list(self) -> list[dict]:
        rows = self.db._all("SELECT * FROM sam_journal ORDER BY entry_date DESC, created_at DESC")
        if not rows:
            return []
        out = []
        for r in rows:
            p = self.journal.decrypt(r["nonce"], r["ciphertext"])
            out.append({"id": r["id"], "entry_date": r["entry_date"], "text": p.get("text", ""),
                        "mood": p.get("mood"), "created_at": r["created_at"]})
        return out

    def journal_remove(self, jid: str) -> None:
        with self.db.connect() as conn:
            if not conn.execute("DELETE FROM sam_journal WHERE id = ?", (jid,)).rowcount:
                raise KeyError(jid)

    # -- agents: consent-gated reads, every attempt logged --
    def for_agent(self, agent_id: str, scope: str) -> list[dict]:
        if scope != JOURNAL_SCOPE and scope not in {s for s, _ in KINDS.values()}:
            raise RecordError(f"unknown scope {scope!r}")
        ok = bool(self.consent and self.consent.allowed(agent_id, scope))
        self.db._insert("sam_access_log", {"id": new_id("sal"), "agent_id": agent_id[:120], "scope": scope,
                                           "allowed": int(ok), "at": now_iso()})
        if not ok:
            raise RecordConsentError(f"{agent_id} has no grant for {scope}. Grant it in Settings > Privacy.")
        if scope == JOURNAL_SCOPE:
            return self.journal_list()
        rows = self.db._all("SELECT * FROM sam_records WHERE scope = ? ORDER BY kind, position", (scope,))
        return [self._row(r) for r in rows]

    def access_log(self, limit: int = 100) -> list[dict]:
        return self.db._all("SELECT * FROM sam_access_log ORDER BY at DESC LIMIT ?", (limit,))

    # -- summary, export, delete --
    def summary(self) -> dict:
        counts = {k: 0 for k in KINDS}
        for r in self.db._all("SELECT kind, COUNT(*) AS n FROM sam_records GROUP BY kind"):
            counts[r["kind"]] = r["n"]
        j = self.db._one("SELECT COUNT(*) AS n FROM sam_journal") or {"n": 0}
        return {"counts": counts, "journal_entries": j["n"], "journal": self.journal.status(),
                "scopes": {k: v[0] for k, v in KINDS.items()} | {"journal": JOURNAL_SCOPE}}

    def export(self) -> dict:
        out: dict[str, Any] = {k: self.list(k) for k in KINDS}
        try:
            out["journal"] = self.journal_list()
        except JournalLocked as exc:
            out["journal"] = {"error": str(exc), "encrypted_rows": self.summary()["journal_entries"]}
        out["agent_access_log"] = self.access_log(1000)
        return out

    def delete_all(self) -> int:
        with self.db.connect() as conn:
            n = conn.execute("DELETE FROM sam_records").rowcount
            n += conn.execute("DELETE FROM sam_journal").rowcount
            n += conn.execute("DELETE FROM sam_access_log").rowcount
        self.journal.forget()
        return n

