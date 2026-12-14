# AURA capability matrix

Last updated 2026-12-08, against `main` at 84f9a4e plus the Phase 1 branch.

## How statuses are used

| Status | Meaning |
|---|---|
| Not started | Nothing usable exists. |
| In progress | Code exists but is incomplete, or is limited to one narrow case. |
| Implemented | Code is complete for its stated scope. The automated suite has no meaningful test for it. |
| Tested in CI | Automated tests pass in the Linux build environment. There is no GitHub Actions pipeline yet (backlog P0-6); "CI" here means the full `pytest` + UI e2e run done for each milestone. |
| Verified on Windows | Run and checked on Devanshi's Legion 5 (Windows 11, RTX 4060). Evidence is in a milestone report or a laptop session. |
| Release ready | Verified on Windows, documented, failure handling checked, and nothing known to be missing for the stated scope. |

A status is never raised because a UI exists, or because Linux tests pass. Today nothing is **Release ready**.

Windows evidence so far comes from the laptop sessions on 2026-12-07/08:
- backend and Ollama chat (qwen2.5-coder:7b)
- the first real mission (126 s)
- the M8 laptop end-to-end pass, which found 16 bugs, all fixed upstream in M9 but **not re-verified**

## Matrix

Phase numbers follow `MASTER_ROADMAP.md`: 1 is Windows reliability, 2 is Mission Engine 2.0 and the workspace, 3 is universal tools and creation, and so on.

