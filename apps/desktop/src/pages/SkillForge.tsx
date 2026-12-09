import { useEffect, useState } from "react";
import { Card, Workspace } from "../components/Workspace";
import { api } from "../lib/api";
import { useAura } from "../lib/store";
import type { BuiltinSkill, Mission, Skill } from "../lib/types";
import { SkillRecorder } from "./SkillRecorder";

/** Skill Forge: save a mission that worked as a reusable skill with {placeholders}. Running a skill
 *  reuses the proven plan (no re-planning) and still checkpoints, asks approvals and writes a receipt. */
export function SkillForge() {
  const a = useAura();
  const [skills, setSkills] = useState<Skill[]>([]);
  const [from, setFrom] = useState<Mission | null>(null);
  const [form, setForm] = useState({ name: "", description: "", template: "" });
  const [values, setValues] = useState<Record<string, Record<string, string>>>({});
  const [err, setErr] = useState("");
  const [edit, setEdit] = useState<{ id: string; name: string; description: string; template: string } | null>(null);
  const [builtin, setBuiltin] = useState<BuiltinSkill[]>([]);
  const [idea, setIdea] = useState<Record<string, string>>({});
  const load = () => api.skills().then(setSkills).catch(() => undefined);
  useEffect(() => { void load(); api.builtinSkills().then(setBuiltin).catch(() => undefined); }, []);
  const useBuiltin = (b: BuiltinSkill) => {
    const text = (idea[b.id] ?? "").trim();
    if (!text) return;
    void a.sendText(`/${b.id} ${text}`, b.agent_id);
    setIdea({ ...idea, [b.id]: "" });
  };
  const done = a.missions.filter((m) => m.status === "completed" && !skills.some((s) => s.source_mission_id === m.id));

  const pick = (m: Mission) => { setFrom(m); setErr(""); setForm({ name: m.title.slice(0, 80), description: "", template: m.objective }); };
  const create = async () => {
    if (!from) return;
    try { await api.createSkill(from.id, form.name, form.description, form.template); setFrom(null); void load(); }
    catch (e) { setErr((e as Error).message); }
  };
  const run = async (s: Skill) => {
    setErr("");
    try {
      const m = await api.runSkill(s.id, values[s.id] ?? {});
      a.setFocusMission(m.id); a.setScreen("missions"); void a.refresh();
    } catch (e) { setErr((e as Error).message); }
  };

  return (
    <Workspace title="Skill Forge" subtitle="Turn missions that worked into one-click skills. Success rates come from real runs.">
      <div className="grid grid-cols-[1fr_400px] gap-5">
        <div className="space-y-3">
          {err && <div className="rounded-xl border border-red-400/30 bg-red-500/10 p-2 text-xs text-red-200">{err}</div>}
          {skills.map((s) => (
            <Card key={s.id}>
              <div className="flex items-start justify-between gap-3">
                <div>
                  <div className="text-sm text-white">{s.name} <span className="text-[10.5px] text-slate-500">v{s.version}</span></div>
                  <div className="mt-0.5 text-xs text-slate-400">{s.description || s.objective_template}</div>
                </div>
                <div className="text-right text-[11px] text-slate-400">
                  <div>{s.runs} runs · {s.runs ? `${Math.round((s.successes / s.runs) * 100)}% completed` : "not run yet"}</div>
                  <div className="text-slate-500">{s.kind} · {(s.plan.steps as unknown[] | undefined)?.length ?? 0} steps</div>
                </div>
              </div>
              <div className="mt-3 flex flex-wrap items-center gap-2">
                {s.parameters.map((p) => (
                  <input key={p} className="input w-48" placeholder={p.replace(/_/g, " ")} value={values[s.id]?.[p] ?? ""}
                    onChange={(e) => setValues({ ...values, [s.id]: { ...values[s.id], [p]: e.target.value } })} />
                ))}
                <button className="btn" onClick={() => void run(s)}>Run skill</button>
                <button className="ml-auto text-xs text-slate-500 hover:text-white" onClick={() => setEdit({ id: s.id, name: s.name, description: s.description, template: s.objective_template })}>Edit</button>
                <button className="text-xs text-slate-500 hover:text-red-300" onClick={async () => { await api.deleteSkill(s.id); void load(); }}>Delete</button>
              </div>
              {edit?.id === s.id && (
                <div className="mt-3 space-y-2 border-t border-white/5 pt-3">
                  <input className="input w-full" value={edit.name} onChange={(e) => setEdit({ ...edit, name: e.target.value })} />
                  <input className="input w-full" placeholder="Description" value={edit.description} onChange={(e) => setEdit({ ...edit, description: e.target.value })} />
                  <textarea className="input h-16 w-full" value={edit.template} onChange={(e) => setEdit({ ...edit, template: e.target.value })} />
                  <div className="flex gap-2 text-xs">
                    <button className="btn" onClick={() => void (async () => { try { await api.reviseSkill(edit.id, edit.name, edit.description, edit.template); setEdit(null); void load(); } catch (e) { setErr((e as Error).message); } })()}>Save as v{s.version + 1}</button>
                    <button className="btn" onClick={() => setEdit(null)}>Cancel</button>
                    <span className="self-center text-slate-500">The current version is kept.</span>
                  </div>
                </div>
              )}
            </Card>
          ))}
          {!skills.length && <div className="text-sm text-slate-500">No skills yet. Complete a mission, then save it here.</div>}
        </div>
        <div className="space-y-5">
        {builtin.map((b) => (
          <Card key={b.id} title={`Built-in: ${b.name}`}>
            <div className="text-xs text-slate-400">{b.description}</div>
            <textarea className="input mt-2 h-20 w-full" placeholder="Your rough idea or an existing prompt" value={idea[b.id] ?? ""}
              onChange={(e) => setIdea({ ...idea, [b.id]: e.target.value })}
              onKeyDown={(e) => { if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) useBuiltin(b); }} />
            <div className="mt-2 flex items-center gap-2">
              <button className="btn" disabled={!(idea[b.id] ?? "").trim()} onClick={() => useBuiltin(b)}>Write prompt</button>
              <span className="text-[11px] text-slate-500">Or type in chat: <code>/{b.id} …</code></span>
            </div>
          </Card>
        ))}
        <SkillRecorder onSaved={() => void load()} />
        <Card title="Save a completed mission">
          {from ? (
            <div className="space-y-2">
              <div className="text-xs text-slate-400">From: {from.title}</div>
              <input className="input w-full" placeholder="Skill name" value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} />
              <input className="input w-full" placeholder="What it does (optional)" value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} />
              <textarea className="input h-24 w-full" value={form.template} onChange={(e) => setForm({ ...form, template: e.target.value })} />
              <div className="text-[11px] text-slate-500">Replace the parts that change with {"{placeholders}"}, e.g. “Research scholarships for a {"{country}"} masters”.</div>
              <div className="flex gap-2"><button className="btn" onClick={() => void create()}>Save skill</button><button className="btn" onClick={() => setFrom(null)}>Cancel</button></div>
            </div>
          ) : done.length ? (
            <div className="space-y-1">
              {done.slice(0, 12).map((m) => (
                <button key={m.id} onClick={() => pick(m)} className="block w-full truncate rounded-lg px-2 py-1.5 text-left text-xs text-slate-300 hover:bg-white/5">
                  ✓ {m.title} <span className="text-slate-500">· {m.kind}</span>
                </button>
              ))}
            </div>
          ) : <div className="text-xs text-slate-500">Only completed missions can become skills. None are waiting.</div>}
        </Card>
        </div>
      </div>
    </Workspace>
  );
}
