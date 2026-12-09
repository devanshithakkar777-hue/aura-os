from __future__ import annotations

import json
import re
from datetime import date, datetime, timedelta, timezone
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from pydantic import BaseModel, Field

from backend.memory.store import Database, new_id, now_iso

SOURCE_KINDS = ("official", "academic", "established", "industry", "news", "aggregator", "third_party", "other")
ACCESS = ("ok", "abstract", "metadata", "paywalled", "unreachable")
CLAIM_STATUSES = (
    # research (backend/research): identity of a scholarly work
    "verified", "partially_verified", "unverified",
    # market: how well a claim is supported
    "verified_official", "corroborated", "single_source", "opinion", "rumour", "conflicting",
    # generic
    "rejected",
)
ITEM_STATUSES = ("draft", "in_review", "published", "unpublished")
DEFAULT_STALE_DAYS = {"samarthya": 180, "market": 7, "research": 365}
TRACKING = re.compile(r"^(utm_|fbclid$|gclid$|mc_|ref$|ref_src$|cmpid$)")
AGENT_PREFIXES = ("agent:", "aura", "ai:", "claude", "model:")


_EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
_URL = re.compile(r"https?://\S+")
_DIGITS = re.compile(r"(?:\+?\d[\d\s-]{5,}\d)")       # phone, Aadhaar, account numbers
_NAME_INTRO = re.compile(r"\b(my name is|i am|i'm|this is)\s+[A-Z][a-z]+(\s+[A-Z][a-z]+)?", re.I)


def redact(text: str) -> str:
    t = _EMAIL.sub("[email]", text)
    t = _URL.sub("[link]", t)
    t = _DIGITS.sub("[number]", t)
    t = _NAME_INTRO.sub(lambda m: m.group(1) + " [name]", t)
    return re.sub(r"\s+", " ", t).strip()


def normalize_question(text: str) -> str:
    t = re.sub(r"\[(email|link|number|name)\]", " ", text.lower())
    t = re.sub(r"[^\w\s]", " ", t)
    return re.sub(r"\s+", " ", t).strip()[:200]


class ReviewError(ValueError):
    pass


def canonical_url(url: str) -> str:
    """Lower-case host, no fragment, no tracking parameters, no trailing slash: one source, one URL."""
    u = urlsplit(url.strip())
    q = urlencode([(k, v) for k, v in parse_qsl(u.query, keep_blank_values=True) if not TRACKING.match(k.lower())])
    path = u.path.rstrip("/") or "/"
    return urlunsplit(((u.scheme or "https").lower(), u.netloc.lower().removeprefix("www."), path, q, ""))


class SourceIn(BaseModel):
    scope: str = Field(min_length=2, max_length=40, pattern=r"^[a-z][a-z0-9_]*$")
    url: str = Field(min_length=4, max_length=2000)
    title: str = ""
    publisher: str = ""
    owner_group: str = ""
    kind: str = Field("other", pattern="^(" + "|".join(SOURCE_KINDS) + ")$")
    doi: str = ""
    published_on: str | None = None
    retrieved_on: str | None = None
    access: str = Field("ok", pattern="^(" + "|".join(ACCESS) + ")$")
    meta: dict[str, Any] = Field(default_factory=dict)


def _is_agent(name: str) -> bool:
    n = (name or "").strip().lower()
    return not n or n.startswith(AGENT_PREFIXES) or n in {"system", "assistant", "bot"}


def _person(actor: str) -> str:
    return actor.split(":", 1)[1] if ":" in actor else actor