| # | Capability | Status | Main files | Phase |
|---|---|---|---|---|
| 1 | Chat with routing to 15 agents | Verified on Windows | `orchestrator/supervisor.py`, `orchestrator/planner.py` | done; quality in 2 |
| 2 | Answer quality (persona, Hinglish, memory hygiene, think-tag removal) | Tested in CI | `agents/base.py`, `models/quality.py`, `memory/*` | 1 (laptop eval) |
| 3 | Model routing: local plus Claude, Gemini, Groq, OpenRouter, OpenAI; sensitive asks stay local | Tested in CI | `models/router.py`, `models/providers.py` | 1 (verify keys) |
| 4 | Intent routing (answer vs research vs execute vs guidance) | Not started | new `orchestrator/intent.py` | 2 |
| 5 | Conversational workspace (streaming, stop, edit/resend, regenerate, search, pin, archive, branch) | In progress (send, list, delete only) | `pages/ConversationPanel.tsx`, `api/routes/core.py` | 2 |
| 6 | Uploads: files, folders, images, audio, video, with processing | In progress (backend: text, code, CSV, PDF, DOCX, XLSX, image metadata, ZIP listing; local-only by default; UI next) | `attachments/`, `api/routes/attachments.py` | 2 |
| 6a | Time Machine undo for mission file changes | Not started | new `timemachine/` | 2 |
| 6b | Offline-first badge | Not started | `TopBar.tsx`, `api/routes/system.py` | 2 |
| 6c | Mission templates from her life | Not started | `missions/planner.py` | 2/5 |
| 6d | Daily morning brief | Not started | `dream/` | 7 |
| 6e | Phone companion for approvals | Not started | new relay/PWA | 7 |
| 6f | ADHD focus kit: "What do I do right now?" (button and chat), tiny steps, focus mode holding notifications plus gentle reminders (snooze, quiet hours, focus-aware, shared daily limit) and a top-three daily brief (chat and Command Centre) | Built, tested, UI e2e; not run on Windows | `backend/focus/`, `RightNow.tsx` | 2 |
| 6g | Optional local LLM gateway provider (FreeLLMAPI/OmniRoute), loopback only, never sensitive | Built, fixture-tested; not run against a real gateway | `models/providers.py` | 1 |
| 6h | Free API discovery catalogue (public-apis, about 2,700 listings in 52 categories) with docs health check, terms/pricing link scan and person-only terms review | Backend built, fixture-tested; UI not started; live import not run | `gateway/catalogue.py`, `/catalogue/*` | 3 |
| 7 | Projects (Workspaces) | Tested in CI | `workspaces/`, `pages/WorkspacesPage.tsx` | 2 (extend) |
| 8 | Mission engine: plan, steps, gates, retry, resume, cancel, receipts | Verified on Windows (basic mission) | `missions/engine.py`, `missions/planner.py` | 2 |
| 9 | Act-observe-repair loop inside steps | Not started | `missions/engine.py` | 2 |
| 10 | Outcome Contracts with real checks (build, HTTP, page, file type) | In progress (text checks plus `step_done`) | `missions/models.py`, `missions/engine.py` | 2 |
| 11 | Live mission steering (add instruction or file, replan) | Not started | `missions/engine.py`, UI | 2 |
| 12 | Approval broker, risk classes, audit, emergency stop | Verified on Windows (approve/reject) | `approvals/`, `api/routes/system` | done |
| 13 | Files tool (scoped read, list, write, trash) | Tested in CI | `tools/runtime.py` | 3 (workspace scope) |
| 14 | Terminal tool (allowlist, no shell) | Tested in CI | `tools/runtime.py` | 3 (project profiles) |
| 15 | Process and dev-server manager | Not started | new `tools/processes.py` | 3 |
| 16 | Browser: render and screenshot | Tested in CI (laptop pop-up bug fixed, not re-verified) | `tools/browser_js.py` | 1, 3 |
| 17 | Browser actions (click, fill, console, network) | Not started | `tools/browser_js.py` | 3 |
| 18 | Web search | Not started (permission label only) | new `tools/search.py` | 3 |
| 19 | Website builder (static one-page, Playwright checks, owner gate) | Tested in CI | `tools/site.py`, `missions/planner.py` | 3 (generalise) |
| 20 | Software builder (npm/uv projects, run, test, build) | Not started | — | 3 |
| 21 | Documents DOCX, PDF | Not started (Markdown only) | — | 3 |
| 22 | Spreadsheets XLSX with formula checks | Not started | — | 3 |
| 23 | Presentations PPTX | Not started | — | 3 |
| 24 | Image generation | Not started | — | 3b (opt-in download) |
| 25 | Video production | Not started | — | 3b |
| 26 | Research and Opportunity engine | In progress (academic research pipeline built; opportunities and web search not started) | `research/`, `agents/opportunity`, `dream/watch.py` | 3 |
| 26a | Academic research: discovery in OpenAlex, Crossref, Semantic Scholar, arXiv | Tested in CI (fixtures; live run pending on laptop) | `research/sources.py`, `research/pipeline.py` | 2 |
| 26b | Citation verification (VERIFIED / PARTIAL / UNVERIFIED), dedupe, retraction exclusion | Tested in CI (fixtures) | `research/verify.py` | 2 |
| 26c | Evidence Auditor, claim-to-source map, APA/IEEE/Harvard bibliography | Tested in CI | `research/pipeline.py`, `research/cite.py` | 2 |
| 26d | Research as a mission type (plan, acceptance r1/r2, chat literature-review routing) | Tested in CI | `missions/planner.py`, `missions/engine.py`, `orchestrator/workflow.py` | 2 |
| 26f | Audit quality gate (uncited rate, source coverage, sections) and a revision step | Built, fixture-tested | `research/pipeline.py`, planner | 1 |
| 26h | Eval dashboard panel (System Monitor: suites, latest, trend, sparkline) | Built, UI e2e | `EvalDashboard.tsx` | 1 |
| 26i | Chat uploads UI: files, folders, drag and drop, status chips | Built, UI e2e | `CommandBar.tsx` | 1 |
| 26g | Identity-free unanswered-questions list (Evidence layer) | Built, tested | `evidence/store.py` | 1 |
| 26e | Full-text reading, embedding relevance, research workspace screen | Not started | — | 2-3 |
| 27 | Voice: push-to-talk, Whisper, Piper | Implemented (GPU path and language fix untested on Windows) | `voice/` | 1, 4 |
| 28 | Wake word "Hey AURA" | In progress (slot exists; needs a custom model) | `voice/wake.py` | 4 |
| 29 | Hindi and English voice; Hinglish text | Tested in CI | `voice/stt.py`, `supervisor.py` | 1, 4 |
| 30 | Gujarati | **Deferred** (her decision, 2026-12-08) | — | later |
| 31 | Memory: facts, semantic search, controls | Tested in CI | `memory/` | 5 |
| 32 | World Model | Tested in CI | `world/` | 5 |
| 33 | Skill Forge, plus skill learning by demonstration | Tested in CI | `skills/` | 5 |
| 34 | Dream Engine and background watch | Tested in CI | `dream/` | 5 |
| 35 | Simulation Lab, Personal Evolution, Agent Studio | Tested in CI | `simulation/`, `studio/` | 5 |
| 36 | Connectors: Gmail (app password), GitHub (token), calendar (.ics) | Tested in CI (no real account used) | `connectors/` | 1 (verify), 7 |
| 37 | Integration Gateway (registry, scopes, health, revocation) | Not started (per-connector code only) | — | 3 |
| 38 | Backups (encrypted, verify, restore) | Tested in CI | `hardening/backup.py` | 1 (verify) |
| 39 | Database encryption (SQLCipher, opt-in) | Tested in CI (with sqlcipher3 present) | `hardening/encryption.py` | 1 (verify) |
| 40 | Local API token | Tested in CI | `api/main.py`, Tauri shell | 1 (verify) |
| 41 | Update check | Tested in CI | `hardening/updates.py` | 1 |
| 42 | Installer (Tauri NSIS, per-user, bundled backend) | Implemented (bundle validated on Linux .deb; NSIS hook never run) | `src-tauri/`, `scripts/build_installer.ps1` | 1 |
| 43 | Tray, autostart, close-to-tray, single instance | Implemented (compiled; partly seen on laptop) | `src-tauri/src` | 1 |
| 44 | 3D command centre plus reduced-effects mode | Verified on Windows (dev mode) | `components/core`, `pages/*` | 6 |
| 45 | Windows self-check (`--verify`) | Tested in CI (this branch) | `backend/verify.py`, `scripts/verify_windows.ps1` | 1 |
| 46 | Desktop app control (UI Automation) | Not started | — | 7 |
| 47 | Automation: schedules, triggers | In progress (skills, watcher, backups have schedulers; no general engine) | `dream/`, `skills/` | 7 |
| 48 | Licensing, entitlements, sync, signing | In progress (`licensing.Entitlements` stub only) | `licensing/` | 8 |

