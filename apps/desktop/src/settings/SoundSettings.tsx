import { useState } from "react";
import { audioManager } from "../experience/audio/AudioManager";
import { SOUNDS } from "../experience/audio/sounds";
import { useExperience } from "../experience/ExperienceProvider";
import type { AuraEventId } from "../experience/events";
import {
  PROFILES, profileModified, SOUND_CATEGORIES, type AmbientLevel, type SoundCategory, type Volumes,
} from "../experience/settings";

const CATEGORY_LABEL: Record<SoundCategory, [string, AuraEventId]> = {
  navigation: ["Navigation", "nav.transition"],
  interaction: ["Interaction", "ui.confirm"],
  intelligence: ["Intelligence", "intel.activate"],
  mission: ["Missions", "mission.completed"],
  voice: ["Voice", "voice.wake"],
  notification: ["Notifications", "notify.approval"],
  environment: ["Ambient environment", "intel.activate"],
};

const VOLUME_LABEL: [keyof Volumes, string, AuraEventId][] = [
  ["master", "Master", "ui.confirm"], ["ui", "Interface", "ui.confirm"], ["notification", "Notifications", "mission.completed"],
  ["ambient", "Ambient", "intel.activate"], ["voice", "Voice (cues and AURA's speech)", "voice.wake"],
];

const STATUS_TEXT = {
  off: "Sound is off. AURA plays nothing until you turn it on.",
  waiting: "Sound is on. It starts at your next click or key press.",
  ready: "Sound is on and playing through the Windows default output.",
  unavailable: "Audio output is unavailable",
} as const;

