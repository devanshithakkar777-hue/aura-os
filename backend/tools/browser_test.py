"""Browser actions with console and network capture, for testing your own app (P2-3).

browser.test opens a page served by a process AURA started (a dev server or preview on this PC),
can click, type, press keys and check text, and reports everything that went wrong: console
errors, uncaught page errors, failed or 4xx/5xx requests and missing text. It only works on
those local servers, so typing and clicking can never submit anything on a real website.
Requests to other hosts are blocked and listed."""
from __future__ import annotations

import os
from pathlib import Path
from typing import Literal
from urllib.parse import urljoin, urlparse

from pydantic import BaseModel, Field

from backend.tools.runtime import ToolContext, ToolError, ToolResult, resolve_in_roots


class Step(BaseModel):
    action: Literal["click", "fill", "press", "wait", "expect_text", "goto"]
    selector: str | None = Field(None, max_length=300)
    text: str | None = Field(None, max_length=2000)   # fill value, key, expected text or path for goto
    ms: int = Field(500, ge=0, le=10000)


class TestArgs(BaseModel):
    url: str = Field(max_length=2000)
    steps: list[Step] = Field(default_factory=list, max_length=25)
    screenshot: str | None = Field(None, max_length=300)
    viewport: Literal["laptop", "phone"] = "laptop"


def _own_server(url: str) -> bool:
    """True when url points at a running server that AURA started."""
    from backend.tools import processes
    u = urlparse(url)
    if u.scheme not in ("http", "https") or u.hostname not in ("127.0.0.1", "localhost", "::1"):
        return False
    m = processes.MANAGER
    if not m:
        return False
    for p in m.procs.values():
        if p.url and p.popen.poll() is None:
            pu = urlparse(p.url)
            if (pu.port or 80) == (u.port or 80):
                return True
    return False


def browser_test(a: TestArgs, ctx: ToolContext) -> ToolResult:
    if not _own_server(a.url):
        raise ToolError("browser.test only opens servers AURA started (project.run dev or preview); for other "
                        "pages use browser.render, which is read-only")
    try:
        from playwright.sync_api import Error as PwError
        from playwright.sync_api import sync_playwright
    except ImportError as exc:
        raise ToolError("The browser is not installed. Run scripts\\setup_browser.ps1 on this PC.") from exc
    origin = urlparse(a.url)
    console: list[str] = []
    page_errors: list[str] = []
    failed: list[str] = []
    blocked: list[str] = []
    checks: list[dict] = []
    shot = None
    if a.screenshot:
        name = a.screenshot if a.screenshot.lower().endswith(".png") else a.screenshot + ".png"
        shot = resolve_in_roots(ctx, name, must_exist=False)
    vp = {"width": 390, "height": 844} if a.viewport == "phone" else {"width": 1280, "height": 900}
    exe = os.environ.get("AURA_BROWSER_EXECUTABLE") or None
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(headless=True, executable_path=exe)
            try:
                context = browser.new_context(viewport=vp, accept_downloads=False)

                def guard(route):
                    u = urlparse(route.request.url)
                    if u.scheme in ("data", "blob") or (u.hostname == origin.hostname and u.port == origin.port):
                        route.continue_()
                    else:
                        blocked.append(route.request.url[:200])
                        route.abort()

                context.route("**/*", guard)
                page = context.new_page()
                page.on("dialog", lambda d: d.dismiss())
                page.on("console", lambda m: console.append(f"{m.type}: {m.text}"[:300])
                        if m.type in ("error", "warning") else None)
                page.on("pageerror", lambda e: page_errors.append(str(e)[:300]))
                page.on("requestfailed", lambda r: failed.append(f"{r.url[:200]} ({r.failure})")
                        if r.url[:200] not in blocked else None)
                page.on("response", lambda r: failed.append(f"{r.url[:200]} (HTTP {r.status})")
                        if r.status >= 400 else None)
                page.goto(a.url, wait_until="load", timeout=30_000)
                for i, st in enumerate(a.steps, 1):
                    try:
                        if st.action == "click":
                            page.click(st.selector or "", timeout=5000)
                        elif st.action == "fill":
                            page.fill(st.selector or "", st.text or "", timeout=5000)
                        elif st.action == "press":
                            page.keyboard.press(st.text or "Enter")
                        elif st.action == "wait":
                            page.wait_for_timeout(st.ms)
                        elif st.action == "goto":
                            page.goto(urljoin(a.url, st.text or "/"), wait_until="load", timeout=30_000)
                        elif st.action == "expect_text":
                            body = page.inner_text(st.selector or "body", timeout=5000)
                            ok = (st.text or "") in body
                            checks.append({"step": i, "expect": st.text, "passed": ok})
                            continue
                        checks.append({"step": i, "action": st.action, "passed": True})
                    except PwError as exc:
                        checks.append({"step": i, "action": st.action, "passed": False,
                                       "error": str(exc).splitlines()[0][:200]})
                page.wait_for_timeout(300)
                if shot:
                    shot.parent.mkdir(parents=True, exist_ok=True)
                    page.screenshot(path=str(shot), full_page=True)
            finally:
                browser.close()
    except PwError as exc:
        raise ToolError(f"browser error: {str(exc).splitlines()[0][:300]}") from exc
    errors = [c for c in console if c.startswith("error")]
    bad_steps = [c for c in checks if not c["passed"]]
    ok = not (errors or page_errors or failed or bad_steps)
    lines = [f"{'PASS' if ok else 'FAIL'} {a.url} ({a.viewport})"]
    lines += [f"console {c}" for c in console] + [f"page error: {e}" for e in page_errors]
    lines += [f"request failed: {f}" for f in failed] + [f"blocked (other host): {b}" for b in blocked[:10]]
    lines += [f"step {c['step']} failed: {c.get('error') or 'expected text not found: ' + str(c.get('expect'))}"
              for c in bad_steps]
    return ToolResult(ok, "\n".join(lines), {"console": console, "page_errors": page_errors, "failed_requests": failed,
                                             "blocked": blocked[:20], "steps": checks,
                                             "screenshot": str(shot) if shot else None},
                      "" if ok else f"{len(errors) + len(page_errors) + len(failed) + len(bad_steps)} problem(s)")


def register() -> None:
    from backend.tools.runtime import EXECUTORS
    EXECUTORS["browser.test"] = (TestArgs, browser_test)
