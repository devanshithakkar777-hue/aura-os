import { useEffect, useRef, useState } from "react";
import { AnimatePresence, motion } from "framer-motion";
import { AGENT_COLORS } from "../lib/agentMeta";
import { api } from "../lib/api";
import { useAura } from "../lib/store";
import type { Conversation } from "../lib/types";

export function ConversationPanel() {
  const a = useAura();
  const [history, setHistory] = useState<Conversation[]>([]);
  const end = useRef<HTMLDivElement>(null);
  useEffect(() => { if (a.chatOpen) api.conversations().then(setHistory).catch(() => undefined); }, [a.chatOpen, a.conversationId]);
  useEffect(() => end.current?.scrollIntoView({ behavior: "smooth" }), [a.messages.length, a.chatOpen]);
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
                    <div className="whitespace-pre-wrap text-sm leading-relaxed">{m.content}</div>
                  </div>
                </div>
              ))}
              <div ref={end} />
            </div>
          </div>
        </motion.section>
      )}
    </AnimatePresence>
  );
}
