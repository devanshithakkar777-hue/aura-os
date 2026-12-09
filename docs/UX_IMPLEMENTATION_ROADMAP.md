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
| 4. World Model + Workspaces | Knowledge Universe, Digital Environment | Not started |
| 5. Research, Skill Forge, Simulation Lab | Discovery Universe, Creation Chamber, Simulation Chamber | Not started |
| 6. Remaining screens | Voice (Resonance Chamber), Memory, Integrations, Security, System Monitor, Settings, Dream Engine, Tasks, Profile | Not started |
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

## Windows verification (laptop thread)

Run on the Legion 5 after pulling this branch. Report each step as pass or fail with a note; do not skip.

Setup: `cd C:\Users\devan\Developer\Projects\aura-os`, `git fetch`, `git checkout <this branch>`, then in
`apps\desktop` run `npm install` and `npm test` (expect 41 passed). Start with `scripts\start_aura.ps1` (dev mode).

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

Not verifiable from Linux: real GPU frame rates, WebView2 audio behaviour, the Windows mixer, Narrator, context loss on
a real driver reset (optional check: change display resolution while AURA runs; it should recover or show the 2D core).

## Phase 3 to 6: backend data each environment needs

| Environment | Exists today | Needs from the platform track |
|---|---|---|
| Operations Universe (built) | missions, steps, events, receipts, evidence | step dependency edges in `StepOut` to draw the path as a graph |
| Intelligence Lab (built) | agents, routes, custom agents, mission steps (stats derived) | per-agent stats endpoint covering all history, not only loaded missions |
| Knowledge Universe | entities with `confirmed`, relations | relation provenance (stated vs inferred) and timestamps |
| Digital Environment | workspaces with folder | file listing per workspace (read-only) |
| Discovery Universe | research pipeline in PR #1 | research records API (papers, DOI, verification status, citations) |
| Creation Chamber | skills | skill versions and test results |
| Simulation Chamber | `/simulate` | stored experiment history |
| Resonance Chamber | voice level, stages | detected language per utterance, VAD activity events |
| Engine Room | CPU, RAM, GPU, VRAM, components | Ollama inference status (model loaded, tokens/s) |

## Acceptance for each later phase

Distinct environment (geometry, light, motion, sound) · all elements from real data with empty states · 2D path for
every 3D action · reduced motion and Performance verified · 60 fps Balanced idle and ≥ 30 fps during inference on the
laptop · unit tests for its signals · e2e still green · Windows steps added to this document.
