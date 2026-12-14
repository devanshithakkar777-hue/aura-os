# AURA master roadmap

Updated 2026-12-08. Baseline: `main` at 84f9a4e, 178 tests passing (Linux, `pytest -o addopts="" -q`, 46 s).

This roadmap follows Devanshi's Master Engineering Mandate (Phases 0 to 8). It folds in everything she asked for on 2026-12-08:
- outcome execution instead of code or advice
- the Website Builder
- research and opportunity intelligence
- the integrations matrix
- the conversational workspace with uploads
- the Creation Studio
- the 36-section capability blueprint
- Computer Use and Desktop Control

Related documents:
- `FINAL_PRODUCT_ARCHITECTURE.md`: the target design
- `CAPABILITY_MATRIX.md`: status of every capability
- `SECURITY_AND_PRIVACY_AUDIT.md`
- `WINDOWS_VERIFICATION_PLAN.md`: the hard gate

## Audit findings (Phase 0)

1. **Why AURA hands back code or instructions.**
   - A normal request never reaches the mission engine: missions start only on "start a mission to…".
   - Mission steps are single model calls with no tools.
   - Web search does not exist.
   - The terminal cannot install packages or serve a site.
   - Verification checks text, not outcomes.
   - Only the restaurant website is a real, tested build.
2. **Why it feels like a command runner.**
   - Chat is a side panel: text only, no streaming, stop, edit or uploads.
   - Missions can only be cancelled or retried, never steered.
   - Results don't come back into the conversation.
3. **What's strong and is kept.**
   - The durable mission engine
   - The approval broker
   - Memory and the World Model
   - Skills, the Dream Engine and the other signature systems
   - Model routing with free cloud options
   - Backups and encryption
   - 15 agents
   - The 3D UI
   - Acceptance tests 1 to 6
4. **Windows.**
   - Most packaging, voice-on-GPU, SQLCipher and installer behaviour has never run on the laptop.
   - The 16 laptop bugs are fixed upstream but not re-verified.
5. **New reliability bug found in this audit.** If AURA.exe crashed or was force-closed, its backend stayed alive with the old token. The next launch then reused it and every request failed with 401 until a reboot. **Fixed** in Phase 1 increment 1 by a parent watchdog.
6. **Stale docs.** `STATUS.md` still describes v0.1. It now points here.
7. **No CI.** Tests run per milestone in the build environment only.

## Phases

| Phase | Goal | Contents | Exit gate |
|---|---|---|---|
| 0 | Audit and baseline | This document, plus the architecture, matrix, security audit and Windows plan | Done |
| 1 | **Windows reliability** | Self-check (`--verify`), `verify_windows.ps1`, parent watchdog, installer and upgrade data-safety, SQLCipher, GPU speech, Playwright in the frozen build, restart, backups, **plus app launching and project-aware opening** (first Computer Use deliverable) | `WINDOWS_VERIFICATION_PLAN.md` V1 to V4 pass on her laptop |
| 2 | Mission Engine 2.0 and conversational workspace | Intent router; **Time Machine undo**; **offline-first badge**; missions started from chat that report back into the thread; streaming, stop and steering; act-observe-repair loop; Outcome Contracts with real checks; honest statuses; uploads (files, folders, media) with processing; projects; edit, regenerate, search, pin, archive | 30-request routing eval; test case C (12 steps); no `completed` with a failing check |
| 3 | Universal tools and creation | Integration Gateway; workspace scope and project command profiles; process manager; browser actions; search and extraction; Website and Software builder; Research and Opportunity engine; DOCX, PDF, XLSX, PPTX and SVG engines with QA; desktop interaction (UI Automation, windows, clipboard, workspace profiles) | Test case A (SaaS site); test case B (Pune jobs); test case D without media |
| 3b | Media (opt-in) | Provider manager with cost and data notice; FFmpeg and Remotion video; ComfyUI image (download only with her OK); optional cloud image and video | Test case D in full; AI video marked partial without a provider |
| 4 | Voice intelligence | Custom "Hey AURA" model, streaming STT and TTS, interruptions, voice mission control, German. Gujarati deferred | Voice round-trip under 3 s on GPU; spoken mission start and approval |
| 5 | Personal intelligence | **Mission templates from her life** (weekly BizIQ review, find internships, viva prep); World Model, memory, Dream Engine, Skill Forge and Evolution on the new engine; project memory | A learned skill replays inside a mission; memory correction works |
| 6 | Interface transformation | Conversation-first layout; 3D state visualisation; 2D fallback; accessibility; performance | UI e2e passes; 60 fps target in reduced mode on the RTX 4060 |
| 7 | Automation and integrations | **Daily morning brief**; **phone companion for approvals**; general schedules and triggers, Google and Microsoft accounts, deploy hosts, notifications, more connectors | Scheduled workflow runs with approvals and history |
| 8 | Commercial readiness | Signing (her decision), updater with a signed manifest, licensing, entitlements, optional sync, docs | Clean install on a second PC |

