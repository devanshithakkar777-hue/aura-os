import type { Screen } from "../../lib/types";
import { environmentFor } from "./registry";

/** Which environment the canvas shows. "backdrop" is the Core, frozen and receded, behind 2D screens. */
export type ViewId = "core" | "backdrop" | "operations" | "intelligence" | "knowledge" | "digital-env" | "forge" | "simulation"
  | "tasks" | "archive" | "vault" | "engine-room" | "hub" | "identity" | "dream";
const VIEW_IDS = new Set<string>(["core", "backdrop", "operations", "intelligence", "knowledge", "digital-env", "forge", "simulation", "tasks", "archive", "vault", "engine-room", "hub", "identity", "dream"]);
const isView = (id: string): id is ViewId => VIEW_IDS.has(id);

/**
 * Whether a screen shows its 3D environment ("universe") or the plain 2D list. A screen is in
 * universe view when its environment is built, WebGL works, and the user hasn't chosen the list.
 */
export function universeFor(screen: Screen, listView: string[], webgl: boolean): boolean {
  if (!webgl || environmentFor(screen).status !== "built") return false;
  return screen === "command" || !listView.includes(screen);
}

/** The canvas view for a screen: its own environment, or the receded Core behind a 2D screen. */
export function viewFor(screen: Screen, listView: string[], webgl: boolean): ViewId {
  const id = environmentFor(screen).id;
  return universeFor(screen, listView, webgl) && isView(id) ? id : "backdrop";
}
