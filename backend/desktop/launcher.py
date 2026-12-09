"""Open apps and projects, then verify. Every action has a precondition, the action, and a
postcondition check. The result is one of:
  verified                - the check confirmed it (a new matching process, or a window showing the project)
  attempted_not_verified  - AURA started it but could not confirm (reported honestly, never as success)
  failed                  - it could not be started (with the reason)
No shell is used; commands are argument lists. Only opening apps and folders happens here (low risk)."""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

import psutil

from backend.desktop.registry import MECHANISMS, App, DesktopRegistry, Project

CREATE_NO_WINDOW = 0x08000000
DETACHED = 0x00000008 | 0x00000200  # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP


@dataclass
class LaunchResult:
    status: str  # verified | attempted_not_verified | failed
    message: str
    app: str = ""
    project: str = ""
    path: str = ""
    command: list[str] = field(default_factory=list)
    evidence: dict = field(default_factory=dict)

    def as_dict(self) -> dict:
        return self.__dict__.copy()


def window_titles() -> list[str]:
    """Visible top-level window titles (Windows only; empty elsewhere)."""
    if os.name != "nt":
        return []
    import ctypes
    from ctypes import wintypes
    user32 = ctypes.windll.user32  # type: ignore[attr-defined]
    titles: list[str] = []
    proto = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def cb(hwnd, _):
        if user32.IsWindowVisible(hwnd):
            n = user32.GetWindowTextLengthW(hwnd)
            if n:
                buf = ctypes.create_unicode_buffer(n + 1)
                user32.GetWindowTextW(hwnd, buf, n + 1)
                titles.append(buf.value)
        return True
    user32.EnumWindows(proto(cb), 0)
    return titles


def _procs() -> dict[int, str]:
    out = {}
    for p in psutil.process_iter(["pid", "name"]):
        try:
            out[p.info["pid"]] = (p.info["name"] or "").lower()
        except psutil.Error:
            continue
    return out


