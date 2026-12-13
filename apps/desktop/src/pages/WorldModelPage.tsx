import { useEffect, useMemo, useState, useSyncExternalStore } from "react";
import { Card, Workspace } from "../components/Workspace";
import { UniverseLayout, ViewToggle, useUniverse } from "../components/UniverseLayout";
import { worldData, worldSelection } from "../experience/scenes/knowledge/layout";
import { api } from "../lib/api";
import type { Entity, WorldGraph } from "../lib/types";

const TYPES: Entity["type"][] = ["person", "project", "goal", "organisation", "place", "skill", "topic"];
const COLOR: Record<Entity["type"], string> = {
  person: "#38cfff", project: "#e25cff", goal: "#fbbf24", organisation: "#4f7dff", place: "#34d399", skill: "#a78bfa", topic: "#c6bfff",
};
const KINDS = ["works_on", "part_of", "knows", "supports", "related_to"];

/** Force-free layout: types on concentric rings so the picture is stable between visits. */
function layout(g: WorldGraph) {
  const pos: Record<string, { x: number; y: number }> = {};
  const byType = TYPES.map((t) => g.entities.filter((e) => e.type === t)).filter((l) => l.length);
  const all = byType.flat();
  all.forEach((e, i) => {
    const t = (i / Math.max(all.length, 1)) * Math.PI * 2 - Math.PI / 2;
    const ring = 0.55 + (TYPES.indexOf(e.type) % 3) * 0.2;
    pos[e.id] = { x: 300 + Math.cos(t) * 270 * ring, y: 190 + Math.sin(t) * 165 * ring };
  });
  return pos;
}

/** World Model: the people, projects, goals and organisations in your life, and how they connect.
 *  Items AURA extracted from chats stay dashed and unused until you confirm them. */
