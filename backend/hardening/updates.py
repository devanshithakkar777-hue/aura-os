"""Update check. AURA looks for a newer version of itself and tells you; it never downloads or
installs anything by itself.

Source: your private GitHub repository (read through the GitHub connection you set up). A
release newer than this build is reported first; without releases, AURA compares this build's
commit with the latest commit on main."""
from __future__ import annotations

import json
import re
import subprocess
from typing import Any

from backend import __version__
from backend.config.settings import FROZEN, REPO_ROOT
from backend.connectors import github
from backend.memory.store import now_iso

KEY = "update_check"
DEFAULT_REPO = "devanshithakkar777-hue/aura-os"


def _ver(v: str) -> tuple[int, ...]:
    return tuple(int(x) for x in re.findall(r"\d+", v)[:3]) or (0,)


def local_commit() -> str | None:
    try:
        from backend import _build  # type: ignore[attr-defined]  # written by build_installer.ps1
        return _build.COMMIT
    except ImportError:
        pass
    if FROZEN or not (REPO_ROOT / ".git").exists():
        return None
    try:
        out = subprocess.run(["git", "-C", str(REPO_ROOT), "rev-parse", "HEAD"], capture_output=True, text=True,
                             timeout=10, check=False)
        return out.stdout.strip() or None
    except OSError:
        return None


class UpdateService:
    def __init__(self, db, connectors) -> None:
        self.db, self.connectors = db, connectors

    def last(self) -> dict[str, Any] | None:
        row = self.db._one("SELECT value FROM profile WHERE key = ?", (KEY,))
        return json.loads(row["value"]) if row else None

    def check(self, repo: str = DEFAULT_REPO) -> dict[str, Any]:
        token = self.connectors.secrets.get("GITHUB_TOKEN")
        res: dict[str, Any] = {"checked_at": now_iso(), "current_version": __version__, "current_commit": local_commit(),
                               "repo": repo, "update_available": False, "latest": None, "url": None, "error": ""}
        if not token:
            res["error"] = "Connect GitHub in Integrations so AURA can check your private repository for updates."
        else:
            try:
                with github._client(token) as c:
                    r = c.get(f"/repos/{repo}/releases/latest")
                    if r.status_code == 200:
                        rel = r.json()
                        res.update(latest=rel["tag_name"], url=rel["html_url"],
                                   update_available=_ver(rel["tag_name"]) > _ver(__version__))
                    elif r.status_code == 404:
                        cm = c.get(f"/repos/{repo}/commits/main")
                        if cm.status_code != 200:
                            res["error"] = f"GitHub said {cm.status_code} for {repo}"
                        else:
                            sha = cm.json()["sha"]
                            res.update(latest=sha[:7], url=f"https://github.com/{repo}/commits/main",
                                       update_available=bool(res["current_commit"]) and sha != res["current_commit"])
                            if not res["current_commit"]:
                                res["error"] = "This build does not know its commit, so it cannot compare."
                    else:
                        res["error"] = f"GitHub said {r.status_code}"
            except Exception as exc:  # noqa: BLE001  (offline, DNS...)
                res["error"] = f"Could not reach GitHub: {type(exc).__name__}"
        res["how_to_update"] = ("Run: git pull, then scripts\\build_installer.ps1 and install the new AURA-Setup.exe. "
                                "Your data in %LOCALAPPDATA%\\AURA is kept.")
        with self.db.connect() as conn:
            conn.execute("INSERT INTO profile (key, value, updated_at) VALUES (?, ?, ?) ON CONFLICT(key) DO UPDATE "
                         "SET value = excluded.value, updated_at = excluded.updated_at", (KEY, json.dumps(res), now_iso()))
        if res["update_available"]:
            self.db.log_activity("update.available", f"A newer AURA is available ({res['latest']})", agent_id="security")
        return res
