"""Project command profiles and the process manager (P2-2).

AURA never runs free-text commands here. It reads the project (package.json scripts, pyproject /
requirements) and offers fixed profiles: install, dev, build, test, preview. Each run needs your
approval (privileged). Long-running profiles (dev, preview) start in the background; AURA keeps
their output in a log, finds the local URL they print, and stops them on request or when AURA
exits. Only processes AURA started can be listed or stopped.

npm install runs with --ignore-scripts unless you allow scripts on the approval card, because
package install scripts are code from the internet."""
from __future__ import annotations

import atexit
import json
import os
import re
import shutil
import signal
import subprocess
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field

from backend.memory.store import new_id
from backend.tools.runtime import ToolContext, ToolError, ToolResult, _safe_env, resolve_in_roots

Profile = Literal["install", "dev", "build", "test", "preview"]
LONG = {"dev", "preview"}
URL_RE = re.compile(r"https?://(?:localhost|127\.0\.0\.1|\[::1\]|0\.0\.0\.0)(?::\d+)?[^\s\x1b]*")


def detect(cwd: Path) -> dict[str, Any]:
    """Which profiles this project supports and the exact command for each."""
    pkg = cwd / "package.json"
    if pkg.is_file():
        try:
            scripts = (json.loads(pkg.read_text(encoding="utf-8")).get("scripts") or {})
        except ValueError as exc:
            raise ToolError(f"package.json is not valid JSON: {exc}") from exc
        pm = "pnpm" if (cwd / "pnpm-lock.yaml").is_file() else "yarn" if (cwd / "yarn.lock").is_file() else "npm"
        prof: dict[str, list[str]] = {"install": [pm, "install"] if pm != "npm" else
                                      ["npm", "ci" if (cwd / "package-lock.json").is_file() else "install"]}
        for p in ("dev", "build", "test", "preview"):
            name = p if p in scripts else ("start" if p == "dev" and "start" in scripts else None)
            if name:
                prof[p] = [pm, "run", name] if pm != "yarn" else ["yarn", name]
        return {"type": "node", "manager": pm, "profiles": prof, "scripts": scripts}
    if (cwd / "pyproject.toml").is_file() or (cwd / "requirements.txt").is_file():
        prof = {"test": ["python", "-m", "pytest", "-q"]}
        if (cwd / "index.html").is_file():
            prof["preview"] = ["python", "-m", "http.server", "0", "--bind", "127.0.0.1"]
        return {"type": "python", "profiles": prof}
    if (cwd / "index.html").is_file():
        return {"type": "static", "profiles": {"preview": ["python", "-m", "http.server", "0", "--bind", "127.0.0.1"]}}
    return {"type": "unknown", "profiles": {}}


@dataclass
class Proc:
    id: str
    argv: list[str]
    cwd: str
    log: str
    popen: subprocess.Popen
    started: float = field(default_factory=time.time)
    url: str | None = None
    mission_id: str | None = None

    def info(self) -> dict[str, Any]:
        code = self.popen.poll()
        return {"id": self.id, "command": " ".join(self.argv), "cwd": self.cwd, "pid": self.popen.pid,
                "running": code is None, "exit_code": code, "url": self.url, "log": self.log,
                "started": time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(self.started)),
                "mission_id": self.mission_id}


class ProcessManager:
    def __init__(self, log_dir: Path) -> None:
        self.log_dir, self.procs = log_dir, {}  # type: dict[str, Proc]
        self._lock = threading.Lock()
        atexit.register(self.stop_all)

    def start(self, argv: list[str], cwd: Path, mission_id: str | None = None) -> Proc:
        exe = shutil.which(argv[0])
        if exe is None:
            raise ToolError(f"{argv[0]} is not installed or not on PATH")
        self.log_dir.mkdir(parents=True, exist_ok=True)
        pid = new_id("prc")
        log = self.log_dir / f"{pid}.log"
        fh = open(log, "w", encoding="utf-8", errors="replace")  # noqa: SIM115 - closed by the reader thread
        kw: dict[str, Any] = {"creationflags": 0x08000000 | 0x00000200} if os.name == "nt" else \
            {"start_new_session": True}  # CREATE_NO_WINDOW | CREATE_NEW_PROCESS_GROUP
        env = {**_safe_env(), "BROWSER": "none", "CI": "1", "FORCE_COLOR": "0", "PYTHONUNBUFFERED": "1"}
        p = subprocess.Popen([exe, *argv[1:]], cwd=cwd, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                             stdin=subprocess.DEVNULL, text=True, encoding="utf-8", errors="replace", **kw)
        proc = Proc(pid, argv, str(cwd), str(log), p, mission_id=mission_id)

        def pump() -> None:
            for line in p.stdout:  # type: ignore[union-attr]
                fh.write(line)
                fh.flush()
                if proc.url is None and (m := URL_RE.search(line)):
                    proc.url = m.group(0).rstrip(".,)/") .replace("0.0.0.0", "127.0.0.1")
            fh.close()

        threading.Thread(target=pump, name=f"proc-{pid}", daemon=True).start()
        with self._lock:
            self.procs[pid] = proc
        return proc

    def wait(self, proc: Proc, timeout: float, until_url: bool = False) -> None:
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            if proc.popen.poll() is not None or (until_url and proc.url):
                return
            time.sleep(0.2)

    def tail(self, pid: str, lines: int = 80) -> str:
        p = self.procs.get(pid)
        if not p:
            raise ToolError("AURA did not start a process with that id")
        text = Path(p.log).read_text(encoding="utf-8", errors="replace") if Path(p.log).is_file() else ""
        return "\n".join(text.splitlines()[-lines:])

    def stop(self, pid: str) -> dict[str, Any]:
        p = self.procs.get(pid)
        if not p:
            raise ToolError("AURA did not start a process with that id")
        if p.popen.poll() is None:
            if os.name == "nt":
                subprocess.run(["taskkill", "/T", "/F", "/PID", str(p.popen.pid)], capture_output=True,
                               creationflags=0x08000000)
            else:
                try:
                    os.killpg(p.popen.pid, signal.SIGTERM)
                except ProcessLookupError:
                    pass
            try:
                p.popen.wait(10)
            except subprocess.TimeoutExpired:
                p.popen.kill()
        return p.info()

    def list(self) -> list[dict[str, Any]]:
        return [p.info() for p in self.procs.values()]

    def stop_all(self) -> None:
        for pid in list(self.procs):
            try:
                self.stop(pid)
            except Exception:  # noqa: BLE001
                pass


