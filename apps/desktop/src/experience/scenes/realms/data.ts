/**
 * Data the remaining screens load themselves, shared with their 3D environments. Pages publish what
 * they fetched; scenes only read. Nothing here is fetched or invented by a scene.
 */
import { useEffect } from "react";
import type { ComponentsHealth, Connector, Evolution, Memory, Metrics, Policy, Profile, Suggestion } from "../../../lib/types";
import { sharedValue } from "../selection";

export const memoryData = sharedValue<Memory[]>([]);
export const policyData = sharedValue<Policy[]>([]);
export const connectorData = sharedValue<Connector[]>([]);
export const profileData = sharedValue<Profile | null>(null);
export const evolutionData = sharedValue<{ ev: Evolution | null; history: Suggestion[] }>({ ev: null, history: [] });
export const systemData = sharedValue<{ metrics: Metrics | null; health: ComponentsHealth | null }>({ metrics: null, health: null });

/** Publish a page's loaded value to its scene while the page is open. */
export function usePublish<T>(target: { set: (v: T) => void }, value: T) {
  useEffect(() => { target.set(value); }, [target, value]);
}
