/**
 * Experience and audio settings. Stored in localStorage, which the Tauri WebView keeps across
 * restarts (per Windows user, under %LOCALAPPDATA%\com.aura.desktop\EBWebView).
 */

export type Quality = "performance" | "balanced" | "immersive";
export type MotionPref = "system" | "reduced" | "full";

export interface ExperienceSettings {
  quality: Quality;
  motion: MotionPref;
  /** Lower the frame rate while the local model is generating, so inference keeps the GPU. */
  yieldToInference: boolean;
  /** Step quality down automatically when the frame rate drops. */
  autoAdapt: boolean;
  showFps: boolean;
  /** Short camera move when entering or leaving the Core. Fast navigation is still the default. */
  transitions: boolean;
  /** Screens shown as a plain 2D list instead of their 3D environment. */
  listView: string[];
}

export const SOUND_CATEGORIES = ["navigation", "interaction", "intelligence", "mission", "voice", "notification", "environment"] as const;
export type SoundCategory = (typeof SOUND_CATEGORIES)[number];
export type AmbientLevel = "off" | "subtle" | "rich";
export type BuiltInProfile = "cinematic" | "minimal" | "immersive";
export type Richness = "dry" | "rich" | "spatial";

export interface Volumes { master: number; ui: number; notification: number; ambient: number; voice: number }

export interface CustomProfile {
  id: string; name: string; base: BuiltInProfile;
  categories: Record<SoundCategory, boolean>; ambient: AmbientLevel; volumes: Volumes; hover: boolean;
}

export interface AudioSettings {
  /** Off until you switch it on: AURA never plays sound before you enable it and interact. */
  enabled: boolean;
  muteAll: boolean;
  profile: BuiltInProfile | string;     // a built-in id or a custom profile id
  categories: Record<SoundCategory, boolean>;
  hover: boolean;                       // hover ticks (only where they help)
  ambient: AmbientLevel;
  volumes: Volumes;
  /** Important cues (approval, completion, wake word, errors) still play when AURA is in the background. */
  alertsWhenUnfocused: boolean;
  /** Keep the ambient soundscape playing when AURA is not the focused window. */
  ambientWhenUnfocused: boolean;
  customProfiles: CustomProfile[];
}

export const DEFAULT_VOLUMES: Volumes = { master: 0.8, ui: 0.7, notification: 0.85, ambient: 0.45, voice: 1 };

const ALL_ON: Record<SoundCategory, boolean> = {
  navigation: true, interaction: true, intelligence: true, mission: true, voice: true, notification: true, environment: true,
};

export interface ProfileDef {
  id: BuiltInProfile; label: string; description: string;
  categories: Record<SoundCategory, boolean>; ambient: AmbientLevel; hover: boolean; richness: Richness;
}

export const PROFILES: Record<BuiltInProfile, ProfileDef> = {
  cinematic: {
    id: "cinematic", label: "Cinematic", description: "Distinctive transitions, futuristic activation, rich but restrained effects.",
    categories: { ...ALL_ON }, ambient: "subtle", hover: false, richness: "rich",
  },
  minimal: {
    id: "minimal", label: "Minimal", description: "Clean confirmation sounds, almost no ambient audio.",
    categories: { ...ALL_ON, navigation: false, environment: false }, ambient: "off", hover: false, richness: "dry",
  },
  immersive: {
    id: "immersive", label: "Immersive", description: "Environment soundscapes, spatial atmosphere and richer effects.",
    categories: { ...ALL_ON }, ambient: "rich", hover: true, richness: "spatial",
  },
};

export const DEFAULT_EXPERIENCE: ExperienceSettings = {
  quality: "balanced", motion: "system", yieldToInference: true, autoAdapt: true, showFps: false, transitions: true, listView: [],
};

export const DEFAULT_AUDIO: AudioSettings = {
  enabled: false, muteAll: false, profile: "cinematic", categories: { ...PROFILES.cinematic.categories }, hover: false,
  ambient: PROFILES.cinematic.ambient, volumes: { ...DEFAULT_VOLUMES }, alertsWhenUnfocused: true,
  ambientWhenUnfocused: false, customProfiles: [],
};

const clamp01 = (x: unknown, d: number) => (typeof x === "number" && Number.isFinite(x) ? Math.min(1, Math.max(0, x)) : d);
const oneOf = <T extends string>(x: unknown, opts: readonly T[], d: T): T => (opts.includes(x as T) ? (x as T) : d);
const bool = (x: unknown, d: boolean) => (typeof x === "boolean" ? x : d);

function readJson(key: string): Record<string, unknown> {
  try {
    const v = JSON.parse(localStorage.getItem(key) ?? "{}");
    return v && typeof v === "object" ? v : {};
  } catch { return {}; }
}

