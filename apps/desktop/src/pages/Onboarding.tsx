import { useEffect, useState } from "react";
import { AnimatePresence, motion } from "framer-motion";
import { api } from "../lib/api";
import { useAura } from "../lib/store";
import type { Profile, Recommendation } from "../lib/types";
import { ListEditor } from "./ProfilePage";

/** First-run setup: who you are, what matters, what your hardware can run, how autonomy works. */
export function Onboarding() {
  const a = useAura();
  const [step, setStep] = useState(0);
  const [p, setP] = useState<Profile>({ about: "", adaptation_enabled: true, communication_style: "adaptive", display_name: "", onboarding_complete: false, preferred_model: "" });
  const [rec, setRec] = useState<Recommendation | null>(null);
  useEffect(() => { api.getProfile().then(setP).catch(() => undefined); api.recommendation().then(setRec).catch(() => undefined); }, []);
  const finish = async () => { await api.saveProfile({ ...p, onboarding_complete: true }); a.setOnboarded(true); };
  const steps = [
    <div key="0" className="space-y-3">
      <h2 className="text-2xl font-semibold text-white">Hello, I'm AURA.</h2>
      <p className="text-sm text-slate-300">Your personal AI operating system. Everything you tell me stays on this computer unless you connect a cloud model.</p>
      <input className="input w-full" placeholder="What should I call you?" value={p.display_name ?? ""} onChange={(e) => setP({ ...p, display_name: e.target.value })} />
      <textarea className="input h-24 w-full" placeholder="A line about you (e.g. student at MIT-WPU, building BizIQ and FinAura)" value={p.about ?? ""} onChange={(e) => setP({ ...p, about: e.target.value })} />
    </div>,
    <div key="1" className="space-y-4">
      <h2 className="text-xl font-semibold text-white">What matters to you right now?</h2>
      <ListEditor label="Goals" value={p.goals ?? []} onChange={(v) => setP({ ...p, goals: v })} />
      <ListEditor label="Projects" value={p.projects ?? []} onChange={(v) => setP({ ...p, projects: v })} />
    </div>,
    <div key="2" className="space-y-3">
      <h2 className="text-xl font-semibold text-white">Your hardware</h2>
      {rec ? <>
        <p className="text-sm text-slate-300">{rec.hardware.ram_total_gb} GB RAM{rec.gpus.map((g) => ` · ${g.name} (${g.vram_total_mb ? Math.round(g.vram_total_mb / 1024) : "?"} GB)`).join("")} · {rec.disk_free_gb} GB free</p>
        <p className="text-sm text-slate-300">I suggest <b className="text-aura-ink">{rec.recommended.model}</b> (~{rec.recommended.size_gb} GB). {rec.recommended.reason}</p>
        {rec.installed_models.some((m) => m === rec.recommended.model || m.startsWith(rec.recommended.model)) ? (
          <p className="text-sm text-emerald-300">Ollama is running and {rec.recommended.model} is installed. You're ready.</p>
        ) : a.models?.ollama.reachable ? <>
          <code className="block rounded bg-black/40 px-3 py-2 text-sm text-aura-soft">{rec.command}</code>
          <p className="text-xs text-slate-400">Ollama is running{rec.installed_models.length ? ` with ${rec.installed_models.join(", ")}, which I'll use until you add the suggested model` : ""}. I won't download anything myself.</p>
        </> : <>
          <code className="block rounded bg-black/40 px-3 py-2 text-sm text-aura-soft">{rec.command}</code>
          <p className="text-xs text-slate-500">I won't download anything myself. Install Ollama from ollama.com and run that command when you're ready.</p>
        </>}
      </> : <p className="text-sm text-slate-500">Measuring your hardware…</p>}
    </div>,
    <div key="3" className="space-y-3">
      <h2 className="text-xl font-semibold text-white">How I act</h2>
      <ul className="space-y-2 text-sm text-slate-300">
        <li>• I plan, draft and organise on my own.</li>
        <li>• Anything consequential (sending, submitting, deleting, buying, running commands) waits for your approval, by click or by saying “approve”.</li>
        <li>• The Stop button, the tray menu and Ctrl+Shift+F12 halt everything instantly.</li>
        <li>• Hold Space to talk to me. Closing the window keeps me in the tray.</li>
      </ul>
    </div>,
  ];
  return (
    <AnimatePresence>
      <motion.div initial={{ opacity: 0 }} animate={{ opacity: 1 }} className="absolute inset-0 z-50 grid place-items-center bg-black/50 backdrop-blur-sm">
        <motion.div key={step} initial={{ opacity: 0, y: 20 }} animate={{ opacity: 1, y: 0 }} className="holo w-[560px] p-8">
          {steps[step]}
          <div className="mt-6 flex items-center justify-between">
            <div className="flex gap-1.5">{steps.map((_, i) => <span key={i} className={`h-1.5 w-6 rounded-full ${i <= step ? "bg-aura-cyan" : "bg-white/10"}`} />)}</div>
            <div className="flex gap-2">
              {step > 0 && <button className="btn" onClick={() => setStep(step - 1)}>Back</button>}
              {step < steps.length - 1
                ? <button className="btn btn--approve" onClick={() => setStep(step + 1)}>Continue</button>
                : <button className="btn btn--approve" onClick={() => void finish()}>Start AURA</button>}
            </div>
          </div>
        </motion.div>
      </motion.div>
    </AnimatePresence>
  );
}
