import { useEffect, useState } from "react";
import { Card } from "../components/Workspace";
import { api } from "../lib/api";
import { useAura } from "../lib/store";
import type { Agent, CustomAgentIn } from "../lib/types";

const EMPTY: CustomAgentIn = { name: "", description: "", keywords: [], capabilities: [], allowed_tools: [], instructions: "" };

/** Agent Studio: build your own agent. It routes like a built-in one, its tools still need approval,
 *  and commands, money, email, forms, GitHub and account access can never be granted. */
export function AgentStudio({ editing, onDone }: { editing: Agent | null; onDone: () => void }) {
  const a = useAura();
  const [f, setF] = useState<CustomAgentIn>(EMPTY);
  const [kw, setKw] = useState("");
  const [tools, setTools] = useState<{ grantable: string[]; note: string } | null>(null);
  const [err, setErr] = useState("");
  useEffect(() => { api.studioTools().then(setTools).catch(() => undefined); }, []);
  useEffect(() => {
    if (editing) {
      setF({ name: editing.name.replace(/ Agent$/, ""), description: editing.description, keywords: editing.keywords ?? [],
        capabilities: editing.capabilities, allowed_tools: editing.allowed_tools, instructions: "" });
      setKw((editing.keywords ?? []).join(", "));
    } else { setF(EMPTY); setKw(""); }
  }, [editing]);

  const save = async () => {
    setErr("");
    const body = { ...f, keywords: kw.split(",").map((k) => k.trim()).filter(Boolean) };
    try {
      if (editing) await api.updateAgent(editing.id, body); else await api.createAgent(body);
      await a.reloadAgents(); setF(EMPTY); setKw(""); onDone();
    } catch (e) { setErr((e as Error).message); }
  };

  return (
    <Card title={editing ? `Edit ${editing.name}` : "Agent Studio: new agent"}>
      <div className="space-y-2">
        <input className="input w-full" placeholder="Name, e.g. Thesis Coach" value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} />
        <input className="input w-full" placeholder="What it helps with" value={f.description} onChange={(e) => setF({ ...f, description: e.target.value })} />
        <input className="input w-full" placeholder="Keywords that route to it, comma separated" value={kw} onChange={(e) => setKw(e.target.value)} />
        <textarea className="input h-20 w-full" placeholder={editing ? "Instructions (leave empty to keep none)" : "Instructions, e.g. “Ask one question at a time. Cite sources.”"}
          value={f.instructions} onChange={(e) => setF({ ...f, instructions: e.target.value })} />
        <div className="text-[10px] uppercase tracking-wider text-slate-500">Tools (each use still asks you when the policy says so)</div>
        <div className="flex flex-wrap gap-1">
          {tools?.grantable.map((t) => {
            const on = f.allowed_tools.includes(t);
            return <button key={t} onClick={() => setF({ ...f, allowed_tools: on ? f.allowed_tools.filter((x) => x !== t) : [...f.allowed_tools, t] })}
              className={`tool-badge ${on ? "border-aura-violet/60 bg-aura-violet/15 text-aura-ink" : "border-white/10 text-slate-500"}`}>{t}</button>;
          })}
        </div>
        {tools && <div className="text-[11px] text-slate-500">{tools.note}</div>}
        {err && <div className="text-xs text-red-300">{err}</div>}
        <div className="flex gap-2">
          <button className="btn" disabled={f.name.trim().length < 3 || f.description.trim().length < 5} onClick={() => void save()}>{editing ? "Save" : "Create agent"}</button>
          {editing && <button className="btn" onClick={onDone}>Cancel</button>}
          {editing && <button className="btn btn--reject ml-auto" onClick={async () => { await api.deleteAgent(editing.id); await a.reloadAgents(); onDone(); }}>Delete</button>}
        </div>
      </div>
    </Card>
  );
}