/** Reads and validates; a corrupt or old value falls back to defaults field by field. */
export function parseExperience(raw: Record<string, unknown>, legacyReduced?: boolean): ExperienceSettings {
  const d = DEFAULT_EXPERIENCE;
  return {
    // the old "Reduced effects" checkbox maps to Performance quality
    quality: oneOf(raw.quality, ["performance", "balanced", "immersive"] as const, legacyReduced ? "performance" : d.quality),
    motion: oneOf(raw.motion, ["system", "reduced", "full"] as const, d.motion),
    yieldToInference: bool(raw.yieldToInference, d.yieldToInference),
    autoAdapt: bool(raw.autoAdapt, d.autoAdapt),
    showFps: bool(raw.showFps, d.showFps),
    transitions: bool(raw.transitions, d.transitions),
    listView: Array.isArray(raw.listView) ? raw.listView.filter((x): x is string => typeof x === "string").slice(0, 32) : d.listView,
  };
}

export function parseVolumes(raw: unknown): Volumes {
  const r = (raw && typeof raw === "object" ? raw : {}) as Record<string, unknown>;
  const d = DEFAULT_VOLUMES;
  return { master: clamp01(r.master, d.master), ui: clamp01(r.ui, d.ui), notification: clamp01(r.notification, d.notification),
    ambient: clamp01(r.ambient, d.ambient), voice: clamp01(r.voice, d.voice) };
}

function parseCategories(raw: unknown, d: Record<SoundCategory, boolean>): Record<SoundCategory, boolean> {
  const r = (raw && typeof raw === "object" ? raw : {}) as Record<string, unknown>;
  return Object.fromEntries(SOUND_CATEGORIES.map((c) => [c, bool(r[c], d[c])])) as Record<SoundCategory, boolean>;
}

export function parseAudio(raw: Record<string, unknown>): AudioSettings {
  const d = DEFAULT_AUDIO;
  const customs = Array.isArray(raw.customProfiles) ? raw.customProfiles.filter((p): p is Record<string, unknown> =>
    !!p && typeof p === "object" && typeof (p as { id?: unknown }).id === "string" && typeof (p as { name?: unknown }).name === "string")
    .slice(0, 12).map((p): CustomProfile => ({
      id: String(p.id), name: String(p.name).slice(0, 40), base: oneOf(p.base, ["cinematic", "minimal", "immersive"] as const, "cinematic"),
      categories: parseCategories(p.categories, d.categories), ambient: oneOf(p.ambient, ["off", "subtle", "rich"] as const, "subtle"),
      volumes: parseVolumes(p.volumes), hover: bool(p.hover, false),
    })) : [];
  const profileIds = [...Object.keys(PROFILES), ...customs.map((c) => c.id)];
  return {
    enabled: bool(raw.enabled, d.enabled),
    muteAll: bool(raw.muteAll, d.muteAll),
    profile: oneOf(raw.profile as string, profileIds, d.profile as string),
    categories: parseCategories(raw.categories, d.categories),
    hover: bool(raw.hover, d.hover),
    ambient: oneOf(raw.ambient, ["off", "subtle", "rich"] as const, d.ambient),
    volumes: parseVolumes(raw.volumes),
    alertsWhenUnfocused: bool(raw.alertsWhenUnfocused, d.alertsWhenUnfocused),
    ambientWhenUnfocused: bool(raw.ambientWhenUnfocused, d.ambientWhenUnfocused),
    customProfiles: customs,
  };
}

export function loadExperience(): ExperienceSettings {
  const legacy = readJson("aura.settings").reducedEffects === true;
  return parseExperience(readJson("aura.experience"), legacy);
}
export function loadAudio(): AudioSettings { return parseAudio(readJson("aura.audio")); }
export function saveExperience(s: ExperienceSettings) { localStorage.setItem("aura.experience", JSON.stringify(s)); }
export function saveAudio(s: AudioSettings) { localStorage.setItem("aura.audio", JSON.stringify(s)); }

/** The profile's base (built-in) definition, for richness. Custom profiles inherit their base. */
export function baseProfile(s: Pick<AudioSettings, "profile" | "customProfiles">): ProfileDef {
  if (s.profile in PROFILES) return PROFILES[s.profile as BuiltInProfile];
  const c = s.customProfiles.find((p) => p.id === s.profile);
  return PROFILES[c?.base ?? "cinematic"];
}

/** Applying a profile resets categories, ambient and hover to that profile's preset (volumes stay yours). */
export function applyProfile(s: AudioSettings, id: string): AudioSettings {
  if (id in PROFILES) {
    const p = PROFILES[id as BuiltInProfile];
    return { ...s, profile: p.id, categories: { ...p.categories }, ambient: p.ambient, hover: p.hover };
  }
  const c = s.customProfiles.find((p) => p.id === id);
  if (!c) return s;
  return { ...s, profile: c.id, categories: { ...c.categories }, ambient: c.ambient, hover: c.hover, volumes: { ...c.volumes } };
}

/** True when the current toggles no longer match the selected profile's preset. */
export function profileModified(s: AudioSettings): boolean {
  const ref = s.profile in PROFILES ? PROFILES[s.profile as BuiltInProfile] : s.customProfiles.find((p) => p.id === s.profile);
  if (!ref) return false;
  return ref.ambient !== s.ambient || ref.hover !== s.hover || SOUND_CATEGORIES.some((c) => ref.categories[c] !== s.categories[c]);
}
