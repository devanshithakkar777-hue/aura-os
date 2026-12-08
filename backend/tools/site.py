"""Website tools for build missions (the restaurant benchmark): turn a drafted page into files,
check it like a reviewer would, and package it for upload after the owner agreed.

All three work only inside the current mission's own folder (no path arguments at all), never
touch the network, and never publish anything. Publishing is something you do yourself with
the packaged zip, after the owner's approval checkpoint.

site.build    extracts the HTML from an earlier step into site/index.html. Scripts and inline
              event handlers are removed: a small business page does not need them, and it
              keeps the preview safe to open.
site.check    viewport, title, headings, image alt text, internal links and anchors, external
              link syntax, no external scripts, size; then renders the page in AURA's private
              browser at 375 px (phone) and 1280 px (laptop), fails on horizontal overflow and
              saves both screenshots as evidence. If the browser is not installed the check
              FAILS and says so: AURA never reports an untested layout as tested.
site.package  zips site/ with a short README on how to publish it (Netlify Drop or GitHub Pages).
"""
from __future__ import annotations

import json
import os
import re
import zipfile
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlparse

from pydantic import BaseModel, Field

from backend.tools.runtime import ToolContext, ToolError, ToolResult

MAX_SITE_BYTES = 600_000
VIEWPORTS = {"mobile": (375, 812), "desktop": (1280, 900)}


class BuildArgs(BaseModel):
    from_step: int = Field(ge=1, le=12)


class CheckArgs(BaseModel):
    pass


class PackageArgs(BaseModel):
    pass


def _mission_dir(ctx: ToolContext) -> Path:
    if not ctx.mission_id:
        raise ToolError("website tools only run inside a mission")
    row = ctx.db._one("SELECT workspace_dir FROM missions WHERE id = ?", (ctx.mission_id,))
    if not row:
        raise ToolError("mission not found")
    return Path(row["workspace_dir"])


SCRIPT_RE = re.compile(r"<script\b[^>]*>.*?</script\s*>|<script\b[^>]*/?>", re.I | re.S)
HANDLER_RE = re.compile(r"\s+on[a-z]+\s*=\s*(\"[^\"]*\"|'[^']*'|[^\s>]+)", re.I)
JS_URL_RE = re.compile(r"(href|src)\s*=\s*([\"'])\s*javascript:[^\"']*\2", re.I)


def extract_html(text: str) -> str:
    fence = re.search(r"```(?:html)?\s*\n(.*?)```", text, re.S | re.I)
    body = fence.group(1) if fence and "<" in fence.group(1) else text
    start = re.search(r"<!doctype html|<html\b", body, re.I)
    end = body.lower().rfind("</html>")
    if not start or end < 0:
        raise ToolError("the step did not produce a complete HTML page (<html> ... </html>)")
    return body[start.start(): end + len("</html>")].strip() + "\n"


def sanitise(html: str) -> tuple[str, int]:
    removed = len(SCRIPT_RE.findall(html)) + len(HANDLER_RE.findall(html)) + len(JS_URL_RE.findall(html))
    html = SCRIPT_RE.sub("", html)
    html = HANDLER_RE.sub("", html)
    html = JS_URL_RE.sub(r'\1=\2#\2', html)
    return html, removed


def site_build(a: BuildArgs, ctx: ToolContext) -> ToolResult:
    ws = _mission_dir(ctx)
    row = ctx.db._one("SELECT output, status FROM mission_steps WHERE mission_id = ? AND idx = ?",
                      (ctx.mission_id, a.from_step))
    if not row or row["status"] != "done" or not row["output"]:
        raise ToolError(f"step {a.from_step} has no finished output to build from")
    html, removed = sanitise(extract_html(row["output"]))
    site = ws / "site"
    site.mkdir(exist_ok=True)
    (site / "index.html").write_text(html, encoding="utf-8")
    note = f" Removed {removed} script(s)/event handler(s)." if removed else ""
    return ToolResult(True, f"Built site/index.html ({len(html.encode())} bytes) from step {a.from_step}.{note}",
                      {"path": "site/index.html", "bytes": len(html.encode()), "removed_scripts": removed})


