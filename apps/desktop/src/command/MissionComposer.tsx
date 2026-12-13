import { useEffect, useState } from "react";
import { AnimatePresence, motion } from "framer-motion";
import { ACTIONS } from "./actions";
import { useAura } from "../lib/store";
import { api } from "../lib/api";
import type { MissionKind } from "../lib/types";

/** Start a mission: objective, type, and whether to pause at a checkpoint for your approval. */
export function MissionComposer() {
  const a = useAura();
  const c = a.composer;
  const [objective, setObjective] = useState("");
  const [kind, setKind] = useState<MissionKind>("general");
  const [checkpoint, setCheckpoint] = useState(true);
  const [mustInclude, setMustInclude] = useState("");
  const [templates, setTemplates] = useState<Record<string, string[]>>({});
  useEffect(() => { api.contractTemplates().then(setTemplates).catch(() => undefined); }, []);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => { if (c) { setObjective(c.objective); setKind(c.kind); setError(null); } }, [c]);
  const action = ACTIONS.find((x) => x.kind === kind);
  const offline = a.models?.active === "offline";

  const submit = async () => {
    setBusy(true); setError(null);
    try {
      await a.startMission(objective.trim(), kind, checkpoint,
        mustInclude.split(/[\n,;]/).map((x) => x.trim()).filter(Boolean).slice(0, 8));
      a.setScreen("missions");
    } catch (e) { setError((e as Error).message); }
    setBusy(false);
  };

  return (
    <AnimatePresence>
      {c && (
        <motion.div className="absolute inset-0 z-40 grid place-items-center bg-black/40 backdrop-blur-sm"
          initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} onClick={() => a.setComposer(null)}>
          <motion.form initial={{ scale: 0.92, y: 20 }} animate={{ scale: 1, y: 0 }} exit={{ scale: 0.95 }}
            onClick={(e) => e.stopPropagation()} onSubmit={(e) => { e.preventDefault(); void submit(); }}
            className="holo w-[min(620px,90vw)] p-6">
            <h2 className="text-lg font-semibold text-white">New mission</h2>
            <p className="mt-1 text-xs text-slate-400">AURA plans the steps, assigns agents, saves a checkpoint after each step
              and writes an execution receipt. Deliverables are files in the mission folder; nothing is sent or changed outside it.</p>
            <div className="mt-4 flex flex-wrap gap-1.5">
              {ACTIONS.map((x) => (
                <button type="button" key={x.kind} onClick={() => setKind(x.kind)}
                  className={`pill ${kind === x.kind ? "pill--on" : ""}`}>{x.icon} {x.label}</button>
              ))}
            </div>
            <textarea autoFocus value={objective} onChange={(e) => setObjective(e.target.value)} rows={4}
              placeholder={action ? `e.g. ${action.example}` : "Describe the outcome you want"} className="input mt-4 w-full resize-none" />
            <input data-testid="must-include" value={mustInclude} onChange={(e) => setMustInclude(e.target.value)} maxLength={900}
              placeholder="Must include (optional, comma separated): checked before it counts as done" className="input mt-2 w-full" />
            <p className="mt-1 text-[11px] text-slate-500">Done means: {(templates[kind] ?? templates.general ?? []).join(" · ")}</p>
            <label className="mt-3 flex items-center gap-2 text-xs text-slate-300">
              <input type="checkbox" checked={checkpoint} onChange={(e) => setCheckpoint(e.target.checked)} className="accent-violet-500" />
              Pause after the first step so I can approve the direction
            </label>
            {offline && <p className="mt-3 rounded-lg border border-amber-400/30 bg-amber-400/10 p-2 text-xs text-amber-100">
              No language model is connected, so the mission will be planned from a template and then stop as blocked
              instead of producing made-up work. Install Ollama to run missions.</p>}
            {error && <p className="mt-3 text-xs text-red-300">{error}</p>}
            <div className="mt-5 flex justify-end gap-2">
              <button type="button" className="pill" onClick={() => a.setComposer(null)}>Cancel</button>
              <button className="btn px-5" disabled={busy || objective.trim().length < 5}>{busy ? "Planning…" : "Start mission"}</button>
            </div>
          </motion.form>
        </motion.div>
      )}
    </AnimatePresence>
  );
}
