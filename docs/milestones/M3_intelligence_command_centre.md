# Milestone 3: Missions, semantic memory and the Command Centre redesign

Date: 2026-12-07 · Branch `milestone-3` merged to `main` · Backend tests: 86 passed

## 1. Files
New:
- `backend/missions/` covers mission contracts (`models.py`), the planner (`planner.py`) and the durable engine (`engine.py`).
- `backend/memory/migrations/0004_missions.sql` adds the missions, mission_steps, mission_events and memory_vectors tables.
- `backend/overview.py` computes insights and the Your World graph. It is served by `GET /api/v1/overview`.
- `backend/api/routes/missions.py` serves list, create, get, events, cancel, retry and read-file.
- Desktop:
  - `src/command/`: `CommandHome`, `HoloCards`, `Pedestal`, `WorldGraph`, `MissionComposer`, `actions`.
  - `src/pages/`: `MissionControl`, `AgentsPage`, `TasksPage`.
- `docs/adr/ADR-17-mission-engine.md`.
- Tests: `tests/missions/test_engine.py` (16) and `tests/memory/test_semantic.py` (2), plus overview tests.

Changed:
- `memory/embeddings.py` and `retrieval.py` add semantic memory.
- `approvals/broker.py` adds decision listeners.
- `orchestrator/workflow.py` and `supervisor.py` let you start a mission from chat or voice.
- `api/deps.py`, `main.py` and `system.py` add resume on start and the emergency-stop pause.
- `health.py` adds a memory component.
- `agents/executive` gains the `mission.checkpoint` scope.
- Desktop: `NavRail`, `AuraScene`, `AgentConstellation`, `store.tsx`, `api.ts`, `types.ts`, `Workspace`, `TaskPanel`, `App.tsx` and `index.css`.

## 2. Architecture changes
- **Mission engine (ADR-17).** This is a custom durable state machine on SQLite, used instead of LangGraph.
  - Every step change is committed before the next step starts.
  - Each mission runs on its own worker thread.
  - Step kinds: analyse, draft, approval and verify.
  - The approval broker now notifies listeners after every decision, whether from the desktop, voice or expiry. The engine uses this to resume a mission or block it.
- **Planner.** It asks the active model for a JSON plan and validates it with Pydantic.
  - Unknown agents are mapped to Personal.
  - If there is no model or the reply isn't valid, it uses a template for that mission type.
  - An optional checkpoint is inserted after step 1, and a verify step is always added at the end.
- **Outcome contract.** These are the acceptance criteria, checked deterministically:
  - every step completed;
  - a deliverable file exists;
  - the deliverable has at least 200 characters;
  - the checkpoint was approved.
  - The resulting status is completed, partial, blocked or failed.
- **Semantic memory.** When `nomic-embed-text` is installed in Ollama, retrieval uses Ollama embeddings and caches the vectors in SQLite. Otherwise it falls back to keyword overlap.

## 3. Features
- **Missions.**
  - Plan, steps with assigned agents, a checkpoint after each step, verification, then an execution receipt. The receipt is stored as JSON and as `RECEIPT.md` next to `PLAN.md` and the `step-NN.md` deliverables in `profiles/<id>/missions/<mission_id>/`.
  - Failed steps retry automatically, up to 2 times with backoff. You can retry manually from the last checkpoint, or cancel (which also cancels a pending checkpoint).
  - Running missions resume after AURA restarts.
  - The emergency stop pauses missions and re-asks the checkpoint on resume. New missions are refused while it is on.
- **No fake work.** When the only provider is the offline fallback, a step is marked *blocked* with instructions. It never writes canned text as a deliverable.
- **Start from voice or chat.** "Start a mission to …" or "Launch a plan mission for …" goes through the same pipeline as typing.
- **Command Centre, rebuilt from your reference.**
  - The orb sits on a 3D pedestal. Ring colour and speed follow AURA's real state, and an amber arc shows real mission progress. The core shows "executing" while a mission runs.
  - Eight curved holographic cards (Research, Build, Create, Automate, Analyze, Plan, Execute, Learn) open the mission composer. A card glows amber while a mission of that type is running.
  - The greeting uses your profile name: "Good evening, Devanshi".
  - Today's Insights are computed from overdue and due-today tasks, pending approvals, blocked or failed missions, missions completed today, and model status.
  - Ongoing Missions shows progress bars.
  - Your World graph:
    - real projects and goals from your profile, with links when tasks, missions or goals mention a project;
    - counts of tasks, missions, memories, conversations and agents;
    - Calendar, Email and GitHub drawn dim as "not connected".
  - Agent strip that highlights the lead and assisting agents, with an Agent Studio link.
  - Active Missions with per-stage bars.
  - Live CPU, GPU and RAM gauges, refreshed every 3 seconds.
