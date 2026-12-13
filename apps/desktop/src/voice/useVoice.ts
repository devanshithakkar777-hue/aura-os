import { useCallback, useEffect, useRef, useState, type MutableRefObject } from "react";
import { auraEvents } from "../experience/events";
import { audioManager } from "../experience/audio/AudioManager";
import { api, apiToken, WS_ROOT } from "../lib/api";
import type { ConverseResult } from "../lib/types";
import { encodeWav } from "./wav";

/**
 * AURA voice controller.
 * - Push-to-talk: click the mic, or hold Space. Default and always available when STT is installed.
 * - "Hey AURA" wake word: opt-in; streams 16 kHz PCM to the backend's openWakeWord detector.
 *   Disabled (with the reason shown) until a real hey_aura.onnx model exists. Never substituted.
 * - Mute closes the microphone completely. The mic indicator is visible whenever it is open.
 * - Barge-in: pressing the mic, Space, Esc or saying the wake word stops AURA mid-sentence.
 * Spoken audio goes to /api/voice/converse, the same orchestrator as typed messages.
 */

type RecordMode = "ptt" | "wake" | "followup";

interface Options {
  levelRef: MutableRefObject<number>;
  getConversationId: () => string | null;
  onStage: (stage: "listening" | "thinking" | "speaking" | "idle" | "error", note?: string) => void;
  onResult: (r: ConverseResult) => void;
  wakeAvailable: boolean;
}

const LANG_TAGS: Record<string, string[]> = {
  en: ["en-IN", "en-GB", "en-US"], hi: ["hi-IN"], gu: ["gu-IN"], de: ["de-DE"],
};

