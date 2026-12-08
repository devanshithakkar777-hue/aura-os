# AURA Voice (v0.1)

Voice and typed input share one pipeline: audio is transcribed, then the transcript goes to the
same orchestrator as a typed message (`/api/v1/voice/converse` calls `Supervisor.handle` with
`source="voice"`). Transcripts are saved in the same conversation history.

| Piece | Implementation | Status in v0.1 |
|---|---|---|
| Microphone | Desktop app (AudioWorklet, 16 kHz mono PCM). Visible mic indicator, Mute closes the mic completely | Code complete; not tested with a real microphone |
| Push-to-talk | Click the mic or hold Space | Code complete; untested on hardware |
| Speech-to-text | faster-whisper (`AURA_WHISPER_MODEL`, default `small`), Silero VAD via `vad_filter`, CUDA with CPU fallback | Code complete; model download and transcription not run here (no network to Hugging Face) |
| Languages | en, hi, de (Gujarati voice left out for now). Whisper auto-detects, clamped to the configured list. Replies use the detected language | Prompt logic unit-tested |
| Text-to-speech | Piper voices in `data/models/piper/` (en_US-lessac-medium, hi_IN-pratham-medium, de_DE-thorsten-medium). Any missing voice falls back to a Windows system voice | Fallback path tested; Piper synthesis untested (voices not downloadable here) |
| Wake word "Hey AURA" | openWakeWord over a WebSocket stream. Needs `data/models/wake/hey_aura.onnx`. Without it, wake mode is disabled with the reason shown. No substitute phrase is ever used | "Unavailable" path tested |
| Continuous conversation | In wake mode, AURA listens about 4 s for a follow-up after speaking | Code complete; untested |
| Barge-in | Mic click, Space, Esc or the wake word stop speech | Code complete; untested |
| Spoken approval | Say "approve" or "reject" right after AURA queues an action | Tested |

## Training the "Hey AURA" model
openWakeWord trains custom phrases from synthetic speech. Use its training notebook
(github.com/dscripka/openWakeWord, "Training New Models"), with the phrase "hey aura", export
ONNX, and save it as `%LOCALAPPDATA%\AURA\models\wake\hey_aura.onnx` (installed app) or
`data\models\wake\hey_aura.onnx` (source checkout). Restart AURA; the "Hey AURA" button enables.
Tune `AURA_WAKE_THRESHOLD` (default 0.5) if it triggers too often or too rarely.
