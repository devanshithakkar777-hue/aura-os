/** Knowledge Universe layout. Pure: positions depend only on the entities, so the map is stable. */
import type { Entity, Relation, WorldGraph } from "../../../lib/types";
import type { Vec3 } from "../operations/layout";
import { sharedValue } from "../selection";

export const ENTITY_TYPES: Entity["type"][] = ["person", "project", "goal", "organisation", "place", "skill", "topic"];
export const ENTITY_COLOR: Record<Entity["type"], string> = {
  person: "#38cfff", project: "#e25cff", goal: "#fbbf24", organisation: "#4f7dff", place: "#34d399", skill: "#a78bfa", topic: "#c6bfff",
};

/** The world graph the World Model page loaded, and the entity selected there or in 3D. */
export const worldData = sharedValue<WorldGraph>({ entities: [], relations: [] });
export const worldSelection = sharedValue<string | null>(null);

export interface EntityNode { id: string; pos: Vec3; size: number; color: string; confirmed: boolean; entity: Entity }

/**
 * Each type is its own constellation in a sector around you (the centre). Inside a sector,
 * entities fill a small golden-angle disc ordered by name; more mentions = brighter and bigger.
 */
export function layoutEntities(entities: Entity[]): EntityNode[] {
  const present = ENTITY_TYPES.filter((t) => entities.some((e) => e.type === t));
  const out: EntityNode[] = [];
  present.forEach((type, ti) => {
    const theta = (ti / present.length) * Math.PI * 2 - Math.PI / 2;
    const centre: Vec3 = [Math.cos(theta) * 3.4, Math.sin(ti * 1.9) * 0.9, Math.sin(theta) * 3.4];
    const members = entities.filter((e) => e.type === type).sort((a, b) => a.name.localeCompare(b.name));
    members.forEach((e, i) => {
      const a = i * 2.399963, r = members.length > 1 ? 0.35 + Math.sqrt(i) * 0.42 : 0;
      out.push({
        id: e.id, entity: e, confirmed: e.confirmed, color: ENTITY_COLOR[e.type] ?? "#c6bfff",
        size: 0.1 + Math.min(0.14, Math.log10(1 + (e.mentions ?? 0)) * 0.08),
        pos: [centre[0] + Math.cos(a) * r, centre[1] + Math.sin(a * 0.7) * r * 0.45, centre[2] + Math.sin(a) * r],
      });
    });
  });
  return out;
}

/** Relations with both ends known, and the ids directly linked to the selected entity. */
export function neighbours(selected: string | null, relations: Relation[]): Set<string> {
  const out = new Set<string>();
  if (!selected) return out;
  for (const r of relations) {
    if (r.source_id === selected) out.add(r.target_id);
    if (r.target_id === selected) out.add(r.source_id);
  }
  return out;
}

/** Sector centres for labels. */
export function sectorCentres(nodes: EntityNode[]): { type: string; pos: Vec3; color: string }[] {
  const acc = new Map<string, { s: Vec3; n: number }>();
  for (const n of nodes) {
    const e = acc.get(n.entity.type) ?? { s: [0, 0, 0] as Vec3, n: 0 };
    e.s = [e.s[0] + n.pos[0], e.s[1] + n.pos[1], e.s[2] + n.pos[2]]; e.n += 1; acc.set(n.entity.type, e);
  }
  return [...acc.entries()].map(([type, e]) => ({ type, color: ENTITY_COLOR[type as Entity["type"]], pos: [e.s[0] / e.n, e.s[1] / e.n, e.s[2] / e.n] }));
}
