import { useEffect, useState, useSyncExternalStore } from "react";
import { Card, Workspace } from "../components/Workspace";
import { UniverseLayout, ViewToggle, useUniverse } from "../components/UniverseLayout";
import { skillColor, skillData, skillSelection, successRate } from "../experience/scenes/forge/layout";
import { api } from "../lib/api";
import { useAura } from "../lib/store";
import type { Mission, Skill } from "../lib/types";
import { SkillRecorder } from "./SkillRecorder";

/** Skill Forge: save a mission that worked as a reusable skill with {placeholders}. Running a skill
 *  reuses the proven plan (no re-planning) and still checkpoints, asks approvals and writes a receipt. */
export function SkillForge() {
  const a = useAura();
  const universe = useUniverse("skills");
  // shared with the 3D Creation Chamber
  const skills = useSyncExternalStore(skillData.subscribe, skillData.get);
  const setSkills = skillData.set;
  const picked = useSyncExternalStore(skillSelection.subscribe, skillSelection.get);
  const [from, setFrom] = useState<Mission | null>(null);
  const [form, setForm] = useState({ name: "", description: "", template: "" });
  const [values, setValues] = useState<Record<string, Record<string, string>>>({});
  const [err, setErr] = useState("");
  const [edit, setEdit] = useState<{ id: string; name: string; description: string; template: string } | null>(null);
  const load = () => api.skills().then(setSkills).catch(() => undefined);
  useEffect(() => { void load(); }, []);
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

  const skillCard = (s: Skill) => (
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
          );
  const side = (<>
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
  </>);
  const actions = <ViewToggle screen="skills" />;
  if (universe.on) {
    const shown = picked ? skills.filter((s) => s.id === picked) : skills;
    return (
      <UniverseLayout title="Skill Forge" subtitle="The Creation Chamber: each skill a crystal. Colour is its real success rate; clear means never run."
        actions={actions} rightLabel="Skills"
        left={<div className="space-y-1">
          {skills.map((s) => {
            const r = successRate(s);
            return (
              <button key={s.id} onClick={() => skillSelection.set(picked === s.id ? null : s.id)} data-sound="ui.select"
                className={`flex w-full items-center gap-2 rounded-lg px-2 py-1.5 text-left text-[12.5px] ${picked === s.id ? "bg-aura-violet/15 text-white" : "text-slate-300 hover:bg-white/5"}`}>
                <span className="h-2.5 w-2.5 shrink-0 rotate-45" style={{ background: skillColor(r) }} />
                <span className="truncate">{s.name}</span>
                <span className="ml-auto text-[10px] text-slate-500">{r === null ? "new" : `${Math.round(r * 100)}%`}</span>
              </button>
            );
          })}
          {!skills.length && <div className="text-xs text-slate-500">No skills yet. Complete a mission, then save it here.</div>}
        </div>}
        right={<div className="space-y-4">
          {err && <div className="rounded-xl border border-red-400/30 bg-red-500/10 p-2 text-xs text-red-200">{err}</div>}
          {shown.map(skillCard)}
          {side}
        </div>} />
    );
  }
  return (
    <Workspace title="Skill Forge" subtitle="Turn missions that worked into one-click skills. Success rates come from real runs." actions={actions}>
      <div className="grid grid-cols-[1fr_400px] gap-5">
        <div className="space-y-3">
          {err && <div className="rounded-xl border border-red-400/30 bg-red-500/10 p-2 text-xs text-red-200">{err}</div>}
          {skills.map(skillCard)}
          {!skills.length && <div className="text-sm text-slate-500">No skills yet. Complete a mission, then save it here.</div>}
        </div>
        <div className="space-y-5">
        {side}
        </div>
      </div>
    </Workspace>
  );
}
