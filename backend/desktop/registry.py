"""App and project registries. Apps are discovered (Start Menu shortcuts, the App Paths registry key,
command-line tools on PATH), never hardcoded per machine; you can add or correct entries. Projects are
aliases you register ("AURA" = a folder) and can inspect, change and remove."""
from __future__ import annotations

import json
import os
import re
import shutil
from dataclasses import asdict, dataclass, field
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any

from backend.memory.store import now_iso

APPS_KEY, PROJECTS_KEY = "desktop_apps", "desktop_projects"

# How to open a folder in apps that support it. The command line is only used if the tool is
# installed (found on PATH or in the registry); nothing here assumes a path.
# {path} is replaced by the project folder. "terminal_cli" = run the CLI inside a terminal at {path}.
MECHANISMS: dict[str, dict[str, Any]] = {
    "vscode": {"names": ["visual studio code", "vs code", "vscode", "code"], "cli": "code",
               "open_folder": ["{cli}", "{path}"], "process": ["code", "code.exe"], "title": "visual studio code"},
    "cursor": {"names": ["cursor"], "cli": "cursor", "open_folder": ["{cli}", "{path}"],
               "process": ["cursor", "cursor.exe"], "title": "cursor"},
    "claude_code": {"names": ["claude code"], "cli": "claude", "terminal_cli": True,
                    "process": ["claude", "claude.exe"]},
    "terminal": {"names": ["terminal", "windows terminal", "wt", "command prompt", "cmd", "powershell"],
                 "cli": "wt", "open_folder": ["{cli}", "-d", "{path}"],
                 "process": ["windowsterminal.exe", "wt.exe", "cmd.exe", "powershell.exe", "pwsh.exe",
                             "gnome-terminal", "xterm", "bash"]},
    "explorer": {"names": ["file explorer", "explorer", "files", "folder"], "process": ["explorer.exe"]},
}
CLI_APPS = {"code": "Visual Studio Code", "cursor": "Cursor", "claude": "Claude Code", "wt": "Windows Terminal",
            "git": "Git", "docker": "Docker", "chrome": "Google Chrome", "msedge": "Microsoft Edge"}


@dataclass
class App:
    name: str
    kind: str = "shortcut"  # shortcut | exe | cli | custom
    target: str = ""  # .lnk path, .exe path or command name
    mechanism: str | None = None  # key into MECHANISMS when AURA knows how to open a folder in it
    source: str = ""


@dataclass
class Project:
    alias: str
    path: str
    repo_url: str = ""
    note: str = ""
    created_at: str = field(default_factory=now_iso)


class Ambiguous(Exception):
    def __init__(self, what: str, options: list[str]) -> None:
        super().__init__(f"\"{what}\" matches more than one: {', '.join(options)}. Which one do you mean?")
        self.options = options


class NotFound(Exception):
    pass


def norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", s.lower()).strip()


def mechanism_for(name: str) -> str | None:
    n = norm(name)
    for key, m in MECHANISMS.items():
        if n in m["names"] or any(n == norm(x) for x in m["names"]):
            return key
    return None


def start_menu_dirs() -> list[Path]:
    dirs = []
    for env in ("ProgramData", "APPDATA"):
        base = os.environ.get(env)
        if base:
            dirs.append(Path(base) / "Microsoft" / "Windows" / "Start Menu" / "Programs")
    return dirs


def _app_paths() -> list[App]:
    if os.name != "nt":
        return []
    import winreg  # type: ignore[import-not-found]
    found = []
    for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        try:
            root = winreg.OpenKey(hive, r"Software\Microsoft\Windows\CurrentVersion\App Paths")
        except OSError:
            continue
        i = 0
        while True:
            try:
                sub = winreg.EnumKey(root, i)
            except OSError:
                break
            i += 1
            try:
                exe = winreg.QueryValue(root, sub)
            except OSError:
                continue
            if exe and exe.strip('"').lower().endswith(".exe"):
                found.append(App(name=Path(sub).stem, kind="exe", target=exe.strip('"'), source="registry"))
    return found


def discover(shortcut_dirs: list[Path] | None = None) -> list[App]:
    apps: dict[str, App] = {}
    for d in shortcut_dirs if shortcut_dirs is not None else start_menu_dirs():
        if not d.is_dir():
            continue
        for lnk in d.rglob("*.lnk"):
            name = lnk.stem
            if re.search(r"uninstall|readme|help|website|release notes", name, re.I):
                continue
            apps.setdefault(norm(name), App(name=name, kind="shortcut", target=str(lnk), source="start menu",
                                            mechanism=mechanism_for(name)))
    for a in _app_paths():
        apps.setdefault(norm(a.name), a)
    for cli, label in CLI_APPS.items():
        if shutil.which(cli):
            key = norm(label)
            existing = apps.get(key)
            mech = mechanism_for(label) or mechanism_for(cli)
            if existing is None:
                apps[key] = App(name=label, kind="cli", target=cli, source="PATH", mechanism=mech)
            elif mech and not existing.mechanism:
                existing.mechanism = mech
    return sorted(apps.values(), key=lambda a: a.name.lower())


