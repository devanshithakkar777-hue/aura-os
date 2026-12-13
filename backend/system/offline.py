"""Offline-first badge: which AURA features work right now without internet.

Internet check: one TCP connect (no data sent) to a public DNS resolver, cached for 60 s. Each
feature says whether it needs the internet and, if it needs something local (a model, a
connected account), whether that is present."""
from __future__ import annotations

import socket
import time
from dataclasses import dataclass
from typing import Any, Callable

PROBES = (("1.1.1.1", 443), ("8.8.8.8", 443))


@dataclass(frozen=True)
class Feature:
    id: str
    label: str
    needs_internet: bool
    needs: str = ""  # "local_model" | "any_model" | "" | connector name


FEATURES = [
    Feature("chat", "Chat with AURA", False, "any_model"),
    Feature("missions", "Missions", False, "any_model"),
    Feature("files", "Files in your folders", False),
    Feature("tasks", "Tasks, focus kit and daily brief", False),
    Feature("desktop", "Open apps and projects", False),
    Feature("memory", "Memory and knowledge", False),
    Feature("voice", "Voice (local speech)", False),
    Feature("backups", "Backups and Time Machine", False),
    Feature("website", "Website builder and checks", False, "any_model"),
    Feature("research", "Research with verified sources", True, "any_model"),
    Feature("web", "Read web pages", True),
    Feature("cloud_models", "Cloud models for hard questions", True, "cloud_model"),
    Feature("email", "Email", True, "email"),
    Feature("github", "GitHub", True, "github"),
    Feature("updates", "Update check", True),
]


class OfflineStatus:
    def __init__(self, router: Any, connected: Callable[[str], bool] | None = None,
                 probe: Callable[[], bool] | None = None) -> None:
        self.router, self.connected = router, connected or (lambda name: False)
        self._probe = probe or self._tcp_probe
        self._cache: tuple[float, bool] | None = None

    @staticmethod
    def _tcp_probe() -> bool:
        for host, port in PROBES:
            try:
                with socket.create_connection((host, port), timeout=1.5):
                    return True
            except OSError:
                continue
        return False

    def internet(self) -> bool:
        now = time.monotonic()
        if self._cache and now - self._cache[0] < 60:
            return self._cache[1]
        ok = bool(self._probe())
        self._cache = (now, ok)
        return ok

    def _models(self) -> tuple[bool, bool]:
        try:
            st = self.router.status()
        except Exception:  # noqa: BLE001
            return False, False
        cloud_ids = {c.get("id") for c in st.get("cloud", [])}
        active = st.get("active")
        local = bool((st.get("ollama") or {}).get("reachable")) or (active not in (None, "offline")
                                                                     and active not in cloud_ids)
        cloud = any(c.get("configured") for c in st.get("cloud", []))
        return local, cloud

    def report(self) -> dict[str, Any]:
        online = self.internet()
        local, cloud = self._models()
        rows = []
        for f in FEATURES:
            why = ""
            if f.needs_internet and not online:
                why = "needs internet"
            elif f.needs == "any_model" and not (local or (cloud and online)):
                why = "no model: start Ollama"
            elif f.needs == "cloud_model" and not cloud:
                why = "no cloud key added"
            elif f.needs in ("email", "github") and not self.connected(f.needs):
                why = "not connected"
            rows.append({"id": f.id, "label": f.label, "needs_internet": f.needs_internet,
                         "works": not why, "reason": why})
        offline_ok = [r for r in rows if not r["needs_internet"]]
        return {"online": online, "features": rows,
                "working": sum(r["works"] for r in rows), "total": len(rows),
                "offline_capable": len(offline_ok),
                "summary": ("Online" if online else
                            f"Offline: {sum(r['works'] for r in rows)} of {len(rows)} features work")}
