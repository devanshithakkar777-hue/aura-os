# AURA final product architecture

Status: target architecture, agreed direction 2026-12-08. It evolves the existing code and replaces none of it. LangGraph and other orchestration frameworks are **not** adopted: the existing SQLite mission engine (ADR-17) already gives durable state, resume, gates and receipts. No limitation found in the audit justifies a migration.

## Principle

You give the objective. AURA understands it, plans, executes with real tools, verifies the result against an Outcome Contract, and hands back a finished deliverable with evidence. Code, advice and instructions are intermediate products, not the default answer.

## One system, shared foundations

AURA has twelve product systems: Intelligence, Interaction, Execution, Research, Development, Creation, Productivity, Business, Automation, Memory, Ecosystem and Trust. They all run on eight shared foundations. No studio or agent builds its own version of any of these.

| Foundation | What it is | Built on (existing code) |
|---|---|---|
| Conversation system | Projects, then Conversations, then Messages (with attachments), then Missions. Streaming, steering, search | `api/routes/core.py`, `memory/store.py`, `workspaces/` |
| Memory | Facts, semantic retrieval, World Model, profile, project memory; all inspectable and deletable | `memory/`, `world/`, `profile.py` |
| Execution engine | Intent router, Outcome Contract, planner, act-observe-repair loop, verifier | `missions/`, `orchestrator/` |
| Integration Gateway | Registry of tools, connectors, CLIs and MCP servers, with manifests, scopes, health and revocation | `tools/runtime.py`, `connectors/`, `config/secrets.py` |
| Permission system | One approval broker. Risk classes. Agents never grant themselves permissions | `approvals/` |
| Mission lifecycle | Requested, Planned, Awaiting approval, Executing, Verifying, then Completed, Partial, Blocked or Failed | `missions/engine.py` |
| Deliverables | Typed outputs with preview, folder, zip and receipt | `missions/engine.py` (receipts) |
| Verification | Contract checks tied to evidence (exit codes, HTTP, screenshots, sources, recalculation) | `missions/engine.py` `_check` (to be extended) |

## Request flow

```
voice / text / attachments
        │
        ▼
Interaction layer ── attachment processor (local extraction, chunking, vision, transcripts)
        │
        ▼
Intent router ── answer | guidance → chat reply (model router, memory context)
        │        research | build | create | operate | analyse | automate
        ▼
Outcome Contract (template per deliverable type + model-proposed additions, never fewer checks)
        │
        ▼
Planner (playbook: website, software, research list, document, sheet, deck, media, desktop task, debug)
        │
        ▼
Executor loop per step:  act (tool call via broker) → observe → evaluate → repair   [budget: calls, time, tokens]
        │                         │
        │                 Integration Gateway → files · terminal profiles · processes · browser · search
        │                                       · creation engines · desktop control · connectors · MCP
        ▼
Verifier (contract checks on real evidence; up to 3 repair rounds; honest status)
        │
        ▼
Deliverable manager → posted back into the conversation (Open, folder, zip, table, receipt)
```

## Subsystems

### AURA Core (Intelligence)
- **Intent router:** fast rules, with the model breaking ties. It separates questions, guidance, research, execution, follow-ups, corrections and mission-control commands.
- **Model router:** local first (qwen3:8b), with cloud providers as optional adapters (Claude, Gemini, Groq, OpenRouter, OpenAI). Sensitive requests are never sent to cloud. AURA never silently switches from local to cloud for private data. Hardware-aware: VRAM checks, model unloading before image/video jobs, context limits.
- **Provider independence:** memory, missions, permissions, tools and identity belong to AURA. Models are interchangeable.

### Multi-agent system
The 15 agents become workers with contracts. Each has:
- typed inputs and outputs
- an allowed tool list
- a memory namespace
- execution limits

Handoffs are steps in the mission plan, never free agent-to-agent chat. A QA role checks the output of other agents before a step counts as done.

### Execution layer
- **Workspace file scope:** a mission writes freely inside its own folder; writing anywhere else needs approval.
- **Project command profiles:** npm, pnpm, uv and pytest. There is no shell. Allowlists, timeouts, a clean environment, and `--ignore-scripts` where possible.
- **Process manager:** dev servers bound to 127.0.0.1, wait-for-port, log tail. Processes are stopped on mission end, emergency stop and app exit.
- **Browser:** Playwright with a separate profile. Navigate, click, fill, read the console and network, take screenshots. Submits need approval. No captcha, MFA or login bypass.
- **Search:** SearXNG (local) or a Tavily key; extraction with provenance.

### Computer Use and Desktop Control (mandatory core capability)
This layer is orchestrated by the mission engine and the broker. It is **not** a second automation framework.

