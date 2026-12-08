"""World Model: the people, projects, goals, organisations and topics in your life and how they
connect. Sources: your profile (projects, goals), things you add, and optional model extraction
from your conversations. Extracted items start UNCONFIRMED and never influence answers until you
confirm them."""
from __future__ import annotations

import json
import re
from typing import Any, Literal

from pydantic import BaseModel, Field

from backend import profile as profile_store
from backend.contracts import Out
from backend.memory.store import Database, new_id, now_iso

EntityType = Literal["person", "project", "goal", "organisation", "place", "skill", "topic"]
TYPES = ("person", "project", "goal", "organisation", "place", "skill", "topic")


class EntityIn(BaseModel):
    type: EntityType
    name: str = Field(min_length=1, max_length=120)
    notes: str = Field("", max_length=2000)
    workspace_id: str | None = None


class EntityOut(Out):
    id: str
    type: EntityType
    name: str
    notes: str
    source: str
    confirmed: bool
    workspace_id: str | None = None
    created_at: str
    updated_at: str
    mentions: int = 0


class RelationIn(BaseModel):
    source_id: str
    target_id: str
    kind: str = Field("related_to", pattern=r"^[a-z_]{2,30}$")


class RelationOut(Out):
    id: str
    source_id: str
    target_id: str
    kind: str
    source: str
    confirmed: bool
    created_at: str


class WorldGraphOut(Out):
    entities: list[EntityOut]
    relations: list[RelationOut]


EXTRACT_PROMPT = """Extract people, projects, organisations, places, skills and topics the USER mentions about
their own life from these messages. Reply with JSON only:
{"entities": [{"type": "person|project|organisation|place|skill|topic", "name": str, "notes": str}],
 "relations": [{"source": name, "target": name, "kind": "works_on|part_of|knows|related_to"}]}
Only include things stated in the messages. Do not guess. At most 15 entities."""


