# AURA Immersive UX Implementation Roadmap

One exceptional environment at a time, starting with AURA Home. This track runs alongside the capability work in
[MASTER_ROADMAP.md](MASTER_ROADMAP.md) (PR #1) and must not slow it: it is frontend-only, adds no backend
endpoints in Phase 2, and each later phase lists the backend data it waits for.

## Status

| Phase | Scope | Status |
|---|---|---|
| 1. Design system | Audit, visual identity, tokens, scene and sound architecture, interaction standards | **Done** (these four docs) |
| 2. AURA Core | Core environment, real states, audio manager, sounds, audio settings, motion and performance modes | **Built and tested in Linux; Windows verification pending** |
| 3. Mission Control + Agent Studio | Operations Universe, Intelligence Lab | **Built and tested in Linux; Windows verification pending** |
| 4. World Model + Workspaces | Knowledge Universe, Digital Environment | **Built and tested in Linux; Windows verification pending** |
| 5. Research, Skill Forge, Simulation Lab | Discovery Universe, Creation Chamber, Simulation Chamber | **Skill Forge and Simulation Lab built and tested in Linux; Windows pending.** Research has no screen of its own yet (it is a Command Centre dashboard and a mission kind in PR #1), so the Discovery Universe waits for a research records screen and API |
| 6. Remaining screens | Voice (Resonance Chamber), Memory, Integrations, Security, System Monitor, Settings, Dream Engine, Tasks, Profile | **Built and tested in Linux (Voice has no screen yet); docs and Windows steps to finish** |
| 7. Transitions and polish | Per-environment entries, motion and audio refinement, performance, accessibility audit | Not started |

## Audit findings (before this work)

1. One shared scene (orb, pedestal, cards, agent halo) rendered at full rate with bloom behind every screen, even where
   a panel hides it. Wasted GPU time that competes with Ollama on the RTX 4060.
2. The core had 6 states; planning, awaiting approval and completed were not shown, although the backend reports them.
3. No sound system, no audio settings.
4. One "Reduced effects" checkbox mixed motion and GPU cost; Windows "Animation effects" was read only at first run.
5. No WebGL context-loss recovery (only the once-only probe fix and an error boundary).
6. Chat showed nothing between sending and the reply.
7. Few keyboard shortcuts (Space, Esc) and no screen-reader announcements of AURA's state.

## Phase 2 (this slice): what was built

- **Core environment** (`experience/scenes/core/`): 9 states derived from real data, each with distinct colour, motion
  and halo; live mission orbits (one per active mission, arc = real progress, colour = real status, click to open);
  GPU data streams while planning or executing; gyroscope rings for thinking and planning; approval halo; completion
  shockwave.
- **Scene infrastructure**: Scene Manager with frame policy (suspended off the Core and when hidden, 30 fps while the
  local model generates, 15 fps unfocused), Environment Registry for all 14 screens, camera transitions, lazy
  environment loading, quality tiers with auto-adapt, FPS probe, WebGL context-loss recovery.
- **Conversation**: your message shows immediately, with a live status bubble (Thinking, Planning, Listening) from the
  real pipeline; state label in the command bar for all 9 states.
- **Audio**: central manager on a semantic event bus, 34 original synthesised sounds in 7 categories, ambient engine,
  three profiles plus custom profiles, Off/Subtle/Rich ambient, five volumes, category toggles, previews, background
  rules, TTS volume, no autoplay.
- **Accessibility**: Motion setting (Follow Windows, Reduced, Full) live-tracking Windows, `.reduce-motion`,
  framer-motion reduced mode, shortcuts and `?` sheet, live state announcements.
- **Tests**: 28 unit tests (`npm test`); `scripts/capture_experience.py` 12 real-flow checks; `scripts/e2e_ui.py` 21/21.

### Known limits of Phase 2

- Other screens keep their 2D layouts over a quiet, suspended Core backdrop. Their environments come in Phases 3 to 6 (Missions and Agents are done, see Phase 3).
- `intel.task_complete`, `notify.alert` and `notify.background_done` exist (previewable) but have no real trigger yet;
  they are wired when tasks and background jobs report completion events.
- The completion and failure flashes come from mission status changes seen by polling (every 1.5 s while a mission runs,
  else 5 s), so a cue can lag the event by up to that interval.
- Linux headless Chromium uses a software renderer, so frame rates measured here say nothing about the RTX 4060.

## Phase 3: what was built

- **Operations Universe** (Missions, `experience/scenes/operations/`): every mission (latest 24) is a body on one golden-angle
  spiral around a small echo of the Core. Active missions sit nearest the centre; finished ones further out, newest first.
  Colour = real status, size = step count, ring arc = real progress, pulse = running, slow breathing = waiting for you.
  The selected mission unfolds its real execution path: steps in order, lit up to the last finished step, a spark
  travelling along it while it runs, approval steps as gate rings, verification as a diamond, a satellite in the colour
  of the agent doing each step, a crystal for each artifact, and a receipt crystal once the receipt exists. Click a
  mission to select it (the view glides to it), click a step to highlight it in the detail panel.
- **Intelligence Lab** (Agents, `experience/scenes/intelligence/`): the orchestrator at the centre, specialists in lobes
  by category, each category with its own shape. Size = real activity count, links = real handoffs between agents in
  missions (consecutive steps by different agents), bright beams = agents routed on the latest chat turn, pulsing ring =
  agent on a running mission step. Click an agent for its detail.
- **Agent detail** gains real numbers from mission records: current step, steps done, failed, retries, success rate
  (shown only when there are finished steps), plus each tool's permission level from the policy table.
- **Environment switching**: the Scene Manager now swaps environments with a short dive out and pull back (0.55 s +
  0.85 s; instant when transitions are off or motion is reduced), keeps one canvas, and lazy-loads each environment.
  Behind 2D screens the Core still rests frozen.
- **Layout over 3D**: list on the left, detail on the right, the scene in the open middle, framed to that space (the camera
  renders the open area as its viewport). "Hide" collapses the detail. Every screen with an environment has a **3D | List**
  switch in its header; List is the previous 2D screen and suspends the scene. Without WebGL the list is used.
- **Sound**: each environment has its own ambient bed (Operations: low A drone with a darker filter; Intelligence: E drone,
  brighter) and navigation pitch; a new `intel.agent_handoff` cue when a running mission passes from one agent to another.
- **Tests**: 41 unit tests (13 new: layouts, stats, collaboration edges, view choice, handoff signal);
  `scripts/capture_experience.py` 18 real-flow checks (6 new); `scripts/e2e_ui.py` 21/21.

### Known limits of Phase 3

- Steps are drawn as a sequence because the backend has no dependency edges yet; the path becomes a graph when `StepOut`
  carries them.
- Agent statistics come from the missions the app has loaded (the same list Missions shows), not a dedicated endpoint.
  "Recorded actions" is the backend's `activity_count`, which counts chat and tool activity, not mission steps.
- Name labels in 3D appear on Balanced and Immersive only (Performance hides them; the panels carry the same text).

## Phase 4: what was built

- **Knowledge Universe** (World Model, `experience/scenes/knowledge/`): you at the centre, each entity type its own
  constellation (people, projects, goals, organisations, places, skills, topics) with type colours. Confirmed items are
  solid stars sized by real mentions; items AURA only extracted from chats are faint, softly wavering wireframes until
  you confirm them. Your relations are the links (dashed while unconfirmed). Selecting an item lights it and its direct
  links (with the relation names) and dims the rest. The page and the scene share the selection and the loaded graph.
- **Digital Environment** (Workspaces, `experience/scenes/digital/`): one hexagonal platform per workspace in its own
  colour around the "Everything" hub. Three pillars per platform are its real counts of missions, tasks and chats (log
  scale, flat at zero); a wireframe folder block marks a linked folder; the active workspace is raised, gently floating,
  with a light beam and a link to the hub. Click a platform to open it in the panel; switching stays an explicit button.
- **Layouts**: World Model has the entity list on the left and review, detail and Add on the right; Workspaces has the
  workspace list on the left and the selected workspace plus the create/edit form on the right. Both have 3D | List.
- **Sound**: Knowledge ambient on B1 with a dark filter and wide B-major bells (space, distance); Digital ambient on G2,
  brighter (rooms, surfaces). Switching the active workspace plays the workspace cue; confirming an item plays the
  confirm sound.
- **Tests**: 48 unit tests (7 new); `scripts/capture_experience.py` 22 checks (4 new: adds real entities and a relation,
  creates and switches workspaces); `scripts/e2e_ui.py` 21/21.

### Known limits of Phase 4

- Relations have no provenance or timestamps yet, so the map cannot show when or why a link appeared.
- Workspace platforms show counts only; a read-only file listing per workspace folder needs a backend endpoint.

## Phase 5: what was built

- **Creation Chamber** (Skill Forge, `experience/scenes/forge/`): a glowing forge in the middle and one crystal per saved
  skill on a ring of pedestals. Crystal height grows with the plan's steps, one ring per version, colour is the real
  success rate (green ≥ 80 %, amber ≥ 50 %, red below, clear and faint when never run). A crystal spins and pulses while a
  mission started from that skill is running. Completed missions that are not yet skills float as ore above the forge.
- **Simulation Chamber** (Simulation Lab, `experience/scenes/simulation/`): a holographic floor where the dry-run plan
  appears as a translucent ghost path in a snake (long plans stay in view). Each step is coloured by what would really
  happen: cyan model call, green automatic, amber ring for your approval, red barrier for blocked or needs a connection.
  A risk halo sits under risky steps; a probe walks the path and stops where the run would stop. A scan ring sweeps while
  AURA plans. Clicking a step highlights it in the plan list and back.
- **Layouts**: Skill Forge has the skills on the left (colour = success) and the selected skill, recorder and "save a
  completed mission" on the right; Simulation Lab has the form and the "if you run it", risks and "done means" cards on
  the left, the plan on the right. Both have 3D | List.
- **Sound**: Creation ambient on C2, warm (the forge); Simulation ambient on F2, bright and glassy.
- **Tests**: 53 unit tests (5 new); `scripts/capture_experience.py` 26 checks (4 new: saves a real skill from the finished
  mission, runs a real dry run and picks a step); `scripts/e2e_ui.py` 21/21.

## Phase 6: what was built (paused before final polish)

Every remaining screen now has its own environment, drawn only from data the screen already loads: **Task Deck**
(Tasks: three lanes, colour = priority, red edge = overdue), **Memory Archive** (Memory: a helix of memory shards, newest
nearest, expired grey), **Control Vault** (Security: each tool a lock on the ring of its real permission level, pending
approvals orbit as keys, the shield turns orange on Emergency Stop), **Engine Room** (System Monitor: columns filled to
measured CPU, RAM, GPU, VRAM and disk, empty and "n/a" when not measured, a light per component), **Connection Hub**
(Integrations: a port per account, lit and linked when connected), **Identity** (Profile: rings of your real goals,
projects, skills, languages and preferences) and **Dream Observatory** (Dream Engine: past weeks as columns, suggestions
as drifting orbs). These screens keep their full 2D content in one panel on the right (`Workspace screen=…`), with
3D | List and Hide. Tests: 61 unit; capture 33/33. Still to do: Windows steps for these seven, a polish pass (Phase 7).
UX12 now needs a screen in List view to see the GPU drop.

## Windows verification (laptop thread)

Run on the Legion 5 after pulling this branch. Report each step as pass or fail with a note; do not skip.

Setup: `cd C:\Users\devan\Developer\Projects\aura-os`, `git fetch`, `git checkout <this branch>`, then in
`apps\desktop` run `npm install` and `npm test` (expect 61 passed). Start with `scripts\start_aura.ps1` (dev mode).

| # | Step | Expected |
|---|---|---|
| UX1 | Open AURA fresh (first launch of the session) | Camera arrives over about 1.5 s; core idle (cyan, slow breathing); label "READY"; no sound at all |
| UX2 | Top bar chip says "Sound off". Click it | Chip changes to "Sound on" and the activation chime plays once (D, A, E bells) |
| UX3 | Settings > Sound and audio: press ▶ next to each category | Each previews a distinct sound; the status line says "playing through the Windows default output" |
| UX4 | Windows volume mixer: lower AURA's volume, then mute it | AURA's sounds follow the mixer |
| UX5 | Type a question and send | Your message appears at once with a "Thinking…" bubble; core turns violet and spins faster; reply arrives; core returns to idle |
| UX6 | Start a Research mission with checkpoint approval on; go back to the Command Centre | Core goes planning (blue, lattice expands) then executing (amber, data streams); an amber orbit shows the real progress |
| UX7 | Wait for the checkpoint | Core turns pink, nearly still, with a steady halo; label "AWAITING APPROVAL"; approval cue plays |
| UX8 | Approve in Missions, return to the Core | Executing again, then a single green shockwave with the completion chord; back to idle after about 3 s |
| UX9 | Hover and click the mission orbit while a mission runs | Label shows title, status and %; click opens that mission |
| UX10 | Hold Space and speak (if voice is installed) | Record-start cue, aqua core with rings following your voice, stop cue, then thinking, then speaking (blue, surface follows speech) |
| UX11 | Settings > Experience: "Show the measured frame rate" on. Watch the badge on the Core while idle, then while the local model answers | Idle near the monitor refresh (60 to 165); "yielding to model" and about 30 fps while it generates |
| UX12 | Open Tasks (a screen without its own 3D environment yet) and watch Task Manager > GPU for AURA (WebView2) | GPU use drops to near zero compared with the Core; badge says "3D paused" |
| UX13 | Minimise AURA during a running mission with sound on | At completion the chime still plays (background alerts on); no ambient while minimised |
| UX14 | Ambient Rich on the Core, then switch to Minimal profile | Rich: soft drone with occasional bells; Minimal: ambient off, only essential cues |
| UX15 | Windows Settings > Accessibility > Visual effects > Animation effects off | Without restarting, motion slows, no camera moves, Settings shows "Now: reduced motion" |
| UX16 | Experience quality: Performance, Balanced, Immersive | Visible difference (bloom, particles); no errors; setting survives restart |
| UX17 | Restart AURA | Sound settings, profile and volumes kept; no sound until the first click |
| UX18 | Press `?`, `Ctrl+K`, `Ctrl+2`, `Ctrl+1`, `Ctrl+,`, `Ctrl+.` | Shortcut sheet; focus command bar; Missions; Core; Settings; mute toggles |
| UX19 | Narrator on, trigger a chat | Narrator reads "AURA is thinking." then "AURA is ready." |
| UX20 | Emergency Stop | Core turns orange (no flashing), label "ATTENTION"; error cue; Resume returns to idle |

Phase 3 steps (Missions and Agents):

| # | Step | Expected |
|---|---|---|
| UX21 | From the Core, click Missions in the nav | The camera dives into the Core, then pulls back into the Operations Universe in under 1.5 s; list on the left, detail on the right, scene in the middle |
| UX22 | Look at the scene with at least one finished and one running mission | Running mission nearest the centre, amber, ring arc matches its % in the panel; finished ones green, further out |
| UX23 | Click another mission body in the scene | It is selected in the list and the detail; the view glides to it; select sound plays (if sound is on) |
| UX24 | Click a step on the selected mission's path | The same step is highlighted (cyan outline) in the detail's step list |
| UX25 | Start a mission with checkpoint approval and stay on Missions | Path lights up step by step with a moving spark; the gate ring breathes pink at the checkpoint; "Approve checkpoint" works from the detail |
| UX26 | When the mission completes | Every step lit, a receipt crystal appears above the last step, the mission body turns green |
| UX27 | Press "Hide ›", then "‹ Mission details" | The detail collapses and the scene re-centres in the wider space; it comes back on click |
| UX28 | Switch the header to List, then back to 3D | List shows the previous 2D Missions screen and the badge shows "3D paused"; 3D returns with the arrival move; the choice survives a restart |
| UX29 | Open Agents | Intelligence Lab: orchestrator in the middle, agents grouped by category in distinct shapes; after a mission, dashed links between the agents that handed work to each other |
| UX30 | Click an agent in the scene, then one in the left list | Both select the agent; detail shows capabilities, tools with permission levels, current step, steps done, failed, retries |
| UX31 | Send a chat that gets routed to a specialist, then open Agents | A bright beam runs from the orchestrator to the routed agent(s) |
| UX32 | FPS badge on, on Missions and Agents, idle and while the local model answers | Near refresh rate idle on Balanced; about 30 fps while generating; no stutter when switching screens |

Phase 4 steps (World Model and Workspaces):

| # | Step | Expected |
|---|---|---|
| UX33 | Open World Model | Knowledge Universe: "You" in the centre, your items in coloured constellations by type; list on the left |
| UX34 | Add a person and a project, then link them | Both appear as solid stars in their constellations; a line joins them |
| UX35 | Click an item in the scene, then in the list | Same selection in both; its links light up with their names, everything else dims |
| UX36 | Press "Update from profile & chats" with some chat history | New extracted items appear as faint wireframes; Confirm turns one solid (confirm sound if sound is on) |
| UX37 | Open Workspaces with two or more workspaces | One platform per workspace in its colour; pillar heights match the counts in the panel; folder block where a folder is linked |
| UX38 | Click a platform, then "Switch here" | Panel shows that workspace; after switching, its platform rises with a beam and a link to the hub; workspace cue plays |
| UX39 | 3D | List on both screens, then restart | List is the previous 2D screen; choice survives restart |
| UX40 | FPS badge on both screens, idle and during local inference | Same targets as UX32 |

Phase 5 steps (Skill Forge and Simulation Lab):

| # | Step | Expected |
|---|---|---|
| UX41 | Open Skill Forge after a mission has completed | Creation Chamber: forge in the middle, ore floating above it for each completed mission not yet saved |
| UX42 | Save the completed mission as a skill | A clear crystal appears on a pedestal; the list shows "new"; the ore count drops by one |
| UX43 | Run the skill and come back while it runs | Its crystal spins faster and pulses; when the mission completes the crystal turns green (1 run, 100 %) |
| UX44 | Open Simulation Lab and simulate a research mission with checkpoint on | Scan ring sweeps while planning; then the ghost path: cyan steps, an amber ring at the checkpoint |
| UX45 | Simulate something that needs an unconnected account (e.g. "email my advisor") | A red barrier at that step; the probe stops there; the path after it is dim |
| UX46 | Click a step in the scene, then in the plan list | Same step highlighted in both |
| UX47 | 3D | List on both screens; FPS badge idle and during local inference | Same as UX39 and UX32 |

Not verifiable from Linux: real GPU frame rates, WebView2 audio behaviour, the Windows mixer, Narrator, context loss on
a real driver reset (optional check: change display resolution while AURA runs; it should recover or show the 2D core).

## Phase 3 to 6: backend data each environment needs

| Environment | Exists today | Needs from the platform track |
|---|---|---|
| Operations Universe (built) | missions, steps, events, receipts, evidence | step dependency edges in `StepOut` to draw the path as a graph |
| Intelligence Lab (built) | agents, routes, custom agents, mission steps (stats derived) | per-agent stats endpoint covering all history, not only loaded missions |
| Knowledge Universe (built) | entities with `confirmed`, mentions, relations | relation provenance (stated vs inferred) and timestamps |
| Digital Environment (built) | workspaces with folder and counts | file listing per workspace (read-only) |
| Discovery Universe | research pipeline in PR #1 | research records API (papers, DOI, verification status, citations) |
| Creation Chamber (built) | skills with version, runs, successes | per-version test results |
| Simulation Chamber (built) | `/simulate` | stored experiment history (to compare dry runs) |
| Resonance Chamber | voice level, stages | detected language per utterance, VAD activity events |
| Engine Room | CPU, RAM, GPU, VRAM, components | Ollama inference status (model loaded, tokens/s) |

## Acceptance for each later phase

Distinct environment (geometry, light, motion, sound) · all elements from real data with empty states · 2D path for
every 3D action · reduced motion and Performance verified · 60 fps Balanced idle and ≥ 30 fps during inference on the
laptop · unit tests for its signals · e2e still green · Windows steps added to this document.