export function useVoice({ levelRef, getConversationId, onStage, onResult, wakeAvailable }: Options) {
  const [micOpen, setMicOpen] = useState(false);
  const [muted, setMuted] = useState(false);
  const [recording, setRecording] = useState<RecordMode | null>(null);
  const [wakeOn, setWakeOn] = useState(false);
  const [wakeNote, setWakeNote] = useState<string | null>(null);
  const [speaking, setSpeaking] = useState(false);

  const ctxRef = useRef<AudioContext | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const nodeRef = useRef<AudioWorkletNode | null>(null);
  const wsRef = useRef<WebSocket | null>(null);
  const chunksRef = useRef<Int16Array[]>([]);
  const recRef = useRef<RecordMode | null>(null);
  const vadRef = useRef({ speech: 0, silence: 0, frames: 0, started: false });
  const outCtxRef = useRef<AudioContext | null>(null);
  const outSrcRef = useRef<AudioBufferSourceNode | null>(null);
  const speakingRef = useRef(false);
  const wakeOnRef = useRef(false);
  const mutedRef = useRef(false);
  const rafRef = useRef<number>(0);

  // ---------------------------------------------------------------- output
  const stopSpeaking = useCallback(() => {
    if (!speakingRef.current) return;
    speakingRef.current = false;
    setSpeaking(false);
    try { outSrcRef.current?.stop(); } catch { /* already stopped */ }
    outSrcRef.current = null;
    window.speechSynthesis?.cancel();
    cancelAnimationFrame(rafRef.current);
    levelRef.current = 0;
  }, [levelRef]);

  // ---------------------------------------------------------------- input
  const handleFrame = useCallback((pcm: Int16Array, level: number) => {
    if (!speakingRef.current) levelRef.current = Math.min(1, level * 6);
    const mode = recRef.current;
    if (mode) {
      chunksRef.current.push(pcm);
      if (mode !== "ptt") {
        const v = vadRef.current;
        v.frames++;
        if (level > 0.02) { v.speech++; v.silence = 0; if (v.speech >= 3) v.started = true; }
        else if (v.started) v.silence++;
        const noSpeechTimeout = mode === "followup" ? 50 : 70; // x80 ms
        if ((v.started && v.silence >= 15) || v.frames > 250) void finishRecording();
        else if (!v.started && v.frames > noSpeechTimeout) cancelRecording();
      }
    }
    const ws = wsRef.current;
    if (ws && ws.readyState === WebSocket.OPEN && mode !== "wake" && mode !== "followup") ws.send(pcm.buffer as ArrayBuffer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const openMic = useCallback(async () => {
    if (ctxRef.current) return true;
    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true, autoGainControl: true },
      });
      const ctx = new AudioContext();
      await ctx.audioWorklet.addModule("/pcm-worklet.js");
      const src = ctx.createMediaStreamSource(stream);
      const node = new AudioWorkletNode(ctx, "pcm-capture");
      node.port.onmessage = (e: MessageEvent<{ pcm: ArrayBuffer; level: number }>) =>
        handleFrame(new Int16Array(e.data.pcm), e.data.level);
      src.connect(node);
      streamRef.current = stream; ctxRef.current = ctx; nodeRef.current = node;
      setMicOpen(true);
      return true;
    } catch (err) {
      onStage("error", `Microphone unavailable: ${(err as Error).message}`);
      return false;
    }
  }, [handleFrame, onStage]);

  const closeMic = useCallback(() => {
    nodeRef.current?.disconnect();
    streamRef.current?.getTracks().forEach((t) => t.stop());
    void ctxRef.current?.close();
    ctxRef.current = null; streamRef.current = null; nodeRef.current = null;
    levelRef.current = 0;
    setMicOpen(false);
  }, [levelRef]);

  // ---------------------------------------------------------------- recording
  const beginRecording = useCallback(async (mode: RecordMode) => {
    if (mutedRef.current) return;
    stopSpeaking();
    if (!(await openMic())) return;
    chunksRef.current = [];
    vadRef.current = { speech: 0, silence: 0, frames: 0, started: false };
    recRef.current = mode;
    setRecording(mode);
    if (mode !== "wake") auraEvents.emit("voice.rec_start");  // the wake cue already announced it
    onStage("listening");
  }, [onStage, openMic, stopSpeaking]);

  function cancelRecording() {
    recRef.current = null;
    chunksRef.current = [];
    setRecording(null);
    onStage("idle");
    if (!wakeOnRef.current) closeMic();
  }

  async function finishRecording() {
    const mode = recRef.current;
    if (!mode) return;
    recRef.current = null;
    setRecording(null);
    const chunks = chunksRef.current;
    chunksRef.current = [];
    if (!wakeOnRef.current) closeMic();
    const samples = chunks.reduce((n, c) => n + c.length, 0);
    auraEvents.emit("voice.rec_stop");
    if (samples < 16000 * 0.4) { onStage("idle"); return; }
    onStage("thinking");
    try {
      const res = await api.converse(encodeWav(chunks), getConversationId());
      if (!res.result) { onStage("idle", "I didn't catch that."); return; }
      auraEvents.emit("voice.stt_done");
      onResult(res);
      await speak(res.result.speak_text, res.result.language, mode !== "ptt");
    } catch (err) {
      onStage("error", (err as Error).message);
    }
  }

  // ---------------------------------------------------------------- speech
  const speak = useCallback(async (text: string, language = "en", followUp = false) => {
    if (!text) { onStage("idle"); return; }
    stopSpeaking();
    speakingRef.current = true;
    setSpeaking(true);
    onStage("speaking");
    const done = () => {
      if (!speakingRef.current) return;
      speakingRef.current = false;
      setSpeaking(false);
      cancelAnimationFrame(rafRef.current);
      levelRef.current = 0;
      onStage("idle");
      // Continuous conversation: in wake mode, listen briefly for a follow-up without the wake word.
      if (followUp && wakeOnRef.current && !mutedRef.current) void beginRecording("followup");
    };
    let audio: ArrayBuffer | null = null;
    try { audio = await api.speak(text, language); } catch { audio = null; }
    if (!speakingRef.current) return; // barged in while synthesising
    if (audio) {
      const ctx = outCtxRef.current ?? new AudioContext();
      outCtxRef.current = ctx;
      const buf = await ctx.decodeAudioData(audio);
      const src = ctx.createBufferSource();
      const analyser = ctx.createAnalyser();
      analyser.fftSize = 256;
      src.buffer = buf;
      const vol = ctx.createGain();
      vol.gain.value = audioManager.ttsGain();  // Settings > Sound: master x voice volume, mute all
      src.connect(analyser).connect(vol).connect(ctx.destination);
      const data = new Uint8Array(analyser.frequencyBinCount);
      const tick = () => {
        analyser.getByteTimeDomainData(data);
        let sum = 0;
        for (const v of data) sum += ((v - 128) / 128) ** 2;
        levelRef.current = Math.min(1, Math.sqrt(sum / data.length) * 5);
        rafRef.current = requestAnimationFrame(tick);
      };
      tick();
      src.onended = done;
      outSrcRef.current = src;
      auraEvents.emit("voice.speak_start");
      src.start();
    } else if ("speechSynthesis" in window) {
      // Fallback: a Windows system voice (e.g. for Gujarati until a Piper voice is verified).
      const u = new SpeechSynthesisUtterance(text);
      u.volume = audioManager.ttsGain();
      const tags = LANG_TAGS[language] ?? LANG_TAGS.en;
      const voices = window.speechSynthesis.getVoices();
      const voice = tags.map((t) => voices.find((v) => v.lang === t && /Microsoft|Natural/i.test(v.name))
        ?? voices.find((v) => v.lang === t)).find(Boolean);
      if (voice) u.voice = voice;
      u.lang = voice?.lang ?? tags[0];
      u.rate = 1.0;
      u.pitch = 0.95;
      const tick = () => {
        levelRef.current = 0.35 + Math.abs(Math.sin(performance.now() / 90)) * 0.4;
        rafRef.current = requestAnimationFrame(tick);
      };
      tick();
      u.onend = done;
      u.onerror = done;
      window.speechSynthesis.speak(u);
    } else {
      done();
    }
  }, [beginRecording, levelRef, onStage, stopSpeaking]);

  // ---------------------------------------------------------------- wake word
  const connectWake = useCallback(async () => {
    if (!(await openMic())) return;
    const token = await apiToken();
    const ws = new WebSocket(`${WS_ROOT}/voice/wake${token ? `?token=${encodeURIComponent(token)}` : ""}`);
    ws.binaryType = "arraybuffer";
    ws.onmessage = (e) => {
      const msg = JSON.parse(e.data as string) as { event: string; reason?: string };
      if (msg.event === "unavailable") {
        setWakeNote(msg.reason ?? "Wake word unavailable");
        setWakeOn(false); wakeOnRef.current = false;
        ws.close();
      } else if (msg.event === "listening") {
        setWakeNote(null);
      } else if (msg.event === "wake") {
        auraEvents.emit("voice.wake");
        void beginRecording("wake");
      }
    };
    ws.onclose = () => { if (wsRef.current === ws) wsRef.current = null; };
    wsRef.current = ws;
  }, [beginRecording, openMic]);

  const setWake = useCallback(async (on: boolean) => {
    if (on && (!wakeAvailable || mutedRef.current)) return;
    wakeOnRef.current = on;
    setWakeOn(on);
    if (on) await connectWake();
    else {
      wsRef.current?.close();
      wsRef.current = null;
      if (!recRef.current) closeMic();
    }
  }, [closeMic, connectWake, wakeAvailable]);

  const toggleMute = useCallback(() => {
    const next = !mutedRef.current;
    mutedRef.current = next;
    setMuted(next);
    if (next) {
      recRef.current = null; setRecording(null); chunksRef.current = [];
      wsRef.current?.close(); wsRef.current = null;
      closeMic();
      onStage("idle");
    } else if (wakeOnRef.current) {
      void connectWake();
    }
  }, [closeMic, connectWake, onStage]);

  const toggleTalk = useCallback(() => {
    if (recRef.current) void finishRecording();
    else void beginRecording("ptt");
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [beginRecording]);

  // Hold Space to talk (when not typing); Esc interrupts.
  useEffect(() => {
    const typing = (t: EventTarget | null) =>
      t instanceof HTMLElement && (t.tagName === "INPUT" || t.tagName === "TEXTAREA" || t.isContentEditable);
    const down = (e: KeyboardEvent) => {
      if (e.code === "Escape") { stopSpeaking(); if (recRef.current) cancelRecording(); }
      if (e.code === "Space" && !e.repeat && !typing(e.target)) { e.preventDefault(); void beginRecording("ptt"); }
    };
    const up = (e: KeyboardEvent) => {
      if (e.code === "Space" && !typing(e.target) && recRef.current === "ptt") { e.preventDefault(); void finishRecording(); }
    };
    window.addEventListener("keydown", down);
    window.addEventListener("keyup", up);
    return () => { window.removeEventListener("keydown", down); window.removeEventListener("keyup", up); };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [beginRecording, stopSpeaking]);

  useEffect(() => () => { wsRef.current?.close(); closeMic(); stopSpeaking(); }, [closeMic, stopSpeaking]);

  return { micOpen, muted, recording, wakeOn, wakeNote, speaking, toggleTalk, toggleMute, setWake, speak, stopSpeaking };
}
