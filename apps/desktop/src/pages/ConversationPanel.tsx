import { useEffect, useRef, useState } from "react";
import { AnimatePresence, motion } from "framer-motion";
import { AGENT_COLORS } from "../lib/agentMeta";
import { api } from "../lib/api";
import { useAura } from "../lib/store";
import type { Conversation, Message, Why } from "../lib/types";

/** Transparency: what went into a reply (agent and why, model, memory, World Model, workspace). */
function WhyView({ m }: { m: Message }) {
  const [open, setOpen] = useState(false);
  const why = (m.meta as { why?: Why } | null)?.why;
  if (!why) return null;
  return (
    <div className="mt-2 text-[11px]">
      <button className="text-aura-soft/70 hover:text-aura-ink" onClick={() => setOpen(!open)}>{open ? "▾" : "▸"} Why this answer?</button>
      {open && (
        <div className="mt-1 space-y-1 rounded-lg border border-aura-line/15 bg-black/20 p-2 text-slate-400">
          <div><span className="text-slate-500">Agent:</span> {why.agent} ({why.route_reason})</div>
          <div><span className="text-slate-500">Model:</span> {why.provider}{why.model ? ` · ${why.model}` : ""} · tone {why.tone}</div>
          {why.workspace && <div><span className="text-slate-500">Workspace:</span> {why.workspace}</div>}
          <div><span className="text-slate-500">Profile:</span> {why.profile_used ? "used" : "not used"}</div>
          {why.world.length > 0 && <div><span className="text-slate-500">World Model:</span><ul className="list-disc pl-4">{why.world.map((w) => <li key={w}>{w}</li>)}</ul></div>}
          {why.memory.length > 0 ? <div><span className="text-slate-500">Memory used:</span><ul className="list-disc pl-4">{why.memory.map((w) => <li key={w}>{w}</li>)}</ul></div>
            : <div><span className="text-slate-500">Memory used:</span> none</div>}
        </div>
      )}
    </div>
  );
}

