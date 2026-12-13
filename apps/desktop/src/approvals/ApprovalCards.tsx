import { useState } from "react";
import { AnimatePresence, motion } from "framer-motion";
import { AGENT_COLORS } from "../lib/agentMeta";
import { api } from "../lib/api";
import { useAura } from "../lib/store";

/** Approval requests float above the command bar as holographic cards. Approving runs local tools exactly as shown;
 *  actions that reach other people or money have no connector and are only recorded. */
const EXECUTABLE = new Set(["files.write", "files.delete", "terminal.execute", "browser.fetch", "desktop.open"]);

export function ApprovalCards() {
  const a = useAura();
  const [editing, setEditing] = useState<string | null>(null);
  const [text, setText] = useState("");
  return (
    <div className="pointer-events-none absolute inset-x-0 bottom-[220px] z-20 flex justify-center gap-4 px-80" style={{ perspective: 900 }}>
      <AnimatePresence>
        {a.approvals.slice(0, 3).map((ap, i) => (
          <motion.div key={ap.id} initial={{ opacity: 0, y: 40, rotateX: 35, scale: 0.9 }}
            animate={{ opacity: 1, y: 0, rotateX: 8, scale: 1 }} exit={{ opacity: 0, y: -30, rotateX: -20, scale: 0.9 }}
            transition={{ delay: i * 0.08, type: "spring", stiffness: 200, damping: 20 }}
            className="holo holo--approval pointer-events-auto w-80 p-4" style={{ borderColor: AGENT_COLORS[ap.agent_id] }}>
            <div className="flex items-center justify-between text-[10px] uppercase tracking-[0.2em]">
              <span style={{ color: AGENT_COLORS[ap.agent_id] }}>{ap.agent_id} agent</span>
              <span className={`risk risk--${ap.risk}`}>{ap.risk} risk</span>
            </div>
            <div className="mt-1 text-sm font-semibold text-white">Pending approval · {ap.action_type}</div>
            {editing === ap.id ? (
              <textarea value={text} onChange={(e) => setText(e.target.value)} className="input mt-2 h-20 w-full text-xs" />
            ) : (
              <p className="mt-1 line-clamp-3 text-xs text-slate-300">{ap.summary}</p>
            )}
            <div className="mt-2 font-mono text-[10px] text-slate-500">
              tool: {ap.tool}
              {Object.entries(ap.arguments).filter(([k]) => !["request", "content", "body"].includes(k)).map(([k, v]) => <div key={k} className="break-all">{k}: {JSON.stringify(v)}</div>)}
              {typeof ap.arguments.body === "string" && <pre className="mt-1 max-h-32 overflow-y-auto whitespace-pre-wrap rounded bg-black/30 p-1">{String(ap.arguments.body)}</pre>}
              {typeof ap.arguments.content === "string" && <pre className="mt-1 max-h-20 overflow-y-auto whitespace-pre-wrap rounded bg-black/30 p-1">{String(ap.arguments.content).slice(0, 600)}</pre>}
            </div>
            <div className="mt-3 flex gap-2">
              {editing === ap.id ? (
                <button className="btn flex-1" onClick={async () => { await api.editApproval(ap.id, text); setEditing(null); void a.refresh(); }}>Save</button>
              ) : (
                <>
                  <button data-sound="mission.approval_granted" className="btn btn--approve flex-1" onClick={() => void a.decide(ap.id, "approve")}>Approve</button>
                  <button data-sound="ui.select" className="btn btn--reject flex-1" onClick={() => void a.decide(ap.id, "reject")}>Reject</button>
                  <button className="btn" onClick={() => { setEditing(ap.id); setText(ap.summary); }}>Edit</button>
                </>
              )}
            </div>
            <div className="mt-2 text-[10px] text-slate-500">Say “approve” or “reject”. {EXECUTABLE.has(ap.tool) ? "Approving runs this on your computer exactly as shown." : ap.tool === "mission.checkpoint" ? "Approving lets the mission continue." : "No connector: approving records the decision; nothing is sent."}</div>
          </motion.div>
        ))}
      </AnimatePresence>
    </div>
  );
}
