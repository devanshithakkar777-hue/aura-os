import { useEffect, useState } from "react";
import { Card, Workspace } from "../components/Workspace";
import { memoryData, usePublish } from "../experience/scenes/realms/data";
import { api } from "../lib/api";
import type { Memory, Message } from "../lib/types";

/** Inspect, correct, expire and delete what AURA remembers; search past conversations. */
export function MemoryExplorer() {
  const [items, setItems] = useState<Memory[]>([]);
  usePublish(memoryData, items);
  const [q, setQ] = useState("");
  const [showExpired, setShowExpired] = useState(false);
  const [draft, setDraft] = useState("");
  const [editing, setEditing] = useState<{ id: string; text: string } | null>(null);
  const [hits, setHits] = useState<Message[]>([]);
  const load = () => api.memories(q, showExpired).then(setItems).catch(() => undefined);
  // eslint-disable-next-line react-hooks/exhaustive-deps
  useEffect(() => { void load(); }, [q, showExpired]);

  return (
    <Workspace screen="memory" title="Memory Explorer" subtitle="Everything AURA remembers about you. Correct it, set it to expire, or delete it.">
      <div className="grid grid-cols-5 gap-5">
        <Card title="Saved memories" className="col-span-3">
          <form className="mb-3 flex gap-2" onSubmit={async (e) => {
            e.preventDefault(); if (!draft.trim()) return; await api.addMemory(draft.trim()); setDraft(""); void load();
          }}>
            <input className="input flex-1" value={draft} onChange={(e) => setDraft(e.target.value)} placeholder="Teach AURA a fact, e.g. “My DBMS exam is on 12 Jan”" />
            <button className="btn">Remember</button>
          </form>
          <div className="mb-3 flex items-center gap-3">
            <input className="input flex-1" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Filter memories…" />
            <label className="flex items-center gap-1.5 text-xs text-slate-400"><input type="checkbox" checked={showExpired} onChange={(e) => setShowExpired(e.target.checked)} /> show expired</label>
          </div>
          <div className="space-y-2">
            {items.map((m) => (
              <div key={m.id} className="rounded-xl border border-white/5 bg-white/[0.02] p-3">
                {editing?.id === m.id ? (
                  <div className="flex gap-2">
                    <input className="input flex-1" value={editing.text} onChange={(e) => setEditing({ ...editing, text: e.target.value })} />
                    <button className="btn" onClick={async () => { await api.editMemory(m.id, { content: editing.text }); setEditing(null); void load(); }}>Save</button>
                  </div>
                ) : <div className="text-sm text-slate-200">{m.content}</div>}
                <div className="mt-2 flex items-center gap-3 text-[11px] text-slate-500">
                  <span>{m.namespace}</span><span>source: {m.source}</span>
                  <span>{new Date(m.created_at).toLocaleDateString()}</span>
                  {m.expires_at && <span className="text-amber-300/80">expires {new Date(m.expires_at).toLocaleDateString()}</span>}
                  <span className="ml-auto flex gap-2">
                    <button className="hover:text-aura-soft" onClick={() => setEditing({ id: m.id, text: m.content })}>Correct</button>
                    <button className="hover:text-aura-soft" onClick={async () => {
                      const d = new Date(); d.setDate(d.getDate() + 30);
                      await api.editMemory(m.id, { expires_at: m.expires_at ? "" : d.toISOString() }); void load();
                    }}>{m.expires_at ? "Keep forever" : "Expire in 30 days"}</button>
                    <button className="hover:text-red-300" onClick={async () => { await api.deleteMemory(m.id); void load(); }}>Delete</button>
                  </span>
                </div>
              </div>
            ))}
            {!items.length && <div className="text-sm text-slate-500">No memories yet. AURA only remembers what you teach it here or in your profile.</div>}
          </div>
        </Card>
        <Card title="Search past conversations" className="col-span-2">
          <form className="mb-3" onSubmit={async (e) => { e.preventDefault(); const t = (new FormData(e.currentTarget).get("q") as string).trim(); if (t) setHits(await api.search(t)); }}>
            <input name="q" className="input w-full" placeholder="e.g. FinAura pitch" />
          </form>
          <div className="space-y-2">
            {hits.map((h) => (
              <div key={h.id} className="rounded-lg bg-white/[0.02] p-2 text-xs">
                <div className="text-slate-500">{h.role} · {new Date(h.created_at).toLocaleString()}</div>
                <div className="line-clamp-3 text-slate-300">{h.content}</div>
              </div>
            ))}
          </div>
        </Card>
      </div>
    </Workspace>
  );
}