- **Full left navigation.** Workspaces, Skill Forge, World Model and Simulation Lab are shown greyed out with an "M5" tag and are not clickable.
- **Mission Control:**
  - filters;
  - step timeline with agent, attempts and model;
  - deliverable viewer;
  - outcome contract with pass/fail;
  - receipt;
  - event log;
  - Approve or Reject checkpoint, Cancel and Retry.
- **Agents page:** scopes, capabilities, mission work and recent activity per agent.
- **Tasks page:** tasks plus the execution monitor.

## 4. Tests executed
- `pytest`: 86 passed. The new tests cover:
  - completion with receipt and files;
  - a checkpoint that waits, then resumes when approved;
  - a rejected checkpoint blocking the mission;
  - retry, then success;
  - failure after 3 attempts, then manual retry;
  - the offline model blocking instead of faking;
  - a valid model plan being used, with an invalid agent remapped;
  - emergency-stop pause and resume with the checkpoint re-asked;
  - cancelling while waiting;
  - resume after a simulated crash;
  - the template checkpoint position;
  - the mission API, including path traversal being refused;
  - chat starting a mission, and mission phrase detection;
  - semantic ranking with vector caching, and the keyword fallback;
  - the overview's insights and graph, including an empty profile reporting honestly.
- `tsc -b` and `vite build` pass. The API contracts were regenerated and the drift test passes.
- Headless Chrome renders of the Command Centre (full and reduced effects) and Mission Control, against a live backend. Screenshots are in this folder.

## 5. Results
All of the above pass.
- During rendering I found and fixed a bug: drei's `Html` dropped the first holographic card when it mounted in the same frame as the canvas.
- The mission in the screenshots honestly shows **blocked**, because there is no language model in this build environment.

## 6. Limitations / not tested
- **No real model end to end.** I have not run a mission with a real model: downloading Ollama was refused by this environment's network. Ranking with real `nomic-embed-text` vectors is also untested; the semantic path was tested with a stand-in embedder.
- **Deliverables are text only.** Steps produce Markdown. Tools (browser, files, terminal) come in Milestone 4.
- **Fixed plan.** No branching or parallel steps, and no re-planning mid-mission.
- **Card layout.** The cards are tuned for 1600×900 and larger; at smaller widths the outer cards overlap the side panels.
- **Not checked on Windows.** I have not run any of this on your Windows machine or your RTX 4060.

## 7. Security
- **Nothing acts outside the mission folder.** Approving a checkpoint only lets AURA continue writing files there. The receipt states "external actions: none".
- **File reads are restricted.** The file endpoint only serves `.md` files directly inside the mission folder; traversal is refused and this is tested.
- **Checkpoints are permission-checked.** The `mission.checkpoint` permission requires approval and is scoped to the Executive agent. The broker still evaluates the scope.
- **Plans can't widen permissions.** Model-generated plans are validated, and planning can't grant tools.

## 8. Performance
- Each step is one model call.
- The UI polls every 1.5 seconds only while a mission is running, and metrics every 3 seconds only while the window is visible.
- The 3D cards are DOM elements.
- Reduced-effects mode drops the bloom and sparkles.

## 9. How to run
Same as before: `scripts\start_aura.ps1`, or build the installer.

For real missions:
- `ollama pull qwen3:4b` (or the model your System Monitor recommends).
- Optional: `ollama pull nomic-embed-text` (about 270 MB) for semantic memory.

## 10. How to verify
1. Open the Command Centre. It should greet you by your profile name.
2. Click **Plan** and enter "Plan my exam preparation over three weeks".
3. Step 1 runs. An approval card appears, and Missions shows the checkpoint.
4. Approve it. The remaining steps run, the pedestal arc fills, and the receipt shows ✓ criteria.
5. Open the files in Mission Control.
6. Try the **Stop** button mid-mission, then Resume.
7. Say or type "Start a mission to research …".

## 11. Remaining work
- **M4 execution:**
  - tool registry and sandbox;
  - Playwright browser;
  - filesystem and terminal tools;
  - desktop automation;
  - executing approved actions through the broker.
- **M5:** World Model, Skill Forge, Dream Engine, Simulation Lab, Workspaces and Agent Studio.
- **Hardening:** DB encryption, backup and restore, updates, signing.
