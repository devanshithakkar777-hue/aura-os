> **This file describes the v0.1 checkpoint and is kept for history.** Current status: `docs/MASTER_ROADMAP.md` and `docs/CAPABILITY_MATRIX.md`.

# AURA v0.1 checkpoint — milestone report

Date: 2026-12-07. Built in a Linux cloud workspace, not on the target Windows laptop.
Purpose: a working, tested prototype to be audited in Milestone 0 and reused in Milestone 1.

## Files created
Whole repository is new (~4,900 lines of Python, TypeScript, Rust, PowerShell). See README "Layout".

## Architecture
- One backend process (FastAPI, Python 3.11+), bound to 127.0.0.1:8765. All routes under `/api/v1`
  (versioned contract; every response carries `X-AURA-API-Version`).
- Typed and spoken input enter the same `Supervisor.handle()` pipeline: approval-reply check,
  route (planner), detect tasks (automatic) and sensitive actions (approval broker), build prompt
  (agent persona, adaptive tone, language, memory context), one model call, persist, log.
- 15 agents are profiles in one registry (no per-agent processes). Routing is keyword scoring with
  supporting agents; LangGraph is not used yet.
- Model router: Ollama -> Claude -> OpenAI -> offline fallback, with per-request failover.
- Approval broker with permission classes (automatic / approval / restricted / connection),
  per-agent tool scopes, expiry, edit, reject, cancel, audit log. **Approving never executes anything.**
- Data: SQLite per profile at `<data>/profiles/<profile_id>/database/aura.db`. `<data>` is
  `<repo>/data` from source or `%LOCALAPPDATA%\AURA` for the installed app.
- Commercial seams: profile id scopes all user data; `licensing.Entitlements` stub (edition gates
  agents and features; default "personal" = everything); API keys in Windows Credential Manager via
  `keyring`, never in files.
- Desktop: Tauri 2 shell (tray, close-to-tray, single instance, start-with-Windows via autostart
  plugin with `--minimized`, launches bundled `aura-backend.exe` with `AURA_DATA_DIR`, kills it on quit,
  native emergency stop from the tray). React + R3F 3D UI.

## Implemented features
| Feature | State |
|---|---|
| Chat with routing to 15 agents, supporting agents, @mentions, "ask this agent" | Working, tested |
| Conversations persisted, history, rename, delete | Working, tested |
| Tasks: auto-created from "remind me / add to my tasks", CRUD in UI | Working, tested |
| Approval queue: sensitive requests (send email, submit, push, delete, buy, run command, calendar) queued, holographic cards, approve/reject/edit, expiry | Working, tested (records only) |
| Spoken/typed "approve" / "reject" | Working, tested |
| Emergency stop (UI button, tray, API): cancels approvals, blocks new actions, mutes mic | Backend tested; tray path compiled, not run on Windows |
| Activity log / execution monitor | Working, tested |
| Long-term memory facts + keyword retrieval into prompts | Working, tested (no embeddings yet) |
| Ollama / Claude / OpenAI adapters | Code complete; **not called against live services** here (offline fallback tested) |
| Voice: push-to-talk, faster-whisper, Piper, wake-word slot, barge-in, follow-up | Backend contract tested with stubs; **no real mic/model run** (see docs/VOICE.md) |
| 3D UI: shader core with idle/listening/thinking/executing/speaking/error, agent constellation with routed beams, dashboards, inspector, tasks, monitor, approval cards, chat, settings, reduced-effects mode | Built; rendered in headless Chrome against the live backend (screenshot verified). Interaction not exercised by automated tests |
| Tauri shell | `cargo check` passes on Linux; Windows build not run |
| Frozen backend (PyInstaller) | Built and started on Linux; health and voice-status answered. Windows build not run |

## Tests executed
- `pytest`: **48 passed** (agents 3, planner 12, workflow 5, supervisor 9, broker 5, integration 14).
- `tsc` strict typecheck: clean. `vite build`: success (bundle 1.57 MB, 459 KB gzip).
- `cargo check` of `src-tauri`: success.
- PyInstaller one-folder build on Linux: success, binary served `/api/v1/health`.
- Headless Chrome render of the UI with live backend: success, no console errors.
- Linux `tauri build --bundles deb` with the bundled backend: success; the package contains `usr/lib/AURA/backend/aura-backend`, which is the path the shell launches. This validates the bundle config; the Windows NSIS build itself was not run.

## Not tested (needs your Windows laptop)
Windows installer build and install/uninstall; tray, autostart and close-to-tray behaviour;
WebView2 microphone permission; real speech recognition, Piper speech, wake word; Ollama on the
RTX 4060; Claude/OpenAI calls; Credential Manager storage (keyring falls back to memory-only here).

## Known limitations
- Routing is keyword-based; no planning, decomposition, missions, checkpoints or verification yet.
- Action detection is regex-based and will miss or over-match phrasing; everything still goes to the broker.
- No tool actually executes (by design for v0.1), so there are no execution receipts yet.
- No database migrations framework yet (schema is `CREATE IF NOT EXISTS`). Milestone 1 item.
- No local DB encryption; no installer signing; no update manager; no crash/mission recovery.
- Backend has no auth token: it binds to 127.0.0.1 only, but any local process can call it.
- "Hey AURA" requires a custom-trained model; none ships.
- Gujarati speech output uses a Windows system voice.
- The UI is one Command Centre with dashboards; the other 13 screens in the directive do not exist yet.
- WebGL failure fallback (non-3D mode) is not implemented; reduced-effects mode is.

## Security implications
- Approval-first enforced centrally; unknown tools default to restricted; agents are scoped to tools;
  agents cannot change policies; approvals cannot execute.
- Prompt instructs models to treat document/web content as untrusted data (prompt-level only).
- Keys never written to disk by AURA. CORS limited to the Tauri and dev origins.
- Gaps: local API unauthenticated, SQLite unencrypted, unsigned binaries.

## Performance implications
- Backend idle memory is small; voice modules load lazily on first use.
- The frozen backend with voice packages is ~640 MB on disk (ctranslate2, onnxruntime, av). `-NoVoice` builds are far smaller.
- 3D scene: normal mode uses bloom and ~6,700 particles; reduced mode drops bloom, labels and most particles. Not profiled on the RTX 4060.
- qwen3:4b (~2.5 GB) plus whisper small on GPU should fit 8 GB VRAM; to be measured.

## How to run / verify
See README. Verification checklist on Windows:
1. `setup_windows.ps1` prints `48 passed` and your RAM/GPU/disk.
2. `start_aura.ps1`: the window opens, "Core online" shows, 15 agents orbit the core.
3. Type "I have an assignment due Friday. Add it to my tasks." -> task appears on the right.
4. Type "Send an email to careers@example.org with my CV" -> approval card appears; type "approve" -> recorded, nothing sent.
5. Close the window -> AURA stays in the tray; tray > Emergency stop -> top bar shows "Stopped".
6. After `ollama pull qwen3:4b`, the top bar shows "Local · qwen3:4b" and replies are real.
7. After `setup_voice.ps1`, hold Space and speak; the transcript appears marked "spoken".

## Remaining work (directive milestones)
Milestone 1: migrations, shared contract generation (OpenAPI -> TS), error envelope, backend
supervisor/restart from the shell, component health monitor, installer verified on Windows.
Milestones 2-9 as in the directive.
