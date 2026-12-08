# AURA 3D Environment Architecture

How the immersive layer is built. Code lives in `apps/desktop/src/experience/`.

## 1. Module map

```
experience/
  ExperienceProvider.tsx   settings, visual state, data adapter, audio wiring, MotionConfig
  coreState.ts             VisualState (9 states), STATE_LOOK, deriveVisualState()   [pure]
  signals.ts               Snapshot, diffSignals(), transientFor()                    [pure]
  events.ts                semantic event bus (auraEvents) + event ids
  settings.ts              ExperienceSettings, AudioSettings, profiles, parse/migrate [pure]
  quality.ts               quality tiers, frame caps, perfStore
  AccessibilityLayer.tsx   live announcer, shortcuts, shortcut sheet, FPS badge
  scenes/
    SceneHost.tsx          Scene Manager: the one Canvas, frame policy, lazy env, context recovery
    registry.ts            Environment Registry: one entry per screen
    infra.tsx              FrameCap, FpsProbe, ContextGuard, CameraRig (transitions)
    SceneBoundary.tsx      WebGL probe (once), error boundary, 2D FallbackCore
    core/                  The Core environment (AURA Home)
      CoreEnvironment.tsx  composition
      AuraCore.tsx, shaders.ts, StateEffects.tsx (rings, particles, energy, Gyro, StateHalo)
      MissionOrbits.tsx, DataStreams.tsx, Pedestal.tsx, HoloCards.tsx, AgentConstellation.tsx
  audio/                   see AUDIO_DESIGN_SYSTEM.md
  __tests__/               unit tests (vitest)
```

The requested infrastructure maps as follows: **Scene Manager** = `SceneHost`; **Environment Registry** =
`scenes/registry.ts`; **Camera Controller** and **Transition Manager** = `CameraRig` (+ the leave window in `SceneHost`);
**Lighting System** = per-environment lights driven by `STATE_LOOK` (core point light tweens to the state colour);
**Animation Controller** = GSAP tweens for state changes plus `useFrame` for continuous motion, all scaled by reduced
motion; **3D Interaction Layer** = R3F pointer events on scene objects with cursor and label conventions;
**Audio Manager / Sound Event Registry** = `audio/`; **Performance Monitor** = drei `PerformanceMonitor` + `FpsProbe` +
quality tiers; **Accessibility Manager** = `AccessibilityLayer` + `MotionConfig` + `.reduce-motion`.

## 2. Data flow (real data only)

```
backend (/missions, /approvals, chat, voice) -> lib/store.tsx (polling, chat, voice pipeline)
    -> ExperienceProvider: deriveVisualState() -> visual state -> scenes, command bar, announcer
                           Snapshot -> diffSignals() -> auraEvents -> AudioManager
voice/useVoice.ts -> auraEvents (voice.wake, rec_start, rec_stop, stt_done, speak_start)
```

Scenes never fetch on their own and never invent values. `deriveVisualState` and `diffSignals` are pure and unit-tested.
No event fires until the first real data has loaded, so missions that finished before start-up don't replay.

## 3. Frame policy

Only the active environment renders continuously.

| Situation | frameloop | Rate |
|---|---|---|
| On the Core, focused | `always` | display refresh |
| On the Core, local model generating (yield on) | `demand` + FrameCap | 30 fps |
| On the Core, window visible but not focused | `demand` + FrameCap | 15 fps |
| Leaving the Core (transition) | `always` | 0.7 s, then suspended |
| Another screen | `demand`, no invalidation | 0 (last frame kept as backdrop) |
| Window hidden or minimised | `demand`, no invalidation | 0 |

Before this slice the full scene (bloom, 5 000 stars, 1 600 particles, HTML cards) rendered at full rate behind every
screen. The Missions screen covers the canvas almost entirely, so that GPU time was wasted, and it competed with Ollama.

## 4. Quality tiers

| | Performance | Balanced (default) | Immersive |
|---|---|---|---|
| Pixel ratio | 1 | 1 to 1.5 | 1 to 2 |
| Bloom / vignette | off | on | on |
| Neural particles | 400 | 1 000 | 1 800 |
| Stars | 1 200 | 3 000 | 5 000 |
| Sparkles | 0 | 80 | 140 |
| Data-stream particles | 0 | 140 | 260 |
| Core subdivision | 24 | 48 | 64 |
| Antialias | off | on | on |

Auto-adapt (default on) uses drei `PerformanceMonitor` while rendering at full rate: on sustained low fps it steps down
one tier (to Performance at most) and back up when fps recovers. It is disabled while frame-capped so a deliberate cap is
not mistaken for a slow GPU. The old "Reduced effects" setting migrates to Performance.

## 5. Resources and recovery

- **Lazy loading**: each environment is a `React.lazy` module (`CoreEnvironment` is its own 54 kB chunk).
- **Disposal**: R3F disposes geometries and materials on unmount; data streams and particles allocate once per count.
- **GPU animation**: data streams run entirely in a vertex shader (no per-frame CPU writes).
- **Instancing**: planned for environments with many nodes (Missions, World Model, Memory); the Core has fewer than
  60 meshes.
- **Context loss**: `ContextGuard` prevents the default, shows the 2D core with "Restoring 3D graphics…", and
  remounts the canvas with a fresh context on restore or after 2.5 s. After three resets in a session AURA stays 2D
  and says why. The WebGL probe still runs once only (the old per-render probe evicted the scene's context).

## 6. Transitions

Fast by default: switching screens never waits. With transitions on and full motion:
leaving the Core flies the camera into the orb (0.55 s) while the next screen fades in, then parks the camera at a
backdrop position; returning pulls the camera out of the orb (0.85 s). First open plays a 1.6 s arrival once per
session. Future environments add their own entry moves through the registry (for example mission nodes expanding into
Agent Studio). Application state lives in the store, so transitions never lose state.

## 7. Adding an environment

1. Create `scenes/<env>/<Env>Environment.tsx`, reading only from `useAura()` / `useExperience()`.
2. Set its registry entry to `status: "built"` and give it an ambient definition and camera preset.
3. Mount it lazily in `SceneHost` for its screen; keep the 2D screen as the side panel or fallback.
4. Respect `q` (quality) and `reducedMotion`; hide meshes whose opacity reaches zero.
5. Add its real-data events to `signals.ts` with unit tests, and its sounds to the registry.
6. Measure fps with "Show the measured frame rate" during local inference on the laptop.

## 8. Testing

- `npm test` (vitest): state derivation, signals, gating, settings migration, registry, quality.
- `python scripts/capture_experience.py`: real backend with a slowed stand-in model; photographs idle, thinking,
  executing, awaiting approval and completed as they really happen, checks audio stays off until enabled, exports
  every sound as WAV.
- `python scripts/e2e_ui.py`: the existing 21-step UI regression suite.
