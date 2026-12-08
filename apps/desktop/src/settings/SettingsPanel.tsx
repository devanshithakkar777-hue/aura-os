import { useEffect, useState } from "react";
import { AnimatePresence, motion } from "framer-motion";
import { api } from "../lib/api";
import { isTauri, useAura } from "../lib/store";
import type { ComponentsHealth } from "../lib/types";
import { Backups } from "./Backups";
import { Security } from "./Security";
import { FolderAccess } from "./FolderAccess";

type Profile = Awaited<ReturnType<typeof api.profile>>;

function Row({ label, ok, detail }: { label: string; ok: boolean; detail?: string | null }) {
  return (
    <div className="flex items-start gap-2 py-1 text-sm">
      <span className={ok ? "text-emerald-300" : "text-amber-300"}>{ok ? "●" : "○"}</span>
      <div><div className="text-slate-200">{label}</div>{detail && <div className="text-xs text-slate-500">{detail}</div>}</div>
    </div>
  );
}

export function SettingsPanel() {
  const a = useAura();
  const [profile, setProfile] = useState<Profile | null>(null);
  const [health, setHealth] = useState<ComponentsHealth | null>(null);
  const [autostart, setAutostart] = useState<boolean | null>(null);
  const [key, setKey] = useState({ name: "ANTHROPIC_API_KEY", value: "" });
  useEffect(() => {
    if (!a.settingsOpen) return;
    api.profile().then(setProfile).catch(() => undefined);
    api.components().then(setHealth).catch(() => undefined);
    if (isTauri) void import("@tauri-apps/plugin-autostart").then((m) => m.isEnabled()).then(setAutostart).catch(() => setAutostart(null));
  }, [a.settingsOpen]);

  const toggleAutostart = async () => {
    const m = await import("@tauri-apps/plugin-autostart");
    if (await m.isEnabled()) await m.disable(); else await m.enable();
    setAutostart(await m.isEnabled());
  };
  const m = a.models, v = a.voiceStatus;
  return (
    <AnimatePresence>
      {a.settingsOpen && (
        <motion.div initial={{ opacity: 0, x: 40 }} animate={{ opacity: 1, x: 0 }} exit={{ opacity: 0, x: 40 }}
          className="holo absolute right-4 top-16 bottom-6 z-40 w-[420px] overflow-y-auto p-5">
          <div className="flex items-center justify-between">
            <div className="text-lg font-semibold text-aura-ink">Settings</div>
            <button onClick={() => a.setSettingsOpen(false)} className="text-slate-400 hover:text-white">✕</button>
          </div>

          <div className="panel-title mt-4">Experience</div>
          <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={a.settings.reducedEffects}
            onChange={(e) => a.setSettings({ reducedEffects: e.target.checked })} /> Reduced effects (lower GPU use)</label>
          <label className="mt-1 flex items-center gap-2 text-sm"><input type="checkbox" checked={a.settings.speakTypedReplies}
            onChange={(e) => a.setSettings({ speakTypedReplies: e.target.checked })} /> Speak replies to typed messages too</label>
          {isTauri && autostart !== null && (
            <label className="mt-1 flex items-center gap-2 text-sm"><input type="checkbox" checked={autostart} onChange={() => void toggleAutostart()} />
              Start AURA with Windows (opens in the tray)</label>
          )}

          <div className="panel-title mt-5">Intelligence</div>
          {m && <>
            <Row label={`Active model: ${m.active}`} ok={m.active !== "offline"} />
            <Row label={`Ollama · ${m.ollama.model}`} ok={m.ollama.reachable && m.ollama.model_installed}
              detail={!m.ollama.reachable ? "Not running. Install Ollama for Windows, then: ollama pull qwen3:4b"
                : !m.ollama.model_installed ? `Run: ollama pull ${m.ollama.model}` : `${m.ollama.models.length} local models`} />
            <Row label={`Claude (optional) · ${m.anthropic.model}`} ok={m.anthropic.configured} detail={m.anthropic.configured ? "Key stored" : "No key"} />
            <Row label={`OpenAI (optional) · ${m.openai.model}`} ok={m.openai.configured} detail={m.openai.configured ? "Key stored" : "No key"} />
          </>}
          <form className="mt-2 flex gap-2" onSubmit={async (e) => {
            e.preventDefault(); await api.setSecret(key.name, key.value); setKey({ ...key, value: "" });
            setProfile(await api.profile());
          }}>
            <select className="input" value={key.name} onChange={(e) => setKey({ ...key, name: e.target.value })}>
              <option value="ANTHROPIC_API_KEY">Claude key</option><option value="OPENAI_API_KEY">OpenAI key</option>
            </select>
            <input className="input flex-1" type="password" placeholder="Paste key (blank removes)" value={key.value}
              onChange={(e) => setKey({ ...key, value: e.target.value })} />
            <button className="btn">Save</button>
          </form>
          <div className="mt-1 text-[11px] text-slate-500">Keys are stored in {profile?.secrets.backend === "environment" ? "memory only (no OS keychain found)" : "Windows Credential Manager"}, never in files.</div>

          <div className="panel-title mt-5">Voice</div>
          {v && <>
            <Row label={`Speech recognition · faster-whisper ${v.stt.model}`} ok={v.stt.installed}
              detail={v.stt.installed ? `Languages: ${v.stt.languages.join(", ")}${v.stt.device ? ` · ${v.stt.device}` : ""}` : "Run scripts\\setup_voice.ps1"} />
            {Object.entries(v.tts.voices).map(([lang, s]) => (
              <Row key={lang} label={`Speech · ${lang.toUpperCase()} · ${s.voice ?? "system voice"}`} ok={s.ready}
                detail={s.ready ? "Piper voice ready" : "Using a Windows system voice"} />
            ))}
            <Row label="Wake word · “Hey AURA”" ok={v.wake.ready} detail={v.wake.reason} />
            <div className="mt-1 text-[11px] text-slate-500">Voice: {v.persona.voice}. Personality: {v.persona.personality}.</div>
          </>}

          <div className="panel-title mt-5">Folders AURA may use</div>
          <FolderAccess />

          <div className="panel-title mt-5">Backups</div>
          <Backups />
          <div className="panel-title mt-5">Encryption and updates</div>
          <Security />

          <div className="panel-title mt-5">System health</div>
          {health ? <>
            <div className="text-xs text-slate-400">Overall: {health.status} · v{health.version} · schema v{health.schema_version} · up {Math.round(health.uptime_seconds / 60)} min</div>
            {health.components.map((c) => <Row key={c.name} label={c.name} ok={c.status === "ok"} detail={c.detail} />)}
          </> : <div className="text-xs text-slate-500">Unavailable</div>}

          <div className="panel-title mt-5">Profile</div>
          {profile && <div className="space-y-1 text-xs text-slate-400">
            <div>Profile: <span className="text-slate-200">{profile.profile_id}</span></div>
            <div className="break-all">Data: {profile.profile_dir}</div>
            <div>Edition: {profile.entitlements.edition}</div>
          </div>}
        </motion.div>
      )}
    </AnimatePresence>
  );
}