class _Scan(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.ids: set[str] = set()
        self.links: list[str] = []
        self.imgs: list[dict] = []
        self.scripts: list[str] = []
        self.meta_viewport = False
        self.title = ""
        self.h1 = 0
        self.forms: list[str] = []
        self.css: list[str] = []
        self._in_title = False

    def handle_starttag(self, tag, attrs):
        a = {k: (v or "") for k, v in attrs}
        if a.get("id"):
            self.ids.add(a["id"])
        if tag == "a" and a.get("name"):
            self.ids.add(a["name"])
        if tag == "a" and "href" in a:
            self.links.append(a["href"].strip())
        elif tag == "img":
            self.imgs.append(a)
        elif tag == "script":
            self.scripts.append(a.get("src", "(inline)"))
        elif tag == "meta" and a.get("name", "").lower() == "viewport":
            self.meta_viewport = "width=device-width" in a.get("content", "").replace(" ", "")
        elif tag == "title":
            self._in_title = True
        elif tag == "h1":
            self.h1 += 1
        elif tag == "form":
            self.forms.append(a.get("action", ""))
        elif tag == "link" and "stylesheet" in a.get("rel", "").lower():
            self.css.append(a.get("href", ""))

    def handle_endtag(self, tag):
        if tag == "title":
            self._in_title = False

    def handle_data(self, data):
        if self._in_title:
            self.title += data


def static_checks(site: Path) -> list[dict]:
    index = site / "index.html"
    html = index.read_text(encoding="utf-8", errors="replace")
    scan = _Scan()
    scan.feed(html)
    checks: list[dict] = []

    def add(name: str, ok: bool, detail: str, severity: str = "error") -> None:
        checks.append({"check": name, "passed": ok, "detail": detail, "severity": severity})

    size = sum(p.stat().st_size for p in site.rglob("*") if p.is_file())
    add("size", size <= MAX_SITE_BYTES, f"{size} bytes (limit {MAX_SITE_BYTES})")
    add("viewport", scan.meta_viewport, "meta viewport width=device-width" + ("" if scan.meta_viewport else " missing"))
    add("title", bool(scan.title.strip()), scan.title.strip()[:80] or "no <title>")
    add("heading", scan.h1 >= 1, f"{scan.h1} <h1>")
    no_alt = [i.get("src", "?")[:60] for i in scan.imgs if not i.get("alt", "").strip()]
    add("image alt text", not no_alt, "all images described" if not no_alt else f"missing alt: {', '.join(no_alt[:5])}")
    missing_imgs = [i.get("src", "") for i in scan.imgs
                    if i.get("src") and not urlparse(i["src"]).scheme and not (site / unquote(i["src"])).is_file()]
    add("images exist", not missing_imgs, "ok" if not missing_imgs else f"not found: {', '.join(missing_imgs[:5])}")
    add("no scripts", not scan.scripts, "no scripts" if not scan.scripts else f"{len(scan.scripts)} script(s)")
    ext_css = [c for c in scan.css if urlparse(c).scheme in ("http", "https")]
    add("no external stylesheets", not ext_css, "self-contained" if not ext_css else ", ".join(ext_css[:3]),
        severity="warning")
    add("no forms", not scan.forms, "no forms" if not scan.forms else
        "forms found: a static page cannot receive orders or messages; use a phone or WhatsApp link")

    broken, external, placeholder, bad = [], [], 0, []
    for href in scan.links:
        u = urlparse(href)
        if href in ("", "#"):
            placeholder += 1
        elif href.startswith("#"):
            if unquote(href[1:]) not in scan.ids:
                broken.append(href)
        elif u.scheme in ("http", "https"):
            (external if u.netloc else bad).append(href)
        elif u.scheme == "tel":
            if not re.fullmatch(r"\+?[\d\s\-()]{6,20}", unquote(u.path)):
                bad.append(href)
        elif u.scheme == "mailto":
            if "@" not in u.path:
                bad.append(href)
        elif u.scheme in ("", "file") and not u.netloc:
            target = site / unquote(u.path)
            if u.scheme == "file" or not target.resolve().is_relative_to(site.resolve()) or not target.exists():
                broken.append(href)
        elif u.scheme not in ("https", "http", "tel", "mailto", "sms", "geo"):
            bad.append(href)
    add("internal links", not broken, f"{len(scan.links)} links, all internal targets exist" if not broken
        else f"broken: {', '.join(broken[:6])}")
    add("link syntax", not bad, "ok" if not bad else f"invalid: {', '.join(bad[:6])}")
    add("placeholder links", placeholder == 0, f"{placeholder} link(s) to '#'", severity="warning")
    checks.append({"check": "external links", "passed": True, "severity": "info",
                   "detail": (f"{len(external)} listed, not opened (AURA does not browse during checks): "
                              + ", ".join(external[:6])) if external else "none"})
    return checks


def render_checks(site: Path, evidence: Path) -> list[dict]:
    try:
        from playwright.sync_api import Error as PwError
        from playwright.sync_api import sync_playwright
    except ImportError:
        return [{"check": "responsive layout", "passed": False, "severity": "error",
                 "detail": "NOT TESTED: the browser is not installed (run scripts\\setup_browser.ps1)"}]
    base = site.resolve().as_uri()
    out: list[dict] = []
    exe = os.environ.get("AURA_BROWSER_EXECUTABLE") or None
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True, executable_path=exe)
            try:
                for name, (w, h) in VIEWPORTS.items():
                    ctx = browser.new_context(viewport={"width": w, "height": h}, java_script_enabled=False,
                                              accept_downloads=False)
                    blocked: list[str] = []

                    def guard(route, blocked=blocked):
                        url = route.request.url
                        if url.startswith(base) or url.startswith("data:"):
                            route.continue_()
                        else:
                            blocked.append(url[:120])
                            route.abort()

                    ctx.route("**/*", guard)
                    page = ctx.new_page()
                    page.goto((site / "index.html").resolve().as_uri(), wait_until="load", timeout=20_000)
                    m = page.evaluate("() => ({sw: document.documentElement.scrollWidth, iw: window.innerWidth,"
                                      " sh: document.documentElement.scrollHeight,"
                                      " tiny: [...document.querySelectorAll('p,li,a,span,td')].filter(e =>"
                                      " e.innerText && e.innerText.trim() && parseFloat(getComputedStyle(e).fontSize)"
                                      " < 12).length})")
                    shot = evidence / f"{name}-{w}px.png"
                    page.screenshot(path=str(shot), full_page=True)
                    ok = m["sw"] <= m["iw"] + 1
                    out.append({"check": f"layout at {w}px ({name})", "passed": ok, "severity": "error",
                                "detail": (f"no horizontal scrolling (content {m['sw']}px, screen {m['iw']}px)" if ok
                                           else f"content is {m['sw']}px wide on a {m['iw']}px screen: it scrolls "
                                                "sideways"), "screenshot": str(shot.relative_to(evidence.parent))})
                    if m["tiny"]:
                        out.append({"check": f"readable text at {w}px", "passed": False, "severity": "warning",
                                    "detail": f"{m['tiny']} text element(s) smaller than 12px"})
                    if blocked:
                        out.append({"check": f"offline assets at {w}px", "passed": False, "severity": "warning",
                                    "detail": f"page tried to load {len(blocked)} outside resource(s): "
                                              + ", ".join(blocked[:3])})
                    ctx.close()
            finally:
                browser.close()
    except PwError as exc:
        msg = "Chromium is not installed (python -m playwright install chromium)" \
            if "Executable doesn't exist" in str(exc) else str(exc).splitlines()[0][:200]
        return [{"check": "responsive layout", "passed": False, "severity": "error", "detail": f"NOT TESTED: {msg}"}]
    return out


