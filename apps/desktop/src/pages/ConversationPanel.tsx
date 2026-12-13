import { useEffect, useRef, useState } from "react";
import { AnimatePresence, motion } from "framer-motion";
import { AGENT_COLORS } from "../lib/agentMeta";
import { api } from "../lib/api";
import { useAura } from "../lib/store";
import { useExperience } from "../experience/ExperienceProvider";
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

/** Live status from the real pipeline while AURA works on your message. */
const WORKING = new Set(["thinking", "listening", "speaking", "planning", "executing"]);

export function ConversationPanel() {
  const a = useAura();
  const xp = useExperience();
  const [history, setHistory] = useState<Conversation[]>([]);
  const end = useRef<HTMLDivElement>(null);
  useEffect(() => { if (a.chatOpen) api.conversations().then(setHistory).catch(() => undefined); }, [a.chatOpen, a.conversationId]);
  useEffect(() => { end.current?.scrollIntoView({ behavior: xp.reducedMotion ? "auto" : "smooth" }); }, [a.messages.length, a.chatOpen, a.pendingText, xp.reducedMotion]);
  const agentName = (id: string | null) => a.agents.find((x) => x.id === id)?.name ?? (id === "security" ? "Security Agent" : "AURA");

  return (
    <AnimatePresence>
      {a.chatOpen && (
        <motion.section initial={{ opacity: 0, scale: 0.92, y: 30 }} animate={{ opacity: 1, scale: 1, y: 0 }}
          exit={{ opacity: 0, scale: 0.94, y: 20 }} transition={{ type: "spring", stiffness: 200, damping: 24 }}
          className="holo absolute left-1/2 top-20 bottom-40 z-30 flex w-[min(760px,60vw)] -translate-x-1/2 overflow-hidden">
          <div className="w-48 shrink-0 border-r border-aura-line/10 p-3">
            <button className="btn mb-3 w-full" onClick={a.newConversation}>New conversation</button>
            <div className="space-y-1 overflow-y-auto text-xs">
              {history.map((c) => (
                <button key={c.id} onClick={() => void a.openConversation(c.id)}
                  className={`block w-full truncate rounded px-2 py-1 text-left ${c.id === a.conversationId ? "bg-aura-violet/15 text-aura-ink" : "text-slate-400 hover:bg-white/5"}`}>
                  {c.title}
                </button>
              ))}
            </div>
          </div>
          <div className="flex min-w-0 flex-1 flex-col">
            <div className="flex items-center justify-between border-b border-aura-line/10 px-4 py-2">
              <div className="text-xs uppercase tracking-[0.2em] text-aura-soft/80">Conversation</div>
              <button onClick={() => a.setChatOpen(false)} aria-label="Close conversation" className="text-slate-400 hover:text-white">✕</button>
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
                    <div className="whitespace-pre-wrap text-sm leading-relaxed">{m.content}</div>
                    {m.role === "assistant" && <WhyView m={m} />}
                  </div>
                </div>
              ))}
              {a.pendingText && (
                <div className="flex justify-end"><div className="bubble bubble--user bubble--pending">
                  <div className="whitespace-pre-wrap text-sm leading-relaxed">{a.pendingText}</div></div></div>
              )}
              {(a.pendingText || a.coreState === "listening") && WORKING.has(xp.visual) && (
                <div className="bubble inline-flex items-center gap-2 text-[12px]" style={{ color: xp.look.color }} data-testid="chat-status">
                  <span className="typing-dots" aria-hidden><span /><span /><span /></span>
                  {xp.visual === "listening" ? "Listening…" : xp.visual === "speaking" ? "Speaking…" : a.coreState === "thinking" ? "Thinking…" : `${xp.look.label}…`}
                </div>
              )}
              <div ref={end} />
            </div>
          </div>
        </motion.section>
      )}
    </AnimatePresence>
  );
}
