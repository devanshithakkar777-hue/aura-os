# AURA Immersive UX Design System

Status: Phase 1 complete, Phase 2 (AURA Home, "The Core") implemented. Companion documents:
[3D_ENVIRONMENT_ARCHITECTURE.md](3D_ENVIRONMENT_ARCHITECTURE.md), [AUDIO_DESIGN_SYSTEM.md](AUDIO_DESIGN_SYSTEM.md),
[UX_IMPLEMENTATION_ROADMAP.md](UX_IMPLEMENTATION_ROADMAP.md).

## 1. Principles

1. **3D communicates information.** Every moving part of a scene maps to a piece of real AURA state (a mission, an
   approval, the microphone level, a routed agent). If nothing real is happening, the scene is calm.
2. **Real data only.** Scenes read from one data adapter (`experience/coreState.ts`, `experience/signals.ts`), never from
   random or invented values. Empty states say so in words.
3. **Speed first.** Navigation is instant by default. Camera moves are under a second, can be turned off, and never block
   input. No screen waits for an animation to finish.
4. **One universe, many places.** All environments share the palette, typography, glass, motion curves and sound
   identity, but each has its own geometry, light, motion and soundscape.
5. **Calm, not noisy.** No constant flashing, no neon overload, no sound for tiny animations. Attention cues (approval,
   error) are steady and recognisable rather than loud.
6. **Every 3D interaction has a 2D path.** Anything you can click in a scene is also reachable from a panel, the
   navigation rail or the keyboard.

## 2. Visual language

### Palette (unchanged, from her reference image; tokens in `apps/desktop/src/index.css`)

| Token | Hex | Use |
|---|---|---|
| `--color-aura-bg` | `#050616` | Deep midnight background |
| `--color-aura-navy` / `--color-aura-indigo` | `#0b0c2c` / `#17134a` | Glass panel bodies |
| `--color-aura-violet` / `--color-aura-glow` | `#8b5cf6` / `#a78bfa` | Rims, glow, selection |
| `--color-aura-cyan` / `--color-aura-blue` | `#38cfff` / `#4f7dff` | Orb, progress, focus |
| `--color-aura-pink` | `#e25cff` | Secondary accent; approvals |
| `--color-aura-ok` | `#34d399` | Healthy, completed |
| `--color-aura-ink` / `--color-aura-soft` | `#eef0ff` / `#c6bfff` | Text |

### State colours (`STATE_LOOK` in `experience/coreState.ts`)

| State | Colour | Why |
|---|---|---|
| Idle | cyan `#4cc9ff` | AURA's resting identity |
| Listening | aqua `#3dffd0` | Clearly "the mic is live" |
| Thinking | violet `#a77bff` | Inward, processing |
| Planning | periwinkle `#7c9cff` | Structure forming |
| Executing | amber `#ffc857` | Work in motion (matches mission progress arcs) |
| Awaiting approval | pink `#e25cff` | Needs you; the palette's accent |
| Speaking | blue `#6aa8ff` | Outward voice |
| Completed | green `#34d399` | Healthy, done |
| Error / attention | orange `#ff7a45` | Distinct from every other state |

Colour is never the only signal: each state also has its own motion, a text label in the command bar, a screen-reader
announcement and (when sound is on) a cue.

### Surfaces, light and type

- Glass: `.glass` (panels) and `.holo` (floating dialogs). Blur 16px, violet rim, inner glow. Use glass for content,
  never stacked more than two deep.
- Glow: bloom only on emissive scene parts (core, rims, orbits); UI text never glows except the greeting.
- Type: Segoe UI Variable (Windows native), light weight for the greeting, uppercase tracked labels for panel titles,
  13 to 15px body. Minimum text contrast 4.5:1 on glass.
- Depth order: scene (z 0) < scanlines (5) < panels (10) < command bar (20) < navigation (30) < dialogs (40 to 50).

## 3. Motion system

