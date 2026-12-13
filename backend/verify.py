"""Windows self-check: `aura-backend.exe --verify` (installed app) or `python -m backend --verify` (source).

Runs every Phase 1 reliability check that can run on the machine itself and writes a JSON report.
It never touches your real AURA data: all write tests use a throwaway data folder in %TEMP%, and the
real data folder is only looked at (read-only: does it exist, how big, which schema version).

Each check reports one of:
  pass  - ran and succeeded
  fail  - ran and failed (the report says why)
  skip  - could not run here (missing optional component, or not requested); never counted as a pass

Usage:
  aura-backend.exe --verify [--json report.json] [--deep] [--restart]
    --deep     also load the speech model on the GPU and transcribe a test clip (slow, ~1 min first time)
    --restart  also start a second backend process twice to prove data survives a restart
Exit code: 0 if no check failed, 1 otherwise.
"""
from __future__ import annotations

import json
import contextlib
import os
import platform
import shutil
import socket
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import traceback
import urllib.request
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Callable

from backend import __version__
from backend.config.settings import FROZEN, Settings, default_data_dir


@dataclass
class Check:
    id: str
    name: str
    status: str = "skip"
    detail: str = ""
    ms: int = 0
    data: dict = field(default_factory=dict)


def installed_data_dir_fallback(default: Path) -> Path:
    """From a source checkout the default is <repo>/data, which is usually empty on her laptop while her real
    data lives in %LOCALAPPDATA%\\AURA (the installed app). Check the real data when the checkout has none."""
    if FROZEN or (default / "profiles").is_dir() and any((default / "profiles").iterdir()):
        return default
    base = os.environ.get("LOCALAPPDATA")
    if base and (Path(base) / "AURA" / "profiles").is_dir():
        return Path(base) / "AURA"
    return default


@contextlib.contextmanager
def _quiet_stderr():
    """Silence native (C-level) stderr for a moment. Python-level errors are still raised normally."""
    try:
        fd = sys.stderr.fileno()
    except (AttributeError, OSError, ValueError):
        yield
        return
    saved = os.dup(fd)
    try:
        with open(os.devnull, "w") as null:
            sys.stderr.flush()
            os.dup2(null.fileno(), fd)
            yield
    finally:
        sys.stderr.flush()
        os.dup2(saved, fd)
        os.close(saved)


