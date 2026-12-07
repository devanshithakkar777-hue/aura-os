# Milestone 2 — Desktop experience (report)

Date: 2026-12-07.

## Files created or modified
New backend: `backend/profile.py`, `backend/system_metrics.py`, `backend/api/routes/profile.py`,
migration `0003_profile_and_memory_controls.sql`, `tests/integration/test_desktop_apis.py`.
New desktop: `components/NavRail.tsx`, `components/Workspace.tsx`, `components/core/SceneBoundary.tsx`,
`pages/{MemoryExplorer,SecurityCentre,SystemMonitor,Integrations,ProfilePage,Onboarding}.tsx`.
Modified: store (screens, onboarding, notifications, reduced-motion default), `AuraScene.tsx` (fallback),
`App.tsx`, API client/types, `src-tauri` (global shortcut, notifications), `backend/agents/base.py`
(removed a hardcoded user name from the base prompt), memory store/routes, supervisor (profile in prompt).
Dependency added: `psutil` (resource metrics; widely used, BSD licence).

## Implemented features
| Feature | State |
|---|---|
| Navigation rail + floating workspaces over the live 3D scene | Built, rendered (screenshots) |
| Personal Intelligence Profile: name, about, goals, projects, skills, preferences, tone, adaptation on/off, reset | Built; API tested; profile reaches prompts only when adaptation is on (tested) |
| Onboarding (first run): identity, goals, measured hardware + model suggestion, how autonomy works | Built, rendered |
| Memory Explorer: add, filter, correct, expire (30 days), keep, delete memories; search past conversations | Built; API tested incl. expiry exclusion from prompts |
| Security Centre: policy table, approval history with approve/reject, filtered audit log, emergency stop/resume | Built, rendered, API tested |
| System Monitor: CPU, RAM, disk, backend memory, NVIDIA GPU VRAM/utilisation/temperature, component health | Built, rendered (GPU path shows "not detected" here; nvidia-smi parsing untested on a real GPU) |
| Integrations: honest status of Ollama, Claude, OpenAI, speech, wake word; tool catalogue | Built |
| Hardware-aware model recommendation (no automatic download) | Tested with RTX 4060-like inputs |
| 2D fallback when WebGL is missing or the scene crashes; reduced-motion respected | Built; fallback not forced in a test |
| Global emergency stop Ctrl+Shift+F12 (native, works while hidden) | Compiles; not run on Windows |
| Desktop notification when an approval arrives while AURA is hidden | Compiles; not run on Windows |

Not built in this milestone (needs Milestone 3-5 engines, so no placeholder screens were added):
Mission Control, Workspace (parallel universes), Agent Studio, Skill Forge, World Model Explorer, Simulation Lab.

## Tests executed and results
`pytest`: **67 passed**. `tsc` strict: clean. `vite build`: success. `cargo check`: success.
Headless Chrome screenshots of Onboarding, System Monitor and Security Centre against the live backend.

## Known limitations
Profile edits are not versioned yet; GPU metrics are NVIDIA-only; notifications only for approvals.

## Security / performance
Profile and memories never alter permissions. Metrics endpoint is local and token-protected in the app.
System Monitor polls every 3 s only while open; `nvidia-smi` call costs ~50-100 ms.

## How to verify (Windows)
First launch shows onboarding; Settings → Profile shows your measured GPU and a suggested `ollama pull`.
Press Ctrl+Shift+F12 with AURA in the tray → reopening shows "Stopped · Resume".
