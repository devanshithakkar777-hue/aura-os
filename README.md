# AURA — Autonomous Unified Resource Assistant

Local-first personal AI operating system for Windows. One FastAPI backend process (15 agent
profiles, orchestrator, approval broker, SQLite memory, local voice) and a Tauri 2 desktop app
with a real-time 3D interface.

> Status: **v0.1 checkpoint** (prototype, input to Milestone 1). Read `docs/STATUS.md` for exactly
> what is tested and what is not.

## Quick start (Windows 11, development)

Prerequisites: Python 3.11 or 3.12 (python.org, tick "Add to PATH"), Node.js 20+ LTS, and for the
desktop window: Rust (rustup.rs, MSVC toolchain) + Visual Studio Build Tools "Desktop development with C++".

```powershell
# from the AURA folder, in PowerShell
Set-ExecutionPolicy -Scope CurrentUser RemoteSigned   # once, allows local scripts
.\scripts\setup_windows.ps1      # .venv + npm install + runs backend tests + hardware report
.\scripts\start_aura.ps1         # backend window + Tauri desktop app
```

No Rust yet? Run `scripts\start_backend.bat`, then in `apps\desktop` run `npm run dev` and open
http://127.0.0.1:1420 in Edge or Chrome. Same UI, browser instead of a native window.

### Local model (recommended)
Install Ollama for Windows (https://ollama.com/download), then:
```powershell
ollama pull qwen3:8b      # ~5.2 GB; fits the RTX 4060 8 GB VRAM (qwen3:4b if short on space)
```
Without Ollama, AURA runs in **offline mode**: routing, tasks, approvals and memory work; replies
are a fixed message. Optional Claude/OpenAI keys go in Settings (stored in Windows Credential Manager).

### Voice (optional)
```powershell
.\scripts\setup_voice.ps1   # faster-whisper, Piper voices, openWakeWord (~0.5-1.5 GB)
```
Hold **Space** (or click the mic) to talk. "Hey AURA" needs a trained wake model: see `docs/VOICE.md`.

### Installer (AURA-Setup.exe)
```powershell
.\scripts\build_installer.ps1          # add -NoVoice for a smaller build
# -> release\AURA-Setup.exe
```
The installer bundles the backend (PyInstaller) with the Tauri app. Installed AURA starts its own
backend, closes to the tray, can start with Windows (Settings), and keeps data in
`%LOCALAPPDATA%\AURA\` (not touched by updates or uninstall). The build is unsigned, so SmartScreen will warn.

## Layout
```
apps/desktop/          Tauri 2 + React + TS + Tailwind + React Three Fiber
  src/components/core  3D scene: shader core, state effects, agent constellation
  src/voice/           mic capture, push-to-talk, wake stream, TTS playback
  src-tauri/           Rust shell: tray, close-to-tray, autostart, backend launcher
backend/
  api/                 FastAPI app, routes (/api/v1/...), request logging
  orchestrator/        supervisor (one pipeline for text + voice), planner, workflow, state
  agents/              base profile, registry, 15 agent folders
  approvals/           permission policies + broker (records decisions, never executes)
  memory/              SQLite store, short/long-term memory, retrieval
  models/              router (Ollama -> Claude -> OpenAI -> offline) and adapters
  voice/               faster-whisper STT, Piper TTS, openWakeWord detector
  licensing/           edition/entitlement stub (commercial seam)
  config/              settings (.env), secrets (Windows Credential Manager)
  tools/               tool catalogue, scoped file search
tests/                 pytest: agents, orchestrator, approvals, integration
scripts/               setup, start, voice setup, PyInstaller spec, installer build
docs/                  STATUS.md (milestone report), VOICE.md
```

## Tests
```powershell
.\.venv\Scripts\python.exe -m pytest
```
