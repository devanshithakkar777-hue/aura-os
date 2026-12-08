import { DASHBOARDS } from "../lib/agentMeta";
import { useAura } from "../lib/store";
import { useExperience } from "../experience/ExperienceProvider";
import { audioManager } from "../experience/audio/AudioManager";
import type { Dashboard } from "../lib/types";

function Chip({ ok, label, title }: { ok: boolean | null; label: string; title?: string }) {
  const color = ok === null ? "bg-slate-500" : ok ? "bg-emerald-400" : "bg-amber-400";
  return (
    <span className="chip" title={title}>
      <span className={`h-1.5 w-1.5 rounded-full ${color}`} />
      {label}
    </span>
  );
}

export function TopBar() {
  const a = useAura();
  const model = a.models;
  const modelLabel = !model ? "Model …" : model.active === "ollama" ? `Local · ${model.ollama.model}`
    : model.active === "offline" ? "Offline mode" : `Cloud · ${model.active}`;
  const v = a.voice;
  const xp = useExperience();
  const sound = xp.audio;
  const soundLabel = !sound.enabled ? "Sound off" : sound.muteAll ? "Muted" : xp.audioStatus.status === "unavailable" ? "No audio" : "Sound on";
  const toggleSound = () => {
    if (!sound.enabled) { const next = { ...sound, enabled: true, muteAll: false }; xp.setAudio(next); void audioManager.enableFromGesture(next); }
    else xp.setAudio({ muteAll: !sound.muteAll });
  };
  return (
    <header className="absolute inset-x-0 top-0 z-20 flex items-center gap-4 px-5 py-3">
      <div className="flex items-center gap-3">
        <div className="logo-orb" />
        <div>
          <div className="text-sm font-semibold tracking-[0.35em] text-aura-ink">AURA</div>
          <div className="text-[10px] uppercase tracking-[0.2em] text-aura-soft/60">Personal AI operating system</div>
        </div>
      </div>

      <nav className="glass ml-6 flex gap-1 rounded-full p-1">
        {(Object.keys(DASHBOARDS) as Dashboard[]).map((d) => (
          <button key={d} onClick={() => a.setDashboard(d)}
            className={`rounded-full px-3 py-1 text-xs transition ${a.dashboard === d ? "bg-aura-violet/20 text-aura-ink" : "text-slate-400 hover:text-aura-ink"}`}>
            {DASHBOARDS[d].label}
          </button>
        ))}
      </nav>

      <div className="ml-auto flex items-center gap-2">
        {a.workspaces.length > 0 && (
          <label className="chip" title="Active workspace: new chats, tasks and missions go here">
            <span className="h-1.5 w-1.5 rounded-full" style={{ background: a.activeWorkspace?.color ?? "#64748b" }} />
            <select aria-label="Workspace" className="bg-transparent text-xs text-aura-ink outline-none" value={a.activeWorkspace?.id ?? ""}
              onChange={(e) => void a.switchWorkspace(e.target.value || null)}>
              <option value="" className="bg-aura-navy">All work</option>
              {a.workspaces.map((w) => <option key={w.id} value={w.id} className="bg-aura-navy">{w.name}</option>)}
            </select>
          </label>
        )}
        <Chip ok={a.online} label={a.online ? "Core online" : "Core starting…"} title="Local AURA backend" />
        <Chip ok={model ? model.active !== "offline" : null} label={modelLabel}
          title={model && !model.ollama.reachable ? "Ollama not running. Install Ollama and run: ollama pull qwen3:8b" : undefined} />
        <span className={`chip ${v.micOpen ? "chip--live" : ""}`} title={v.muted ? "Microphone muted" : v.micOpen ? "Microphone is ON" : "Microphone is off"}>
          <span className={`h-1.5 w-1.5 rounded-full ${v.muted ? "bg-red-500" : v.micOpen ? "bg-red-400 animate-pulse" : "bg-slate-500"}`} />
          {v.muted ? "Mic muted" : v.micOpen ? (v.wakeOn ? "Listening for “Hey AURA”" : "Mic on") : "Mic off"}
        </span>
        <button onClick={toggleSound} className="chip" aria-pressed={sound.enabled && !sound.muteAll}
          title={!sound.enabled ? "Turn on AURA's sounds (Settings has profiles and volumes)" : xp.audioStatus.reason ?? "Mute or unmute all sound (Ctrl+.)"}>
          <SpeakerIcon on={sound.enabled && !sound.muteAll} />{soundLabel}
        </button>
        {a.halted ? (
          <button onClick={() => void a.resume()} className="chip border-amber-400/60 text-amber-200">Stopped · Resume</button>
        ) : (
          <button onClick={() => void a.emergencyStop()} title="Emergency stop: mute mic, cancel approvals, pause actions"
            className="chip border-red-500/50 text-red-300 hover:bg-red-500/20">■ Stop</button>
        )}
        <button onClick={() => a.setSettingsOpen(true)} className="chip" title="Settings">⚙</button>
      </div>
    </header>
  );
}

function SpeakerIcon({ on }: { on: boolean }) {
  return (
    <svg viewBox="0 0 24 24" className="h-3.5 w-3.5" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden>
      <path d="M4 9v6h4l5 4V5L8 9H4z" />
      {on ? <path d="M16.5 8.5a5 5 0 0 1 0 7M19 6a8.5 8.5 0 0 1 0 12" /> : <path d="M17 9l5 6M22 9l-5 6" />}
    </svg>
  );
}