/** Sound and audio settings: profiles, ambient, volumes, categories, previews and custom profiles. */
export function SoundSettings() {
  const xp = useExperience();
  const s = xp.audio;
  const [name, setName] = useState("");
  const [all, setAll] = useState(false);
  const modified = profileModified(s);
  const enable = (on: boolean) => {
    const next = { ...s, enabled: on, muteAll: false };
    xp.setAudio(next);
    if (on) void audioManager.enableFromGesture(next);
  };
  const preview = (id: AuraEventId) => void audioManager.preview(id);
  const saveCustom = () => {
    const n = name.trim();
    if (!n) return;
    const id = `custom_${Date.now().toString(36)}`;
    const base = (s.profile in PROFILES ? s.profile : s.customProfiles.find((c) => c.id === s.profile)?.base ?? "cinematic") as keyof typeof PROFILES;
    xp.setAudio((cur) => ({ ...cur, profile: id, customProfiles: [...cur.customProfiles, {
      id, name: n, base, categories: { ...cur.categories }, ambient: cur.ambient, volumes: { ...cur.volumes }, hover: cur.hover }].slice(-12) }));
    setName("");
  };
  const removeCustom = (id: string) => xp.setAudio((cur) => ({
    ...cur, customProfiles: cur.customProfiles.filter((c) => c.id !== id), profile: cur.profile === id ? "cinematic" : cur.profile }));

  return (
    <div className="space-y-3">
      <div className="flex items-center gap-2">
        <label className="flex flex-1 items-center gap-2 text-sm">
          <input type="checkbox" data-testid="sound-enabled" checked={s.enabled} onChange={(e) => enable(e.target.checked)} /> Enable AURA's sounds
        </label>
        <label className="flex items-center gap-2 text-sm">
          <input type="checkbox" checked={s.muteAll} disabled={!s.enabled} onChange={(e) => xp.setAudio({ muteAll: e.target.checked })} /> Mute all
        </label>
      </div>
      <div data-testid="audio-status" data-status={xp.audioStatus.status} className="text-[11px] text-slate-500">
        {STATUS_TEXT[xp.audioStatus.status]}{xp.audioStatus.reason ? `: ${xp.audioStatus.reason}` : ""}
      </div>

      <div>
        <div className="mb-1 flex items-center justify-between text-[12px] text-slate-300">
          <span>Sound profile {modified && <span className="text-slate-500">(modified)</span>}</span>
        </div>
        <div className="grid grid-cols-3 gap-1.5">
          {Object.values(PROFILES).map((p) => (
            <button key={p.id} type="button" onClick={() => xp.chooseProfile(p.id)} aria-pressed={s.profile === p.id} title={p.description}
              className={`rounded-lg border px-2 py-1.5 text-left text-[11.5px] transition ${s.profile === p.id ? "border-aura-glow/70 bg-aura-violet/25 text-white" : "border-aura-line/20 text-slate-400 hover:text-aura-ink"}`}>
              <div className="font-medium">{p.label}</div>
              <div className="mt-0.5 text-[10px] leading-snug text-slate-500">{p.description}</div>
            </button>
          ))}
        </div>
        {s.customProfiles.length > 0 && (
          <div className="mt-1.5 flex flex-wrap gap-1.5">
            {s.customProfiles.map((c) => (
              <span key={c.id} className={`chip ${s.profile === c.id ? "border-aura-glow/70 text-white" : ""}`}>
                <button type="button" onClick={() => xp.chooseProfile(c.id)}>{c.name}</button>
                <button type="button" aria-label={`Delete profile ${c.name}`} className="text-slate-500 hover:text-red-300" onClick={() => removeCustom(c.id)}>✕</button>
              </span>
            ))}
          </div>
        )}
        <div className="mt-1.5 flex gap-1.5">
          <input className="input flex-1 !py-1 text-xs" placeholder="Save current settings as a profile…" value={name} maxLength={40}
            onChange={(e) => setName(e.target.value)} onKeyDown={(e) => e.key === "Enter" && saveCustom()} />
          <button type="button" data-sound="ui.confirm" className="btn" disabled={!name.trim()} onClick={saveCustom}>Save</button>
        </div>
      </div>

      <div>
        <div className="mb-1 text-[12px] text-slate-300">Ambient audio</div>
        <div className="seg" role="group" aria-label="Ambient audio">
          {(["off", "subtle", "rich"] as AmbientLevel[]).map((l) => (
            <button key={l} type="button" aria-pressed={s.ambient === l} onClick={() => xp.setAudio({ ambient: l })}>{l[0].toUpperCase() + l.slice(1)}</button>
          ))}
        </div>
        <div className="mt-1 text-[11px] text-slate-500">The Core has its own soundscape. Other screens use a quieter bed until their environments are built.</div>
      </div>

      <div className="space-y-1.5">
        {VOLUME_LABEL.map(([k, label, sample]) => (
          <div key={k} className="flex items-center gap-2 text-[12px]">
            <label htmlFor={`vol-${k}`} className="w-40 shrink-0 text-slate-300">{label}</label>
            <input id={`vol-${k}`} type="range" min={0} max={100} className="range flex-1" value={Math.round(s.volumes[k] * 100)}
              onChange={(e) => xp.setAudio((cur) => ({ ...cur, volumes: { ...cur.volumes, [k]: Number(e.target.value) / 100 } }))} />
            <span className="w-8 text-right font-mono text-[11px] text-slate-400">{Math.round(s.volumes[k] * 100)}</span>
            <button type="button" className="text-aura-soft/70 hover:text-white" title="Preview" aria-label={`Preview ${label}`} onClick={() => preview(sample)}>▶</button>
          </div>
        ))}
      </div>

      <div>
        <div className="mb-1 text-[12px] text-slate-300">Sound categories</div>
        <div className="grid grid-cols-2 gap-x-3 gap-y-1">
          {SOUND_CATEGORIES.map((c) => (
            <div key={c} className="flex items-center gap-2 text-[12.5px]">
              <label className="flex flex-1 items-center gap-2"><input type="checkbox" checked={s.categories[c]}
                onChange={(e) => xp.setAudio((cur) => ({ ...cur, categories: { ...cur.categories, [c]: e.target.checked } }))} />{CATEGORY_LABEL[c][0]}</label>
              <button type="button" className="text-aura-soft/70 hover:text-white" aria-label={`Preview ${CATEGORY_LABEL[c][0]}`} onClick={() => preview(CATEGORY_LABEL[c][1])}>▶</button>
            </div>
          ))}
        </div>
        <label className="mt-1 flex items-center gap-2 text-[12.5px]"><input type="checkbox" checked={s.hover}
          onChange={(e) => xp.setAudio({ hover: e.target.checked })} /> Hover ticks on mission cards (Immersive profile)</label>
      </div>

      <label className="flex items-center gap-2 text-[12.5px]"><input type="checkbox" checked={s.alertsWhenUnfocused}
        onChange={(e) => xp.setAudio({ alertsWhenUnfocused: e.target.checked })} /> Play important alerts when AURA is in the background</label>
      <label className="flex items-center gap-2 text-[12.5px]"><input type="checkbox" checked={s.ambientWhenUnfocused}
        onChange={(e) => xp.setAudio({ ambientWhenUnfocused: e.target.checked })} /> Keep ambient audio playing in the background</label>

      <div>
        <button type="button" className="text-[12px] text-aura-soft/80 hover:text-white" onClick={() => setAll(!all)}>{all ? "▾" : "▸"} Preview every sound</button>
        {all && (
          <div className="mt-1 grid grid-cols-2 gap-1">
            {Object.values(SOUNDS).map((d) => (
              <button key={d.id} type="button" className="truncate rounded border border-aura-line/15 px-2 py-1 text-left text-[11px] text-slate-300 hover:bg-white/5"
                onClick={() => preview(d.id)} title={`${d.category}${d.important ? " · plays in background" : ""}`}>▶ {d.label}</button>
            ))}
          </div>
        )}
      </div>
      <div className="text-[11px] text-slate-500">All sounds are synthesised by AURA on this computer: original, no audio files, no licences. Output follows the Windows volume mixer.</div>
    </div>
  );
}