**Additions (2026-12-09, her request):** Time Machine undo and the offline badge go in Phase 2 because they protect the engine being rebuilt there. Mission templates sit at the end of Phase 2 and early Phase 5 (they need the new engine). The daily brief and phone companion are Phase 7 because they need the scheduler, calendar connector and a reachable relay. Market Intelligence and Samarthya integration run in their own threads.

**Ordering note.** Her capability blueprint listed the workspace first; her priority list put the execution engine first. Phase 2 builds both together, because each is useless without the other. Basic search moves into early Phase 3, so research requests return real results before the full Opportunity engine is done.

## Prioritised backlog

P0 means it blocks the current phase, P1 is the next phase, P2 is later. Complexity is S, M, L or XL.

| ID | Pri | Item | Cx | Files | Acceptance |
|---|---|---|---|---|---|
| P0-1 | P0 | Run the Windows plan V1 to V4 on the laptop | M | — | summary.json with no failures |
| P0-2 | P0 | Fix whatever V1 to V4 finds | ? | — | Re-run is clean |
| P0-3 | P0 | Desktop app registry and project-aware opening ("Open AURA in VS Code / Claude Code / terminal") with verification | M | `backend/desktop/`, `api/routes/desktop.py`, `supervisor.py` | Laptop M9 check passes; ambiguity asks; reports verified or attempted |
| P0-4 | P0 | Decide S4 (Credential Manager only for every secret) | S | `config/secrets.py` | Her decision recorded |
| P0-5 | P0 | Answer-quality before/after eval on the laptop | S | `scripts/eval_answers.py` | Report attached |
| P0-7 | P0 | Live research eval on the laptop, then her MARL literature-review prompt as a mission | S | `scripts/eval_research.py` | Fabricated marked verified = 0; real counts reported |
| P0-6 | P1 | GitHub Actions: pytest, tsc, `pip-audit`, `npm audit` | S | `.github/workflows/ci.yml` | Green on push |
| P1-R2 | P1 | Research: open-access full text with page-level evidence | L | `research/` | Access shows full text only when read |
| P1-R3 | P1 | Research: model-assisted screening and query refinement (auditor stays final) | M | `research/pipeline.py` | Relevance spot check improves |
| P1-R4 | P1 | Research workspace screen and DOCX export | M | UI, `creation/` | Sources table with statuses |
| P1-TM | P1 | **Time Machine undo** (**built 13 Dec**: `backend/timemachine/`, migration 0014, Missions page card): every file a mission writes, moves or deletes is snapshotted first; "Undo this mission" or one step restores them; external actions show what cannot be undone | L | `missions/engine.py`, `tools/runtime.py` (trash exists), new `timemachine/` | Undo restores files byte-identical; external actions listed as not undoable |
| P1-OFF | P1 | **Offline-first badge** (**built 13 Dec**: `/system/offline`, TopBar badge): each capability reports whether it works with no internet; status bar shows "Offline: N of M features work" and greys out the rest | S | `api/routes/system.py`, `TopBar.tsx`, capability registry | Pull the network cable: badge is right for chat, files, missions, research (off) |
| P2-TPL | P2 | **Mission templates from her life**: "Weekly BizIQ review", "Find internships", "Prep for viva", editable, with schedules later | M | `missions/planner.py`, Skill Forge | Each template runs end to end on the laptop |
| P3-BRIEF | P3 (Phase 7) | **Daily brief**: one morning summary of calendar, missions, approvals, research alerts and market news (from the Market Intelligence thread), shown and optionally spoken. Opens with **her top three things for today** (ADHD-friendly, she asked 9 Dec), each with its first tiny step | M | `dream/`, scheduler, calendar connector | Arrives at her chosen time; top three first; every item links to its source |
| P2-ADHD | P2 (built 12 Dec: what-now, tiny steps, focus mode, gentle reminders, top-three brief; laptop check pending) | **ADHD-friendly focus kit** (she asked 9 Dec, "both"): (1) **"What do I do right now?" button** (and voice phrase) that picks ONE next action from tasks, deadlines, energy and calendar, says why, and offers the first 2-minute step; (2) **tiny steps**: any task or mission step can be broken into 5 to 15 minute steps with a visible checklist; (3) **focus mode**: one task on screen, timer (Pomodoro-style, length she sets), notifications held, distracting apps optionally closed through computer use (approval-gated), gentle check-in at the end; (4) **gentle reminders**: kind wording, snooze without guilt, no streak shaming, quiet hours respected, escalation only for real deadlines. Folded into life mission templates (P2-TPL) and the daily brief (P3-BRIEF) | L | `tasks`, `missions/planner.py`, background watch, UI, voice | "What now?" returns one action with a reason in under 2 s; a task splits into steps under 15 min; focus mode holds notifications and restores them; reminders respect quiet hours |
| P1-BENCH | P1-P2 | **Speed and energy benchmark** (**built 13 Dec**: `backend/evals/bench.py`; laptop run pending) (idea from OpenJarvis, approved 9 Dec): `python -m backend --bench` measures first-token latency, tokens/s and GPU energy per query (NVML) for each local model and records them to the eval dashboard | S | `backend/evals/`, `verify.py` | Numbers from the laptop shown on the dashboard with trend |
| P4-TUNE | P4 | **Opt-in prompt tuning from her usage** (idea from OpenJarvis/DSPy, approved 9 Dec): with her permission, rated conversations and mission outcomes tune AURA's prompts locally; never fine-tunes or sends data without a separate approval; every change shown and reversible | L | `models/quality.py`, Dream Engine, consent scope `learning.usage` | Answer-quality eval improves; turning it off restores the old prompts |
| P3-PRESET | P3 | **Presets** (idea from OpenJarvis, approved 9 Dec): ready-made routines such as morning digest, weekly review and code assistant, editable, built on mission templates and the daily brief | S | `missions/planner.py`, P2-TPL, P3-BRIEF | Each preset runs on the laptop |
| P1-GW | P1 | **Optional local LLM gateway** (FreeLLMAPI, OmniRoute) as one more model provider: loopback only, treated as cloud (never sensitive), cool-down when not running. She installs it herself if wanted; FreeLLMAPI recommended, OmniRoute not | S | `models/providers.py`, `models/router.py`, Settings > Models | Done in code, 6 tests; laptop check when installed |
| P3-APIS | P3 (backend done 9 Dec) | **Free API discovery catalogue** from public-apis for the Integration Marketplace: per-entry health check and licence/terms check; unchecked entries stay unverified; Market and Samarthya may pull candidates | M | `gateway/` | Catalogue imported; each entry shows health, licence, checked date |
| P3-PHONE | P3 (Phase 7) | **Phone companion**: approve or reject pending actions from her phone while away. Needs a relay or her home node to be reachable; no data beyond the approval card leaves the PC | L | new relay/PWA, `approvals/` | Approve from phone; laptop executes; audit shows "approved via phone" |
| P1-1 | P1 | Intent router, plus missions from chat that report back (**built 13 Dec**: `orchestrator/intent.py`, 30/30 on evals/intent_routing.json; products become build missions; "find live info" says search is missing instead of inventing) | L | `orchestrator/intent.py`, `supervisor.py` | Routing eval at least 28/30 |
| P1-2 | P1 | Streaming replies (SSE) with Stop (**built 13 Dec**: `/chat/stream`, local models stream, Stop keeps the partial answer) | M | `api/routes/core.py`, `ConversationPanel.tsx` | First token under 1 s locally |
| P1-3 | P1 | Act-observe-repair loop with budgets (**built 13 Dec**: tool steps with `repair_from` send failures back as feedback; per-step and per-mission budgets; website plan repairs on site.check) | XL | `missions/engine.py` | Fake-model repair test |
| P1-4 | P1 | Outcome Contract templates and evidence checks (**built 13 Dec**: no-placeholder check on every deliverable, kind templates for plan/analyze, your "must include" items, evidence file on each criterion) | L | `missions/models.py`, `engine.py` | No false `completed` |
| P1-5 | P1 | Live steering: add instruction or file, replan (**built 13 Dec**: `POST /missions/{id}/steer`, "tell the mission to …" in chat, Missions page box; finished missions re-run from the final deliverable) | M | `missions/engine.py`, UI | "make it darker" test |
| P1-6 | P1 | Uploads and processors (PDF, DOCX, XLSX, code, image, audio, video, ZIP) | XL | new `attachments/`, migration 0008 | Test case C steps 3 to 5 |
| P1-7 | P1 | Conversation features: search, pin, archive, rename, edit, regenerate, branch (**built 13 Dec**: migration 0015, chat panel controls) | M | store, routes, UI | API and UI tests |
| P2-1 | P2 | Integration Gateway registry, health, revocation (**built 13 Dec**: `gateway/registry.py`, switches on Integrations page) | L | new `gateway/` | Disabling an integration stops its tools |
| P2-2 | P2 | Project command profiles and process manager (**built 13 Dec**: `tools/processes.py`; project.run is privileged, fixed profiles only, npm install without scripts unless you allow them; laptop npm test pending) | L | `tools/runtime.py`, `tools/processes.py` | npm install and dev server on the laptop |
| P2-3 | P2 | Browser actions and console/network capture (**built 13 Dec**: `tools/browser_test.py`, only on servers AURA started; planted-bug test passes) | M | `tools/browser_js.py` | Planted bugs found |
| P2-4 | P2 | Website and Software builder playbooks (**website built 14 Dec**: `landing_plan`, test case A in tests/acceptance/test_7_saas_landing.py; software playbook next) | L | `missions/planner.py`, `tools/site.py` | Test case A |
| P2-5 | P2 | Search adapter (SearXNG or Tavily) and extraction | M | `tools/search.py` | Sourced results |
| P2-6 | P2 | Opportunity engine | L | new `research/` | Test case B |
| P2-7 | P2 | Document, Spreadsheet and Presentation engines with QA (**built 14 Dec**: `creation/engine.py` doc/sheet/slides.create with per-format checks, formula validation; missions asking for a file get a checked file step with repair) | L | new `creation/` | Test case D (no media) |
| P2-8 | P2 | Desktop interaction: UI Automation, window manager, clipboard, workspace profiles | L | `backend/desktop/` | Arrange windows; prepare a prompt in Claude without submitting |
| P2-9 | P2 | Media provider manager, video, image | L | `creation/` | Test case D |
| P3+ | — | Voice phase, personal intelligence, interface, automation, commercial | — | — | See phases |

