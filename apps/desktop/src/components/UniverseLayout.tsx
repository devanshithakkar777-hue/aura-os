import type { ReactNode } from "react";
import { motion } from "framer-motion";
import { useEffect, useRef, useState } from "react";
import { stageInsets } from "../experience/scenes/selection";
import { useExperience } from "../experience/ExperienceProvider";
import { webglAvailable } from "../experience/scenes/SceneBoundary";
import { universeFor } from "../experience/scenes/view";
import { environmentFor } from "../experience/scenes/registry";
import type { Screen } from "../lib/types";

/** Whether this screen is showing its 3D environment, plus the switch between 3D and list views. */
export function useUniverse(screen: Screen) {
  const xp = useExperience();
  const webgl = webglAvailable();
  const on = universeFor(screen, xp.experience.listView, webgl);
  const available = webgl && environmentFor(screen).status === "built";
  const set = (universe: boolean) => {
    const rest = xp.experience.listView.filter((s) => s !== screen);
    xp.setExperience({ listView: universe ? rest : [...rest, screen] });
  };
  return { on, available, set };
}

/** "3D | List" switch shown in the screen header when the screen has a built environment. */
export function ViewToggle({ screen }: { screen: Screen }) {
  const u = useUniverse(screen);
  if (!u.available) return null;
  return (
    <div className="seg w-[132px]" role="group" aria-label="View">
      <button aria-pressed={u.on} onClick={() => u.set(true)} data-sound="ui.select" title={environmentFor(screen).name}>3D</button>
      <button aria-pressed={!u.on} onClick={() => u.set(false)} data-sound="ui.select">List</button>
    </div>
  );
}

/**
 * Screen layout over a 3D environment: a compact list on the left and the detail on the right,
 * leaving the centre to the scene so it stays visible and clickable. Same content as list view.
 */
export function UniverseLayout({ title, subtitle, actions, left, right, rightLabel = "Details" }: {
  title: string; subtitle?: string; actions?: ReactNode; left: ReactNode; right: ReactNode; rightLabel?: string;
}) {
  const [open, setOpen] = useState(true);
  const leftRef = useRef<HTMLElement>(null);
  const rightRef = useRef<HTMLElement>(null);
  // tell the scene which part of the window is open, so it frames itself there
  useEffect(() => {
    const measure = () => {
      const W = window.innerWidth, H = window.innerHeight;
      const l = leftRef.current?.getBoundingClientRect(), r = rightRef.current?.getBoundingClientRect();
      stageInsets.set({ left: Math.round(l ? l.right + 8 : 216), right: Math.round(r ? W - r.left + 8 : 24), top: 64, bottom: Math.round(Math.min(H * 0.18, 120)) });
    };
    measure();
    const t = window.setTimeout(measure, 400); // after the panels' entrance animation
    const ro = new ResizeObserver(measure);
    if (leftRef.current) ro.observe(leftRef.current);
    if (rightRef.current) ro.observe(rightRef.current);
    window.addEventListener("resize", measure);
    return () => { window.clearTimeout(t); ro.disconnect(); window.removeEventListener("resize", measure); };
  }, [open]);
  useEffect(() => () => stageInsets.set(null), []);
  return (
    <>
      <motion.section ref={leftRef} initial={{ opacity: 0, x: -24 }} animate={{ opacity: 1, x: 0 }} exit={{ opacity: 0, x: -16 }}
        transition={{ type: "spring", stiffness: 210, damping: 26 }}
        className="holo absolute left-[216px] top-16 bottom-28 z-20 flex w-[256px] flex-col overflow-hidden">
        <header className="border-b border-aura-line/10 px-4 py-3">
          <h1 className="text-lg font-semibold text-white">{title}</h1>
          {subtitle && <p className="mt-0.5 text-[11px] leading-snug text-slate-400">{subtitle}</p>}
          <div className="mt-2 flex flex-wrap items-center gap-2">{actions}</div>
        </header>
        <div className="min-h-0 flex-1 overflow-y-auto p-3">{left}</div>
      </motion.section>
      {open ? (
        <motion.section ref={rightRef} initial={{ opacity: 0, x: 24 }} animate={{ opacity: 1, x: 0 }} exit={{ opacity: 0, x: 16 }}
          transition={{ type: "spring", stiffness: 210, damping: 26 }}
          className="holo absolute right-4 top-16 bottom-28 z-20 flex w-[min(460px,34vw)] flex-col overflow-hidden" aria-label={rightLabel}>
          <div className="flex justify-end px-3 pt-2">
            <button className="text-[11px] text-slate-500 hover:text-white" onClick={() => setOpen(false)} aria-label={`Hide ${rightLabel.toLowerCase()}`}>Hide ›</button>
          </div>
          <div className="min-h-0 flex-1 overflow-y-auto px-5 pb-5">{right}</div>
        </motion.section>
      ) : (
        <button className="holo absolute right-4 top-16 z-20 px-3 py-2 text-xs text-slate-300 hover:text-white" onClick={() => setOpen(true)}>‹ {rightLabel}</button>
      )}
    </>
  );
}
