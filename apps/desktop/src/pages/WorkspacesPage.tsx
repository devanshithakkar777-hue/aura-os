import { useEffect, useState, useSyncExternalStore } from "react";
import { Card, Workspace } from "../components/Workspace";
import { UniverseLayout, ViewToggle, useUniverse } from "../components/UniverseLayout";
import { workspaceSelection } from "../experience/scenes/digital/layout";
import { api } from "../lib/api";
import { useAura } from "../lib/store";
import type { WorkspaceT } from "../lib/types";

const COLORS = ["#8b5cf6", "#38cfff", "#e25cff", "#34d399", "#4f7dff", "#fbbf24"];
const EMPTY = { name: "", description: "", context: "", folder: null as string | null, color: COLORS[0] };

/** Workspaces: separate contexts (a venture, a course, personal life). The active one scopes new
 *  chats, tasks and missions and gives every agent its context note. */
export function WorkspacesPage() {
  const a = useAura();
  const universe = useUniverse("workspaces");
  const picked = useSyncExternalStore(workspaceSelection.subscribe, workspaceSelection.get);
  const [form, setForm] = useState(EMPTY);
  const [editing, setEditing] = useState<string | null>(null);
  const [folders, setFolders] = useState<string[]>([]);
  const [err, setErr] = useState("");
  useEffect(() => { api.folders().then((f) => setFolders(f.folders)).catch(() => undefined); }, []);

  const save = async () => {
    setErr("");
    try {
      if (editing) await api.updateWorkspace(editing, form); else await api.createWorkspace(form);
      setForm(EMPTY); setEditing(null); void a.refresh();
    } catch (e) { setErr((e as Error).message); }
  };
  const edit = (w: WorkspaceT) => {
    setEditing(w.id);
    setForm({ name: w.name, description: w.description, context: w.context, folder: w.folder ?? null, color: w.color });
  };

  const subtitle = "Keep BizIQ, FinAura, college and personal life apart. The active workspace scopes new work and tells agents the context.";
  const actions = <ViewToggle screen="workspaces" />;
  const formCard = (
        <Card title={editing ? "Edit workspace" : "New workspace"}>
          <div className="space-y-2">
            <input className="input w-full" placeholder="Name, e.g. BizIQ" value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} />
            <input className="input w-full" placeholder="Short description" value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} />
            <textarea className="input h-28 w-full" placeholder="Context agents should know while you work here, e.g. “B2B analytics SaaS for Pune SMEs. Co-founder: …”"
              value={form.context} onChange={(e) => setForm({ ...form, context: e.target.value })} />
            <select className="input w-full" value={form.folder ?? ""} onChange={(e) => setForm({ ...form, folder: e.target.value || null })}>
              <option value="">No folder</option>
              {folders.map((f) => <option key={f} value={f}>{f}</option>)}
            </select>
            <div className="text-[11px] text-slate-500">Only folders you allowed in Settings can be linked. A workspace never grants new file access.</div>
            <div className="flex gap-2">{COLORS.map((c) => (
              <button key={c} onClick={() => setForm({ ...form, color: c })} aria-label={c}
                className={`h-6 w-6 rounded-full border-2 ${form.color === c ? "border-white" : "border-transparent"}`} style={{ background: c }} />
            ))}</div>
            {err && <div className="text-xs text-red-300">{err}</div>}
            <div className="flex gap-2 pt-1">
              <button className="btn" disabled={form.name.trim().length < 2} onClick={() => void save()}>{editing ? "Save" : "Create"}</button>
              {editing && <button className="btn" onClick={() => { setEditing(null); setForm(EMPTY); }}>Cancel</button>}
            </div>
          </div>
        </Card>
  );
  if (universe.on) {
    const ws = a.workspaces.filter((w) => w.id === picked);
    return (
      <UniverseLayout title="Workspaces" subtitle="The Digital Environment: one platform per workspace. Pillars are its real missions, tasks and chats."
        actions={actions} rightLabel="Workspace"
        left={<div className="space-y-1">
          <button onClick={() => workspaceSelection.set(null)} data-sound="ui.select"
            className={`flex w-full items-center gap-2 rounded-lg px-2 py-1.5 text-left text-[12.5px] ${picked === null ? "bg-aura-violet/15 text-white" : "text-slate-300 hover:bg-white/5"}`}>
            <span className="h-2.5 w-2.5 rounded-full border border-aura-line/50" />Everything
            {!a.activeWorkspace && <span className="ml-auto text-[10px] uppercase tracking-wider text-aura-ok">active</span>}
          </button>
          {a.workspaces.map((w) => (
            <button key={w.id} onClick={() => workspaceSelection.set(w.id)} data-sound="ui.select" data-testid={`ws-row-${w.name}`}
              className={`flex w-full items-center gap-2 rounded-lg px-2 py-1.5 text-left text-[12.5px] ${picked === w.id ? "bg-aura-violet/15 text-white" : "text-slate-300 hover:bg-white/5"}`}>
              <span className="h-2.5 w-2.5 shrink-0 rounded-full" style={{ background: w.color, boxShadow: `0 0 8px ${w.color}` }} />
              <span className="truncate">{w.name}</span>
              {w.active && <span className="ml-auto text-[10px] uppercase tracking-wider text-aura-ok">active</span>}
            </button>
          ))}
        </div>}
        right={<div className="space-y-4">
          {picked === null ? (
          <button onClick={() => void a.switchWorkspace(null)}
            className={`rounded-2xl border p-4 text-left ${!a.activeWorkspace ? "border-aura-line/40 bg-aura-violet/10" : "border-white/5 bg-white/[0.02] hover:bg-white/5"}`}>
            <div className="text-sm text-white">Everything</div>
            <div className="mt-1 text-xs text-slate-400">No workspace: all chats, tasks and missions, no extra context.</div>
          </button>
          ) : ws.map((w) => (

            <div key={w.id} className={`rounded-2xl border p-4 ${w.active ? "bg-aura-violet/10" : "bg-white/[0.02]"}`}
              style={{ borderColor: w.active ? w.color : "rgba(255,255,255,0.06)" }}>
              <div className="flex items-center gap-2">
                <span className="h-2.5 w-2.5 rounded-full" style={{ background: w.color, boxShadow: `0 0 10px ${w.color}` }} />
                <span className="text-sm text-white">{w.name}</span>
                {w.active && <span className="ml-auto text-[10px] uppercase tracking-wider text-aura-ok">active</span>}
              </div>
              {w.description && <div className="mt-1 text-xs text-slate-400">{w.description}</div>}
              {w.context && <div className="mt-2 line-clamp-2 text-[11px] text-slate-500">Context: {w.context}</div>}
              {w.folder && <div className="mt-1 truncate text-[11px] text-slate-500" title={w.folder}>Folder: {w.folder}</div>}
              <div className="mt-2 text-[11px] text-slate-400">{w.counts.missions} missions · {w.counts.tasks} tasks · {w.counts.conversations} chats</div>
              <div className="mt-3 flex gap-2">
                {!w.active && <button className="btn" onClick={() => void a.switchWorkspace(w.id)}>Switch here</button>}
                <button className="btn" onClick={() => edit(w)}>Edit</button>
                <button className="btn btn--reject" onClick={async () => { await api.archiveWorkspace(w.id); void a.refresh(); }}>Archive</button>
              </div>
            </div>
          ))}
          {formCard}
        </div>} />
    );
  }
  return (
    <Workspace title="Workspaces" subtitle={subtitle} actions={actions}>
      <div className="grid grid-cols-[1fr_380px] gap-5">
        <div className="grid content-start gap-3 xl:grid-cols-2">
          <button onClick={() => void a.switchWorkspace(null)}
            className={`rounded-2xl border p-4 text-left ${!a.activeWorkspace ? "border-aura-line/40 bg-aura-violet/10" : "border-white/5 bg-white/[0.02] hover:bg-white/5"}`}>
            <div className="text-sm text-white">Everything</div>
            <div className="mt-1 text-xs text-slate-400">No workspace: all chats, tasks and missions, no extra context.</div>
          </button>
          {a.workspaces.map((w) => (
            <div key={w.id} className={`rounded-2xl border p-4 ${w.active ? "bg-aura-violet/10" : "bg-white/[0.02]"}`}
              style={{ borderColor: w.active ? w.color : "rgba(255,255,255,0.06)" }}>
              <div className="flex items-center gap-2">
                <span className="h-2.5 w-2.5 rounded-full" style={{ background: w.color, boxShadow: `0 0 10px ${w.color}` }} />
                <span className="text-sm text-white">{w.name}</span>
                {w.active && <span className="ml-auto text-[10px] uppercase tracking-wider text-aura-ok">active</span>}
              </div>
              {w.description && <div className="mt-1 text-xs text-slate-400">{w.description}</div>}
              {w.context && <div className="mt-2 line-clamp-2 text-[11px] text-slate-500">Context: {w.context}</div>}
              {w.folder && <div className="mt-1 truncate text-[11px] text-slate-500" title={w.folder}>Folder: {w.folder}</div>}
              <div className="mt-2 text-[11px] text-slate-400">{w.counts.missions} missions · {w.counts.tasks} tasks · {w.counts.conversations} chats</div>
              <div className="mt-3 flex gap-2">
                {!w.active && <button className="btn" onClick={() => void a.switchWorkspace(w.id)}>Switch here</button>}
                <button className="btn" onClick={() => edit(w)}>Edit</button>
                <button className="btn btn--reject" onClick={async () => { await api.archiveWorkspace(w.id); void a.refresh(); }}>Archive</button>
              </div>
            </div>
          ))}
        </div>
        {formCard}
      </div>
    </Workspace>
  );
}