class Launcher:
    def __init__(self, registry: DesktopRegistry, spawn: Callable[[list[str], str | None], None] | None = None,
                 titles: Callable[[], list[str]] = window_titles, procs: Callable[[], dict[int, str]] = _procs,
                 wait_s: float = 25.0, windows: bool | None = None) -> None:
        self.registry = registry
        self.windows = os.name == "nt" if windows is None else windows
        self.spawn = spawn or self._spawn
        self.titles, self.procs, self.wait_s = titles, procs, wait_s

    # ---- process start -------------------------------------------------------------------------
    @staticmethod
    def _spawn(argv: list[str], cwd: str | None) -> None:
        if argv and argv[0] == "@startfile":
            if os.name == "nt":
                os.startfile(argv[1])  # type: ignore[attr-defined]  # noqa: S606
            else:
                subprocess.Popen(["xdg-open", argv[1]], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return
        exe = shutil.which(argv[0]) or argv[0]
        flags = DETACHED if os.name == "nt" else 0
        subprocess.Popen([exe, *argv[1:]], cwd=cwd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, creationflags=flags, close_fds=True,
                         start_new_session=os.name != "nt")

    def _terminal_cmd(self, path: str, run: str | None) -> list[str]:
        if self.windows:
            if shutil.which("wt"):
                return ["wt", "-d", path, *([run] if run else [])]
            # cmd's start: new console window at the folder; /k keeps it open after the CLI starts
            return ["cmd", "/c", "start", "", "/D", path, "cmd", *(["/k", run] if run else [])]
        for term in ("x-terminal-emulator", "gnome-terminal", "xterm"):
            if shutil.which(term):
                return [term] + (["-e", run] if run else [])
        raise FileNotFoundError("no terminal program found")

    # ---- verification ----------------------------------------------------------------------------
    def _verify(self, before: dict[int, str], names: list[str], title_hint: str | None,
                titles_before: list[str], app_title: str | None = None,
                process_ok: bool = False) -> tuple[bool, dict]:
        """Only evidence that appeared AFTER the launch counts: a new window whose title shows the project
        (or app), or a new process of the app. A window that was already open never verifies a launch,
        unless it is the same app showing the same project (re-opening focuses the existing window)."""
        names = [n.lower() for n in names]
        hint = (title_hint or "").lower()
        seen = {t for t in titles_before}
        end = time.monotonic() + self.wait_s
        while True:
            now = self.procs()
            new = sorted({n for pid, n in now.items() if pid not in before and n in names})
            current = self.titles()
            fresh = [t for t in current if t not in seen and hint and hint in t.lower()]
            if process_ok:
                # A CLI in a terminal (Claude Code): Windows Terminal may reuse a window whose title changes,
                # so a title is ambiguous. Only a new process of the CLI itself counts.
                if new:
                    return True, {"new_processes": new, "windows": fresh[:3], "evidence": "new process"}
                fresh = []
            if fresh:
                return True, {"windows": fresh[:3], "new_processes": new, "evidence": "new window"}
            if hint and app_title:
                same = [t for t in current if hint in t.lower() and app_title in t.lower()]
                if same and time.monotonic() >= end - self.wait_s / 2:  # give a new window time first
                    return True, {"windows": same[:3], "new_processes": new,
                                  "evidence": "the app already shows this project"}
            if new and (not hint or process_ok):
                return True, {"new_processes": new, "evidence": "new process"}
            if time.monotonic() >= end:
                return False, {"new_processes": new, "window_titles_checked": bool(current),
                               "matching_old_windows": [t for t in current if hint and hint in t.lower()][:3]}
            time.sleep(0.5)

    # ---- actions ---------------------------------------------------------------------------------
    def open_app(self, name: str) -> LaunchResult:
        app = self.registry.find_app(name)
        argv = ["@startfile", app.target] if app.kind == "shortcut" else [app.target]
        mech = MECHANISMS.get(app.mechanism or "", {})
        names = mech.get("process") or [Path(app.target).stem.lower() + (".exe" if self.windows else ""),
                                        Path(app.target).stem.lower()]
        before, titles_before = self.procs(), self.titles()
        try:
            self.spawn(argv, None)
        except OSError as exc:
            return LaunchResult("failed", f"Couldn't start {app.name}: {exc}", app=app.name, command=argv)
        ok, ev = self._verify(before, names, app.name if self.windows else None, titles_before)
        return LaunchResult("verified" if ok else "attempted_not_verified",
                            f"Opened {app.name}." if ok else
                            f"I started {app.name} but couldn't confirm a window opened. Check your taskbar.",
                            app=app.name, command=argv, evidence=ev)

    def open_project(self, project: str, app_name: str | None = None) -> LaunchResult:
        proj: Project = self.registry.find_project(project)
        path = proj.path
        if not Path(path).is_dir():  # precondition
            return LaunchResult("failed", f"The folder for {proj.alias} is missing: {path}. Update it in Settings > Desktop.",
                                project=proj.alias, path=path)
        folder = Path(path).name
        if not app_name:
            argv, mech_key, label = ["@startfile", path], "explorer", "File Explorer"
        else:
            app = self.registry.find_app(app_name)
            mech_key, label = app.mechanism, app.name
            mech = MECHANISMS.get(mech_key or "")
            if not mech:
                return LaunchResult("failed", f"I don't know how to open a folder in {app.name} yet. "
                                    "I can open the app on its own, or open the folder in VS Code, Claude Code, "
                                    "Terminal or File Explorer.", app=app.name, project=proj.alias, path=path)
            cli = mech.get("cli")
            if cli and not shutil.which(cli) and app.kind != "cli":
                return LaunchResult("failed", f"{app.name} is installed, but its command-line tool \"{cli}\" is not "
                                    "on PATH, so I can't open a folder in it.", app=app.name, project=proj.alias, path=path)
            if mech.get("terminal_cli"):
                argv = self._terminal_cmd(path, cli)
            elif mech.get("open_folder"):
                argv = [a.replace("{cli}", cli or app.target).replace("{path}", path) for a in mech["open_folder"]]
            else:
                argv = ["@startfile", path]
        before, titles_before = self.procs(), self.titles()
        try:
            self.spawn(argv, path)
        except (OSError, FileNotFoundError) as exc:
            return LaunchResult("failed", f"Couldn't open {proj.alias} in {label}: {exc}", app=label,
                                project=proj.alias, path=path, command=argv)
        names = MECHANISMS.get(mech_key or "", {}).get("process", [])
        hint = folder if self.windows else None
        mech = MECHANISMS.get(mech_key or "", {})
        # a CLI started in a terminal at the folder (Claude Code): its own new process is evidence enough
        ok, ev = self._verify(before, names, hint, titles_before, mech.get("title"),
                              process_ok=bool(mech.get("terminal_cli")))
        msg = (f"Opened {proj.alias} in {label} ({path})." if ok else
               f"I started {label} on {path}, but couldn't confirm the project window. It may still be loading.")
        return LaunchResult("verified" if ok else "attempted_not_verified", msg, app=label, project=proj.alias,
                            path=path, command=argv, evidence=ev)


def describe(res: LaunchResult) -> str:
    tag = {"verified": "Verified", "attempted_not_verified": "Attempted, not verified", "failed": "Failed"}[res.status]
    return f"{res.message} ({tag})"


__all__ = ["Launcher", "LaunchResult", "describe", "window_titles", "App", "sys"]