| Kind | Duration | Easing | Reduced motion |
|---|---|---|---|
| State colour and shape | 0.8 s | `power2.out` / `sine.inOut` | 0.2 s |
| Outcome pulse (executing, completed) | 1.4 to 1.6 s | `expo.out` | 0.4 s |
| Leave the Core (camera into the orb) | 0.55 s | `power2.in` | none |
| Return to the Core (camera out of the orb) | 0.85 s | `power3.out` | none |
| First open (arrival) | 1.6 s, once per session | `power3.out` | none |
| Panels (framer-motion springs) | ~0.3 s | spring 200/24 | instant |
| Breathing (idle / approval) | 7 s / 4.5 s period | sine | amplitude cut to a third |

Rules: no motion faster than 3 flashes per second; error flicker is subtle and off in reduced motion; nothing animates
while the window is hidden; only the active environment runs a render loop.

Reduced motion is on when Settings > Experience > Motion is "Reduced", or "Follow Windows" and Windows Settings >
Accessibility > Visual effects > Animation effects is off. It slows scene motion to about a third, removes camera
moves and flicker, and stops decorative CSS animation (`.reduce-motion`).

## 4. The Core's state language

| State | Comes from (real source) | Visual behaviour | Sound (when enabled) |
|---|---|---|---|
| Idle | nothing pending | Slow breathing, gentle surface flow, cyan | none |
| Listening | voice pipeline recording (`coreState`) | Aqua, expanding sound rings driven by the live mic level | `voice.rec_start` / `voice.wake` |
| Thinking | chat or voice request in flight | Violet, fast spin, gyroscope rings spinning, particles brighten | `intel.thinking` |
| Planning | a mission with status `planning` | Inner lattice expands, gyroscope rings swing and settle, data streams | `intel.planning` |
| Executing | a mission `running`, or an approved action executing | Amber, energy bands, data streams rise from the pedestal into the core, mission orbit advances | `mission.started`, `mission.checkpoint` |
| Awaiting approval | pending approvals or a mission `awaiting_approval` | Nearly still, slow deep breathing, steady pink halo ring | `mission.approval_required` / `notify.approval` |
| Speaking | AURA's TTS playing | Blue, surface swells with the real speech level | `voice.speak_start` |
| Completed | a mission just became `completed` (2.8 s) | One green shockwave ring and pulse, then back to idle | `mission.completed` |
| Error | request failed, emergency stop, mission failed (2.8 s) | Orange, still, steady halo, subtle flicker (none in reduced motion) | `notify.error` / `mission.failed` |

Priority (highest first): error, listening, speaking, thinking, awaiting approval, planning, executing, completed, idle.
What you are doing now beats background work; anything that needs you beats work AURA can finish alone.

## 5. Interaction standards

- **Click** selects or opens; **double click** is never required. Scene objects show a pointer cursor and a label on
  hover (mission orbits show title, status and real progress).
- **Hover** never reveals information that is not also available elsewhere.
- **Selection** uses the violet rim (`nav-item--on`, `aria-pressed`), never colour alone.
- **Keyboard**: `Ctrl+K` command bar, `Ctrl+1..9` screens, `Ctrl+,` settings, `Ctrl+.` mute sound, `Space` push to talk,
  `Esc` stop speaking, `?` shortcut sheet. All buttons are real `<button>`s with labels.
- **Screen readers**: a polite live region announces state changes ("AURA is waiting for your approval."); the canvas
  is `aria-hidden` because everything in it is mirrored in panels.
- **2D fallback**: if WebGL is missing or the driver resets more than three times, a 2D core shows the same state colour
  and the whole app keeps working.

## 6. Screen catalogue

Every existing screen, its current implementation, its intended environment and what it needs. "Backend data" lists
what exists today; items marked *new* need backend work first. Performance budgets are for the RTX 4060 at 1440p with
local inference running (yield mode on).

