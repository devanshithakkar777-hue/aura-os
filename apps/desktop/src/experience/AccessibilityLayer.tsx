import { useEffect, useRef, useState, useSyncExternalStore } from "react";
import { useAura } from "../lib/store";
import type { Screen } from "../lib/types";
import { useExperience } from "./ExperienceProvider";
import { perfStore } from "./quality";

/** Ctrl+1..9 order matches the navigation rail. */
const SCREENS: Screen[] = ["command", "missions", "agents", "tasks", "workspaces", "skills", "world", "simulation", "evolution"];

export const SHORTCUTS: [string, string][] = [
  ["Ctrl+K", "Focus the command bar"],
  ["Space (hold)", "Push to talk"],
  ["Esc", "Stop AURA speaking or cancel recording"],
  ["Ctrl+1 … Ctrl+9", "Go to a screen (1 is the Core)"],
  ["Ctrl+,", "Open settings"],
  ["Ctrl+.", "Mute or unmute all sound"],
  ["?", "Show these shortcuts"],
];

const typing = (t: EventTarget | null) =>
  t instanceof HTMLElement && (t.tagName === "INPUT" || t.tagName === "TEXTAREA" || t.tagName === "SELECT" || t.isContentEditable);

/**
 * Accessibility manager: announces AURA's state changes to screen readers, provides keyboard
 * shortcuts and the shortcut sheet, and shows the measured frame rate when asked.
 */
export function AccessibilityLayer() {
  const a = useAura();
  const xp = useExperience();
  const [help, setHelp] = useState(false);
  const [announce, setAnnounce] = useState("");
  const last = useRef(xp.visual);

  useEffect(() => {
    if (last.current === xp.visual) return;
    last.current = xp.visual;
    setAnnounce(xp.look.announce);
  }, [xp.visual, xp.look.announce]);

  useEffect(() => {
    const down = (e: KeyboardEvent) => {
      const mod = e.ctrlKey || e.metaKey;
      if (mod && e.key.toLowerCase() === "k") {
        e.preventDefault();
        document.getElementById("aura-command-input")?.focus();
      } else if (mod && e.key === ",") {
        e.preventDefault(); a.setSettingsOpen(true);
      } else if (mod && e.key === ".") {
        e.preventDefault();
        if (!xp.audio.enabled) a.setNotice("Sound is off. Turn it on in Settings, Sound and audio.");
        else xp.setAudio({ muteAll: !xp.audio.muteAll });
      } else if (mod && /^[1-9]$/.test(e.key)) {
        const s = SCREENS[Number(e.key) - 1];
        if (s) { e.preventDefault(); a.setScreen(s); }
      } else if (e.key === "?" && !typing(e.target)) {
        setHelp((h) => !h);
      } else if (e.key === "Escape" && help) {
        setHelp(false);
      }
    };
    window.addEventListener("keydown", down);
    return () => window.removeEventListener("keydown", down);
  }, [a, xp, help]);

  return (
    <>
      <div className="sr-only" role="status" aria-live="polite">{announce}</div>
      {xp.experience.showFps && <FpsBadge />}
      {help && (
        <div role="dialog" aria-label="Keyboard shortcuts" className="holo absolute left-1/2 top-1/2 z-50 w-[380px] -translate-x-1/2 -translate-y-1/2 p-5"
          onClick={() => setHelp(false)}>
          <div className="mb-3 flex items-center justify-between"><div className="text-sm font-semibold text-aura-ink">Keyboard shortcuts</div>
            <button className="text-slate-400 hover:text-white" aria-label="Close">✕</button></div>
          <dl className="space-y-1.5 text-[13px]">
            {SHORTCUTS.map(([k, d]) => (
              <div key={k} className="flex justify-between gap-4"><dt><kbd className="kbd">{k}</kbd></dt><dd className="text-slate-300">{d}</dd></div>
            ))}
          </dl>
        </div>
      )}
    </>
  );
}

function FpsBadge() {
  const xp = useExperience();
  const fps = useSyncExternalStore(perfStore.subscribe, perfStore.get);
  return (
    <div className="chip pointer-events-none absolute bottom-24 right-4 z-30 font-mono" title="Frames rendered in the last second (measured)">
      {fps === null ? "3D paused" : `${fps} fps`} · {xp.experience.quality}{xp.inferenceBusy && xp.experience.yieldToInference ? " · yielding to model" : ""}
    </div>
  );
}