class EvidenceStore:
    def __init__(self, db: Database, stale_days: dict[str, int] | None = None) -> None:
        self.db = db
        self.stale_days = {**DEFAULT_STALE_DAYS, **(stale_days or {})}

    # ---- audit -----------------------------------------------------------------------------------
    def _audit(self, target: str, actor: str, action: str, detail: str = "") -> None:
        self.db._insert("ev_audit", {"id": new_id("eva"), "target_id": target, "actor": actor, "action": action,
                                     "detail": detail[:2000], "at": now_iso()})

    def audit_log(self, target_id: str) -> list[dict]:
        return self.db._all("SELECT * FROM ev_audit WHERE target_id = ? ORDER BY at, rowid", (target_id,))

    # ---- sources ---------------------------------------------------------------------------------
    def add_source(self, s: SourceIn, actor: str = "system") -> dict:
        """Idempotent per (scope, canonical URL): re-adding updates retrieval date and fills blanks."""
        url = canonical_url(s.url)
        row = self.db._one("SELECT * FROM ev_sources WHERE scope = ? AND url = ?", (s.scope, url))
        data = s.model_dump()
        data.update(url=url, domain=urlsplit(url).netloc, retrieved_on=s.retrieved_on or now_iso(),
                    owner_group=s.owner_group or s.publisher or urlsplit(url).netloc, meta=json.dumps(s.meta))
        if row:
            upd = {k: v for k, v in data.items() if v and (k in ("retrieved_on", "access") or not row.get(k))}
            self.db._update("ev_sources", row["id"], upd)
            return self.source(row["id"])  # type: ignore[return-value]
        data["id"] = new_id("src")
        self.db._insert("ev_sources", data)
        self._audit(data["id"], actor, "source.added", url)
        return self.source(data["id"])  # type: ignore[return-value]

    def source(self, sid: str) -> dict | None:
        r = self.db._one("SELECT * FROM ev_sources WHERE id = ?", (sid,))
        if r:
            r["meta"] = json.loads(r["meta"] or "{}")
        return r

    def sources(self, scope: str, limit: int = 500) -> list[dict]:
        return self.db._all("SELECT * FROM ev_sources WHERE scope = ? ORDER BY retrieved_on DESC LIMIT ?",
                            (scope, limit))

    # ---- claims ------------------------------------------------------------------------------------
    def add_claim(self, scope: str, claim: str, source_ids: list[str], status: str, checker: str,
                  detail: dict | None = None) -> dict:
        if status not in CLAIM_STATUSES:
            raise ValueError(f"unknown claim status {status!r}")
        for sid in source_ids:
            if self.source(sid) is None:
                raise ValueError(f"unknown source {sid}")
        if status in ("verified", "verified_official", "corroborated") and not source_ids:
            raise ValueError(f"a {status} claim needs at least one source")
        cid = new_id("clm")
        self.db._insert("ev_claims", {"id": cid, "scope": scope, "claim": claim[:4000], "status": status,
                                      "checker": checker, "checked_at": now_iso(), "detail": json.dumps(detail or {})})
        with self.db.connect() as conn:
            conn.executemany("INSERT INTO ev_claim_sources (claim_id, source_id) VALUES (?, ?)",
                             [(cid, s) for s in dict.fromkeys(source_ids)])
        self._audit(cid, checker, "claim.checked", status)
        return self.claim(cid)  # type: ignore[return-value]

    def claim(self, cid: str) -> dict | None:
        r = self.db._one("SELECT * FROM ev_claims WHERE id = ?", (cid,))
        if r:
            r["detail"] = json.loads(r["detail"] or "{}")
            r["source_ids"] = [x["source_id"] for x in self.db._all(
                "SELECT source_id FROM ev_claim_sources WHERE claim_id = ?", (cid,))]
        return r

    def recheck(self, cid: str, status: str, checker: str, detail: dict | None = None) -> dict:
        if status not in CLAIM_STATUSES:
            raise ValueError(f"unknown claim status {status!r}")
        self.db._update("ev_claims", cid, {"status": status, "checker": checker, "checked_at": now_iso(),
                                           "detail": json.dumps(detail or {})})
        self._audit(cid, checker, "claim.rechecked", status)
        return self.claim(cid)  # type: ignore[return-value]

    def attach_sources(self, cid: str, source_ids: list[str], actor: str) -> dict:
        """Add sources to an existing claim (idempotent). Does not change its status: call recheck for that."""
        if self.claim(cid) is None:
            raise KeyError(cid)
        for sid in source_ids:
            if self.source(sid) is None:
                raise ValueError(f"unknown source {sid}")
        with self.db.connect() as conn:
            added = sum(conn.execute("INSERT OR IGNORE INTO ev_claim_sources (claim_id, source_id) VALUES (?, ?)",
                                     (cid, s)).rowcount for s in dict.fromkeys(source_ids))
        if added:
            self._audit(cid, actor, "claim.sources_added", ",".join(source_ids))
        return self.claim(cid)  # type: ignore[return-value]

    def independent_sources(self, cid: str) -> int:
        """Distinct owner groups behind a claim (two outlets of one media group count once)."""
        r = self.db._one("SELECT COUNT(DISTINCT s.owner_group) AS n FROM ev_claim_sources cs JOIN ev_sources s "
                         "ON s.id = cs.source_id WHERE cs.claim_id = ?", (cid,))
        return int(r["n"]) if r else 0

    # ---- reviewed items --------------------------------------------------------------------------
    def create_item(self, scope: str, title: str, body: str, created_by: str, source_id: str | None = None,
                    kind: str = "article") -> dict:
        iid, ts = new_id("evi"), now_iso()
        self.db._insert("ev_items", {"id": iid, "scope": scope, "kind": kind, "title": title, "body": body,
                                     "source_id": source_id, "status": "draft", "created_by": created_by,
                                     "created_at": ts, "updated_at": ts})
        self._audit(iid, created_by, "item.created")
        return self.item(iid)  # type: ignore[return-value]

    def item(self, iid: str) -> dict | None:
        r = self.db._one("SELECT * FROM ev_items WHERE id = ?", (iid,))
        if r:
            r["stale"] = self.is_stale(r)
        return r

    def _need(self, iid: str) -> dict:
        it = self.item(iid)
        if it is None:
            raise ReviewError("item not found")
        return it

    def edit(self, iid: str, actor: str, title: str | None = None, body: str | None = None,
             source_id: str | None = None) -> dict:
        it = self._need(iid)
        upd = {k: v for k, v in (("title", title), ("body", body), ("source_id", source_id)) if v is not None}
        if it["status"] == "published":
            upd["status"] = "draft"  # editing published content sends it back through review
            upd["reviewed_by"] = None
        self.db._update("ev_items", iid, {**upd, "updated_at": now_iso()})
        self._audit(iid, actor, "item.edited", ", ".join(upd))
        return self._need(iid)

    def submit(self, iid: str, actor: str, last_verified: str) -> dict:
        it = self._need(iid)
        if not it["source_id"]:
            raise ReviewError("a source is required before review")
        date.fromisoformat(last_verified[:10])
        self.db._update("ev_items", iid, {"status": "in_review", "last_verified": last_verified[:10],
                                          "updated_at": now_iso()})
        self._audit(iid, actor, "item.submitted", f"last verified {last_verified[:10]}")
        return self._need(iid)

    def _check_reviewer(self, it: dict, reviewer: str) -> None:
        if _is_agent(reviewer):
            raise ReviewError("the reviewer must be a named person; AURA or any agent can never review")
        if _person(reviewer).strip().lower() == _person(it["created_by"]).strip().lower():
            raise ReviewError("the reviewer must be a different person from the editor")

    def publish(self, iid: str, reviewer: str) -> dict:
        it = self._need(iid)
        if it["status"] != "in_review":
            raise ReviewError("only items in review can be published")
        if not it["source_id"] or not it["last_verified"]:
            raise ReviewError("publishing needs a source and a last-verified date")
        self._check_reviewer(it, reviewer)
        ts = now_iso()
        self.db._update("ev_items", iid, {"status": "published", "reviewed_by": reviewer, "reviewed_at": ts,
                                          "updated_at": ts})
        self._audit(iid, reviewer, "item.published")
        return self._need(iid)

    def reject(self, iid: str, reviewer: str, reason: str) -> dict:
        it = self._need(iid)
        self._check_reviewer(it, reviewer)
        self.db._update("ev_items", iid, {"status": "draft", "updated_at": now_iso()})
        self._audit(iid, reviewer, "item.rejected", reason)
        return self._need(iid)

    def unpublish(self, iid: str, reviewer: str, reason: str) -> dict:
        it = self._need(iid)
        self._check_reviewer(it, reviewer)
        self.db._update("ev_items", iid, {"status": "unpublished", "updated_at": now_iso()})
        self._audit(iid, reviewer, "item.unpublished", reason)
        return self._need(iid)

    def reverify(self, iid: str, reviewer: str, last_verified: str) -> dict:
        it = self._need(iid)
        self._check_reviewer(it, reviewer)
        date.fromisoformat(last_verified[:10])
        self.db._update("ev_items", iid, {"last_verified": last_verified[:10], "updated_at": now_iso()})
        self._audit(iid, reviewer, "item.reverified", last_verified[:10])
        return self._need(iid)

    def is_stale(self, it: dict, today: date | None = None) -> bool:
        if not it.get("last_verified"):
            return True
        days = self.stale_days.get(it["scope"], 365)
        today = today or datetime.now(timezone.utc).date()
        return date.fromisoformat(it["last_verified"][:10]) + timedelta(days=days) < today

    def published(self, scope: str, include_stale: bool = False) -> list[dict]:
        """What retrieval may use: published items only, and not stale unless asked."""
        rows = self.db._all("SELECT * FROM ev_items WHERE scope = ? AND status = 'published' ORDER BY updated_at DESC",
                            (scope,))
        out = []
        for r in rows:
            r["stale"] = self.is_stale(r)
            if include_stale or not r["stale"]:
                out.append(r)
        return out

    def items(self, scope: str, status: str | None = None) -> list[dict]:
        if status:
            return self.db._all("SELECT * FROM ev_items WHERE scope = ? AND status = ? ORDER BY updated_at DESC",
                                (scope, status))
        return self.db._all("SELECT * FROM ev_items WHERE scope = ? ORDER BY updated_at DESC", (scope,))

    # ---- unanswered questions (identity-free) -----------------------------------------------------
    def record_unanswered(self, scope: str, question: str) -> dict:
        """Count a question the domain could not answer. Stores no identity: personal details are redacted
        and nothing links the entry to a person or conversation."""
        example = redact(question)[:300].strip()
        norm = normalize_question(example)
        if not norm:
            raise ValueError("empty question")
        ts = now_iso()
        with self.db.connect() as conn:
            conn.execute("INSERT INTO ev_questions (id, scope, normalized, example, first_asked, last_asked) "
                         "VALUES (?, ?, ?, ?, ?, ?) ON CONFLICT (scope, normalized) DO UPDATE SET "
                         "times_asked = times_asked + 1, last_asked = excluded.last_asked, "
                         "status = CASE WHEN status = 'dismissed' THEN 'dismissed' ELSE 'open' END",
                         (new_id("q"), scope, norm, example, ts, ts))
        return self.db._one("SELECT * FROM ev_questions WHERE scope = ? AND normalized = ?", (scope, norm))

    def unanswered(self, scope: str, status: str = "open", limit: int = 200) -> list[dict]:
        return self.db._all("SELECT * FROM ev_questions WHERE scope = ? AND status = ? "
                            "ORDER BY times_asked DESC, last_asked DESC LIMIT ?", (scope, status, limit))

    def resolve_question(self, qid: str, reviewer: str, item_id: str | None = None, dismiss: bool = False) -> dict:
        if not reviewer.strip() or _is_agent(reviewer):
            raise ReviewError("a named person must resolve a question, not an agent")
        who = _person(reviewer)
        q = self.db._one("SELECT * FROM ev_questions WHERE id = ?", (qid,))
        if not q:
            raise KeyError(qid)
        if item_id and not self.item(item_id):
            raise ReviewError("that guidance item does not exist")
        with self.db.connect() as conn:
            conn.execute("UPDATE ev_questions SET status = ?, resolved_by = ?, item_id = ? WHERE id = ?",
                         ("dismissed" if dismiss else "answered", who, item_id, qid))
        self._audit(qid, who, "question.dismissed" if dismiss else "question.answered", item_id or "")
        return self.db._one("SELECT * FROM ev_questions WHERE id = ?", (qid,))

    # ---- domain export / delete ------------------------------------------------------------------
    def export_scope(self, scope: str) -> dict:
        claims = self.db._all("SELECT * FROM ev_claims WHERE scope = ?", (scope,))
        questions = self.db._all("SELECT * FROM ev_questions WHERE scope = ?", (scope,))
        return {"sources": self.sources(scope, 100_000), "claims": claims, "items": self.items(scope),
                "unanswered_questions": questions}

    def delete_scope(self, scope: str) -> int:
        with self.db.connect() as conn:
            n = 0
            for t in ("ev_items", "ev_claims", "ev_sources", "ev_questions"):
                n += conn.execute(f"DELETE FROM {t} WHERE scope = ?", (scope,)).rowcount  # noqa: S608 (fixed names)
        return n
