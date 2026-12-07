import type { MissionKind } from "../lib/types";

/** The eight mission types on the Command Centre. Each starts a real mission of that kind. */
export const ACTIONS: { kind: MissionKind; label: string; icon: string; hint: string; example: string }[] = [
  { kind: "research", label: "Research", icon: "⌕", hint: "Investigate and compare", example: "Research fully funded master's programmes in Germany for computer science" },
  { kind: "build", label: "Build", icon: "⌘", hint: "Design and draft code", example: "Build a landing page plan for BizIQ with sections and copy" },
  { kind: "create", label: "Create", icon: "✎", hint: "Write and design", example: "Write a LinkedIn post about my internship project" },
  { kind: "automate", label: "Automate", icon: "⟳", hint: "Design a workflow", example: "Design a weekly routine that reviews my tasks every Sunday evening" },
  { kind: "analyze", label: "Analyze", icon: "◔", hint: "Evaluate options", example: "Analyze whether to focus on FinAura or BizIQ this semester" },
  { kind: "plan", label: "Plan", icon: "☷", hint: "Milestones and schedule", example: "Plan my end-semester exam preparation over three weeks" },
  { kind: "execute", label: "Execute", icon: "▶", hint: "Prepare actions for review", example: "Prepare my research internship applications for review" },
  { kind: "learn", label: "Learn", icon: "✧", hint: "Study plan and practice", example: "Learn the basics of transformers with a two-week study plan" },
];

export function greeting(d = new Date()): string {
  const h = d.getHours();
  return h < 5 ? "Good night" : h < 12 ? "Good morning" : h < 17 ? "Good afternoon" : "Good evening";
}

export const ACTIVE = new Set(["running", "planning", "awaiting_approval", "paused"]);
