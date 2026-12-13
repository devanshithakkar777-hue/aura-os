import { useEffect, useState } from "react";
import { Card, Workspace } from "../components/Workspace";
import { profileData, usePublish } from "../experience/scenes/realms/data";
import { api } from "../lib/api";
import type { Profile, Recommendation } from "../lib/types";

const LIST_FIELDS = [["goals", "Goals"], ["projects", "Projects"], ["skills", "Skills"], ["preferences", "Preferences"]] as const;

export function ListEditor({ label, value, onChange }: { label: string; value: string[]; onChange: (v: string[]) => void }) {
  const [draft, setDraft] = useState("");
  return (
    <div>
      <div className="mb-1 text-xs text-slate-400">{label}</div>
      <div className="mb-2 flex flex-wrap gap-1.5">
        {value.map((x, i) => (
          <span key={i} className="chip">{x}<button className="text-slate-500 hover:text-red-300" onClick={() => onChange(value.filter((_, j) => j !== i))}>✕</button></span>
        ))}
      </div>
      <input className="input w-full" value={draft} placeholder={`Add to ${label.toLowerCase()} and press Enter`} onChange={(e) => setDraft(e.target.value)}
        onKeyDown={(e) => { if (e.key === "Enter" && draft.trim()) { e.preventDefault(); onChange([...value, draft.trim()]); setDraft(""); } }} />
    </div>
  );
}

/** Personal Intelligence Profile: fully visible and editable; adaptation can be switched off. */
export function ProfilePage() {
  const [p, setP] = useState<Profile | null>(null);
  usePublish(profileData, p);
  const [rec, setRec] = useState<Recommendation | null>(null);
  const [saved, setSaved] = useState(false);
  const [confirming, setConfirming] = useState(false);
  useEffect(() => {
    api.getProfile().then(setP).catch(() => undefined);
    api.recommendation().then(setRec).catch(() => undefined);
  }, []);
  if (!p) return <Workspace screen="profile" title="Personal Profile"><div className="text-sm text-slate-500">Loading…</div></Workspace>;
  const set = (patch: Partial<Profile>) => { setP({ ...p, ...patch }); setSaved(false); };
  return (
    <Workspace screen="profile" title="Personal Intelligence Profile" subtitle="What AURA knows about you. You can change or reset it any time; it never changes permissions."
      actions={<>
        <button className={`btn ${confirming ? "btn--reject" : ""}`} onBlur={() => setConfirming(false)}
          onClick={async () => { if (!confirming) { setConfirming(true); return; } setP(await api.resetProfile()); setConfirming(false); }}>
          {confirming ? "Click again to reset" : "Reset"}</button>
        <button className="btn btn--approve" onClick={async () => { setP(await api.saveProfile(p)); setSaved(true); }}>{saved ? "Saved" : "Save"}</button>
      </>}>
      <div className="grid grid-cols-3 gap-5">
        <Card title="Identity" className="col-span-2">
          <div className="grid grid-cols-2 gap-3">
            <label className="text-xs text-slate-400">Name<input className="input mt-1 w-full" value={p.display_name ?? ""} onChange={(e) => set({ display_name: e.target.value })} /></label>
            <label className="text-xs text-slate-400">Tone
              <select className="input mt-1 w-full" value={p.communication_style ?? "adaptive"} onChange={(e) => set({ communication_style: e.target.value as Profile["communication_style"] })}>
                <option value="adaptive">Adaptive (professional for work, warmer for personal)</option>
                <option value="professional">Always professional</option><option value="friendly">Always friendly</option>
              </select></label>
          </div>
          <label className="mt-3 block text-xs text-slate-400">About you
            <textarea className="input mt-1 h-20 w-full" value={p.about ?? ""} onChange={(e) => set({ about: e.target.value })} /></label>
          <div className="mt-3 grid grid-cols-2 gap-4">
            {LIST_FIELDS.map(([k, label]) => <ListEditor key={k} label={label} value={(p[k] as string[] | undefined) ?? []} onChange={(v) => set({ [k]: v })} />)}
          </div>
          <label className="mt-4 flex items-center gap-2 text-sm"><input type="checkbox" checked={p.adaptation_enabled ?? true} onChange={(e) => set({ adaptation_enabled: e.target.checked })} />
            Let AURA use this profile and my memories to personalise answers</label>
        </Card>
        <Card title="Your hardware">
          {rec ? <div className="space-y-2 text-sm">
            <div className="text-slate-300">{rec.hardware.ram_total_gb} GB RAM · {rec.hardware.cpu_threads} threads</div>
            {rec.gpus.map((g) => <div key={g.name} className="text-slate-300">{g.name} · {g.vram_total_mb ? Math.round(g.vram_total_mb / 1024) : "?"} GB VRAM</div>)}
            {!rec.gpus.length && <div className="text-slate-500">No NVIDIA GPU detected</div>}
            <div className="text-slate-400">{rec.disk_free_gb} GB free disk</div>
            <div className="mt-3 rounded-xl border border-aura-line/20 bg-aura-violet/5 p-3">
              <div className="text-xs uppercase tracking-[0.2em] text-aura-soft/70">Recommended model</div>
              <div className="text-white">{rec.recommended.model} (~{rec.recommended.size_gb} GB)</div>
              <div className="text-xs text-slate-400">{rec.recommended.reason}</div>
              <code className="mt-2 block rounded bg-black/40 px-2 py-1 text-xs text-aura-soft">{rec.command}</code>
              <div className="mt-1 text-[11px] text-slate-500">AURA never downloads models by itself. Run this in PowerShell if you want it.</div>
            </div>
            {rec.installed_models.length > 0 && <div className="text-xs text-slate-500">Installed: {rec.installed_models.join(", ")}</div>}
          </div> : <div className="text-sm text-slate-500">Measuring…</div>}
        </Card>
      </div>
    </Workspace>
  );
}
