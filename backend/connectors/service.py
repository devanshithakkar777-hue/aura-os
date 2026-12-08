"""Connections you set up yourself (Settings > Connections). Agents cannot change any of this.

Each connector keeps non-secret settings in the profile table and its secret (token or app
password) in Windows Credential Manager. A connector's tools exist only while it is connected:
reads then run automatically, while anything that sends or changes something still needs your
approval for every single action."""
from __future__ import annotations

import json
from typing import Any

from backend.connectors import calendar, email, github
from backend.memory.store import Database, now_iso
from backend.tools import runtime

TOOL_CONNECTOR = {"github.read": "github", "github.modify": "github", "email.read": "email", "email.send": "email"}
SECRET = {"github": "GITHUB_TOKEN", "email": "EMAIL_APP_PASSWORD"}


def register_executors() -> None:
    runtime.EXECUTORS.update({
        "github.read": (github.GithubReadArgs, github.github_read),
        "github.modify": (github.GithubModifyArgs, github.github_modify),
        "email.send": (email.SendArgs, email.email_send),
        "email.read": (email.ReadArgs, email.email_read),
        "calendar.create_event": (calendar.EventArgs, calendar.calendar_create_event),
    })


class _KeychainOnly:
    """Connector secrets come only from what you saved in Settings, never from environment
    variables (a GITHUB_TOKEN set for other tools on your PC must not be picked up silently)."""

    def __init__(self, store) -> None:
        self._store = store

    def get(self, name: str) -> str:
        return self._store.get(name, env_fallback=False)

    def set(self, name: str, value: str) -> None:
        self._store.set(name, value)


class ConnectorService:
    def __init__(self, db: Database, secrets) -> None:
        self.db, self.secrets = db, _KeychainOnly(secrets)
        register_executors()

    def _key(self, name: str) -> str:
        return f"connector_{name}"

    def settings(self, name: str) -> dict[str, Any] | None:
        row = self.db._one("SELECT value FROM profile WHERE key = ?", (self._key(name),))
        return json.loads(row["value"]) if row else None

    def _save(self, name: str, value: dict[str, Any] | None) -> None:
        with self.db.connect() as conn:
            if value is None:
                conn.execute("DELETE FROM profile WHERE key = ?", (self._key(name),))
            else:
                conn.execute("INSERT INTO profile (key, value, updated_at) VALUES (?, ?, ?) ON CONFLICT(key) DO UPDATE "
                             "SET value = excluded.value, updated_at = excluded.updated_at",
                             (self._key(name), json.dumps(value), now_iso()))

    def connected(self, name: str) -> bool:
        return bool(self.settings(name)) and bool(self.secrets.get(SECRET[name]))

    def connections(self) -> dict[str, dict]:
        return {n: self.settings(n) or {} for n in SECRET if self.connected(n)}

    def tool_ready(self, tool: str) -> bool | None:
        """None: the tool needs no connector. Otherwise whether its connector is set up."""
        name = TOOL_CONNECTOR.get(tool)
        return None if name is None else self.connected(name)

    def status(self) -> list[dict[str, Any]]:
        gh, em = self.settings("github") or {}, self.settings("email") or {}
        return [
            {"id": "github", "label": "GitHub", "connected": self.connected("github"),
             "secret_stored": bool(self.secrets.get("GITHUB_TOKEN")), "settings": {"repos": gh.get("repos", []),
                                                                                   "login": gh.get("login", "")},
             "tools": ["github.read", "github.modify"],
             "note": "Fine-grained token with Issues read/write on the repositories you list. AURA cannot push, merge or delete."},
            {"id": "email", "label": "Email", "connected": self.connected("email"),
             "secret_stored": bool(self.secrets.get("EMAIL_APP_PASSWORD")),
             "settings": {k: em.get(k) for k in ("address", "smtp_host", "smtp_port", "imap_host", "imap_port",
                                                 "display_name") if k in em},
             "tools": ["email.read", "email.send"],
             "note": "Your mailbox over SMTP/IMAP with an app password. Every email is shown to you exactly and sent only after you approve."},
            {"id": "calendar", "label": "Calendar (.ics)", "connected": True, "secret_stored": False, "settings": {},
             "tools": ["calendar.create_event"],
             "note": "Events are saved as .ics files and opened in your calendar app after you approve. No account access."},
        ]

    # ---- set up (only from the desktop UI) ------------------------------------------------
    def set_github(self, repos: list[str], token: str | None) -> dict[str, Any]:
        clean = github.clean_repos(repos)
        login = (self.settings("github") or {}).get("login", "")
        if token:
            check = github.test_connection(token)
            if not check["ok"]:
                raise ValueError(check["error"])
            self.secrets.set("GITHUB_TOKEN", token)
            login = check["login"]
        elif not self.secrets.get("GITHUB_TOKEN"):
            raise ValueError("paste a GitHub token first")
        self._save("github", {"repos": clean, "login": login})
        self.db.log_activity("connector.github", f"GitHub connected ({len(clean)} repositories)", agent_id="security",
                             detail={"repos": clean})
        return self.status()[0]

    def set_email(self, conf: dict[str, Any], password: str | None) -> dict[str, Any]:
        s = email.EmailSettings(**conf).model_dump()
        pw = password or self.secrets.get("EMAIL_APP_PASSWORD")
        if not pw:
            raise ValueError("paste an app password first")
        check = email.test_connection(s, pw)
        if not check["ok"]:
            raise ValueError(check["error"])
        if password:
            self.secrets.set("EMAIL_APP_PASSWORD", password)
        self._save("email", s)
        self.db.log_activity("connector.email", "Email connected", agent_id="security")
        return self.status()[1]

    def disconnect(self, name: str) -> None:
        if name not in SECRET:
            raise ValueError("unknown connection")
        self.secrets.set(SECRET[name], "")
        self._save(name, None)
        self.db.log_activity(f"connector.{name}", f"{name} disconnected", agent_id="security")
