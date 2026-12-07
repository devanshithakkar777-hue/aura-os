import type { Dashboard } from "./types";

/** Visual identity for each agent in the 3D scene and panels. */
export const AGENT_COLORS: Record<string, string> = {
  academic: "#5ee7ff", research: "#7c9cff", learning: "#56f0c3",
  career: "#ffcf5e", networking: "#ffa95e",
  developer: "#9dff6b", founder: "#ff6bd5", finance: "#5effa1",
  executive: "#c69bff", communication: "#6bd0ff", productivity: "#ffe66b",
  knowledge: "#8ff3ff", personal: "#ff9bb5", opportunity: "#ffb86b", security: "#ff6b6b",
};

export const AGENT_GLYPH: Record<string, string> = {
  academic: "AC", research: "RS", learning: "LN", career: "CR", networking: "NW", developer: "DV",
  founder: "FD", finance: "FN", executive: "EX", communication: "CM", productivity: "PR", knowledge: "KN",
  personal: "PA", opportunity: "OP", security: "SC",
};

export const DASHBOARDS: Record<Dashboard, { label: string; agents: string[] | null; hue: string }> = {
  command: { label: "Command", agents: null, hue: "#8b5cf6" },
  research: { label: "Research", agents: ["research", "academic", "learning", "knowledge", "opportunity"], hue: "#7c9cff" },
  coding: { label: "Coding", agents: ["developer", "founder", "knowledge", "security"], hue: "#9dff6b" },
  personal: { label: "Personal", agents: ["personal", "executive", "productivity", "finance", "communication", "networking", "career"], hue: "#ff9bb5" },
};

export const STATE_COLORS = {
  idle: "#4cc9ff",
  listening: "#3dffd0",
  thinking: "#a77bff",
  executing: "#ffc857",
  speaking: "#6aa8ff",
  error: "#ff7a45",
} as const;
