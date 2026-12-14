import { useEffect, useState } from "react";
import { api, type ModelRouting } from "../lib/api";
import { useAura } from "../lib/store";

/** Which model answers what: local (Ollama) first, a cloud model for harder requests, sensitive
 *  requests always local. Keys go to Windows Credential Manager. */
export function Models() {
  const a = useAura();
  const [st, setSt] = useState<ModelRouting | null>(null);
  const [keys, setKeys] = useState<Record<string, string>>({});
  const [msg, setMsg] = useState("");
  const load = () => api.modelRouting().then(setSt).catch(() => undefined);
  useEffect(() => { void load(); }, []);
  if (!st) return null;
  const r = st.routing;
  const save = async (patch: Partial<ModelRouting["routing"]>) => {
    try { setSt(await api.setModelRouting({ ...r, ...patch })); setMsg("Saved"); void a.refresh(); } catch (e) { setMsg((e as Error).message); }
  };
  const saveKey = async (secret: string) => {
    try { await api.setSecret(secret, keys[secret] ?? ""); setKeys({ ...keys, [secret]: "" }); setMsg(keys[secret] ? "Key saved" : "Key removed"); void load(); }
    catch (e) { setMsg((e as Error).message); }
  };
  const m = a.models;
  const anyFree = st.providers.some((p) => p.free && p.key_set);

  return (
    <div className="space-y-2 text-xs">
      <div className="rounded-lg border border-white/10 p-2 text-slate-300">
        <div>Everyday questions: <b className="text-aura-ink">{m?.active === "ollama" ? `local · ${m.ollama.model}` : m?.active ?? "…"}</b></div>
        <div>Harder questions: <b className="text-aura-ink">{(m as unknown as { hard_requests?: string })?.hard_requests ?? "…"}</b> · sensitive ones always stay local</div>
        {m && !m.ollama.reachable && <div className="text-amber-300">Ollama is not running. Start it from the Start menu.</div>}
        {m && m.ollama.reachable && !m.ollama.model_installed && <div className="text-amber-300">Run: ollama pull {r.local_model || st.default_local_model}</div>}
      </div>
      <label className="flex items-center gap-2 text-slate-300">Local model
        <input className="input flex-1" placeholder={st.default_local_model} defaultValue={r.local_model} onBlur={(e) => e.target.value !== r.local_model && void save({ local_model: e.target.value.trim() })} />
      </label>
      <label className="flex items-center gap-2 text-slate-300">Cloud model
        <select className="input flex-1" value={r.cloud} onChange={(e) => void save({ cloud: e.target.value })}>
          <option value="auto">Best one with a key</option><option value="off">Never use the cloud</option>
          {st.providers.map((p) => <option key={p.id} value={p.id}>{p.label}</option>)}
        </select>
      </label>
      <label className="flex items-center gap-2 text-slate-300">Use it for
        <select className="input flex-1" value={r.cloud_for} onChange={(e) => void save({ cloud_for: e.target.value as ModelRouting["routing"]["cloud_for"] })}>
          <option value="hard">Harder questions (planning, research, writing, code)</option>
          <option value="all">Every question</option>
          <option value="fallback">Only when the local model is off</option>
        </select>
      </label>
      <label className="flex items-start gap-2 text-slate-300">
        <input type="checkbox" className="mt-0.5" checked={r.share_context} onChange={(e) => void save({ share_context: e.target.checked })} />
        <span>Let cloud models see my profile and memory for more personal answers <span className="text-slate-500">(off: they only get your name and the conversation)</span></span>
      </label>
      <div className="space-y-1.5 pt-1">
        {st.providers.map((p) => (
          <div key={p.id} className="rounded-lg border border-white/5 p-2">
            <div className="flex items-center gap-2">
              <span className={p.key_set ? "text-emerald-300" : "text-slate-500"}>{p.key_set ? "●" : "○"}</span>
              <span className="text-slate-200">{p.label}</span>
              {p.free && <span className="rounded border border-emerald-400/30 px-1 text-[10px] text-emerald-300">free tier</span>}
              {p.cooling_down && <span className="text-[10px] text-amber-300">rate limited, using local for now</span>}
              <span className="ml-auto truncate text-slate-500" title={p.model}>{p.model}</span>
            </div>
            <div className="mt-0.5 text-[11px] text-slate-500">{p.note} Get a key: <span className="select-all text-aura-soft">{p.key_url}</span></div>
            <div className="mt-1 flex gap-2">
              <input className="input flex-1" type="password" placeholder={p.key_set ? "Key stored. Paste to replace, or leave blank and Save to remove" : "Paste key"}
                value={keys[p.secret] ?? ""} onChange={(e) => setKeys({ ...keys, [p.secret]: e.target.value })} />
              <button className="btn" onClick={() => void saveKey(p.secret)}>Save</button>
            </div>
            {p.base_url !== undefined && (
              <input className="input mt-1 w-full" placeholder="Gateway address on this PC, e.g. http://127.0.0.1:3001/v1" defaultValue={r.gateway_url ?? p.base_url}
                onBlur={(e) => e.target.value.trim() !== (r.gateway_url ?? p.base_url) && void save({ gateway_url: e.target.value.trim() })} />
            )}
            <input className="input mt-1 w-full" placeholder={`Model (default ${p.default_model})`} defaultValue={r.models[p.id] ?? ""}
              onBlur={(e) => (e.target.value.trim() || undefined) !== r.models[p.id] && void save({ models: { ...r.models, ...(e.target.value.trim() ? { [p.id]: e.target.value.trim() } : {}) } })} />
          </div>
        ))}
      </div>
      <div className={anyFree ? "text-amber-200/90" : "text-slate-500"}>{st.free_tier_notice}</div>
      {msg && <div className="text-aura-soft">{msg}</div>}
    </div>
  );
}
