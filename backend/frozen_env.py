"""Environment fixes for the packaged (PyInstaller) backend, applied before anything imports Playwright.

PyInstaller's Playwright runtime hook sets PLAYWRIGHT_BROWSERS_PATH=0, which makes Playwright look for
Chromium inside the bundle (_internal\\playwright\\driver\\package\\.local-browsers). AURA does not bundle
browsers: scripts\\setup_browser.ps1 installs them to the normal per-user folder, %LOCALAPPDATA%\\ms-playwright.
So when the bundle has no browsers, point Playwright at that folder instead."""
from __future__ import annotations

import os
import sys
from pathlib import Path


def bundled_browsers_dir(meipass: str) -> Path:
    return Path(meipass) / "playwright" / "driver" / "package" / ".local-browsers"


def user_browsers_dir(env: dict) -> Path | None:
    base = env.get("LOCALAPPDATA")
    return Path(base) / "ms-playwright" if base else None


def fix_playwright_path(env: dict | None = None, frozen: bool | None = None, meipass: str | None = None) -> str | None:
    """Returns the path it set, or None if it left the environment alone."""
    env = os.environ if env is None else env
    frozen = getattr(sys, "frozen", False) if frozen is None else frozen
    meipass = getattr(sys, "_MEIPASS", "") if meipass is None else meipass
    if not frozen or env.get("PLAYWRIGHT_BROWSERS_PATH", "0") != "0":
        return None  # running from source, or the user chose a path themselves
    if meipass and bundled_browsers_dir(meipass).is_dir():
        return None  # browsers really are bundled
    target = user_browsers_dir(env)
    if target is None:
        return None
    env["PLAYWRIGHT_BROWSERS_PATH"] = str(target)
    return str(target)
