"""End-to-end UI check: the real built desktop UI (vite preview) against the real backend, driven
by Chromium. A scripted local model server stands in for Ollama so missions do real work without
internet. Visits every screen and runs the main flows; fails on any console error, page crash or
5xx response. Screenshots go to the output folder.

    python scripts/e2e_ui.py [--out DIR] [--chromium PATH] [--port 8799] [--ui-port 1499]

Ports default to free ones, so it can run next to an installed AURA on 8765.

Needs: apps/desktop built (npm run build), playwright for Python, a Chromium."""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import httpx
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
API = ""  # set in main() from --port
UI = ""


def free_port() -> int:
    import socket
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]

SITE = """```html
<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>Shree Misal House, Kothrud</title>
<style>body{margin:0;font:16px/1.5 system-ui;color:#222}header,section,footer{padding:24px 16px;max-width:960px;margin:auto}
.btn{display:inline-block;padding:12px 18px;background:#c0392b;color:#fff;border-radius:8px;text-decoration:none}</style>
</head><body><header id="hero"><nav><a href="#menu">Menu</a> <a href="#hours">Hours</a></nav><h1>Shree Misal House</h1>
<p>Kolhapuri misal on Paud Road, Kothrud.</p><a class="btn" href="tel:+919822000000">Call</a></header>
<section id="about"><h2>About</h2><p>Family-run. Since: [confirm with owner]</p></section>
<section id="menu"><h2>Menu</h2><p>Misal pav, poha. Prices: [confirm with owner]</p></section>
<section id="hours"><h2>Hours</h2><p>[confirm with owner]</p></section>
<section id="location"><h2>Location</h2><p>Paud Road, Kothrud, Pune</p></section>
<footer id="contact"><p>Preview made for the owner's review. Not published.</p></footer></body></html>
```"""


class FakeOllama(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, obj):
        body = json.dumps(obj).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        self._send({"models": [{"name": "qwen2.5-coder:7b"}]})

    def do_POST(self):
        req = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        system = req["messages"][0]["content"]
        user = req["messages"][-1]["content"]
        if "You plan missions" in system:
            text = "not json"  # use the deterministic template
        elif "Build the complete one-page website" in user:
            text = SITE
        else:
            text = ("Shree Misal House on Paud Road has no website in the listing. Facts to confirm with the owner: "
                    "hours, prices. Design: warm red, menu first, big call button. ") * 3
        self._send({"message": {"role": "assistant", "content": text}, "eval_count": 1, "total_duration": 1})