## Major capabilities in detail

Each entry gives: what exists, what's missing, files, dependencies, complexity (S, M, L or XL), risks, acceptance criteria and how it's tested.

### Windows reliability (Phase 1)
- **Exists:** PyInstaller spec, Tauri NSIS config with a per-user install hook, setup scripts, `/health/components`, backups, encryption, update check, and the 16 laptop fixes.
- **Missing:**
  - one reproducible, automated verification run on the laptop;
  - the NSIS hook has never run;
  - SQLCipher, the GPU Whisper path, Playwright in the frozen build, restart persistence and upgrade-without-data-loss are all unverified.
- **Files:** `scripts/*.ps1`, `scripts/aura-backend.spec`, `src-tauri/*`, `backend/verify.py`.
- **Depends on:** the laptop session.
- **Complexity:** M.
- **Risks:**
  - PyInstaller misses native DLLs (CUDA, sqlcipher);
  - the NSIS hook deletes the wrong folder. Mitigated: it only deletes AURA's own exe and uninstaller in the data folder, and `verify_windows.ps1` takes a data manifest before and after.
- **Acceptance:** `WINDOWS_VERIFICATION_PLAN.md` passes end to end, and the report JSON is attached to the milestone.
- **Test:** `tests/m10/test_verify.py` (Linux), then `scripts/verify_windows.ps1` on the laptop.

### Mission Engine 2.0 and intent routing (Phase 2)
- **Exists:** a durable SQLite state machine, plans (model-made or template), approval gates, retries, resume after restart, emergency pause, receipts with tests and preview, and skills as plans.
- **Missing:**
  - the intent router (missions start only on "start a mission…");
  - tool use inside a step (each step is one model call);
  - dependency graphs and parallel steps;
  - outcome checks;
  - live steering;
  - mission results posted into chat;
  - agent handoff contracts.
- **Files:** `orchestrator/supervisor.py`, `orchestrator/workflow.py`, `missions/*`, the new `orchestrator/intent.py`.
- **Depends on:** Phase 1 being green. Live tools come in Phase 3, but the loop can be built against fake tools.
- **Complexity:** XL.
- **Risks:**
  - small local models loop or stall; contained by step and time budgets and a cloud fallback for hard steps;
  - runaway token use; contained by per-mission budgets shown in the receipt.