class Verifier:
    def __init__(self, deep: bool = False, restart: bool = False, real_data_dir: Path | None = None,
                 ollama_host: str | None = None) -> None:
        self.deep, self.restart = deep, restart
        self.real_data_dir = real_data_dir or (Path(os.environ["AURA_DATA_DIR"]) if os.environ.get("AURA_DATA_DIR")
                                               else installed_data_dir_fallback(default_data_dir()))
        self.ollama_host = (ollama_host or os.environ.get("OLLAMA_HOST") or "http://127.0.0.1:11434").rstrip("/")
        if not self.ollama_host.startswith("http"):
            self.ollama_host = "http://" + self.ollama_host
        self.tmp = Path(tempfile.mkdtemp(prefix="aura-verify-"))
        self.checks: list[Check] = []

    # ---- runner -------------------------------------------------------------------------------
    def _run(self, cid: str, name: str, fn: Callable[[Check], None]) -> Check:
        c = Check(cid, name)
        start = time.monotonic()
        limit = CHECK_TIMEOUT.get(cid, 120)
        _progress(f"[{len(self.checks) + 1}/{TOTAL_CHECKS}] {name} ...")
        try:
            box: dict = {}

            def target() -> None:
                try:
                    fn(c)
                except BaseException as exc:  # noqa: BLE001 - re-raised below in this thread
                    box["exc"] = exc

            th = threading.Thread(target=target, name=f"verify-{cid}", daemon=True)
            th.start()
            th.join(limit)
            if th.is_alive():
                raise TimeoutError(f"no result after {limit} s; moved on (the check keeps running in the "
                                   f"background until this program exits)")
            if "exc" in box:
                raise box["exc"]
            if c.status == "skip" and not c.detail:
                c.detail = "not run"
        except _Skip as exc:
            c.status, c.detail = "skip", str(exc)
        except Exception as exc:  # noqa: BLE001
            c.status, c.detail = "fail", f"{type(exc).__name__}: {exc}"[:600]
            c.data["trace"] = traceback.format_exc(limit=4)[-1500:]
        c.ms = int((time.monotonic() - start) * 1000)
        self.checks.append(c)
        _progress(f"      {c.status.upper()}  {c.detail[:160]}")
        return c

    def run_all(self) -> dict:
        steps: list[tuple[str, str, Callable[[Check], None]]] = [
            ("environment", "Runtime and machine", self.c_environment),
            ("real_data", "Your data folder (read-only look)", self.c_real_data),
            ("migrations", "Fresh database and all migrations", self.c_migrations),
            ("container", "Backend starts in a throwaway profile", self.c_container),
            ("backup", "Encrypted backup: create, verify, restore", self.c_backup),
            ("sqlcipher", "Database encryption (SQLCipher)", self.c_sqlcipher),
            ("keyring", "Windows Credential Manager", self.c_keyring),
            ("gpu", "NVIDIA GPU", self.c_gpu),
            ("ollama", "Ollama and models", self.c_ollama),
            ("speech", "Speech recognition (faster-whisper)", self.c_speech),
            ("tts", "Speech output (Piper)", self.c_tts),
            ("browser", "Browser automation (Playwright + Chromium)", self.c_browser),
            ("restart", "Data survives a backend restart", self.c_restart),
        ]
        for cid, name, fn in steps:
            self._run(cid, name, fn)
        shutil.rmtree(self.tmp, ignore_errors=True)
        counts = {s: sum(1 for c in self.checks if c.status == s) for s in ("pass", "fail", "skip")}
        return {"aura_version": __version__, "frozen": FROZEN, "created": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
                "summary": counts, "ok": counts["fail"] == 0,
                "checks": [asdict(c) for c in self.checks]}

    # ---- helpers --------------------------------------------------------------------------------
    def _settings(self, sub: str) -> Settings:
        s = Settings()
        s.data_dir = (self.tmp / sub).resolve()
        s.background_jobs = False
        s.voice_enabled = False
        s.ollama_host = self.ollama_host
        return s

    # ---- checks ---------------------------------------------------------------------------------
    def c_environment(self, c: Check) -> None:
        c.data = {"os": platform.platform(), "python": sys.version.split()[0], "frozen": FROZEN,
                  "executable": sys.executable, "machine": platform.machine()}
        try:
            import psutil  # type: ignore[import-not-found]
            vm = psutil.virtual_memory()
            c.data["ram_gb"] = round(vm.total / 1e9, 1)
        except ImportError:
            pass
        free = shutil.disk_usage(self.real_data_dir.anchor or "/").free if self.real_data_dir.anchor else \
            shutil.disk_usage("/").free
        c.data["disk_free_gb"] = round(free / 1e9, 1)
        c.status = "pass"
        c.detail = f"{c.data['os']}, Python {c.data['python']}, {'installed app' if FROZEN else 'source'}"

    def c_real_data(self, c: Check) -> None:
        d = self.real_data_dir
        c.data["path"] = str(d)
        if not d.exists():
            c.status, c.detail = "pass", f"{d} does not exist yet (first run creates it)"
            return
        profiles = sorted(p.name for p in (d / "profiles").iterdir() if p.is_dir()) if (d / "profiles").is_dir() else []
        c.data["profiles"] = profiles
        versions = {}
        for prof in profiles:
            db = d / "profiles" / prof / "database" / "aura.db"
            if not db.is_file():
                continue
            marker = db.parent / "encryption.json"
            if marker.is_file() and json.loads(marker.read_text(encoding="utf-8")).get("enabled"):
                versions[prof] = "encrypted (not opened)"
                continue
            conn = sqlite3.connect(f"file:{db.as_posix()}?mode=ro", uri=True)
            try:
                row = conn.execute("SELECT MAX(version) FROM schema_migrations").fetchone()
                versions[prof] = row[0] if row else None
            except sqlite3.Error as exc:
                versions[prof] = f"unreadable: {exc}"
            finally:
                conn.close()
        c.data["schema_versions"] = versions
        stray = [n for n in ("AURA.exe", "uninstall.exe") if (d / n).exists()]
        c.data["program_files_in_data_folder"] = stray
        c.status = "pass"
        c.detail = f"{len(profiles)} profile(s); schema {versions}" + \
                   (f"; old program files still in the data folder: {stray}" if stray else "")

    def c_migrations(self, c: Check) -> None:
        from backend.memory.migrations import discover, migrate
        db = self.tmp / "mig" / "aura.db"
        db.parent.mkdir(parents=True)
        applied = migrate(str(db))
        latest = max(m.version for m in discover())
        again = migrate(str(db))
        c.data = {"applied": applied, "latest": latest, "second_run": again}
        if not applied or max(applied) != latest or again:
            c.status, c.detail = "fail", f"applied {applied}, latest {latest}, second run {again}"
            return
        c.status, c.detail = "pass", f"{len(applied)} migrations applied up to v{latest}; re-run is a no-op"

    def c_container(self, c: Check) -> None:
        from backend.api.deps import build_container
        from backend.config.secrets import SecretStore
        ct = build_container(self._settings("ct"), secrets=SecretStore("aura-verify"), threaded_missions=False)
        task = ct.db.create_task("verify task")
        conv = ct.db.create_conversation("verify")
        ct.db.add_message(conv["id"], "user", "hello")
        ok = ct.db.get_conversation(conv["id"]) is not None and bool(task["id"])
        c.data = {"schema": ct.db.schema_version(), "agents": len(ct.registry.all())}
        c.status = "pass" if ok else "fail"
        c.detail = f"schema v{c.data['schema']}, {c.data['agents']} agents, write and read ok"

    def c_backup(self, c: Check) -> None:
        from backend.api.deps import build_container
        from backend.config.secrets import SecretStore
        ct = build_container(self._settings("bk"), secrets=SecretStore("aura-verify"), threaded_missions=False)
        ct.db.create_task("before backup")
        res = ct.backups.create(password="verify-pass-123", label="verify")
        path = res["path"]
        ver = ct.backups.verify(path, password="verify-pass-123")
        ct.db.create_task("after backup")
        rest = ct.backups.restore(path, password="verify-pass-123")
        titles = [t["title"] for t in ct.db.list_tasks()]
        ok = "before backup" in titles and "after backup" not in titles
        c.data = {"verify": {k: ver.get(k) for k in ("ok", "files", "schema_version") if k in ver},
                  "restored_tasks": titles}
        c.status = "pass" if ok else "fail"
        c.detail = "backup restored to the exact earlier state" if ok else f"tasks after restore: {titles}"
        _ = rest

    def c_sqlcipher(self, c: Check) -> None:
        from backend.memory import driver
        if not driver.sqlcipher_available():
            raise _Skip("sqlcipher3 is not installed, so database encryption is unavailable "
                        "(py -m pip install sqlcipher3-wheels)")
        key = driver.new_key()
        db = str(self.tmp / "enc.db")
        conn = driver.connect(db, key)
        conn.execute("CREATE TABLE t (x TEXT)")
        conn.execute("INSERT INTO t VALUES ('secret')")
        conn.commit()
        conn.close()
        conn = driver.connect(db, key)
        val = conn.execute("SELECT x FROM t").fetchone()[0]
        conn.close()
        plain_fails = False
        try:
            p = sqlite3.connect(db)
            p.execute("SELECT * FROM t").fetchall()
            p.close()
        except sqlite3.DatabaseError:
            plain_fails = True
        wrong_fails = False
        with _quiet_stderr():  # SQLCipher logs "hmac check failed" for this intentional wrong-key probe
            try:
                w = driver.connect(db, driver.new_key())
                try:
                    w.execute("PRAGMA cipher_log_level = NONE")
                except Exception:  # noqa: BLE001  (older SQLCipher builds)
                    pass
                w.execute("SELECT * FROM t").fetchall()
                w.close()
            except Exception:  # noqa: BLE001
                wrong_fails = True
        raw = Path(db).read_bytes()
        ok = val == "secret" and plain_fails and wrong_fails and b"secret" not in raw
        c.data = {"read_with_key": val == "secret", "plain_sqlite_refused": plain_fails,
                  "wrong_key_refused": wrong_fails, "plaintext_in_file": b"secret" in raw}
        c.status = "pass" if ok else "fail"
        c.detail = "encrypted file unreadable without the key" if ok else json.dumps(c.data)

    def c_keyring(self, c: Check) -> None:
        try:
            import keyring  # type: ignore[import-not-found]
        except ImportError as exc:
            raise _Skip("keyring is not installed") from exc
        kr = keyring.get_keyring()
        backend = f"{type(kr).__module__}.{type(kr).__name__}"
        c.data["backend"] = backend
        if os.name == "nt" and "Win" not in backend:
            c.status, c.detail = "fail", f"expected Windows Credential Manager, got {backend}"
            return
        service, user, value = "AURA-verify", "selfcheck", "ok-" + str(int(time.time()))
        try:
            keyring.set_password(service, user, value)
        except Exception as exc:  # noqa: BLE001
            if os.name == "nt":
                raise
            raise _Skip(f"no OS keychain here ({backend}); AURA keeps keys in memory only") from exc
        got = keyring.get_password(service, user)
        keyring.delete_password(service, user)
        gone = keyring.get_password(service, user) is None
        c.status = "pass" if got == value and gone else "fail"
        c.detail = f"{backend}: write, read and delete of a test entry ok" if c.status == "pass" else \
            f"{backend}: read back {got!r}, deleted {gone}"

    def c_gpu(self, c: Check) -> None:
        exe = shutil.which("nvidia-smi")
        if not exe:
            raise _Skip("nvidia-smi not found (no NVIDIA driver on PATH); AURA will use the CPU")
        out = subprocess.run([exe, "--query-gpu=name,memory.total,memory.used,driver_version",
                              "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=20)
        if out.returncode != 0:
            c.status, c.detail = "fail", out.stderr.strip()[:300]
            return
        name, total, used, driver = [x.strip() for x in out.stdout.strip().splitlines()[0].split(",")]
        c.data = {"name": name, "vram_mb": int(total), "used_mb": int(used), "driver": driver}
        c.status, c.detail = "pass", f"{name}, {total} MB VRAM ({used} MB in use), driver {driver}"

    def c_ollama(self, c: Check) -> None:
        try:
            with urllib.request.urlopen(f"{self.ollama_host}/api/tags", timeout=5) as r:
                tags = json.loads(r.read())
        except OSError as exc:
            raise _Skip(f"Ollama not reachable at {self.ollama_host} ({exc}); start Ollama to check models") from exc
        names = [m.get("name", "") for m in tags.get("models", [])]
        want = os.environ.get("AURA_OLLAMA_MODEL", "qwen3:8b")
        c.data = {"models": names, "wanted": want}
        if not any(n == want or n.split(":")[0] == want.split(":")[0] and want in n for n in names):
            c.status, c.detail = "fail", f"{want} is not pulled (have: {', '.join(names) or 'none'})"
            return
        try:
            with urllib.request.urlopen(f"{self.ollama_host}/api/ps", timeout=5) as r:
                c.data["loaded"] = [{"name": m.get("name"), "vram_mb": round(m.get("size_vram", 0) / 1e6)}
                                    for m in json.loads(r.read()).get("models", [])]
        except OSError:
            pass
        c.status, c.detail = "pass", f"{want} available ({len(names)} models installed)"

    def c_speech(self, c: Check) -> None:
        from backend.voice.stt import add_cuda_dll_dirs
        add_cuda_dll_dirs()
        try:
            import ctranslate2  # type: ignore[import-not-found]
            import faster_whisper  # type: ignore[import-not-found]  # noqa: F401
        except ImportError as exc:
            raise _Skip("faster-whisper is not installed (scripts\\setup_voice.ps1)") from exc
        cuda = ctranslate2.get_cuda_device_count()
        c.data = {"cuda_devices": cuda, "faster_whisper": getattr(faster_whisper, "__version__", "?")}
        if not self.deep:
            c.status = "pass"
            c.detail = f"installed; CUDA devices seen by ctranslate2: {cuda}" + \
                       ("" if cuda else " (speech will run on the CPU)") + "; run with --deep to load the model"
            return
        import wave
        import numpy as np  # type: ignore[import-not-found]
        from faster_whisper import WhisperModel  # type: ignore[import-not-found]
        clip = self.tmp / "silence.wav"
        with wave.open(str(clip), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(16000)
            w.writeframes((np.zeros(16000, dtype=np.int16)).tobytes())
        device = "cuda" if cuda else "cpu"
        name = "large-v3-turbo" if cuda else "small"
        t = time.monotonic()
        # Use the model AURA already downloaded into your data folder, never download here: the old check
        # used the default cache, so it silently started a ~1.6 GB download and looked hung on the laptop.
        from backend.voice.stt import add_cuda_dll_dirs
        add_cuda_dll_dirs()
        root = self.real_data_dir / "models" / "whisper"
        try:
            model = WhisperModel(name, device=device, compute_type="float16" if cuda else "int8",
                                 download_root=str(root), local_files_only=True)
        except Exception as exc:  # noqa: BLE001
            if "local" in str(exc).lower() or "not found" in str(exc).lower() or "snapshot" in str(exc).lower():
                raise _Skip(f"{name} is not downloaded in {root} yet; AURA downloads it the first time you use "
                            f"voice (this check never downloads)") from exc
            raise
        list(model.transcribe(str(clip))[0])
        c.data.update({"model": name, "device": device, "load_and_run_s": round(time.monotonic() - t, 1)})
        c.status, c.detail = "pass", f"{name} loaded on {device} and ran in {c.data['load_and_run_s']} s"

    def c_tts(self, c: Check) -> None:
        import importlib.util
        if not (importlib.util.find_spec("piper_tts") or importlib.util.find_spec("piper")):
            raise _Skip("Piper is not installed (scripts\\setup_voice.ps1); Windows system voice is the fallback")
        voices = sorted(p.stem for p in (self.real_data_dir / "models" / "piper").glob("*.onnx")) \
            if (self.real_data_dir / "models" / "piper").is_dir() else []
        c.data = {"voices": voices}
        c.status = "pass" if voices else "fail"
        c.detail = f"voices: {', '.join(voices)}" if voices else "Piper installed but no voices downloaded"

    def c_browser(self, c: Check) -> None:
        try:
            from playwright.sync_api import sync_playwright  # type: ignore[import-not-found]
        except ImportError as exc:
            raise _Skip("Playwright is not installed (scripts\\setup_browser.ps1)") from exc
        shot = self.tmp / "browser.png"
        exe = os.environ.get("AURA_BROWSER_EXECUTABLE") or None
        with sync_playwright() as p:
            b = p.chromium.launch(headless=True, executable_path=exe)
            try:
                page = b.new_page(viewport={"width": 375, "height": 600})
                page.set_content("<h1 id='t'>AURA</h1>")
                text = page.inner_text("#t")
                page.screenshot(path=str(shot))
            finally:
                b.close()
        ok = text == "AURA" and shot.is_file() and shot.stat().st_size > 0
        c.status = "pass" if ok else "fail"
        c.detail = "Chromium launched, rendered a page and saved a screenshot" if ok else f"text={text!r}"

    def c_restart(self, c: Check) -> None:
        if not self.restart:
            raise _Skip("not requested (add --restart)")
        data = self.tmp / "restart"
        port = _free_port()
        cmd = [sys.executable] if FROZEN else [sys.executable, "-m", "backend"]
        env = {**os.environ, "AURA_DATA_DIR": str(data), "AURA_PORT": str(port), "AURA_API_TOKEN": "",
               "AURA_PROVIDER": "offline", "AURA_VOICE_ENABLED": "0"}
        base = f"http://127.0.0.1:{port}/api/v1"
        title = f"restart-check-{int(time.time())}"
        for round_ in (1, 2):
            proc = subprocess.Popen(cmd, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                    creationflags=0x08000000 if os.name == "nt" else 0)
            try:
                _wait_http(f"{base}/health", 60)
                if round_ == 1:
                    req = urllib.request.Request(f"{base}/tasks", data=json.dumps({"title": title}).encode(),
                                                 headers={"Content-Type": "application/json"}, method="POST")
                    urllib.request.urlopen(req, timeout=10).read()
                else:
                    with urllib.request.urlopen(f"{base}/tasks", timeout=10) as r:
                        tasks = json.loads(r.read())
                    found = any(t.get("title") == title for t in tasks)
                    c.status = "pass" if found else "fail"
                    c.detail = "task written before the restart was there after it" if found else \
                        "task missing after restart"
            finally:
                proc.terminate()
                try:
                    proc.wait(15)
                except subprocess.TimeoutExpired:
                    proc.kill()


class _Skip(Exception):
    pass


TOTAL_CHECKS = 13
CHECK_TIMEOUT = {"speech": 420, "browser": 120, "restart": 240, "ollama": 60, "gpu": 40, "backup": 180}


def _progress(line: str) -> None:
    """Print each check as it runs, so a slow check never looks like a hang."""
    try:
        print(line, flush=True)
    except Exception:  # noqa: BLE001 (no console in the windowed build)
        pass


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _wait_http(url: str, timeout: float) -> None:
    end = time.monotonic() + timeout
    last: Exception | None = None
    while time.monotonic() < end:
        try:
            urllib.request.urlopen(url, timeout=2).read()
            return
        except OSError as exc:
            last = exc
            time.sleep(0.5)
    raise TimeoutError(f"backend did not answer {url} within {timeout:.0f}s ({last})")


def format_report(rep: dict) -> str:
    icon = {"pass": "PASS", "fail": "FAIL", "skip": "SKIP"}
    lines = [f"AURA self-check {rep['aura_version']} ({'installed app' if rep['frozen'] else 'source'})", ""]
    for c in rep["checks"]:
        lines.append(f"[{icon[c['status']]}] {c['name']}: {c['detail']}")
    s = rep["summary"]
    lines += ["", f"{s['pass']} passed, {s['fail']} failed, {s['skip']} skipped. "
              + ("No failures." if rep["ok"] else "See the failures above.")]
    return "\n".join(lines)


def main(argv: list[str]) -> int:
    deep, restart = "--deep" in argv, "--restart" in argv
    out = None
    if "--json" in argv:
        i = argv.index("--json")
        out = argv[i + 1] if i + 1 < len(argv) else "aura-verify.json"
    rep = Verifier(deep=deep, restart=restart).run_all()
    text = format_report(rep)
    if out:
        Path(out).write_text(json.dumps(rep, indent=1), encoding="utf-8")
        text += f"\nReport written to {out}"
    try:
        print(text)
    except Exception:  # noqa: BLE001  (no console in the windowed build)
        pass
    if out is None and FROZEN:  # windowed build has no console: always leave a report next to the data
        fallback = Path(tempfile.gettempdir()) / "aura-verify.json"
        fallback.write_text(json.dumps(rep, indent=1), encoding="utf-8")
    return 0 if rep["ok"] else 1