def wait_http(url: str, timeout: float = 60) -> None:
    end = time.time() + timeout
    while time.time() < end:
        try:
            if httpx.get(url, timeout=2).status_code < 500:
                return
        except httpx.HTTPError:
            pass
        time.sleep(0.5)
    raise SystemExit(f"{url} did not come up")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(ROOT / "e2e-output"))
    ap.add_argument("--chromium", default=os.environ.get("AURA_BROWSER_EXECUTABLE", "/opt/pw-browsers/chromium"))
    ap.add_argument("--port", type=int, default=0, help="backend port (default: a free port)")
    ap.add_argument("--ui-port", type=int, default=0, help="UI preview port (default: a free port)")
    args = ap.parse_args()
    global API, UI
    port, ui_port = args.port or free_port(), args.ui_port or free_port()
    API = f"http://127.0.0.1:{port}/api/v1"
    UI = f"http://127.0.0.1:{ui_port}/?apiPort={port}"
    print(f"backend on {port}, UI on {ui_port}")
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    exe = args.chromium if Path(args.chromium).exists() else None

    ollama = ThreadingHTTPServer(("127.0.0.1", 0), FakeOllama)
    threading.Thread(target=ollama.serve_forever, daemon=True).start()
    data = Path(tempfile.mkdtemp(prefix="aura-e2e-"))
    env = {**os.environ, "AURA_DATA_DIR": str(data), "OLLAMA_HOST": f"http://127.0.0.1:{ollama.server_address[1]}",
           "AURA_NO_DESKTOP_OPEN": "1", "PYTHONPATH": str(ROOT),
           "AURA_PORT": str(port), "AURA_UI_PORT": str(ui_port)}
    env.pop("GITHUB_TOKEN", None)
    if exe:
        env["AURA_BROWSER_EXECUTABLE"] = exe
    backend = subprocess.Popen([sys.executable, "-m", "backend"], cwd=ROOT, env=env,
                               stdout=open(out / "backend.log", "w"), stderr=subprocess.STDOUT)
    npx = shutil.which("npx") or "npx"
    preview = subprocess.Popen([npx, "vite", "preview", "--port", str(ui_port), "--strictPort", "--host", "127.0.0.1"],
                               cwd=ROOT / "apps" / "desktop", stdout=open(out / "preview.log", "w"),
                               stderr=subprocess.STDOUT)
    results: list[tuple[str, bool, str]] = []
    problems: list[str] = []
    try:
        wait_http(f"{API}/health")
        wait_http(UI)
        # finish first-run onboarding the way the dialog would, so it does not cover the screens
        httpx.put(f"{API}/profile", json={"display_name": "Devanshi", "about": "Student at MIT-WPU, building BizIQ",
                                          "goals": ["Finish thesis"], "onboarding_complete": True}, timeout=10)
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True, executable_path=exe)
            page = browser.new_page(viewport={"width": 1440, "height": 900})
            page.set_default_timeout(10_000)
            page.on("console", lambda m: m.type == "error" and problems.append(f"console: {m.text[:200]}"))
            page.on("pageerror", lambda e: problems.append(f"page error: {str(e)[:200]}"))
            page.on("response", lambda r: r.status >= 500 and problems.append(f"HTTP {r.status} {r.url}"))
            page.goto(UI, wait_until="networkidle")
            page.wait_for_timeout(1500)

            def step(name: str, fn) -> None:
                before = len(problems)
                try:
                    fn()
                    ok = len(problems) == before
                    results.append((name, ok, "; ".join(problems[before:])[:300]))
                except Exception as exc:  # noqa: BLE001
                    results.append((name, False, f"{type(exc).__name__}: {str(exc)[:300]}"))
                page.screenshot(path=str(out / f"{len(results):02d}-{name.replace(' ', '_')[:40]}.png"))

            def nav(label: str) -> None:
                page.locator("nav button", has_text=label).first.click()
                page.wait_for_timeout(900)

            for label in ["Command Centre", "Missions", "Agents", "Tasks", "Workspaces", "Skill Forge", "World Model",
                          "Simulation Lab", "Dream Engine", "Memory", "Integrations", "Security", "System Monitor",
                          "Profile", "Market Intelligence"]:
                step(f"screen {label}", lambda label=label: nav(label))

            def chat():
                nav("Command Centre")
                box = page.get_by_placeholder("Ask AURA anything", exact=False)
                box.fill("Remember that my thesis draft is due on 18 December")
                box.press("Enter")
                page.get_by_text("New conversation").wait_for(timeout=5000)  # the panel opens by itself
                page.get_by_text("Shree Misal", exact=False).first.wait_for(timeout=20000)
                page.locator("button", has_text="Chat").last.click()  # toggle the panel closed again
                page.get_by_text("New conversation").wait_for(state="hidden", timeout=5000)
            step("chat with the local model", chat)

            def task():
                nav("Tasks")
                page.get_by_placeholder("Add a task…").fill("E2E: submit thesis draft")
                page.get_by_placeholder("Add a task…").press("Enter")
                page.get_by_text("E2E: submit thesis draft").first.wait_for(timeout=5000)
            step("add a task", task)

            def settings():
                page.locator("button[title=Settings]").click()
                page.get_by_text("Encryption and updates").wait_for(timeout=5000)
                page.get_by_text("Database encryption").wait_for()
                page.locator("button", has_text="Check now").last.click()
                page.get_by_text("Connect GitHub", exact=False).first.wait_for(timeout=10000)
                page.locator("div.holo button", has_text="✕").first.click()
                page.get_by_text("Encryption and updates").wait_for(state="hidden", timeout=5000)
            step("settings: encryption and update check", settings)

            def recorder():
                nav("Skill Forge")
                page.get_by_placeholder("Skill name, e.g. Daily standup note").fill("E2E skill")
                page.locator("button", has_text="Record").click()
                page.get_by_text("Recording", exact=False).first.wait_for(timeout=5000)
                page.locator("button", has_text="Stop and build workflow").click()
                page.get_by_text("No actions were recorded", exact=False).wait_for(timeout=5000)
                page.locator("button", has_text="Discard").last.click()
            step("skill forge: record and stop", recorder)

            def watch():
                nav("Integrations")
                page.get_by_text("Background watch").wait_for(timeout=5000)
                page.get_by_test_id("watch-check").click()
                page.get_by_text("0 new", exact=False).first.wait_for(timeout=10000)
            step("integrations: background watch", watch)

            def website_mission():
                nav("Missions")
                page.locator("button", has_text="New mission").click()
                page.locator("textarea").first.fill("Build a website for Shree Misal House, a restaurant in Kothrud, "
                                                    "Pune that has no website")
                page.locator("button", has_text="Start mission").click()
                page.locator("button", has_text="Approve checkpoint").wait_for(timeout=30000)
                page.locator("button", has_text="Approve checkpoint").click()  # direction checkpoint
                page.get_by_text("Website preview").wait_for(timeout=60000)
                page.get_by_text("All required checks passed").wait_for(timeout=60000)
                page.locator("button", has_text="Approve checkpoint").wait_for(timeout=30000)
                page.screenshot(path=str(out / "website-preview-before-owner-approval.png"), full_page=True)
                page.locator("button", has_text="Approve checkpoint").click()  # owner approval
                page.get_by_text("Packaged: site.zip", exact=False).wait_for(timeout=30000)
            step("restaurant website mission with preview and owner approval", website_mission)

            def uploads():
                nav("Command Centre")
                sample = out / "e2e-notes.txt"
                sample.write_text("Thesis milestone: chapter 3 due on 18 December.\n", encoding="utf-8")
                secret = out / ".env"
                secret.write_text("API_KEY=do-not-read\n", encoding="utf-8")
                page.locator("input[type=file][multiple]").set_input_files([str(sample), str(secret)])
                page.get_by_text("e2e-notes.txt").first.wait_for(timeout=10000)
                page.get_by_text("1 readable", exact=False).first.wait_for(timeout=10000)  # .env is skipped
                box = page.get_by_placeholder("Ask AURA anything", exact=False)
                box.fill("When is chapter 3 due?")
                box.press("Enter")
                page.get_by_text("1 readable", exact=False).first.wait_for(state="hidden", timeout=20000)  # chips clear
                page.locator("button", has_text="Chat").last.click()
            step("attach files to a message (local processing, secrets skipped)", uploads)

            def evals():
                httpx.post(f"{API}/evals/results", json={"suite": "research_quality", "metric": "citation_precision",
                                                         "value": 0.95, "n": 7, "label": "e2e-1"}, timeout=10)
                httpx.post(f"{API}/evals/results", json={"suite": "research_quality", "metric": "citation_precision",
                                                         "value": 1.0, "n": 7, "label": "e2e-2"}, timeout=10)
                nav("System Monitor")
                page.get_by_text("Quality and evals").wait_for(timeout=5000)
                page.get_by_text("citation precision").wait_for(timeout=5000)
                page.get_by_text("▲ better").first.wait_for(timeout=5000)
            step("eval dashboard shows recorded results and trend", evals)

            def right_now():
                nav("Command Centre")
                page.get_by_test_id("right-now").click()
                card = page.get_by_test_id("right-now-card")
                card.get_by_text("Because", exact=False).wait_for(timeout=5000)
                card.locator("button", has_text="Break it down").click()
                card.locator("li").first.wait_for(timeout=60000)
                card.locator("li input[type=checkbox]").first.click()
                card.get_by_text("Done. Next", exact=False).wait_for(timeout=5000)
                card.locator("button", has_text="Start focus").click()
                page.get_by_test_id("focus-timer").get_by_text("notifications held", exact=False).wait_for(timeout=5000)
                page.get_by_test_id("focus-timer").locator("button", has_text="Stop early").click()
                page.get_by_test_id("focus-timer").wait_for(state="hidden", timeout=5000)
                page.get_by_test_id("right-now-card").locator("button[aria-label=Close]").click()
            step("right now card, tiny steps and focus timer", right_now)

            def top_three():
                nav("Tasks")
                nav("Command Centre")
                page.get_by_test_id("top-three").get_by_text("E2E: submit thesis draft", exact=False).wait_for(timeout=10000)
            step("daily brief: top three on the Command Centre", top_three)

            def market_screens():
                # synthetic NSE-style CSV downloads in the import folder; the sandbox has no market hosts
                import math
                import random
                folder = Path(httpx.get(f"{API}/market/import-folder", timeout=10).json()["folder"])
                folder.mkdir(parents=True, exist_ok=True)
                rnd = random.Random(7)
                for sym, drift in (("NIFTY50", 0.0004), ("TCS", 0.0003), ("INFY", 0.0002)):
                    px, rows, day = 1000.0, [], 0
                    import datetime as dt
                    d = dt.date(2022, 1, 3)
                    while day < 800:
                        if d.weekday() < 5:
                            px *= math.exp(drift + rnd.gauss(0, 0.012))
                            rows.append(f"{d.strftime('%d-%b-%Y')},{px:.2f},{px*1.01:.2f},{px*0.99:.2f},{px:.2f},{rnd.randint(100000, 900000)}")
                            day += 1
                        d += dt.timedelta(days=1)
                    (folder / f"{sym}.csv").write_text("Date,Open,High,Low,Close,Volume\n" + "\n".join(rows) + "\n")
                nav("Market Intelligence")
                page.locator("[role=tab]", has_text="Market Command Centre").click()
                page.locator("button", has_text="Import").last.click()
                page.get_by_text("file(s) imported", exact=False).wait_for(timeout=30000)
                for tab in ["Global Intelligence", "News Observatory", "Research Workbench", "Risk Observatory"]:
                    page.locator("[role=tab]", has_text=tab).click()
                    page.wait_for_timeout(700)
                page.locator("[role=tab]", has_text="Predictive Analytics Lab").click()
                page.locator("select[aria-label=Instrument]").select_option("TCS")
                page.locator("button", has_text="Backtest").click()
                page.get_by_text("Validation (out of sample)").wait_for(timeout=5000)
                page.get_by_text("model", exact=True).wait_for(timeout=120000)
                page.locator("button", has_text="Forecast and record").click()
                page.get_by_text("ledger id", exact=False).wait_for(timeout=120000)
                page.locator("[role=tab]", has_text="Company Intelligence").click()
                page.get_by_text("Analyst findings").wait_for(timeout=10000)
                page.wait_for_timeout(1500)
            step("market intelligence screens, CSV import, backtest and forecast", market_screens)

            def memory():
                nav("Memory")
                page.wait_for_timeout(500)
            step("memory screen after chat", memory)
            browser.close()
    finally:
        import psutil
        for proc in (preview, backend):
            try:  # npx starts vite as a child: stop the whole tree, or a stray preview blocks the next run
                for child in psutil.Process(proc.pid).children(recursive=True):
                    child.terminate()
            except psutil.Error:
                pass
            proc.terminate()
            try:
                proc.wait(10)
            except subprocess.TimeoutExpired:
                proc.kill()
        ollama.shutdown()

    report = {"passed": sum(ok for _, ok, _ in results), "failed": sum(not ok for _, ok, _ in results),
              "results": [{"step": n, "ok": ok, "detail": d} for n, ok, d in results]}
    (out / "e2e-report.json").write_text(json.dumps(report, indent=2))
    for n, ok, d in results:
        print(f"{'PASS' if ok else 'FAIL'}  {n}" + (f"  -- {d}" if d else ""))
    print(f"\n{report['passed']} passed, {report['failed']} failed. Screenshots: {out}")
    return 0 if report["failed"] == 0 and results else 1


if __name__ == "__main__":
    raise SystemExit(main())
