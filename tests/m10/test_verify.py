"""Phase 1: the Windows self-check runs its checks, never writes to the real data folder, and
reports skip (not pass) for anything it could not run."""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import pytest

from backend import verify
from backend.verify import Verifier, format_report


def _snapshot(d: Path) -> dict[str, tuple[int, float]]:
    return {str(p.relative_to(d)): (p.stat().st_size, p.stat().st_mtime) for p in d.rglob("*") if p.is_file()}


@pytest.fixture()
def real_data(tmp_path: Path) -> Path:
    """A fake 'real' data folder with an existing profile database, as an installed app would have."""
    from backend.memory.migrations import migrate
    d = tmp_path / "AURA"
    db = d / "profiles" / "default" / "database" / "aura.db"
    db.parent.mkdir(parents=True)
    migrate(str(db))
    (d / "AURA.exe").write_text("old program file", encoding="utf-8")
    return d


def test_core_checks_pass_and_real_data_is_untouched(real_data: Path, monkeypatch):
    before = _snapshot(real_data)
    monkeypatch.setenv("OLLAMA_HOST", "http://127.0.0.1:9")  # nothing listens: Ollama check must skip
    rep = Verifier(real_data_dir=real_data).run_all()
    by = {c["id"]: c for c in rep["checks"]}
    for cid in ("environment", "real_data", "migrations", "container", "backup"):
        assert by[cid]["status"] == "pass", (cid, by[cid]["detail"])
    assert by["ollama"]["status"] == "skip"
    assert by["restart"]["status"] == "skip"  # only with --restart
    assert by["real_data"]["data"]["schema_versions"]["default"] >= 7
    assert by["real_data"]["data"]["program_files_in_data_folder"] == ["AURA.exe"]
    assert _snapshot(real_data) == before, "the self-check must never write to the real data folder"


def test_skips_never_count_as_passes(real_data: Path, monkeypatch):
    monkeypatch.setenv("OLLAMA_HOST", "http://127.0.0.1:9")
    rep = Verifier(real_data_dir=real_data).run_all()
    s = rep["summary"]
    assert s["pass"] + s["fail"] + s["skip"] == len(rep["checks"])
    assert rep["ok"] == (s["fail"] == 0)
    text = format_report(rep)
    assert "SKIP" in text and f"{s['pass']} passed" in text


def test_sqlcipher_check_proves_encryption_when_available(real_data: Path):
    from backend.memory import driver
    v = Verifier(real_data_dir=real_data)
    c = v._run("sqlcipher", "x", v.c_sqlcipher)
    if not driver.sqlcipher_available():
        assert c.status == "skip"
    else:
        assert c.status == "pass", c.detail
        assert c.data["plaintext_in_file"] is False and c.data["wrong_key_refused"] is True


def test_failure_is_reported_not_raised(real_data: Path, monkeypatch):
    v = Verifier(real_data_dir=real_data)

    def boom(c):
        raise RuntimeError("disk on fire")
    c = v._run("x", "Broken check", boom)
    assert c.status == "fail" and "disk on fire" in c.detail


def test_restart_check_survives_a_real_restart(real_data: Path):
    rep_check = Verifier(real_data_dir=real_data, restart=True)
    c = rep_check._run("restart", "restart", rep_check.c_restart)
    assert c.status == "pass", c.detail


def test_cli_writes_json_and_exit_code(tmp_path: Path, real_data: Path, monkeypatch):
    monkeypatch.setenv("AURA_DATA_DIR", str(real_data))
    monkeypatch.setenv("OLLAMA_HOST", "http://127.0.0.1:9")
    monkeypatch.setattr(verify.Verifier, "c_browser", lambda self, c: None)  # environment-specific
    monkeypatch.setattr(verify.Verifier, "c_tts", lambda self, c: None)
    monkeypatch.setattr(verify.Verifier, "c_keyring", lambda self, c: None)
    out = tmp_path / "rep.json"
    code = verify.main(["--verify", "--json", str(out)])
    rep = json.loads(out.read_text(encoding="utf-8"))
    assert code == (0 if rep["ok"] else 1)
    assert rep["checks"][0]["id"] == "environment"


def test_main_module_routes_verify_flag():
    src = Path(__file__).resolve().parents[2] / "backend" / "__main__.py"
    text = src.read_text(encoding="utf-8")
    assert text.index('"--verify"') < text.index("from backend.api.main import run")


def test_watchdog_fires_when_parent_exits():
    import subprocess
    import threading
    from backend.hardening import watchdog
    child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(1.5)"])
    fired = threading.Event()
    t = watchdog.start(child.pid, on_gone=fired.set, interval=0.2)
    assert t is not None
    assert not fired.wait(0.6), "must not fire while the parent runs"
    child.wait()
    assert fired.wait(5), "must fire once the parent is gone"


def test_watchdog_ignores_reused_pid():
    from backend.hardening import watchdog
    me = os.getpid()
    assert watchdog.parent_alive(me, None)
    assert not watchdog.parent_alive(me, created=1.0)  # same pid, different start time = not our parent


def test_watchdog_not_started_without_env(monkeypatch):
    from backend.hardening import watchdog
    monkeypatch.delenv("AURA_PARENT_PID", raising=False)
    assert watchdog.start_from_env() is None


def test_backend_process_exits_when_parent_dies(tmp_path):
    """End to end: a backend started with AURA_PARENT_PID stops by itself after that process ends."""
    import subprocess
    import time
    from backend.verify import _free_port, _wait_http
    parent = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(600)"])
    port = _free_port()
    env = {**os.environ, "AURA_DATA_DIR": str(tmp_path / "d"), "AURA_PORT": str(port), "AURA_API_TOKEN": "",
           "AURA_PROVIDER": "offline", "AURA_VOICE_ENABLED": "0", "AURA_PARENT_PID": str(parent.pid)}
    backend = subprocess.Popen([sys.executable, "-m", "backend"], env=env, stdout=subprocess.DEVNULL,
                               stderr=subprocess.DEVNULL, cwd=Path(__file__).resolve().parents[2])
    try:
        _wait_http(f"http://127.0.0.1:{port}/api/v1/health", 60)
        parent.kill()
        parent.wait()
        backend.wait(timeout=20)
        assert backend.returncode is not None
    finally:
        if backend.poll() is None:
            backend.kill()
        if parent.poll() is None:
            parent.kill()


def test_slow_check_times_out_and_progress_prints(tmp_path, capsys, monkeypatch):
    import time as _t

    from backend import verify as v
    monkeypatch.setitem(v.CHECK_TIMEOUT, "slow", 1)
    ver = v.Verifier(real_data_dir=tmp_path)
    c = ver._run("slow", "A slow check", lambda c: _t.sleep(5))
    assert c.status == "fail" and "no result after 1 s" in c.detail
    out = capsys.readouterr().out
    assert "A slow check ..." in out and "FAIL" in out