1. **Application registry:** discovers apps from Start Menu shortcuts (`.lnk`), the `App Paths` registry keys and CLIs on PATH (`code`, `claude`, `wt`). It records name, executable, arguments, location and known project-opening mechanisms. Nothing is hardcoded per app; she can add or correct entries.
2. **Project registry:** aliases ("AURA" means `C:\Users\devan\Developer\Projects\aura-os`), local paths and repository URLs. She can inspect, correct and remove entries. Ambiguous names prompt a question, never a guess.
3. **Project-aware launching** uses the app's own documented mechanism:
   - VS Code: `code <folder>`
   - Claude Code: run `claude` in a terminal opened at the folder, after checking the installed version
   - Terminal: `wt -d <folder>`
   - Chrome or the default browser: open a URL
4. **Window manager:** enumerate, focus, move, resize, minimise and arrange windows.
5. **Interaction engine:** Windows UI Automation and accessibility first, screenshot vision second, coordinates last. It re-reads the screen before every action and never replays old coordinates.
6. **Action contract:** each action has a precondition, the action itself, a postcondition and verification. Results are reported as `verified`, or as `attempted, not verified` when the check is inconclusive.
7. **Risk tiers** go through the broker:
   - **Low:** open an app or folder, switch windows, read. These are automatic.
   - **Medium:** type into apps, edit files, run tests, install dependencies, change settings. These need approval by default; she can change that policy.
   - **High:** send, publish, buy, delete, change credentials, run privileged commands, submit forms, approve actions in external AI tools. These always need explicit approval.
   - UAC prompts and MFA are never bypassed. Passwords never appear in logs or saved screenshots.
8. **External AI tools** (Claude Code, Claude, ChatGPT): AURA may open them and prepare a prompt. It never submits a prompt or approves a tool action there without her approval.
9. **Workspace profiles:** named sets such as "launch workspace", which opens the editor, terminal, browser and docs together.

### Creation Studio
Document, Spreadsheet, Presentation, Design, Image and Video engines. Each has a format QA step:
- documents: rendered pages are reviewed
- spreadsheets: recalculated with LibreOffice; zero formula errors
- presentations: overflow check
- images and video: ffprobe and vision review

A provider manager shows local vs cloud, estimated cost and data egress before any cloud job. Model licences are shown before download.

### Research and Opportunity Intelligence
Multi-source search, then extraction to records, then verification (live link, eligibility, work mode), then de-duplication, ranking and a tracker. Unknown fields stay `unknown`. Site terms are respected: no scraping of LinkedIn, Naukri or Indeed.

### Personal Intelligence
World Model, Dream Engine, Skill Forge, Personal Evolution and Simulation Lab are kept and connected to the new engine. They learn only from explicit feedback and verified outcomes. They never touch permissions.

### Voice
Push-to-talk and the wake word ("Hey AURA" needs a custom model), faster-whisper (GPU), Piper, VAD and barge-in. Voice commands use the same pipeline as typed ones. A voice "approve" is enough only where the policy allows; it is never enough for high-risk actions. English, Hindi and Hinglish are supported. Gujarati is deferred by her decision. German is planned.

### Interface
Conversation-first layout:
- a sidebar with Workspace (Conversations, Projects, Missions, Deliverables), Intelligence (Agents, World Model, Skill Forge, Memory) and System (Integrations, Security, Monitor, Settings)
- a composer fixed at the bottom with attach, folder and voice
- live mission cards in the thread

The 3D core shows real state (agents, missions, health), has a 2D fallback, and never sits behind text.

### Trust
- local API token
- broker and audit log
- Credential Manager
- opt-in SQLCipher
- encrypted backups
- profile isolation
- untrusted-content labelling
- per-integration scopes
- parent watchdog, so no orphaned backend survives the app

See `SECURITY_AND_PRIVACY_AUDIT.md`.

## Data model additions (planned migrations, all additive)

Migration numbering continues at 0008. Old data stays readable, and each migration runs only after an automatic backup.

| Table | Purpose |
|---|---|
| `attachments` | Hash, name, type, size, path, processing status, extracted-text reference |
| `message_attachments` | Message to attachment links |
| `conversations` (new columns) | `pinned`, `archived`, `project_id`, `parent_message_id` (branching) |
| `mission_events` (existing) | Plus `instruction` events for live steering |
| `contracts` | Per-mission contract items with evidence and status |
| `integrations` | Manifest, enabled scopes, health, last error |
| `apps`, `projects` | Desktop app registry and project aliases |
| `opportunities` | Opportunity records with provenance and verification time |
