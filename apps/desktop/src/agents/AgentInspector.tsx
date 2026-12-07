import { useState } from "react";
import { AnimatePresence, motion } from "framer-motion";
import { AGENT_COLORS } from "../lib/agentMeta";
import { useAura } from "../lib/store";

const PERMISSION: Record<string, string> = {
  "email.send": "approval", "forms.submit": "approval", "github.modify": "approval", "files.delete": "approval",
  "payments.purchase": "approval", "calendar.create_event": "approval", "terminal.execute": "restricted",
  "browser.search": "connection", "calendar.read": "connection",
};

export function AgentInspector() {
  const a = useAura();
  const agent = a.agents.find((x) => x.id === a.selectedAgent);
  const [ask, setAsk] = useState("");
  const recent = a.activity.filter((x) => x.agent_id === agent?.id).slice(0, 6);
  return (
    <AnimatePresence>
      {agent && (
        <motion.div key={agent.id} initial={{ opacity: 0, x: -30, rotateY: 12 }} animate={{ opacity: 1, x: 0, rotateY: 0 }}
          exit={{ opacity: 0, x: -30 }} transition={{ type: "spring", stiffness: 220, damping: 24 }}
          className="holo absolute left-82 top-24 z-30 w-96 p-5" style={{ borderColor: AGENT_COLORS[agent.id] }}>
          <div className="flex items-start justify-between">
            <div>
              <div className="text-[10px] uppercase tracking-[0.2em] text-slate-400">{agent.category}</div>
              <div className="text-lg font-semibold" style={{ color: AGENT_COLORS[agent.id] }}>{agent.name}</div>
            </div>
            <button onClick={() => a.setSelectedAgent(null)} className="text-slate-400 hover:text-white">✕</button>
          </div>
          <p className="mt-2 text-sm text-slate-300">{agent.description}</p>
          <div className="panel-title mt-4">Capabilities</div>
          <ul className="space-y-1 text-sm text-slate-200">{agent.capabilities.map((c) => <li key={c}>• {c}</li>)}</ul>
          <div className="panel-title mt-4">Tools and permissions</div>
          <div className="flex flex-wrap gap-1.5">
            {agent.allowed_tools.map((t) => (
              <span key={t} className={`tool-badge tool-badge--${PERMISSION[t] ?? "automatic"}`}>{t} · {PERMISSION[t] ?? "auto"}</span>
            ))}
          </div>
          <div className="panel-title mt-4">Recent work</div>
          {recent.length ? recent.map((r) => <div key={r.id} className="text-xs text-slate-400">{r.summary}</div>)
            : <div className="text-xs text-slate-500">No activity yet.</div>}
          <form className="mt-4 flex gap-2" onSubmit={(e) => {
            e.preventDefault(); if (!ask.trim()) return;
            void a.sendText(ask, agent.id); setAsk(""); a.setChatOpen(true);
          }}>
            <input value={ask} onChange={(e) => setAsk(e.target.value)} placeholder={`Ask the ${agent.name}…`} className="input flex-1" />
            <button className="btn">Ask</button>
          </form>
        </motion.div>
      )}
    </AnimatePresence>
  );
}