## Phase 1 progress

**Increment 1 (done on branch `phase1-windows-reliability`):**
- `backend/verify.py` and `--verify`: 13 self-checks. They never write to her data and report skip instead of pretending to pass.
- `scripts/verify_windows.ps1`: install, data fingerprint before and after, packaged self-check, app start/stop, and an optional uninstall.
- `backend/hardening/watchdog.py` plus `AURA_PARENT_PID` from the Tauri shell: the orphaned-backend fix.
- 11 new tests.

**Increment 2 (done):** P0-3, desktop app registry and project-aware opening (18 tests; laptop check M9 pending).

**Increment 3 (done): Research Intelligence 2.0.** The "To verify" references were traced to a research template
with no retrieval step. Built source adapters, verification, auditor and the research mission type
(`RESEARCH_INTELLIGENCE_ARCHITECTURE.md`). 22 fixture tests. Live run pending on the laptop (P0-7).

**Laptop re-test of PR 1 (9 Dec):** 231 tests pass, installer builds, watchdog works, app opening and the MARL
research mission pass. Five bugs fixed after it: verify script and installer used the wrong binary name; the
packaged Playwright looked for browsers inside the bundle; "open Claude Code in the AURA project" parsing and
Claude Code verification by new `claude.exe` process only; research audit now fails on uncited claims (over 25%),
unused sources (under 80% cited) or missing sections, with a revision step before the final audit; the chat
reply on mission start is the mission record, never model text.

**Blueprint (9 Dec):** the master document "AURA OS — Product Vision, Capability Architecture & Master
Development Blueprint" (Claude Doc) folds in the 15 domains, AURA Critic, deliberation, Desktop Mission Recording,
Project Digital Twin, Cross-Domain Context Graph, Agent Manager, Knowledge Boundaries, approvals by action type and
MCP hardening, in her phase order: core reliability, computer use, flagship domains, intelligence, immersive,
commercial.

**OpenJarvis (9 Dec):** evaluated, not integrated (overlapping runtime with its own permissions; Windows via WSL2 only). Three ideas adopted: P1-BENCH, P4-TUNE, P3-PRESET. It stays a standalone tool on her laptop.

**Next exact task after that:** the laptop runs `WINDOWS_VERIFICATION_PLAN.md` V1 to V4 and returns the JSON files.
