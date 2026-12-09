"""Parent watchdog: the backend exits when the desktop app that started it is gone.

Why: the app stops its backend on a normal quit, but if AURA.exe crashes or is force-closed the
backend kept running with the old launch token. The next launch then found port 8765 busy, assumed a
developer backend, and every request failed with 401 until a reboot. The shell now passes its own
process id in AURA_PARENT_PID, and the backend exits within a few seconds of that process ending.
Dev runs (no AURA_PARENT_PID) are unaffected."""
from __future__ import annotations

import logging
import os
import threading
from typing import Callable

import psutil

log = logging.getLogger("aura.watchdog")


def _identity(pid: int) -> float | None:
    try:
        return psutil.Process(pid).create_time()
    except (psutil.NoSuchProcess, psutil.AccessDenied, ValueError):
        return None


def parent_alive(pid: int, created: float | None) -> bool:
    """True while the same process (same pid AND start time, so a reused pid doesn't count) runs."""
    now = _identity(pid)
    if now is None:
        return False
    try:
        if psutil.Process(pid).status() == psutil.STATUS_ZOMBIE:
            return False
    except psutil.Error:
        return False
    return created is None or abs(now - created) < 1.0


def start(pid: int, on_gone: Callable[[], None] | None = None, interval: float = 2.0) -> threading.Thread | None:
    created = _identity(pid)
    if created is None:
        log.warning("AURA_PARENT_PID %s is not running; watchdog not started", pid)
        return None
    stop_fn = on_gone or (lambda: os._exit(0))  # SQLite commits are atomic; nothing half-written survives

    def loop() -> None:
        ev = threading.Event()
        while not ev.wait(interval):
            if not parent_alive(pid, created):
                log.info("desktop app (pid %s) is gone; backend exiting", pid)
                stop_fn()
                return

    t = threading.Thread(target=loop, name="aura-parent-watchdog", daemon=True)
    t.start()
    return t


def start_from_env() -> threading.Thread | None:
    raw = os.environ.get("AURA_PARENT_PID", "").strip()
    if not raw.isdigit():
        return None
    return start(int(raw))