- **Acceptance:**
  - a 30-request routing eval passes;
  - a fake-model loop repairs a failing command and stops on budget;
  - no mission reports `completed` while a contract check fails;
  - "make it darker" changes the running mission.
- **Test:** unit tests with a fake router and fake tools, acceptance tests 1 to 6 kept green, plus new contract tests.

### Conversational and multimodal workspace (Phase 2)
- **Exists:** a conversation list and messages API, a chat side panel, and Workspaces.
- **Missing:**
  - streaming (SSE) and stop;
  - edit, regenerate and branch;
  - search, pin and archive;
  - uploads and their processors;
  - project files;
  - the conversation-first layout.
- **Files:** `api/routes/core.py`, `memory/store.py` (migration 0008+), the new `attachments/`, and `ConversationPanel.tsx` with a new `pages/Conversation*`.
- **Depends on:** the intent router.
- **Complexity:** XL.
- **Risks:**
  - prompt injection through uploads; handled by labelled data blocks, never instructions, and approvals still required;
  - very large folders; handled by asynchronous indexing with caps.
- **Acceptance:** test case C (12 steps) passes, and a malicious PDF is ignored.
- **Test:** API tests, a UI e2e extension, and an injection fixture.

### Universal tools, website and software builder (Phase 3)
- **Exists:**
  - scoped files;
  - the allowlisted terminal;
  - Playwright render;
  - `site.build`, `site.check` and `site.package` for one-page static sites.
- **Missing:**
  - project command profiles (npm install, npm create, uv);
  - a process manager;
  - browser actions;
  - Node detection;
  - the website playbook for any site;
  - the software and debug playbooks.
- **Files:** `tools/runtime.py`, the new `tools/processes.py`, `tools/browser_js.py` and `tools/site.py`.
- **Depends on:** the Phase 2 loop.
- **Complexity:** L.
- **Risks:**
  - npm packages run install scripts; mitigated by limiting this to the mission workspace, `--ignore-scripts` by default where possible, and Docker isolation later;
  - orphaned dev servers; mitigated by killing them on mission end, emergency stop and shutdown.
- **Acceptance:** test case A (SaaS landing page) passes on the laptop.
- **Test:** sandbox tests with a local npm cache fixture, plus a laptop run.

### Research and Opportunity Intelligence (Phase 3)
- **Exists:** the research, opportunity and career agents, fetch and render, and the watcher.
- **Missing:**
  - a search adapter (SearXNG, or a Tavily key);
  - extraction;
  - an opportunity record model;
  - link verification;
  - de-duplication and ranking;
  - a tracker.
- **Complexity:** L.
- **Risks:**
  - site terms; AURA uses no scraping of LinkedIn, Naukri or Indeed and relies on public job APIs and company pages;
  - stale listings; mitigated by HTTP checks at delivery time.
- **Acceptance:** test case B (remote software jobs for Pune) passes, with every link verified and unknown fields marked `unknown`.
- **Test:** recorded fixtures for parsers, plus a live laptop run.

### Creation Studio (Phases 3 and 3b)
- **Exists:** Markdown deliverables.
- **Missing:**
  - the DOCX, PDF, XLSX, PPTX and SVG engines, each with its own QA;
  - a provider manager for image and video;
  - FFmpeg and Remotion video.
- **Complexity:** L for documents, sheets and decks; L for media.
- **Risks:**
  - formula errors; handled by a LibreOffice recalculation check;
  - GPU contention with the LLM; handled by unloading one model before loading the other;
  - model licences; each licence is shown before download.
- **Acceptance:** test case D, the investor package, with media marked partial if no provider is connected.

### Voice (Phases 1 and 4)
- **Exists:** push-to-talk, faster-whisper with auto model choice, CUDA DLL setup, Piper, VAD, barge-in, the wake socket, and a Hindi/Urdu merge fix.
- **Missing:**
  - Windows verification of the GPU path;
  - the custom "Hey AURA" model;
  - streaming STT and TTS;
  - voice mission control.
- **Gujarati:** deferred.
- **Acceptance:** spoken Hinglish is detected as `hi` on the laptop, and push-to-talk round-trips in under 3 s on GPU.

### Security and privacy
See `SECURITY_AND_PRIVACY_AUDIT.md`.
