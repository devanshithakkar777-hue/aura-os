"""Capture the AURA Home (Core) experience in REAL states, against the real backend.

Starts the backend with a scripted stand-in for Ollama (slowed down, so thinking/planning/executing
last long enough to photograph), serves the built UI, then drives real flows: idle, chat (thinking),
a mission (planning -> executing -> awaiting approval -> completed), settings. Also checks the
audio manager starts only after sound is enabled and a click, and exports every sound as WAV.

    python scripts/capture_experience.py [--out DIR] [--delay SECONDS]

Needs: apps/desktop built (npm run build), playwright for Python, a Chromium."""
from __future__ import annotations

import argparse
import base64
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from http.server import ThreadingHTTPServer
from pathlib import Path

import httpx
from playwright.sync_api import TimeoutError as PlaywrightTimeout
from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parent))
from e2e_ui import API, ROOT, UI, FakeOllama, wait_http  # noqa: E402

DELAY = 0.0


class SlowOllama(FakeOllama):
    def do_POST(self):  # noqa: N802
        time.sleep(DELAY)
        super().do_POST()


def main() -> int:
    global DELAY
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(Path(tempfile.gettempdir()) / "aura-experience"))
    ap.add_argument("--delay", type=float, default=3.0)
    ap.add_argument("--chromium", default=os.environ.get("AURA_BROWSER_EXECUTABLE", "/opt/pw-browsers/chromium"))
    args = ap.parse_args()
    DELAY = args.delay
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    exe = args.chromium if Path(args.chromium).exists() else None

    ollama = ThreadingHTTPServer(("127.0.0.1", 0), SlowOllama)
    threading.Thread(target=ollama.serve_forever, daemon=True).start()
    data = Path(tempfile.mkdtemp(prefix="aura-xp-"))
    env = {**os.environ, "AURA_DATA_DIR": str(data), "OLLAMA_HOST": f"http://127.0.0.1:{ollama.server_address[1]}",
           "AURA_NO_DESKTOP_OPEN": "1", "PYTHONPATH": str(ROOT)}
    env.pop("GITHUB_TOKEN", None)
    backend = subprocess.Popen([sys.executable, "-m", "backend"], cwd=ROOT, env=env,
                               stdout=open(out / "backend.log", "w"), stderr=subprocess.STDOUT)
    preview = subprocess.Popen([shutil.which("npx") or "npx", "vite", "preview", "--port", "1420", "--strictPort", "--host",
                                "127.0.0.1"], cwd=ROOT / "apps" / "desktop", stdout=open(out / "preview.log", "w"),
                               stderr=subprocess.STDOUT)
    checks: list[tuple[str, bool, str]] = []
    problems: list[str] = []

    def check(name: str, ok: bool, detail: str = "") -> None:
        checks.append((name, ok, detail))
        print(("PASS  " if ok else "FAIL  ") + name + (f"  -- {detail}" if detail else ""))

    try:
        wait_http(f"{API}/health")
        wait_http(UI)
        httpx.put(f"{API}/profile", json={"display_name": "Devanshi", "about": "", "goals": ["Finish thesis"],
                                          "onboarding_complete": True}, timeout=10)
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True, executable_path=exe,
                                        args=["--use-gl=angle", "--use-angle=swiftshader", "--autoplay-policy=user-gesture-required"])
            page = browser.new_page(viewport={"width": 1440, "height": 900}, device_scale_factor=1)
            page.set_default_timeout(15_000)
            page.on("console", lambda m: m.type == "error" and problems.append(f"console: {m.text[:200]}"))
            page.on("pageerror", lambda e: problems.append(f"page error: {str(e)[:200]}"))
            page.goto(UI, wait_until="networkidle")
            state = lambda: page.get_by_test_id("core-state").get_attribute("data-state")  # noqa: E731
            shot = lambda name: page.screenshot(path=str(out / f"{name}.png"))  # noqa: E731

            page.wait_for_timeout(3500)  # arrival camera move
            check("core starts idle", state() == "idle", state() or "")
            shot("01-core-idle")
            status = page.evaluate("() => window.__auraAudio.status().status")
            check("no audio before sound is enabled", status == "off", status)

            # chat -> thinking (real request in flight)
            box = page.get_by_placeholder("Ask AURA anything", exact=False)
            box.fill("What should I focus on this week?")
            box.press("Enter")
            page.wait_for_timeout(800)
            check("chat request shows thinking", state() == "thinking", state() or "")
            page.get_by_test_id("chat-status").wait_for(timeout=3000)
            shot("02-core-thinking-chat")
            page.get_by_text("Shree Misal", exact=False).first.wait_for(timeout=30000)
            page.wait_for_timeout(400)
            shot("03-chat-reply")
            page.locator("button", has_text="Chat").last.click()

            # mission -> planning / executing / awaiting approval / completed
            page.locator("holo-card, button.holo-card", has_text="Research").first.click()
            page.locator("textarea").first.fill("Research fully funded master's programmes in Germany for computer science")
            page.get_by_role("button", name="Start mission", exact=True).click()
            page.locator("nav button", has_text="Command Centre").click()  # starting opens Mission Control; watch from the Core
            seen: dict[str, bool] = {}
            t0 = time.time()
            # stay on the Core and photograph each real state as it happens
            while time.time() - t0 < 120:
                s = state() or ""
                if s in ("planning", "executing", "awaiting_approval", "completed") and s not in seen:
                    seen[s] = True
                    page.wait_for_timeout(700)
                    shot(f"04-core-{s}")
                if s == "awaiting_approval":
                    break
                page.wait_for_timeout(150)
            check("mission shows planning or executing", bool(seen.get("planning") or seen.get("executing")), ",".join(seen))
            check("checkpoint shows awaiting approval", bool(seen.get("awaiting_approval")), ",".join(seen))
            # Phase 3: the Operations Universe with a real mission waiting at its checkpoint
            view = lambda: page.locator("[data-aura-view]").first.get_attribute("data-aura-view")  # noqa: E731
            page.locator("nav button", has_text="Missions").click()
            page.wait_for_timeout(2200)  # dive out of the Core, arrive in the Operations Universe
            check("missions screen shows the Operations Universe", view() == "operations", view() or "")
            shot("08-operations-awaiting-approval")
            page.get_by_test_id("step-2").click()
            check("picking a step highlights it", "step-hl" in (page.get_by_test_id("step-2").get_attribute("class") or ""))
            page.locator("button", has_text="List").first.click()
            page.wait_for_timeout(900)
            check("list view suspends the 3D scene", view() == "backdrop", view() or "")
            shot("09-missions-list-view")
            page.locator("button", has_text="3D").first.click()
            page.wait_for_timeout(1600)
            check("3D view comes back", view() == "operations", view() or "")
            # approve from Mission Control, then come back to the Core
            page.locator("button", has_text="Approve checkpoint").first.click()
            page.locator("nav button", has_text="Command Centre").click()
            t0 = time.time()
            done = False
            while time.time() - t0 < 120:
                s = state() or ""
                if s == "completed":
                    page.wait_for_timeout(300)
                    shot("05-core-completed")
                    done = True
                    break
                if s == "awaiting_approval" and time.time() - t0 > 4:  # some plans have a second checkpoint
                    page.locator("nav button", has_text="Missions").click()
                    gate = page.locator("button", has_text="Approve checkpoint").first
                    try:
                        gate.wait_for(timeout=4000)  # the core can lag one poll behind the approval
                        gate.click()
                    except PlaywrightTimeout:
                        pass
                    page.locator("nav button", has_text="Command Centre").click()
                    t0 = time.time()
                page.wait_for_timeout(150)
            check("mission completion shows completed", done, state() or "")
            page.wait_for_timeout(3500)
            check("completed returns to idle", state() == "idle", state() or "")

            # Phase 3: the finished mission in the Operations Universe, and the Intelligence Lab
            page.locator("nav button", has_text="Missions").click()
            page.wait_for_timeout(2200)
            shot("10-operations-completed")
            page.locator("nav button", has_text="Agents").click()
            page.wait_for_timeout(2200)
            check("agents screen shows the Intelligence Lab", view() == "intelligence", view() or "")
            page.get_by_test_id("agent-row-research").click()
            page.wait_for_timeout(600)
            done_n = page.locator("text=steps done").locator("xpath=..").inner_text().split()[0]
            check("agent detail shows real mission work", int(done_n) > 0, f"research steps done: {done_n}")
            shot("11-intelligence-lab")

            # Phase 4: the Knowledge Universe with real entities you add, and the Digital Environment
            page.locator("nav button", has_text="World Model").click()
            page.wait_for_timeout(2200)
            check("world model shows the Knowledge Universe", view() == "knowledge", view() or "")
            name = page.get_by_placeholder("Name", exact=True)
            for etype, ename in (("person", "Asha Kulkarni"), ("project", "BizIQ"), ("place", "Kothrud, Pune")):
                name.locator("xpath=preceding-sibling::select").select_option(etype)
                name.fill(ename)
                page.get_by_role("button", name="Add", exact=True).click()
                page.wait_for_timeout(400)
            page.locator("button", has_text="Asha Kulkarni").first.click()
            page.wait_for_timeout(300)
            link = page.locator("select", has=page.locator("option", has_text="link to…"))
            link.select_option(label="BizIQ")
            page.get_by_role("button", name="Link", exact=True).click()
            page.wait_for_timeout(600)
            check("relation shows in the detail", page.get_by_text("knows", exact=False).count() + page.get_by_text("related to", exact=False).count() > 0)
            page.wait_for_timeout(800)
            shot("12-knowledge-universe")
            page.locator("nav button", has_text="Workspaces").click()
            page.wait_for_timeout(2200)
            check("workspaces shows the Digital Environment", view() == "digital-env", view() or "")
            for wname in ("BizIQ", "MIT-WPU"):
                page.get_by_placeholder("Name, e.g. BizIQ").fill(wname)
                page.get_by_role("button", name="Create", exact=True).click()
                page.wait_for_timeout(700)
            page.get_by_test_id("ws-row-BizIQ").click()
            page.get_by_role("button", name="Switch here").click()
            page.wait_for_timeout(1200)
            check("switching makes the workspace active", page.get_by_test_id("ws-row-BizIQ").inner_text().lower().find("active") >= 0)
            shot("13-digital-environment")
            # Phase 6: every remaining screen has its own environment
            for i, (label, vid) in enumerate([("Tasks", "tasks"), ("Memory", "archive"), ("Security", "vault"), ("System Monitor", "engine-room"),
                                              ("Integrations", "hub"), ("Profile", "identity"), ("Dream Engine", "dream")]):
                page.locator("nav button", has_text=label).click()
                page.wait_for_timeout(2400)
                check(f"{label} shows its environment", view() == vid, view() or "")
                shot(f"2{i}-{vid}")

            # Phase 5: forge the finished mission into a skill, then a dry run in the Simulation Chamber
            page.locator("nav button", has_text="Skill Forge").click()
            page.wait_for_timeout(2200)
            check("skill forge shows the Creation Chamber", view() == "forge", view() or "")
            page.locator("button", has_text="✓ Research fully").first.click()
            page.get_by_role("button", name="Save skill").click()
            page.wait_for_timeout(1000)
            check("saved skill appears, not run yet", page.get_by_text("not run yet").count() > 0)
            shot("15-creation-chamber")
            page.locator("nav button", has_text="Simulation Lab").click()
            page.wait_for_timeout(2200)
            check("simulation lab shows the Simulation Chamber", view() == "simulation", view() or "")
            page.get_by_placeholder("e.g. Research part-time", exact=False).fill("Research scholarships for a masters in Germany and email my advisor a summary")
            page.get_by_role("button", name="Simulate").click()
            page.get_by_test_id("sim-step-2").wait_for(timeout=60000)
            page.get_by_test_id("sim-step-2").click()
            check("picking a planned step highlights it", "step-hl" in (page.get_by_test_id("sim-step-2").get_attribute("class") or ""))
            page.wait_for_timeout(1200)
            shot("16-simulation-chamber")
            page.locator("nav button", has_text="Command Centre").click()
            page.wait_for_timeout(1600)

            # sound: enable from settings (that click is the gesture), audio starts, activation plays
            page.locator("button[title=Settings]").click()
            page.get_by_text("Sound and audio").wait_for()
            shot("06-settings-sound")
            page.get_by_test_id("sound-enabled").check()
            page.wait_for_timeout(1200)
            status = page.evaluate("() => window.__auraAudio.status().status")
            check("audio ready after enabling", status == "ready", status)
            log = page.evaluate("() => window.__auraAudio.log.map(e => e.id + ':' + (e.played ? 'played' : e.reason))")
            check("activation sound played on enable", any(x.startswith("intel.activate:played") for x in log), ", ".join(log[-6:]))
            page.locator("button", has_text="Minimal").first.click()
            page.locator("button", has_text="Cinematic").first.click()
            page.locator("div.holo button", has_text="✕").first.click()
            page.locator("nav button", has_text="Missions").click()
            page.wait_for_timeout(300)
            log = page.evaluate("() => window.__auraAudio.log.map(e => e.id + ':' + (e.played ? 'played' : e.reason))")
            check("navigation sound played", any(x.startswith("nav.transition:played") for x in log), ", ".join(log[-6:]))
            page.locator("nav button", has_text="Command Centre").click()
            page.wait_for_timeout(1200)

            # reduced motion + performance mode
            page.locator("button[title=Settings]").click()
            page.locator("button", has_text="Reduced").first.click()
            page.locator("button", has_text="Performance").first.click()
            page.locator("div.holo button", has_text="✕").first.click()
            page.wait_for_timeout(1200)
            shot("17-core-performance-reduced-motion")
            check("no console errors", not problems, "; ".join(problems[:3]))

            # export every sound as WAV (rendered by the same synthesiser the app uses) for listening
            wav_dir = out / "sounds"
            wav_dir.mkdir(exist_ok=True)
            ids = page.evaluate("() => window.__auraAudio.ids()")
            for sid in ids:
                b64 = page.evaluate("(id) => window.__auraAudio.wav(id, 'rich')", sid)
                (wav_dir / f"{sid}.wav").write_bytes(base64.b64decode(b64))
            check("exported every sound as WAV", len(list(wav_dir.glob("*.wav"))) == len(ids), f"{len(ids)} sounds")

            browser.close()
    finally:
        for proc in (preview, backend):
            proc.terminate()
            try:
                proc.wait(10)
            except subprocess.TimeoutExpired:
                proc.kill()
        ollama.shutdown()
    (out / "report.json").write_text(json.dumps([{"check": n, "ok": ok, "detail": d} for n, ok, d in checks], indent=2))
    failed = [n for n, ok, _ in checks if not ok]
    print(f"\n{len(checks) - len(failed)} passed, {len(failed)} failed. Output: {out}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
