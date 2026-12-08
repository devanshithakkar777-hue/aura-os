# Milestone 5: Differentiators

World Model, Skill Forge, Agent Studio, Workspaces, Dream Engine, Personal Evolution, Simulation Lab
and Transparency. Outcome Contracts (acceptance criteria and receipts) were built in Milestone 3; this
milestone adds the skill and workspace to every receipt and lets skills and simulations reuse a plan.

## 1. Files

New backend modules:
- `backend/memory/migrations/0006_differentiators.sql`: tables `entities`, `relations`, `skills`, `custom_agents`, `workspaces`, `suggestions`. Adds `workspace_id` to missions, tasks and conversations, and `skill_id` to missions.
- `backend/world/model.py`: World Model (entities, relations, profile sync, model extraction, prompt context).
- `backend/skills/forge.py`: Skill Forge.
- `backend/studio/agents.py`: Agent Studio (custom agents).
- `backend/workspaces/service.py`: Workspaces.
- `backend/dream/engine.py`: Dream Engine (suggestions plus a daily scheduler) and `evolution()`.
- `backend/simulation/lab.py`: Simulation Lab.
- `backend/api/routes/m5.py`: all routes for the above.

Changed backend files:
- `backend/missions/engine.py`: `create(req, plan_override, skill_id, workspace_id)`, `_reuse_plan`, skill outcome on finish, skill/workspace in the receipt.
- `backend/missions/planner.py`: uses the live registry, so custom agents can be planned.
- `backend/orchestrator/planner.py`: custom agents win when their keywords match.
- `backend/orchestrator/supervisor.py`: workspace and World Model context; records "why" for each reply.
- `backend/memory/store.py`: workspace on conversations and tasks, with list filters.
- `backend/agents/registry.py`: register and remove custom agents.
- `backend/api/deps.py`: a registry per container; wires the new services.
- `backend/api/main.py`: syncs the profile into the World Model on start and runs the Dream scheduler.
- `backend/config/settings.py`: `background_jobs`.
- `backend/contracts.py`, `backend/missions/models.py`: `workspace_id` and `skill_id` fields.
- `scripts/aura-backend.spec`: **bundles the SQL migrations**. They were missing, so an installed build would have started with an empty schema. This was found during this milestone; the installer itself is still untested.