MANAGER: ProcessManager | None = None


def manager(ctx: ToolContext) -> ProcessManager:
    global MANAGER
    if MANAGER is None:
        MANAGER = ProcessManager(ctx.trash_dir.parent / "processes")
    return MANAGER


class RunArgs(BaseModel):
    cwd: str
    profile: Profile
    allow_scripts: bool = False   # npm/pnpm/yarn install scripts (code from the internet)
    timeout: int = Field(900, ge=10, le=1800)


class DetectArgs(BaseModel):
    cwd: str


class StopArgs(BaseModel):
    process_id: str


class LogsArgs(BaseModel):
    process_id: str
    lines: int = Field(80, ge=1, le=500)


def project_detect(a: DetectArgs, ctx: ToolContext) -> ToolResult:
    cwd = resolve_in_roots(ctx, a.cwd)
    d = detect(cwd)
    lines = [f"{k}: {' '.join(v)}" for k, v in d["profiles"].items()] or ["no runnable profiles found"]
    return ToolResult(True, f"{d['type']} project\n" + "\n".join(lines), d)


def project_run(a: RunArgs, ctx: ToolContext) -> ToolResult:
    cwd = resolve_in_roots(ctx, a.cwd)
    d = detect(cwd)
    argv = d["profiles"].get(a.profile)
    if not argv:
        raise ToolError(f"this project has no '{a.profile}' profile (found: {', '.join(d['profiles']) or 'none'})")
    argv = list(argv)
    if a.profile == "install" and d["type"] == "node" and not a.allow_scripts:
        argv.append("--ignore-scripts")
    pm = manager(ctx)
    proc = pm.start(argv, cwd, ctx.mission_id)
    if a.profile in LONG:
        pm.wait(proc, 60, until_url=True)
        info = proc.info()
        if not info["running"]:
            return ToolResult(False, pm.tail(proc.id), info, f"{' '.join(argv)} exited with {info['exit_code']}")
        return ToolResult(True, (f"Running at {proc.url}\n" if proc.url else "Running (no URL printed yet)\n")
                          + pm.tail(proc.id, 30), info)
    pm.wait(proc, a.timeout)
    info = proc.info()
    if info["running"]:
        pm.stop(proc.id)
        return ToolResult(False, pm.tail(proc.id), info, f"timed out after {a.timeout}s and was stopped")
    out = pm.tail(proc.id, 200) or f"(finished with exit code {info['exit_code']} and printed nothing)"
    return ToolResult(info["exit_code"] == 0, out, info,
                      "" if info["exit_code"] == 0 else f"exit code {info['exit_code']}")


def project_stop(a: StopArgs, ctx: ToolContext) -> ToolResult:
    info = manager(ctx).stop(a.process_id)
    return ToolResult(True, f"Stopped {info['command']}", info)


def project_logs(a: LogsArgs, ctx: ToolContext) -> ToolResult:
    return ToolResult(True, manager(ctx).tail(a.process_id, a.lines), {"process_id": a.process_id})


def register() -> None:
    from backend.tools.browser_test import register as reg_test
    from backend.tools.runtime import EXECUTORS
    reg_test()
    EXECUTORS.update({"project.detect": (DetectArgs, project_detect), "project.run": (RunArgs, project_run),
                      "project.stop": (StopArgs, project_stop), "project.logs": (LogsArgs, project_logs)})