class DesktopRegistry:
    def __init__(self, db) -> None:
        self.db = db

    # ---- storage --------------------------------------------------------------------------------
    def _get(self, key: str) -> Any:
        row = self.db._one("SELECT value FROM profile WHERE key = ?", (key,))
        return json.loads(row["value"]) if row else None

    def _put(self, key: str, value: Any) -> None:
        with self.db.connect() as conn:
            conn.execute("INSERT INTO profile (key, value, updated_at) VALUES (?, ?, ?) ON CONFLICT(key) DO UPDATE "
                         "SET value = excluded.value, updated_at = excluded.updated_at",
                         (key, json.dumps(value), now_iso()))

    # ---- apps ---------------------------------------------------------------------------------
    def apps(self) -> list[App]:
        data = self._get(APPS_KEY) or {}
        found = [App(**a) for a in data.get("discovered", [])]
        custom = [App(**a) for a in data.get("custom", [])]
        merged = {norm(a.name): a for a in found}
        merged.update({norm(a.name): a for a in custom})  # your corrections win
        return sorted(merged.values(), key=lambda a: a.name.lower())

    def refresh(self, shortcut_dirs: list[Path] | None = None) -> list[App]:
        data = self._get(APPS_KEY) or {}
        data["discovered"] = [asdict(a) for a in discover(shortcut_dirs)]
        data["refreshed_at"] = now_iso()
        self._put(APPS_KEY, data)
        return self.apps()

    def ensure_apps(self) -> list[App]:
        return self.apps() if (self._get(APPS_KEY) or {}).get("discovered") is not None else self.refresh()

    def add_app(self, name: str, target: str, mechanism: str | None = None) -> App:
        if mechanism and mechanism not in MECHANISMS:
            raise ValueError(f"unknown mechanism {mechanism}")
        app = App(name=name.strip(), kind="custom", target=target.strip(), source="you",
                  mechanism=mechanism or mechanism_for(name))
        data = self._get(APPS_KEY) or {}
        data["custom"] = [a for a in data.get("custom", []) if norm(a["name"]) != norm(app.name)] + [asdict(app)]
        self._put(APPS_KEY, data)
        return app

    def find_app(self, name: str) -> App:
        apps = self.ensure_apps()
        n = norm(name)
        mech = mechanism_for(name)
        exact = [a for a in apps if norm(a.name) == n]
        if exact:
            return exact[0]
        if mech:
            withm = [a for a in apps if a.mechanism == mech]
            if withm:  # prefer the command-line entry: it can open folders
                return sorted(withm, key=lambda a: a.kind != "cli")[0]
        partial = [a for a in apps if n and (n in norm(a.name).split() or norm(a.name).startswith(n))]
        if len(partial) == 1:
            return partial[0]
        if len(partial) > 1:
            raise Ambiguous(name, [a.name for a in partial[:6]])
        raise NotFound(f"I couldn't find an app called \"{name}\" on this computer. "
                       "Refresh the app list in Settings > Desktop, or add it there.")

    # ---- projects -------------------------------------------------------------------------------
    def projects(self) -> list[Project]:
        return [Project(**p) for p in (self._get(PROJECTS_KEY) or [])]

    def add_project(self, alias: str, path: str, repo_url: str = "", note: str = "") -> Project:
        alias = alias.strip()
        p = Path(path.strip().strip('"')).expanduser()
        if not alias:
            raise ValueError("give the project a name")
        if not p.is_dir():
            raise ValueError(f"{p} is not a folder on this computer")
        proj = Project(alias=alias, path=str(p.resolve()), repo_url=repo_url.strip(), note=note)
        rest = [asdict(x) for x in self.projects() if norm(x.alias) != norm(alias)]
        self._put(PROJECTS_KEY, rest + [asdict(proj)])
        return proj

    def remove_project(self, alias: str) -> bool:
        before = self.projects()
        after = [asdict(x) for x in before if norm(x.alias) != norm(alias)]
        self._put(PROJECTS_KEY, after)
        return len(after) < len(before)

    def find_project(self, name: str) -> Project:
        n = norm(name)
        projects = self.projects()
        exact = [p for p in projects if norm(p.alias) == n or norm(Path(p.path).name) == n]
        if len(exact) == 1:
            return exact[0]
        if len(exact) > 1:
            raise Ambiguous(name, [f"{p.alias} ({p.path})" for p in exact])
        close = [p for p in projects if SequenceMatcher(None, n, norm(p.alias)).ratio() >= 0.8
                 or (n and n in norm(p.alias).split())]
        if len(close) == 1:
            return close[0]
        if len(close) > 1:
            raise Ambiguous(name, [f"{p.alias} ({p.path})" for p in close])
        raise NotFound(f"I don't know a project called \"{name}\" yet. Tell me where it is, for example: "
                       f"\"When I say {name}, I mean C:\\Users\\you\\Projects\\{name.lower()}\".")