Desktop:
- New pages: `pages/WorkspacesPage.tsx`, `SkillForge.tsx`, `WorldModelPage.tsx`, `SimulationLab.tsx`, `EvolutionPage.tsx`.
- New component: `agents/AgentStudio.tsx`.
- Changed: `NavRail` (Milestone 5 items enabled, plus Dream Engine), `TopBar` (workspace switcher), `CommandHome` (Dream suggestion in Today's insights), `ConversationPanel` ("Why this answer?"), `AgentsPage` (New agent / Edit), `agentMeta` (colour and initials for custom agents), `store`, `api`, `types`, and the regenerated `contracts.gen.ts`.
- Fixed: the chat crashed in current Chrome/WebView2 because `scrollIntoView` now returns a Promise, which React tried to call as an effect cleanup.

Tests: `tests/m5/test_differentiators.py` (13 tests). `tests/conftest.py` turns background jobs off.

## 2. Architecture changes

- **Agent registry per container.** It was a process-wide singleton. Custom agents belong to a profile's database, so each container now builds its own registry and loads custom agents from the database.
- **Plan reuse.** `MissionEngine.create` accepts `plan_override`. Approval and verify steps are stripped from the plan and rebuilt for each run, the checkpoint is added again, and the acceptance criteria are recomputed so their step numbers match. Skill Forge and Simulation Lab both use this path, so a reused plan still checkpoints, asks for approvals and writes a receipt.
- **Prompt context with provenance.** `_system_prompt` returns the prompt together with a `why` record. The record is stored in the assistant message's `meta.why`: agent and routing reason, model, tone, workspace, whether the profile was used, World Model facts and memory snippets.
- **Background job.** The Dream Engine runs in a daemon thread. It checks hourly and runs a review if the last one was more than 20 hours ago. Settings `background_jobs=False` disables it.

## 3. Features

- **World Model.** People, projects, goals, organisations, places, skills and topics, with links between them.
  - Profile projects and goals are imported, with "supports" links where a goal names a project.
  - "Update from profile & chats" asks the model for entities in your last 40 messages. A name the model returns that does not appear in your messages is dropped.
  - Extracted items start unconfirmed and are never used in answers until you confirm them.
  - Confirmed items named in a message, and their links, are added to the prompt.
- **Skill Forge.** Save a completed mission as a skill with `{placeholders}`.
  - Running a skill fills in the placeholders and reuses the proven plan without calling the planner again.
  - Runs and completions are counted from real missions.
- **Agent Studio.** Create, edit and delete your own agents: name, remit, routing keywords, instructions and tool scope.
  - Terminal, payments, email sending, forms, GitHub, account access and the mission checkpoint can never be granted.
  - Tools you do grant still go through the approval broker.
  - Your instructions are labelled as unable to override AURA's safety rules.
- **Workspaces.** BizIQ, College and so on.
  - The active workspace (switch from the top bar) scopes new chats, tasks and missions, and adds its context note to every prompt.
  - Lists can be filtered by workspace.
  - A linked folder must already be one you allowed in Settings.
  - Archiving a workspace keeps its data.
- **Dream Engine.** A daily review that suggests and never acts. Each suggestion shows why it was made.
  - Overdue tasks (more than 3 days).
  - Failed, blocked or partial missions from the last 7 days.
  - Repeated mission types with no skill yet.
  - Profile goals with no task or mission in 14 days.
  - World Model items waiting for review.
  - Approvals pending for more than a day.
  - Suggestions are not repeated within a week, and never again once decided.
  - Accepting one only opens a screen, retries a mission or starts a planning mission, and that mission still stops at its checkpoint.
- **Personal Evolution.** Eight weeks of real counts: missions completed and success rate, tasks created and done, approvals, tool runs and conversations. Also shows which agents you use and skill success. A week with no finished missions shows no rate rather than 0%.
- **Simulation Lab.** Plans a mission with the real planner, then walks it without running anything.
  - Shows the agent for each step and the broker's decision for each tool: automatic, needs approval, needs a connection, or denied.
  - Shows the checkpoint, the "done means" criteria and the risks.
  - Gives an estimate only when you have past missions of the same type.
  - "Start this exact plan" runs that plan.
- **Transparency.** "Why this answer?" under every new reply.

## 4. Tests executed and results

- `python -m pytest`: **119 passed** (106 before, plus 13 new). This was run in the build sandbox (Linux, Python 3.13) with a fake model router, so no real model was involved.
- The new tests check:
  - Custom agents: routing, persistence across restarts, per-container isolation, refusal of forbidden tools, and that their tools still need approval.
  - World Model: only confirmed entities reach the prompt; extracted names not found in your messages are dropped; an offline model extracts nothing; profile sync works.
  - Workspaces: an unallowed folder is refused; new chats, tasks and missions are scoped; the context appears in the prompt and in `why`; archiving clears the active workspace.
  - Skills: only completed missions can be saved; required placeholders are enforced; no re-planning; the checkpoint is re-added; runs and successes are counted.
  - Simulation: no missions, approvals or folders are created; tool decisions are flagged; the plan started is the same as the simulated one.
  - Dream Engine: suggestions are grounded, not repeated, and accepting one still checkpoints; dismissed suggestions cannot be accepted.
  - Evolution: counts match real records.
- `tsc --noEmit` and `vite build` both pass.
- Headless renders at 1440 px of World Model, Simulation Lab, Workspaces, Skill Forge, Agent Studio, Dream Engine and the chat with "Why this answer?" open: all render without errors. **The data in these screenshots was seeded by a script with a fake model, not by real use.**

## 5. Limitations / not tested

- **Nothing in this milestone has been run on your laptop yet,** and nothing has been run against a real Ollama model. Model extraction quality with qwen3:4b or qwen2.5-coder:7b is unknown.
- World Model extraction runs only when you press the button, not automatically.
- The Dream Engine runs only while AURA is open. The "repeated missions" rule groups by mission type, not by topic.
- Time estimates in Simulation Lab are medians of your past missions of the same type; with fewer than one there is no estimate.
- The World Model graph uses a fixed ring layout. It gets crowded past about 40 items.
- Editing a custom agent's instructions replaces them; the current text is not shown in the edit form.
- The installer, tray, microphone and Whisper/Piper are still unverified on Windows. The migration bundling fix above is untested until the installer is built.

## 6. Security

- AURA never grants itself permissions. Custom agents cannot receive restricted tools, the list is checked by the API, and every granted tool still goes through the broker. Agent changes are logged to activity under the Security agent.
- Model-extracted World Model data is treated as untrusted. It is unconfirmed, unused until you confirm it, and anything not present in your own messages is dropped.
- The Dream Engine and Simulation Lab never execute tools. Accepting a suggestion can only start a mission that stops at its checkpoint.
- A workspace folder must already be allowed, so a workspace cannot widen file access.
- Mission plans reused from skills or simulations are rebuilt: approval gates and criteria are regenerated, and agents that no longer exist fall back to the personal agent.

## 7. How to run and verify on your laptop

```powershell
cd C:\Users\devan\Developer\Projects\aura-os
git pull
py -3.11 -m pytest            # expect 119 passed (3 voice tests may skip)
scripts\start_backend.bat     # or: py -3.11 -m backend
cd apps\desktop; npm install; npm run dev
```

1. **Workspaces:** create "BizIQ" with a context note, then switch to it from the top bar. Ask something in chat, open "Why this answer?" and check that it shows the workspace.
2. **World Model:** press "Update from profile & chats". Your projects and goals should appear. Confirm or remove anything AURA found in your chats.
3. **Agent Studio:** go to Agents, then New agent. Create "Thesis Coach" with the keyword "thesis", then ask about your thesis; the reply should come from Thesis Coach.
4. **Simulation Lab:** simulate "Research part-time data internships in Pune", check the steps and approvals, then press "Start this exact plan".
5. **Skill Forge:** after a mission completes, save it with a placeholder, then run it with a new value.
6. **Dream Engine:** press "Review now" and accept or dismiss a suggestion.

## 8. Remaining work

- Real connectors behind approvals: email (Gmail), calendar, GitHub and forms. These stay record-only until connected and approved by you.
- A JavaScript-capable browser (Playwright) for the restaurant mission. This needs your explicit go-ahead to install Chromium (about 150 MB).
- Personal hardening: database encryption, backup and restore, updates, and code signing.
- Verify Milestones 4 and 5 and the installer on Windows. Rust is still needed for the Tauri build.