| Screen | Current implementation | Intended environment | Interaction design | Audio identity | Backend data | Performance |
|---|---|---|---|---|---|---|
| **Command Centre (AURA Home)** | **Built in this slice.** 3D Core on a pedestal with 9 real states, mission orbits, data streams, agent halo, 8 mission cards; insights, missions, Your World, agents, system panels; chat | **The Core** | Click core to talk; click a mission orbit to open it; cards start missions; drag to orbit, scroll to zoom | Core drone in D, shimmer bells (Rich); activation chime | `/overview`, `/missions`, `/approvals`, `/agents`, `/system/metrics`, chat route, voice level | 60 fps Balanced; 30 fps cap while the model generates |
| Missions | 2D list + detail: steps, outcome contract, events, receipt, approve/reject | **Operations Universe**: missions as nodes, steps as connected paths, agents on steps, gates as rings, receipts as crystals | Select a mission to fly to it; step nodes open evidence; 2D detail stays as a side panel | Confirmation, progress, completion cues; low pulse bed | `/missions`, `/missions/{id}`, `/events`, files, evidence | Instanced nodes, ≤ 200 visible; suspend when idle |
| Agents (Agent Studio) | 2D list of 15 specialists + custom agents, scopes, activity; builder | **Intelligence Lab**: neural network of agents with distinct forms; live links for routed collaboration | Select agent: responsibilities, tools, permissions, current task, record | Processing and connection ticks | `/agents`, `/studio/*`, activity; *new*: per-agent performance stats | ≤ 30 agents, instanced links |
| Tasks | 2D task list with priority and due dates | **Task Deck** (light 3D: a timeline rail) | Drag to reschedule; keyboard first | Soft confirm only | `/tasks` | 2D-first; minimal 3D |
| Workspaces | 2D cards of contexts with folder and colour | **Digital Environment**: each workspace a room with floating documents and recent activity | Enter a workspace (camera moves in); open real files | Workspace enter whoosh | `/workspaces`, `/system/folders`; *new*: file listing per workspace | Lazy-load per workspace; ≤ 100 file nodes |
| Skill Forge | 2D skills list, run, revise, record by demo | **Creation Chamber**: workflows as connected step structures, versions as layers | Inspect steps, run a test, see validation | Forge clicks, test pass/fail cues | `/skills`, `/skill-recordings`; *new*: skill versions, test results | Small graphs |
| World Model | 2D SVG rings of entities and relations | **Knowledge Universe**: navigable 3D graph, clusters by type, time axis | Zoom, pan, rotate, filter, search; inspect node; verified vs inferred styling | Spatial tones, discovery chime | `/world` (entities have `confirmed`); *new*: temporal links | ≤ 2k nodes with LOD, instanced |
| Simulation Lab | 2D dry-run of a mission plan: steps, risks, approvals | **Simulation Chamber**: plan as a 3D timeline, risk volumes, scenario comparison | Change parameters, compare runs, start for real | Computational ambience, completion cue | `/simulate`; *new*: stored experiment history | Only real simulation output is drawn |
| Dream Engine | 2D suggestions and weekly evolution trends | **Dream Observatory**: suggestions as constellations, trends as arcs | Accept or dismiss; trends inspectable | Night-sky bed, gentle notification | `/dream/*`, `/evolution` | Light |
| Memory | 2D list: inspect, edit, expire, delete; conversation search | **Memory Archive**: memory clusters by project and time, provenance threads | Inspect, correct, delete with explicit buttons (never by gesture alone) | Archive tones | `/memories`, `/search` | ≤ 2k items, LOD |
| Integrations | 2D GitHub, email, calendar connectors, compose forms, background watch | **Connection Hub**: services as nodes, scopes as rings, data flow as particles only when real traffic happened | Connect, inspect scopes, disconnect | Connection established / lost cues | `/connectors`, `/tools`, `/watch` | Small |
| Security | 2D policies, approval history, audit log, emergency stop | **Control Vault**: permission layers, approval queue, audit stream; clarity first | Approve, reject, review audit; emergency stop always 2D | Approval and error cues only | `/approvals`, `/approvals/policies`, `/activity` | 2D-first with a light 3D header |
| System Monitor | 2D gauges: CPU, RAM, disk, GPU, VRAM, components | **Engine Room**: real telemetry as machines; model activity | Hover for exact numbers; no fabricated metrics | Low machine hum (Rich only) | `/system/metrics`, `/health/components`; *new*: Ollama inference status | Updates at the 3 s polling rate |
| Profile | 2D personal profile, hardware recommendation | **Identity** (light) | Edit fields | None | `/profile` | 2D |

Voice Intelligence (Resonance Chamber) and Research Intelligence (Discovery Universe) are new screens; see the roadmap
for their data dependencies (voice language state, research records from the Research Intelligence work in PR #1).
