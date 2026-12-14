from __future__ import annotations

import re
from typing import Any, Callable

from backend.memory.store import Database, new_id, now_iso

SCOPE_RE = re.compile(r"^[a-z][a-z0-9_]*(\.[a-z0-9_*]+)+$")
# never granted by default, whatever a domain asks for
SENSITIVE = re.compile(r"^(wellness|health|medical|mental|journal|finance\.personal|identity|documents\.id|"
                       r"location|contacts|messages)(\.|$)")
DEFAULT_OPEN = {"profile.basic"}
K_ANON = 10


class ConsentError(PermissionError):
    pass


class ConsentStore:
    def __init__(self, db: Database) -> None:
        self.db = db
        self._domains: dict[str, dict[str, Callable[[], Any]]] = {}

    @staticmethod
    def _check_scope(scope: str) -> None:
        if not SCOPE_RE.match(scope):
            raise ValueError(f"scope must look like domain.area, got {scope!r}")

    @staticmethod
    def is_sensitive(scope: str) -> bool:
        return bool(SENSITIVE.match(scope))

    def _active(self, agent_id: str, scope: str) -> dict | None:
        domain = scope.split(".", 1)[0]
        return self.db._one(
            "SELECT * FROM consent_grants WHERE agent_id = ? AND revoked_at IS NULL AND (scope = ? OR scope = ?) "
            "ORDER BY (scope = ?) DESC, granted_at DESC LIMIT 1", (agent_id, scope, f"{domain}.*", scope))

    def allowed(self, agent_id: str, scope: str) -> bool:
        self._check_scope(scope)
        if scope in DEFAULT_OPEN and not self.is_sensitive(scope):
            return True
        g = self._active(agent_id, scope)
        if g and self.is_sensitive(scope) and g["scope"].endswith(".*"):
            return False  # a wildcard never covers a sensitive scope: grant it by name
        return g is not None

    def require(self, agent_id: str, scope: str) -> None:
        if not self.allowed(agent_id, scope):
            raise ConsentError(f"{agent_id} may not read {scope}: grant it in Settings > Privacy")

    def grant(self, agent_id: str, scope: str, granted_by: str = "user", note: str = "") -> dict:
        self._check_scope(scope)
        if granted_by != "user":
            raise ConsentError("only you can grant access; agents can never grant themselves anything")
        existing = self._active(agent_id, scope)
        if existing and existing["scope"] == scope:
            return existing
        row = {"id": new_id("cns"), "agent_id": agent_id, "scope": scope, "granted_at": now_iso(),
               "granted_by": "user", "revoked_at": None, "note": note[:300]}
        self.db._insert("consent_grants", row)
        self.db.log_activity("consent.granted", f"You let {agent_id} read {scope}", agent_id="security",
                             detail={"scope": scope})
        return row

    def revoke(self, agent_id: str, scope: str) -> int:
        with self.db.connect() as conn:
            n = conn.execute("UPDATE consent_grants SET revoked_at = ? WHERE agent_id = ? AND scope = ? AND "
                             "revoked_at IS NULL", (now_iso(), agent_id, scope)).rowcount
        if n:
            self.db.log_activity("consent.revoked", f"You stopped {agent_id} reading {scope}", agent_id="security",
                                 detail={"scope": scope})
        return n

    def grants(self, include_revoked: bool = False) -> list[dict]:
        sql = "SELECT * FROM consent_grants" + ("" if include_revoked else " WHERE revoked_at IS NULL")
        return self.db._all(sql + " ORDER BY granted_at DESC")

    # ---- aggregate reports -------------------------------------------------------------------------
    def set_aggregate_opt_in(self, on: bool) -> None:
        with self.db.connect() as conn:
            conn.execute("INSERT INTO consent_settings (key, value, updated_at) VALUES ('aggregate_opt_in', ?, ?) "
                         "ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at",
                         ("1" if on else "0", now_iso()))

    def aggregate_allowed(self, cohort_size: int) -> bool:
        r = self.db._one("SELECT value FROM consent_settings WHERE key = 'aggregate_opt_in'")
        return bool(r and r["value"] == "1") and cohort_size >= K_ANON

    # ---- per-domain export and delete ---------------------------------------------------------------
    def register_domain(self, domain: str, export: Callable[[], Any], delete: Callable[[], Any]) -> None:
        self._domains[domain] = {"export": export, "delete": delete}

    def domains(self) -> list[str]:
        return sorted(self._domains)

    def export_domain(self, domain: str) -> dict:
        if domain not in self._domains:
            raise KeyError(domain)
        grants = [g for g in self.grants(include_revoked=True) if g["scope"].startswith(domain + ".")]
        return {"domain": domain, "exported_at": now_iso(), "data": self._domains[domain]["export"](),
                "consent_history": grants}

    def delete_domain(self, domain: str) -> Any:
        if domain not in self._domains:
            raise KeyError(domain)
        out = self._domains[domain]["delete"]()
        with self.db.connect() as conn:
            conn.execute("UPDATE consent_grants SET revoked_at = ? WHERE scope LIKE ? AND revoked_at IS NULL",
                         (now_iso(), domain + ".%"))
        self.db.log_activity("consent.domain_deleted", f"You deleted all {domain} data", agent_id="security")
        return out
