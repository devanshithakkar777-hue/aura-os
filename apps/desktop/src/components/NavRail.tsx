import { useAura } from "../lib/store";
import type { Screen } from "../lib/types";

const ITEMS: { id: Screen; label: string; icon: string }[] = [
  { id: "command", label: "Command Centre", icon: "◉" },
  { id: "memory", label: "Memory Explorer", icon: "◈" },
  { id: "profile", label: "Personal Profile", icon: "☺" },
  { id: "security", label: "Security Centre", icon: "⛨" },
  { id: "system", label: "System Monitor", icon: "▤" },
  { id: "integrations", label: "Integrations", icon: "⇄" },
];

export function NavRail() {
  const a = useAura();
  return (
    <nav className="glass absolute left-3 top-20 bottom-28 z-30 flex w-12 flex-col items-center gap-1 rounded-2xl py-2">
      {ITEMS.map((it) => (
        <button key={it.id} title={it.label} aria-label={it.label} onClick={() => a.setScreen(it.id)}
          className={`grid h-9 w-9 place-items-center rounded-xl text-base transition ${a.screen === it.id ? "bg-cyan-400/20 text-cyan-100 shadow-[0_0_14px_rgba(94,231,255,0.35)]" : "text-slate-400 hover:bg-white/5 hover:text-cyan-100"}`}>
          {it.icon}
        </button>
      ))}
      {a.approvals.length > 0 && (
        <button onClick={() => a.setScreen("security")} title="Pending approvals"
          className="mt-auto grid h-7 w-7 place-items-center rounded-full bg-amber-400/20 text-[11px] text-amber-200">{a.approvals.length}</button>
      )}
    </nav>
  );
}
