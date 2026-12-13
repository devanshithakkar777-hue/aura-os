# AURA Audio Design System

AURA's sound identity, the event registry, profiles, ambient soundscapes and the audio engine.
Code: `apps/desktop/src/experience/audio/`.

## 1. Identity

- **Premium, calm, intelligent.** Short, soft, glassy. Nothing arcade-like, nothing loud, no sci-fi clichés.
- **One harmonic world.** Every tonal cue lives in D major with a Lydian lift (D, E, F#, A and their octaves), voiced
  as soft FM "glass" bells over sine bodies. Cues sound related even when you hear them in isolation.
- **Meaning by shape.** Positive outcomes resolve upward to D (completed: D, F#, A, D). Approvals ask an open question,
  E falling to A, played twice softly. Failures fall to a minor colour (A, F, D). Errors use a muted square timbre that
  no other sound uses. Voice cues are quick sine sweeps: up to start listening, down to stop. The wake chime is the
  brightest sound in the set, so it carries when AURA is not focused.
- **Original by construction.** Every sound is synthesised from a small recipe on your computer with the Web Audio API
  and cached. There are no audio files, no samples and nothing copied or licensed. Noise and reverb use a seeded random
  generator, so a sound is identical every time.

## 2. Event registry

Each event is announced on the semantic bus by the code that knows it happened; only the audio manager plays sound.
Tiers: **essential** plays in every profile, **standard** in Cinematic and Immersive, **rich** in Immersive only.
"Background" means the cue may play while AURA is not the focused window (if that option is on).

| Event | Label | Category | Bus | Tier | Background | Cooldown | Fires when |
|---|---|---|---|---|---|---|---|
| `nav.transition` | Screen transition | navigation | ui | standard |  | 150 ms | Screen changes (signals diff); pitch shifted per environment |
| `panel.open` | Panel opens | navigation | ui | standard |  | 120 ms | Conversation or Settings panel opens |
| `panel.close` | Panel closes | navigation | ui | standard |  | 120 ms | Conversation or Settings panel closes |
| `workspace.enter` | Entering a workspace | navigation | ui | standard |  | 300 ms | You open Workspaces, or switch the active workspace |
| `ui.confirm` | Confirm | interaction | ui | essential |  | 80 ms | Send button, saving a sound profile |
| `ui.select` | Select | interaction | ui | standard |  | 60 ms | Mission cards, mission-kind buttons, reject buttons |
| `ui.toggle_on` | Toggle on | interaction | ui | essential |  | 60 ms | Any checkbox switched on |
| `ui.toggle_off` | Toggle off | interaction | ui | essential |  | 60 ms | Any checkbox switched off |
| `ui.hover` | Hover | interaction | ui | rich |  | 90 ms | Hover on mission cards (Immersive or hover toggle) |
| `intel.activate` | AURA activation | intelligence | ui | essential | yes | 4000 ms | Audio first starts in a session; backend comes online |
| `intel.listen_start` | Listening starts | intelligence | ui | essential |  | 200 ms | Reserved alias of voice.rec_start (preview only) |
| `intel.listen_stop` | Listening stops | intelligence | ui | essential |  | 200 ms | Reserved alias of voice.rec_stop (preview only) |
| `intel.thinking` | Thinking | intelligence | ui | standard |  | 4000 ms | A chat request starts |
| `intel.planning` | Planning | intelligence | ui | standard |  | 3000 ms | A mission enters planning |
| `intel.agent_activate` | Agent activation | intelligence | ui | standard |  | 400 ms | A chat turn is routed to a specialist |
| `intel.agent_handoff` | Agent handoff | intelligence | ui | standard |  | 400 ms | The routed turn has supporting agents, or a running mission passes from one agent's step to another's |
| `intel.task_complete` | Task complete | intelligence | ui | standard |  | 300 ms | Reserved for task completion (not yet wired) |
| `mission.created` | Mission created | mission | notification | standard |  | 500 ms | A new mission appears |
| `mission.started` | Mission started | mission | notification | standard |  | 500 ms | Mission planning -> running |
| `mission.checkpoint` | Checkpoint reached | mission | notification | standard |  | 700 ms | A mission step completes |
| `mission.approval_required` | Approval required | mission | notification | essential | yes | 2500 ms | Mission reaches a checkpoint gate |
| `mission.approval_granted` | Approval granted | mission | notification | essential |  | 600 ms | Mission resumes after approval; Approve on chat approval cards |
| `mission.completed` | Mission completed | mission | notification | essential | yes | 1500 ms | Mission status completed |
| `mission.failed` | Mission failed | mission | notification | essential | yes | 1500 ms | Mission status failed |
| `voice.wake` | Wake word detected | voice | voice | essential | yes | 1200 ms | "Hey AURA" detected by the backend |
| `voice.rec_start` | Recording started | voice | voice | essential |  | 200 ms | Recording starts (push-to-talk, follow-up) |
| `voice.rec_stop` | Recording stopped | voice | voice | essential |  | 200 ms | Recording ends |
| `voice.stt_done` | Speech recognised | voice | voice | standard |  | 300 ms | Transcript returned |
| `voice.speak_start` | AURA starts speaking | voice | voice | standard |  | 500 ms | AURA's speech audio starts |
| `notify.alert` | Important alert | notification | notification | essential | yes | 2000 ms | Reserved for important alerts (not yet wired) |
| `notify.background_done` | Background task done | notification | notification | essential | yes | 1500 ms | Reserved for background jobs (not yet wired) |
| `notify.approval` | Approval request | notification | notification | essential | yes | 2500 ms | A new approval card from a chat tool |
| `notify.warning` | Warning | notification | notification | essential |  | 1500 ms | Mission ends partial or blocked |
| `notify.error` | Error | notification | notification | essential | yes | 1500 ms | Chat or voice request fails |

Durations: every cue's audible body is under 1.8 s (most under 0.5 s); tails are reverb.
Loudness: recipe gains are relative and scaled by `OUTPUT_GAIN`; the loudest cues (activation, completion, wake) peak
near -5 dBFS before your volume settings, and a gentle limiter on the master bus stops stacked cues from clipping.

## 3. Profiles

| Profile | Plays | Ambient default | Richness |
|---|---|---|---|
| **Cinematic** (default when sound is on) | essential + standard; all categories | Subtle | rich: full reverb tails |
| **Minimal** | essential only; navigation and environment off | Off | dry: short, little reverb |
| **Immersive** | everything, including hover ticks | Rich | spatial: wider stereo, longer space, agent cues panned |

Choosing a profile resets categories, ambient and hover to that profile (your volumes stay). Changing any toggle
afterwards shows "(modified)". **Custom profiles**: "Save current settings as a profile" stores categories, ambient,
volumes and hover under a name, based on the current built-in profile's richness; up to 12.

## 4. Ambient soundscapes (Off / Subtle / Rich)

Synthesised live, never from files:

- **The Core**: a warm drone on D (D2, A2, D3 and a sub), through a low-pass filter that drifts slowly; Rich adds soft
  "air" (band-limited noise) and a sparse shimmer of motif bells every 6 to 14 seconds.
- **Operations Universe** (Missions): a lower drone on A1 (55 Hz) behind a darker filter, with sparse A-major bells:
  the hum of work in progress. Entering it pitches the navigation whoosh up 200 cents.
- **Intelligence Lab** (Agents): a drone on E2 (82.4 Hz), brighter filter, E-Lydian bells: thought, not machinery.
  Navigation +400 cents.
- **Knowledge Universe** (World Model): B1 drone, dark filter, wide B-major bells: space and distance. Navigation -300 cents.
- **Digital Environment** (Workspaces): G2 drone, brighter filter, open fifths: rooms and surfaces. Navigation -100 cents.
  Switching the active workspace plays `workspace.enter`.
- **Creation Chamber** (Skill Forge): C2 drone, warm filter, C-major bells: the forge. Navigation +300 cents.
- **Simulation Chamber** (Simulation Lab): F2 drone, bright glassy filter, F-Lydian bells: a lab. Navigation +500 cents.
- **Other screens** (until their environments are built): the same bed, quieter and darker. Each registry entry has its
  own root, filter and level, so later environments only change data.
- Ducks to 30% while you speak or AURA speaks. Fades out when AURA is not focused, unless "Keep ambient audio playing in
  the background" is on.

## 5. Settings (Settings > Sound and audio)

Enable sound (off by default) · Mute all · profile (Cinematic, Minimal, Immersive, custom) · ambient Off/Subtle/Rich ·
volumes: master, interface, notifications, ambient, voice (cues and AURA's spoken replies) · seven category toggles,
each with a preview · hover ticks · play important alerts in the background · keep ambient in the background ·
preview every sound. A speaker chip in the top bar turns sound on or mutes it; `Ctrl+.` mutes. Settings persist in
the WebView's local storage across restarts.

AURA's spoken replies (Piper or Windows voice) follow master x voice volume and Mute all, even when interface sounds
are off, so they keep working exactly as before by default.

## 6. Engine

```
auraEvents (bus) -> AudioManager.play(id)
   gate(): enabled? muted? category? profile tier? focused or important? cooldown? volume > 0?
   -> cached AudioBuffer (rendered once per richness via OfflineAudioContext)
   -> AudioBufferSourceNode -> [panner in Immersive] -> bus gain (ui | notification | voice)
   -> master gain -> limiter -> Windows default output
AmbientEngine -> ambient bus gain -> master
```

- **No autoplay.** No `AudioContext` exists until sound is enabled and you click or press a key in AURA; this also
  satisfies WebView2's autoplay policy. The first start plays the activation chime once.
- **Preloading.** The 13 most frequent sounds render when audio starts; others render on first use (a few ms).
- **Pooling and limits.** At most 8 voices at once (oldest stolen). Each sound has a cooldown for duplicate suppression.
  A cue that cannot start within 250 ms is dropped rather than played late.
- **Cleanup.** Sources disconnect when they end; ambient nodes stop two seconds after fading; the context suspends
  after 30 s hidden with nothing to play (unless background alerts are on) and closes when the app unmounts.
- **Errors.** If audio cannot start, the manager reports "unavailable" with the reason in Settings and AURA continues
  silently. Playback never throws into the UI.
- **Windows.** Output uses the default device; the Windows volume mixer, per-app volume, mute and device switching all
  apply. Background behaviour follows window focus and visibility.
- **Diagnostics.** `window.__auraAudio` exposes the last 100 play decisions with reasons and can render any sound to WAV
  (used by `scripts/capture_experience.py`, which exports the whole set).

## 7. Adding a sound

Add the event id to `events.ts`, a `SoundDef` with recipe to `sounds.ts` (stay in the harmonic world, body under 1.8 s,
part gain ≤ 0.25), emit it from the one place that knows the event happened, and extend the unit tests.
