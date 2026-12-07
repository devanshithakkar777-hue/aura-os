import { useState } from "react";
import { AnimatePresence, motion } from "framer-motion";
import { AGENT_COLORS, DASHBOARDS } from "../lib/agentMeta";
import { api } from "../lib/api";
import { useAura } from "../lib/store";

const KIND_ICON: Record<string, string> = {
  route: "⇢", response: "◆", "task.created": "＋", "approval.requested": "⚑", "approval.approved": "✓",
  "approval.rejected": "✕", "input.voice": "◉", "input.text": "›", "voice.wake": "◎", "action.blocked": "⛔",
};

export function TaskPanel({ embedded = false }: { embedded?: boolean }) {
  const a = useAura();
  const [title, setTitle] = useState("");
  const dash = DASHBOARDS[a.dashboard];
  const tasks = a.tasks.filter((t) => !dash.agents || !t.agent_id || dash.agents.includes(t.agent_id));
  const toggle = async (id: string, done: boolean) => { await api.updateTask(id, { status: done ? "done" : "todo" }); void a.refresh(); };
  return (
    <aside className={embedded ? "grid h-full grid-cols-2 gap-4" : "absolute right-4 top-20 bottom-36 z-10 flex w-80 flex-col gap-3"}>
      <section className="glass panel flex min-h-0 flex-1 flex-col p-3">
        <div className="panel-title">Active tasks <span className="text-aura-soft/50">{tasks.filter((t) => t.status !== "done").length}</span></div>
        <form className="mb-2 flex gap-2" onSubmit={async (e) => {
          e.preventDefault(); if (!title.trim()) return;
          await api.createTask(title.trim()); setTitle(""); void a.refresh();
        }}>
          <input value={title} onChange={(e) => setTitle(e.target.value)} placeholder="Add a task…" className="input flex-1" />
        </form>
        <div className="min-h-0 flex-1 space-y-1 overflow-y-auto pr-1">
          <AnimatePresence initial={false}>
            {tasks.map((t) => (
              <motion.div key={t.id} layout initial={{ opacity: 0, x: 20 }} animate={{ opacity: 1, x: 0 }} exit={{ opacity: 0, x: 20 }}
                className={`task-row ${t.status === "done" ? "opacity-40" : ""}`}>
                <input type="checkbox" checked={t.status === "done"} onChange={(e) => void toggle(t.id, e.target.checked)} className="accent-violet-500" />
                <div className="min-w-0 flex-1">
                  <div className={`truncate text-sm ${t.status === "done" ? "line-through" : ""}`}>{t.title}</div>
                  <div className="flex gap-2 text-[10px] text-slate-500">
                    {t.agent_id && <span style={{ color: AGENT_COLORS[t.agent_id] }}>{t.agent_id}</span>}
                    {t.due_date && <span>due {t.due_date}</span>}
                    <span>{t.priority}</span>
                  </div>
                </div>
                <button onClick={async () => { await api.deleteTask(t.id); void a.refresh(); }} className="text-slate-600 hover:text-red-300">✕</button>
              </motion.div>
            ))}
          </AnimatePresence>
          {!tasks.length && <div className="text-xs text-slate-500">No tasks. Try “Remind me to revise DBMS tomorrow”.</div>}
        </div>
      </section>
      <section className={`glass panel flex min-h-0 flex-col p-3 ${embedded ? "" : "h-[42%]"}`}>
        <div className="panel-title">Execution monitor</div>
        <div className="min-h-0 flex-1 space-y-1 overflow-y-auto pr-1 font-mono text-[11px]">
          {a.activity.map((x) => (
            <div key={x.id} className="flex gap-2 text-slate-400">
              <span className="w-3 text-aura-soft">{KIND_ICON[x.kind] ?? "·"}</span>
              <span className="text-slate-600">{new Date(x.created_at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}</span>
              <span className="truncate" title={x.summary}>{x.summary}</span>
            </div>
          ))}
        </div>
      </section>
    </aside>
  );
}