export function WorldModelPage() {
  const universe = useUniverse("world");
  const g = useSyncExternalStore(worldData.subscribe, worldData.get);
  const setG = worldData.set;
  // selection is shared with the 3D Knowledge Universe
  const sel = useSyncExternalStore(worldSelection.subscribe, worldSelection.get);
  const setSel = worldSelection.set;
  const [form, setForm] = useState({ type: "person" as Entity["type"], name: "", notes: "" });
  const [link, setLink] = useState({ target: "", kind: "related_to" });
  const [msg, setMsg] = useState("");
  const load = () => api.world().then(setG).catch(() => undefined);
  useEffect(() => { void load(); }, []);
  const pos = useMemo(() => layout(g), [g]);
  const byId = Object.fromEntries(g.entities.map((e) => [e.id, e]));
  const s = sel ? byId[sel] : null;
  const pending = g.entities.filter((e) => !e.confirmed);

  const syncButton = (
      <button className="btn" onClick={async () => {
        setMsg("Reviewing…");
        const r = await api.syncWorld().catch((e) => ({ synced_from_profile: 0, extracted_added: 0, extracted_reason: (e as Error).message }));
        setMsg(`From profile: ${r.synced_from_profile}. From chats: ${r.extracted_added} new to review${r.extracted_reason ? ` (${r.extracted_reason})` : ""}.`);
        void load();
      }}>Update from profile & chats</button>
  );
  const actions = <>{syncButton}<ViewToggle screen="world" /></>;
  const graphCard = (
          <Card className="p-2">
            {g.entities.length ? (
              <svg viewBox="0 0 600 380" className="h-[380px] w-full">
                {g.relations.map((r) => pos[r.source_id] && pos[r.target_id] && (
                  <g key={r.id}>
                    <line x1={pos[r.source_id].x} y1={pos[r.source_id].y} x2={pos[r.target_id].x} y2={pos[r.target_id].y}
                      stroke="#8f7dff" strokeOpacity={r.confirmed ? 0.5 : 0.25} strokeDasharray={r.confirmed ? undefined : "4 4"} />
                    <text x={(pos[r.source_id].x + pos[r.target_id].x) / 2} y={(pos[r.source_id].y + pos[r.target_id].y) / 2 - 3}
                      fill="#8f7dff" fontSize="8" textAnchor="middle" opacity={0.7}>{r.kind.replace("_", " ")}</text>
                  </g>
                ))}
                {g.entities.map((e) => (
                  <g key={e.id} onClick={() => setSel(e.id)} className="cursor-pointer">
                    <circle cx={pos[e.id].x} cy={pos[e.id].y} r={sel === e.id ? 11 : 8} fill={COLOR[e.type]} fillOpacity={e.confirmed ? 0.9 : 0.2}
                      stroke={COLOR[e.type]} strokeDasharray={e.confirmed ? undefined : "3 2"} style={{ filter: `drop-shadow(0 0 6px ${COLOR[e.type]})` }} />
                    <text x={pos[e.id].x} y={pos[e.id].y + 22} fill="#eef0ff" fontSize="10" textAnchor="middle" opacity={e.confirmed ? 1 : 0.55}>{e.name.length > 30 ? `${e.name.slice(0, 29)}…` : e.name}</text>
                  </g>
                ))}
              </svg>
            ) : <div className="p-10 text-center text-sm text-slate-500">Nothing here yet. Add someone or something on the right, or update from your profile.</div>}
            <div className="flex flex-wrap gap-3 px-2 pb-1 text-[10px] text-slate-400">
              {TYPES.map((t) => <span key={t} className="flex items-center gap-1"><span className="h-2 w-2 rounded-full" style={{ background: COLOR[t] }} />{t}</span>)}
              <span className="ml-auto">dashed = waiting for your confirmation</span>
            </div>
          </Card>
  );
  const reviewCard = !!pending.length && (
            <Card title={`Review (${pending.length})`}>
              <div className="space-y-1.5">
                {pending.map((e) => (
                  <div key={e.id} className="flex items-center gap-2 text-xs">
                    <span className="w-20 text-slate-500">{e.type}</span><span className="flex-1 text-slate-200">{e.name}{e.notes && <span className="text-slate-500"> · {e.notes}</span>}</span>
                    <button className="btn btn--approve" data-sound="ui.confirm" onClick={async () => { await api.patchEntity(e.id, { confirmed: true }); void load(); }}>Confirm</button>
                    <button className="btn btn--reject" onClick={async () => { await api.deleteEntity(e.id); void load(); }}>Remove</button>
                  </div>
                ))}
              </div>
            </Card>
          );
  const detailCard = s && (
            <Card title={s.name}>
              <div className="text-[11px] text-slate-500">{s.type} · from {s.source} · {s.confirmed ? "confirmed" : "not confirmed"}</div>
              <textarea className="input mt-2 h-20 w-full" defaultValue={s.notes} key={s.id} placeholder="Notes"
                onBlur={async (e) => { if (e.target.value !== s.notes) { await api.patchEntity(s.id, { notes: e.target.value }); void load(); } }} />
              <div className="mt-2 space-y-1">
                {g.relations.filter((r) => r.source_id === s.id || r.target_id === s.id).map((r) => (
                  <div key={r.id} className="flex items-center text-xs text-slate-300">
                    <span className="flex-1">{byId[r.source_id]?.name} <span className="text-aura-soft">{r.kind.replace("_", " ")}</span> {byId[r.target_id]?.name}</span>
                    <button className="text-slate-500 hover:text-red-300" onClick={async () => { await api.unrelate(r.id); void load(); }}>✕</button>
                  </div>
                ))}
              </div>
              <div className="mt-2 flex gap-1">
                <select className="input w-24" value={link.kind} onChange={(e) => setLink({ ...link, kind: e.target.value })}>{KINDS.map((k) => <option key={k}>{k}</option>)}</select>
                <select className="input flex-1" value={link.target} onChange={(e) => setLink({ ...link, target: e.target.value })}>
                  <option value="">link to…</option>{g.entities.filter((e) => e.id !== s.id).map((e) => <option key={e.id} value={e.id}>{e.name}</option>)}
                </select>
                <button className="btn" disabled={!link.target} onClick={async () => { await api.relate(s.id, link.target, link.kind); setLink({ ...link, target: "" }); void load(); }}>Link</button>
              </div>
              <div className="mt-3 flex gap-2">
                {!s.confirmed && <button className="btn btn--approve" data-sound="ui.confirm" onClick={async () => { await api.patchEntity(s.id, { confirmed: true }); void load(); }}>Confirm</button>}
                <button className="btn btn--reject" onClick={async () => { await api.deleteEntity(s.id); setSel(null); void load(); }}>Delete</button>
              </div>
            </Card>
          );
  const addCard = (
          <Card title="Add">
            <div className="space-y-2">
              <select className="input w-full" value={form.type} onChange={(e) => setForm({ ...form, type: e.target.value as Entity["type"] })}>{TYPES.map((t) => <option key={t}>{t}</option>)}</select>
              <input className="input w-full" placeholder="Name" value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} />
              <input className="input w-full" placeholder="Notes (optional)" value={form.notes} onChange={(e) => setForm({ ...form, notes: e.target.value })} />
              <button className="btn" disabled={!form.name.trim()} onClick={async () => { await api.addEntity(form); setForm({ ...form, name: "", notes: "" }); void load(); }}>Add</button>
            </div>
          </Card>
  );
  const message = msg && <div className="mb-3 text-xs text-aura-soft">{msg}</div>;

  if (universe.on) {
    return (
      <UniverseLayout title="World Model" subtitle="The Knowledge Universe: you at the centre, your world in constellations. Faint wireframes wait for your confirmation."
        actions={actions} rightLabel="Details"
        left={<div className="space-y-3">{message}
          <div className="flex flex-wrap gap-2 text-[10px] text-slate-400">
            {TYPES.map((t) => <span key={t} className="flex items-center gap-1"><span className="h-2 w-2 rounded-full" style={{ background: COLOR[t] }} />{t}</span>)}
          </div>
          <div className="space-y-1">
            {g.entities.map((e) => (
              <button key={e.id} onClick={() => setSel(e.id)} data-sound="ui.select"
                className={`flex w-full items-center gap-2 rounded-lg px-2 py-1 text-left text-[12px] ${sel === e.id ? "bg-aura-violet/15 text-white" : "text-slate-300 hover:bg-white/5"}`}>
                <span className="h-2 w-2 shrink-0 rounded-full" style={{ background: e.confirmed ? COLOR[e.type] : "transparent", border: `1px dashed ${COLOR[e.type]}` }} />
                <span className="truncate">{e.name}</span><span className="ml-auto text-[10px] text-slate-500">{e.type}</span>
              </button>
            ))}
            {!g.entities.length && <div className="text-xs text-slate-500">Nothing here yet. Add someone or something on the right, or update from your profile.</div>}
          </div>
        </div>}
        right={<div className="space-y-4">{reviewCard}{detailCard}{addCard}</div>} />
    );
  }
  return (
    <Workspace title="World Model" subtitle="Who and what matters in your life. Confirmed items give AURA context; unconfirmed ones are ignored."
      actions={actions}>
      {message}
      <div className="grid grid-cols-[1fr_360px] gap-5">
        <div className="space-y-4">{graphCard}{reviewCard}</div>
        <div className="space-y-4">{detailCard}{addCard}</div>
      </div>
    </Workspace>
  );
}
