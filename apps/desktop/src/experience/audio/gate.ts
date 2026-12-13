import type { AudioSettings } from "../settings";
import { baseProfile } from "../settings";
import type { SoundDef, Tier } from "./sounds";

const TIERS_FOR: Record<string, Tier[]> = {
  dry: ["essential"], rich: ["essential", "standard"], spatial: ["essential", "standard", "rich"],
};

export interface GateContext { focused: boolean; now: number; lastPlayed: number | undefined }

/** Why a sound does or doesn't play. Pure, so the rules are unit-tested. */
export function gate(def: SoundDef, s: AudioSettings, c: GateContext): { play: boolean; reason: string } {
  if (!s.enabled) return { play: false, reason: "sound off" };
  if (s.muteAll) return { play: false, reason: "muted" };
  if (!s.categories[def.category]) return { play: false, reason: `${def.category} sounds off` };
  const tiers = TIERS_FOR[baseProfile(s).richness];
  if (!tiers.includes(def.tier)) return { play: false, reason: "not in this profile" };
  if (def.id === "ui.hover" && !s.hover) return { play: false, reason: "hover sounds off" };
  if (!c.focused && !(def.important && s.alertsWhenUnfocused)) return { play: false, reason: "AURA is in the background" };
  if (c.lastPlayed !== undefined && c.now - c.lastPlayed < def.cooldown) return { play: false, reason: "duplicate" };
  const bus = def.bus === "ui" ? s.volumes.ui : def.bus === "notification" ? s.volumes.notification : s.volumes.voice;
  if (s.volumes.master <= 0 || bus <= 0) return { play: false, reason: "volume is zero" };
  return { play: true, reason: "ok" };
}
