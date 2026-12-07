import type { ReactNode } from "react";
import { motion } from "framer-motion";

/** Floating translucent workspace panel used by every non-Command screen. */
export function Workspace({ title, subtitle, actions, children }: {
  title: string; subtitle?: string; actions?: ReactNode; children: ReactNode;
}) {
  return (
    <motion.section initial={{ opacity: 0, y: 24, scale: 0.98 }} animate={{ opacity: 1, y: 0, scale: 1 }}
      exit={{ opacity: 0, y: 16 }} transition={{ type: "spring", stiffness: 210, damping: 26 }}
      className="holo absolute left-[216px] right-4 top-16 bottom-28 z-20 flex flex-col overflow-hidden">
      <header className="flex items-end justify-between border-b border-aura-line/10 px-6 py-4">
        <div>
          <h1 className="text-xl font-semibold text-white">{title}</h1>
          {subtitle && <p className="mt-0.5 text-xs text-slate-400">{subtitle}</p>}
        </div>
        <div className="flex gap-2">{actions}</div>
      </header>
      <div className="min-h-0 flex-1 overflow-y-auto p-6">{children}</div>
    </motion.section>
  );
}

export function Card({ title, children, className = "" }: { title?: string; children: ReactNode; className?: string }) {
  return (
    <div className={`rounded-2xl border border-aura-line/10 bg-white/[0.02] p-4 ${className}`}>
      {title && <div className="panel-title">{title}</div>}
      {children}
    </div>
  );
}

export function Meter({ label, value, max = 100, unit = "%", warn = 85 }: {
  label: string; value: number | null | undefined; max?: number; unit?: string; warn?: number;
}) {
  const v = value ?? 0;
  const pct = Math.min(100, (v / (max || 1)) * 100);
  return (
    <div>
      <div className="flex justify-between text-xs"><span className="text-slate-400">{label}</span>
        <span className="text-slate-200">{value == null ? "n/a" : `${Math.round(v * 10) / 10}${unit}`}{max !== 100 && value != null ? ` / ${max}${unit}` : ""}</span></div>
      <div className="mt-1 h-1.5 rounded-full bg-white/5">
        <div className={`h-full rounded-full ${pct > warn ? "bg-amber-400" : "bg-aura-cyan"}`} style={{ width: `${pct}%` }} />
      </div>
    </div>
  );
}
