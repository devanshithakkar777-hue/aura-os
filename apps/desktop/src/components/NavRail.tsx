import { useAura } from "../lib/store";
import type { Screen } from "../lib/types";

type Item = { id: Screen; label: string; icon: string } | { id: null; label: string; icon: string; milestone: string };

// Items without an engine yet can be listed with a milestone tag; they are shown greyed out and are not clickable.
const ITEMS: Item[] = [
  { id: "command", label: "Command Centre", icon: "◉" },
  { id: "missions", label: "Missions", icon: "⟐" },
  { id: "agents", label: "Agents", icon: "✦" },
  { id: "tasks", label: "Tasks", icon: "☑" },
  { id: "workspaces", label: "Workspaces", icon: "▣" },
  { id: "skills", label: "Skill Forge", icon: "⚒" },
  { id: "world", label: "World Model", icon: "◍" },
  { id: "market", label: "Market Intelligence", icon: "◭" },
  { id: "simulation", label: "Simulation Lab", icon: "⚗" },
  { id: "evolution", label: "Dream Engine", icon: "☾" },
  { id: "memory", label: "Memory", icon: "◈" },
  { id: "integrations", label: "Integrations", icon: "⇄" },
  { id: "security", label: "Security", icon: "⛨" },
  { id: "system", label: "System Monitor", icon: "▤" },
  { id: "profile", label: "Profile", icon: "☺" },
];

export function NavRail() {
  const a = useAura();
  const badge: Partial<Record<Screen, number>> = {
    security: a.approvals.length,
    missions: a.missions.filter((m) => ["running", "planning", "awaiting_approval", "paused"].includes(m.status)).length,
    tasks: a.tasks.filter((t) => t.status !== "done").length,
    evolution: a.suggestions.length,
  };
  return (
    <nav aria-label="Main navigation" className="glass nav absolute left-3 top-16 bottom-4 z-30 flex w-48 flex-col gap-0.5 rounded-2xl p-2">
      {ITEMS.map((it) => it.id === null ? (
        <div key={it.label} title={`${it.label} is built in Milestone 5`} aria-disabled
          className="nav-item cursor-default opacity-35">
          <span className="w-5 text-center">{it.icon}</span>
          <span className="flex-1 truncate">{it.label}</span>
          <span className="rounded border border-slate-600/50 px-1 text-[9px] text-slate-400">{it.milestone}</span>
        </div>
      ) : (
        <button key={it.id} onClick={() => a.setScreen(it.id)} aria-current={a.screen === it.id ? "page" : undefined}
          aria-label={it.label + (badge[it.id] ? `, ${badge[it.id]} waiting` : "")}
          className={`nav-item ${a.screen === it.id ? "nav-item--on" : ""}`}>
          <span className="w-5 text-center" aria-hidden>{it.icon}</span>
          <span className="flex-1 truncate text-left">{it.label}</span>
          {!!badge[it.id] && <span className={`rounded-full px-1.5 text-[10px] ${it.id === "security" ? "bg-amber-400/20 text-amber-200" : "bg-aura-violet/15 text-aura-soft"}`}>{badge[it.id]}</span>}
        </button>
      ))}
      <div className="mt-auto rounded-xl border border-aura-line/10 p-2 text-[10px] leading-relaxed text-slate-500">
        <div className="flex items-center gap-1.5 text-slate-300">
          <span className={`h-1.5 w-1.5 rounded-full ${a.halted ? "bg-red-400" : a.online ? "bg-emerald-400" : "bg-slate-500"}`} />
          {a.halted ? "Emergency stop on" : a.online ? "All actions approval-first" : "Core offline"}
        </div>
        <div className="mt-0.5">Local data · {a.models?.active === "ollama" ? a.models.ollama.model : a.models?.active ?? "…"}</div>
      </div>
    </nav>
  );
}