export function ConversationPanel() {
  const a = useAura();
  const [history, setHistory] = useState<Conversation[]>([]);
  const end = useRef<HTMLDivElement>(null);
  useEffect(() => { if (a.chatOpen) api.conversations().then(setHistory).catch(() => undefined); }, [a.chatOpen, a.conversationId]);
  useEffect(() => { end.current?.scrollIntoView({ behavior: "smooth" }); }, [a.messages.length, a.chatOpen, a.streaming?.text.length]);
  const [query, setQuery] = useState("");
  const [showArchived, setShowArchived] = useState(false);
  const [editing, setEditing] = useState<{ id: string; text: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const reloadHistory = () => (showArchived ? api.archivedConversations() : api.conversations()).then(setHistory).catch(() => undefined);
  useEffect(() => { if (a.chatOpen) void reloadHistory(); }, [showArchived]); // eslint-disable-line react-hooks/exhaustive-deps
  const cid = a.conversationId;
  const current = history.find((c) => c.id === cid);
  const rerun = async (fn: () => Promise<unknown>) => {
    if (!cid) return;
    setBusy(true);
    try { await fn(); await a.openConversation(cid); } finally { setBusy(false); setEditing(null); }
  };
  const shown = history.filter((c) => !query.trim() || c.title.toLowerCase().includes(query.trim().toLowerCase()));
  const lastAssistant = [...a.messages].reverse().find((m) => m.role === "assistant")?.id;
  const agentName = (id: string | null) => a.agents.find((x) => x.id === id)?.name ?? (id === "security" ? "Security Agent" : "AURA");

  return (
    <AnimatePresence>
      {a.chatOpen && (
        <motion.section initial={{ opacity: 0, scale: 0.92, y: 30 }} animate={{ opacity: 1, scale: 1, y: 0 }}
          exit={{ opacity: 0, scale: 0.94, y: 20 }} transition={{ type: "spring", stiffness: 200, damping: 24 }}
          className="holo absolute left-1/2 top-20 bottom-40 z-30 flex w-[min(760px,60vw)] -translate-x-1/2 overflow-hidden">
          <div className="w-48 shrink-0 border-r border-aura-line/10 p-3">
            <button className="btn mb-3 w-full" onClick={a.newConversation}>New conversation</button>
            <input data-testid="conv-search" className="input mb-2 w-full text-xs" placeholder="Search titles" value={query} onChange={(e) => setQuery(e.target.value)} />
            <div className="space-y-1 overflow-y-auto text-xs">
              {shown.map((c) => (
                <button key={c.id} onClick={() => void a.openConversation(c.id)}
                  className={`block w-full truncate rounded px-2 py-1 text-left ${c.id === a.conversationId ? "bg-aura-violet/15 text-aura-ink" : "text-slate-400 hover:bg-white/5"}`}>
                  {c.pinned ? "📌 " : ""}{c.title}
                </button>
              ))}
            </div>
            <button className="mt-2 text-[10px] text-slate-500 hover:text-slate-300" onClick={() => setShowArchived((x) => !x)}>
              {showArchived ? "← Back to conversations" : "Archived"}
            </button>
          </div>
          <div className="flex min-w-0 flex-1 flex-col">
            <div className="flex items-center justify-between border-b border-aura-line/10 px-4 py-2">
              <div className="flex items-center gap-2 text-xs uppercase tracking-[0.2em] text-aura-soft/80">
                Conversation
                {cid && current && <>
                  <button className="pill normal-case tracking-normal" onClick={() => void api.updateConversation(cid, { pinned: !current.pinned }).then(reloadHistory)}>{current.pinned ? "Unpin" : "Pin"}</button>
                  <button className="pill normal-case tracking-normal" onClick={() => void api.updateConversation(cid, { archived: !current.archived }).then(reloadHistory)}>{current.archived ? "Unarchive" : "Archive"}</button>
                  <button className="pill normal-case tracking-normal" onClick={() => { const t = window.prompt("Rename conversation", current.title); if (t?.trim()) void api.updateConversation(cid, { title: t.trim() }).then(reloadHistory); }}>Rename</button>
                </>}
              </div>
              <button onClick={() => a.setChatOpen(false)} className="text-slate-400 hover:text-white">✕</button>
            </div>
            <div className="flex-1 space-y-3 overflow-y-auto p-4">
              {!a.messages.length && (
                <div className="mt-10 text-center text-sm text-slate-400">
                  <div className="text-lg text-aura-ink">Hello, I'm AURA.</div>
                  Type below or hold Space to speak.
                </div>
              )}
              {a.messages.map((m) => (
                <div key={m.id} className={m.role === "user" ? "flex justify-end" : ""}>
                  <div className={m.role === "user" ? "bubble bubble--user" : "bubble"}>
                    {m.role === "assistant" && (
                      <div className="mb-1 flex items-center gap-2 text-[10px] uppercase tracking-[0.15em]">
                        <span style={{ color: AGENT_COLORS[m.agent_id ?? ""] ?? "#4cc9ff" }}>{agentName(m.agent_id)}</span>
                        <span className="text-slate-600">{m.provider}{m.model ? ` · ${m.model}` : ""}</span>
                      </div>
                    )}
                    {m.role === "user" && m.meta?.source === "voice" && <div className="mb-1 text-[10px] text-aura-soft/70">◉ spoken</div>}
                    {editing?.id === m.id ? (
                      <form onSubmit={(e) => { e.preventDefault(); void rerun(() => api.editMessage(cid!, m.id, editing.text)); }}>
                        <textarea className="input w-full text-sm" rows={3} value={editing.text} onChange={(e) => setEditing({ id: m.id, text: e.target.value })} />
                        <div className="mt-1 flex gap-1"><button className="pill" disabled={busy || !editing.text.trim()}>Send edit</button>
                          <button type="button" className="pill" onClick={() => setEditing(null)}>Cancel</button></div>
                      </form>
                    ) : <div className="whitespace-pre-wrap text-sm leading-relaxed">{m.content}</div>}
                    {m.role === "assistant" && <WhyView m={m} />}
                    {cid && !editing && (
                      <div className="mt-1 flex gap-2 text-[10px] text-slate-500">
                        {m.role === "user" && <button className="hover:text-slate-300" onClick={() => setEditing({ id: m.id, text: m.content })}>Edit</button>}
                        {m.id === lastAssistant && <button data-testid="regenerate" className="hover:text-slate-300" disabled={busy} onClick={() => void rerun(() => api.regenerate(cid))}>↻ Regenerate</button>}
                        <button className="hover:text-slate-300" onClick={() => void api.branch(cid, m.id).then((c) => a.openConversation(c.id)).then(reloadHistory)}>Branch from here</button>
                      </div>
                    )}
                  </div>
                </div>
              ))}
              {a.streaming && (
                <>
                  <div className="flex justify-end"><div className="bubble bubble--user"><div className="whitespace-pre-wrap text-sm leading-relaxed">{a.streaming.user}</div></div></div>
                  <div className="bubble" data-testid="streaming-reply">
                    <div className="whitespace-pre-wrap text-sm leading-relaxed">{a.streaming.text || "…"}</div>
                    <button className="pill mt-2" onClick={a.stopReply} disabled={!a.streaming.sid}>■ Stop</button>
                  </div>
                </>
              )}
              <div ref={end} />
            </div>
          </div>
        </motion.section>
      )}
    </AnimatePresence>
  );
}