class WorldModel:
    def __init__(self, db: Database) -> None:
        self.db = db

    # ---- entities -------------------------------------------------------------------------
    def _row(self, r: dict) -> dict:
        r["confirmed"] = bool(r["confirmed"])
        return r

    def list(self, include_unconfirmed: bool = True, workspace_id: str | None = None) -> list[dict]:
        sql = "SELECT * FROM entities"
        conds, params = [], []
        if not include_unconfirmed:
            conds.append("confirmed = 1")
        if workspace_id:
            conds.append("(workspace_id = ? OR workspace_id IS NULL)")
            params.append(workspace_id)
        if conds:
            sql += " WHERE " + " AND ".join(conds)
        rows = [self._row(r) for r in self.db._all(sql + " ORDER BY type, name", tuple(params))]
        texts = self._texts()
        for r in rows:
            r["mentions"] = sum(1 for t in texts if _mentions(r["name"], t))
        return rows

    def get(self, entity_id: str) -> dict | None:
        r = self.db._one("SELECT * FROM entities WHERE id = ?", (entity_id,))
        return self._row(r) if r else None

    def find(self, type_: str, name: str) -> dict | None:
        r = self.db._one("SELECT * FROM entities WHERE type = ? AND name = ? COLLATE NOCASE", (type_, name.strip()))
        return self._row(r) if r else None

    def upsert(self, e: EntityIn, source: str = "user", confirmed: bool = True) -> dict:
        existing = self.find(e.type, e.name)
        ts = now_iso()
        if existing:
            fields: dict[str, Any] = {"updated_at": ts}
            if e.notes and not existing["notes"]:
                fields["notes"] = e.notes
            if confirmed and not existing["confirmed"]:
                fields["confirmed"] = 1
            self.db._update("entities", existing["id"], fields)
            return self.get(existing["id"])  # type: ignore[return-value]
        row = {"id": new_id("ent"), "type": e.type, "name": e.name.strip(), "notes": e.notes, "source": source,
               "confirmed": int(confirmed), "workspace_id": e.workspace_id, "created_at": ts, "updated_at": ts}
        self.db._insert("entities", row)
        return self.get(row["id"])  # type: ignore[return-value]

    def update(self, entity_id: str, fields: dict[str, Any]) -> dict | None:
        allowed = {k: v for k, v in fields.items() if k in ("name", "notes", "confirmed", "workspace_id", "type")}
        if "confirmed" in allowed:
            allowed["confirmed"] = int(bool(allowed["confirmed"]))
        if allowed:
            allowed["updated_at"] = now_iso()
            self.db._update("entities", entity_id, allowed)
        return self.get(entity_id)

    def delete(self, entity_id: str) -> None:
        with self.db.connect() as conn:
            conn.execute("DELETE FROM entities WHERE id = ?", (entity_id,))

    # ---- relations -------------------------------------------------------------------------
    def relate(self, r: RelationIn, source: str = "user", confirmed: bool = True) -> dict:
        if r.source_id == r.target_id:
            raise ValueError("an entity cannot relate to itself")
        if not self.get(r.source_id) or not self.get(r.target_id):
            raise ValueError("entity not found")
        existing = self.db._one("SELECT * FROM relations WHERE source_id = ? AND target_id = ? AND kind = ?",
                                (r.source_id, r.target_id, r.kind))
        if existing:
            if confirmed and not existing["confirmed"]:
                self.db._update("relations", existing["id"], {"confirmed": 1})
            return self._rel(existing["id"])
        row = {"id": new_id("rel"), "source_id": r.source_id, "target_id": r.target_id, "kind": r.kind,
               "source": source, "confirmed": int(confirmed), "created_at": now_iso()}
        self.db._insert("relations", row)
        return self._rel(row["id"])

    def _rel(self, rid: str) -> dict:
        r = self.db._one("SELECT * FROM relations WHERE id = ?", (rid,))
        r["confirmed"] = bool(r["confirmed"])  # type: ignore[index]
        return r  # type: ignore[return-value]

    def relations(self, include_unconfirmed: bool = True) -> list[dict]:
        rows = self.db._all("SELECT * FROM relations" + ("" if include_unconfirmed else " WHERE confirmed = 1"))
        for r in rows:
            r["confirmed"] = bool(r["confirmed"])
        return rows

    def unrelate(self, relation_id: str) -> None:
        with self.db.connect() as conn:
            conn.execute("DELETE FROM relations WHERE id = ?", (relation_id,))

    def confirm(self, entity_id: str) -> dict | None:
        with self.db.connect() as conn:
            conn.execute("UPDATE relations SET confirmed = 1 WHERE (source_id = ? OR target_id = ?) AND source_id IN "
                         "(SELECT id FROM entities WHERE confirmed = 1 OR id = ?) AND target_id IN "
                         "(SELECT id FROM entities WHERE confirmed = 1 OR id = ?)",
                         (entity_id, entity_id, entity_id, entity_id))
        return self.update(entity_id, {"confirmed": True})

    # ---- sync & extraction ----------------------------------------------------------------
    def sync_profile(self) -> int:
        """Projects and goals in your profile become confirmed entities (never deleted automatically)."""
        prof = profile_store.load(self.db)
        n = 0
        for p in prof.projects:
            if p.strip():
                self.upsert(EntityInternal(type="project", name=p), source="profile"); n += 1
        for g in prof.goals:
            if g.strip():
                goal = self.upsert(EntityInternal(type="goal", name=g[:120]), source="profile"); n += 1
                for p in prof.projects:
                    if _mentions(p, g):
                        proj = self.find("project", p)
                        if proj:
                            self.relate(RelationIn(source_id=proj["id"], target_id=goal["id"], kind="supports"),
                                        source="profile")
        return n

    def extract(self, router, limit_messages: int = 40) -> dict:
        """Ask the model for entities in your recent messages. Results are unconfirmed."""
        msgs = self.db._all("SELECT content FROM messages WHERE role = 'user' ORDER BY created_at DESC LIMIT ?",
                            (limit_messages,))
        if not msgs:
            return {"added": 0, "reason": "no messages yet"}
        text = "\n".join(f"- {m['content'][:400]}" for m in reversed(msgs))
        resp = router.chat(EXTRACT_PROMPT, [{"role": "user", "content": text}])
        if resp.provider == "offline":
            return {"added": 0, "reason": "no language model connected"}
        try:
            data = json.loads(re.search(r"\{.*\}", resp.text, re.S).group(0))  # type: ignore[union-attr]
        except (AttributeError, json.JSONDecodeError):
            return {"added": 0, "reason": "the model did not return valid JSON"}
        added, by_name = 0, {}
        for e in data.get("entities", [])[:15]:
            if not isinstance(e, dict) or e.get("type") not in TYPES or not str(e.get("name", "")).strip():
                continue
            name = str(e["name"]).strip()[:120]
            if not any(_mentions(name, m["content"]) for m in msgs):
                continue  # not actually in your messages: drop hallucinations
            before = self.find(e["type"], name)
            row = self.upsert(EntityInternal(type=e["type"], name=name, notes=str(e.get("notes", ""))[:500]),
                              source="model", confirmed=False)
            by_name[name.lower()] = row
            added += 0 if before else 1
        for r in data.get("relations", [])[:30]:
            if not isinstance(r, dict):
                continue
            s, t = by_name.get(str(r.get("source", "")).lower()), by_name.get(str(r.get("target", "")).lower())
            kind = str(r.get("kind", "related_to"))
            if s and t and re.fullmatch(r"[a-z_]{2,30}", kind):
                try:
                    self.relate(RelationIn(source_id=s["id"], target_id=t["id"], kind=kind), source="model",
                                confirmed=False)
                except ValueError:
                    pass
        self.db.log_activity("world.extract", f"World Model: {added} new items to review", agent_id="knowledge")
        return {"added": added, "reason": ""}

    def graph(self, include_unconfirmed: bool = True) -> dict:
        return {"entities": self.list(include_unconfirmed), "relations": self.relations(include_unconfirmed)}

    def context_for(self, message: str, limit: int = 5) -> list[str]:
        """Confirmed entities named in a message, with their links, for the prompt."""
        ents = [e for e in self.list(include_unconfirmed=False) if _mentions(e["name"], message)][:limit]
        if not ents:
            return []
        by_id = {e["id"]: e for e in self.list(include_unconfirmed=False)}
        out = []
        for e in ents:
            links = [f"{r['kind'].replace('_', ' ')} {by_id[r['target_id']]['name']}" for r in self.relations(False)
                     if r["source_id"] == e["id"] and r["target_id"] in by_id]
            links += [f"{by_id[r['source_id']]['name']} {r['kind'].replace('_', ' ')} it" for r in self.relations(False)
                      if r["target_id"] == e["id"] and r["source_id"] in by_id]
            out.append(f"{e['type']} {e['name']}" + (f": {e['notes'][:160]}" if e["notes"] else "") +
                       (f" ({'; '.join(links[:4])})" if links else ""))
        return out

    def _texts(self) -> list[str]:
        tasks = self.db._all("SELECT title, notes FROM tasks")
        missions = self.db._all("SELECT objective FROM missions")
        return [t["title"] + " " + (t["notes"] or "") for t in tasks] + [m["objective"] for m in missions]


class EntityInternal(EntityIn):
    type: str  # type: ignore[assignment]


def _mentions(name: str, text: str) -> bool:
    n = name.strip().lower()
    return len(n) >= 3 and re.search(rf"(?<!\w){re.escape(n)}(?!\w)", text.lower()) is not None