def site_check(a: CheckArgs, ctx: ToolContext) -> ToolResult:
    ws = _mission_dir(ctx)
    site = ws / "site"
    if not (site / "index.html").is_file():
        raise ToolError("no site/index.html yet: run site.build first")
    evidence = ws / "evidence"
    evidence.mkdir(exist_ok=True)
    checks = static_checks(site) + render_checks(site, evidence)
    errors = [c for c in checks if not c["passed"] and c["severity"] == "error"]
    warnings = [c for c in checks if not c["passed"] and c["severity"] == "warning"]
    (evidence / "site-check.json").write_text(json.dumps(checks, indent=2), encoding="utf-8")
    lines = [f"{'PASS' if c['passed'] else ('FAIL' if c['severity'] == 'error' else 'WARN')}  {c['check']}: {c['detail']}"
             for c in checks]
    summary = (f"{len(checks) - len(errors) - len(warnings)} passed, {len(warnings)} warning(s), "
               f"{len(errors)} failed")
    return ToolResult(not errors, summary + "\n" + "\n".join(lines),
                      {"checks": checks, "errors": len(errors), "warnings": len(warnings),
                       "screenshots": [c["screenshot"] for c in checks if c.get("screenshot")]},
                      "" if not errors else "website checks failed: " + "; ".join(e["check"] for e in errors))


README = """# Website package

Made by AURA in mission {mid}. The owner approved it in AURA on {when} (approval {approval}).

## Publish (you do this, AURA does not)
- Netlify Drop: open https://app.netlify.com/drop and drag this unzipped folder onto the page.
- GitHub Pages: put index.html in a repository, then Settings > Pages > Deploy from branch.

Check the phone number, address, hours and menu with the owner once more before you share the link.
"""


def site_package(a: PackageArgs, ctx: ToolContext) -> ToolResult:
    ws = _mission_dir(ctx)
    site = ws / "site"
    if not (site / "index.html").is_file():
        raise ToolError("no site to package")
    gate = ctx.db._one("SELECT s.approval_id, a.status, a.decided_at FROM mission_steps s LEFT JOIN approvals a "
                       "ON a.id = s.approval_id WHERE s.mission_id = ? AND s.kind = 'approval' ORDER BY s.idx DESC "
                       "LIMIT 1", (ctx.mission_id,))
    if not gate or gate["status"] != "approved":
        raise ToolError("the owner-approval checkpoint has not been approved, so nothing is packaged")
    zpath = ws / "site.zip"
    with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(site.rglob("*")):
            if f.is_file():
                z.write(f, f.relative_to(site).as_posix())
        z.writestr("README-PUBLISH.md", README.format(mid=ctx.mission_id, when=gate["decided_at"] or "?",
                                                      approval=gate["approval_id"]))
    return ToolResult(True, f"Packaged site.zip ({zpath.stat().st_size} bytes). Nothing was published.",
                      {"path": "site.zip", "bytes": zpath.stat().st_size})
