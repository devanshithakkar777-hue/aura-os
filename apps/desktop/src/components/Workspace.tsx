import type { ReactNode } from "react";
import { useEffect, useRef, useState } from "react";
import { motion } from "framer-motion";
import { stageInsets } from "../experience/scenes/selection";
import type { Screen } from "../lib/types";
import { useUniverse, ViewToggle } from "./UniverseLayout";

/**
 * Floating translucent workspace panel used by every non-Command screen. With `screen` set and its
 * 3D environment on, the same content moves into a panel on the right and the environment fills the
 * rest of the window (the camera frames it in the open space).
 */
export function Workspace({ title, subtitle, actions, children, screen }: {
  title: string; subtitle?: string; actions?: ReactNode; children: ReactNode; screen?: Screen;
}) {
  const universe = useUniverse(screen ?? "command");
  const fullActions = screen && universe.available ? <>{actions}<ViewToggle screen={screen} /></> : actions;
  if (screen && universe.on) return <SidePanel title={title} subtitle={subtitle} actions={fullActions}>{children}</SidePanel>;
  return (
    <motion.section initial={{ opacity: 0, y: 24, scale: 0.98 }} animate={{ opacity: 1, y: 0, scale: 1 }}
      exit={{ opacity: 0, y: 16 }} transition={{ type: "spring", stiffness: 210, damping: 26 }}
      className="holo absolute left-[216px] right-4 top-16 bottom-28 z-20 flex flex-col overflow-hidden">
      <header className="flex items-end justify-between border-b border-aura-line/10 px-6 py-4">
        <div>
          <h1 className="text-xl font-semibold text-white">{title}</h1>
          {subtitle && <p className="mt-0.5 text-xs text-slate-400">{subtitle}</p>}
        </div>
        <div className="flex gap-2">{fullActions}</div>
      </header>
      <div className="min-h-0 flex-1 overflow-y-auto p-6">{children}</div>
    </motion.section>
  );
}

function SidePanel({ title, subtitle, actions, children }: { title: string; subtitle?: string; actions?: ReactNode; children: ReactNode }) {
  const [open, setOpen] = useState(true);
  const ref = useRef<HTMLElement>(null);
  useEffect(() => {
    const measure = () => {
      const r = ref.current?.getBoundingClientRect();
      stageInsets.set({ left: 224, right: Math.round(r ? window.innerWidth - r.left + 8 : 24), top: 64, bottom: Math.round(Math.min(window.innerHeight * 0.18, 120)) });
    };
    measure();
    const t = window.setTimeout(measure, 400);
    const ro = new ResizeObserver(measure);
    if (ref.current) ro.observe(ref.current);
    window.addEventListener("resize", measure);
    return () => { window.clearTimeout(t); ro.disconnect(); window.removeEventListener("resize", measure); };
  }, [open]);
  useEffect(() => () => stageInsets.set(null), []);
  if (!open) {
    return (
      <div className="holo absolute right-4 top-16 z-20 flex items-center gap-3 px-3 py-2">
        <span className="text-sm text-white">{title}</span>
        <button className="text-xs text-slate-300 hover:text-white" onClick={() => setOpen(true)}>‹ Show panel</button>
      </div>
    );
  }
  return (
    <motion.section ref={ref} initial={{ opacity: 0, x: 24 }} animate={{ opacity: 1, x: 0 }} exit={{ opacity: 0, x: 16 }}
      transition={{ type: "spring", stiffness: 210, damping: 26 }}
      className="holo absolute right-4 top-16 bottom-28 z-20 flex w-[min(700px,48vw)] flex-col overflow-hidden">
      <header className="border-b border-aura-line/10 px-5 py-3">
        <div className="flex items-start justify-between gap-3">
          <div>
            <h1 className="text-lg font-semibold text-white">{title}</h1>
            {subtitle && <p className="mt-0.5 text-[11px] text-slate-400">{subtitle}</p>}
          </div>
          <button className="shrink-0 text-[11px] text-slate-500 hover:text-white" onClick={() => setOpen(false)}>Hide ›</button>
        </div>
        <div className="mt-2 flex flex-wrap items-center gap-2">{actions}</div>
      </header>
      <div className="min-h-0 flex-1 overflow-y-auto p-5">{children}</div>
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
