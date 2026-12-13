import { useMemo, useRef, useState } from "react";
import { useFrame } from "@react-three/fiber";
import { Stars } from "@react-three/drei";
import * as THREE from "three";
import { useAura } from "../../../lib/store";
import { auraEvents } from "../../events";
import { useExperience } from "../../ExperienceProvider";
import type { QualityProfile } from "../../quality";
import { Caption, Empty, Label, pointer } from "./common";
import { layoutTasks, type TaskNode } from "./layout";

const LANE_LABEL = ["To do", "Doing", "Done"];
const LANE_COLOR = ["#7c9cff", "#ffc857", "#34d399"];
const localDate = () => new Date().toLocaleDateString("en-CA");

/** Tasks: the Task Deck. Three lanes of glass cards; colour = priority, a red edge = overdue, done cards settle and dim. */
export function TaskDeck({ q }: { q: QualityProfile }) {
  const a = useAura();
  const reduced = useExperience().reducedMotion;
  const nodes = useMemo(() => layoutTasks(a.tasks, localDate()), [a.tasks]);
  const counts = [0, 1, 2].map((l) => a.tasks.filter((t) => t.status === ["todo", "in_progress", "done"][l]).length);
  return (
    <>
      <Stars radius={60} depth={40} count={Math.round(q.stars * 0.5)} factor={2.4} fade speed={reduced ? 0 : 0.2} />
      {[0, 1, 2].map((l) => (
        <group key={l} position={[(l - 1) * 2.3, 0, 0]}>
          <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, 0, -0.6]}>
            <planeGeometry args={[1.9, 5.4]} />
            <meshBasicMaterial color={LANE_COLOR[l]} transparent opacity={0.06} />
          </mesh>
          <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, 0.005, 2.05]}>
            <planeGeometry args={[1.9, 0.04]} />
            <meshBasicMaterial color={LANE_COLOR[l]} toneMapped={false} />
          </mesh>
          {q.labels && <Caption at={[0, 0.1, 2.5]} color={LANE_COLOR[l]}>{LANE_LABEL[l]} · {counts[l]}</Caption>}
        </group>
      ))}
      {nodes.map((n) => <TaskCard key={n.task.id} n={n} reduced={reduced} labels={q.labels} />)}
      {!nodes.length && <Empty>No tasks yet. Add one on the right, or ask AURA in chat.</Empty>}
    </>
  );
}

function TaskCard({ n, reduced, labels }: { n: TaskNode; reduced: boolean; labels: boolean }) {
  const ref = useRef<THREE.Group>(null);
  const [hover, setHover] = useState(false);
  const done = n.lane === 2, doing = n.lane === 1;
  useFrame((s) => {
    if (!ref.current) return;
    const t = s.clock.elapsedTime;
    ref.current.position.y = n.pos[1] + (doing && !reduced ? Math.sin(t * 2 + n.pos[2]) * 0.04 : 0) + (hover ? 0.12 : 0);
  });
  return (
    <group ref={ref} position={n.pos} rotation={[-0.5, 0, 0]}
      onClick={(e) => { e.stopPropagation(); auraEvents.emit("ui.select"); }}
      onPointerOver={(e) => { e.stopPropagation(); setHover(true); pointer.over(); }}
      onPointerOut={() => { setHover(false); pointer.out(); }}>
      <mesh>
        <boxGeometry args={[1.6, 0.04, 0.3]} />
        <meshStandardMaterial color="#141a3a" emissive={n.color} emissiveIntensity={done ? 0.08 : doing ? 0.45 : 0.25} transparent opacity={done ? 0.5 : 0.9} />
      </mesh>
      <mesh position={[-0.77, 0.025, 0]}>
        <boxGeometry args={[0.05, 0.02, 0.3]} />
        <meshBasicMaterial color={n.overdue ? "#ff3b5c" : n.color} toneMapped={false} />
      </mesh>
      <Label at={[0, 0.25, 0]} color={n.color} show={labels && hover}>
        <div className="max-w-[220px] truncate text-white">{n.task.title}</div>
        <div style={{ color: n.color }}>{n.task.priority} priority{n.task.due_date ? ` · due ${n.task.due_date}` : ""}{n.overdue ? " · overdue" : ""}</div>
      </Label>
    </group>
  );
}
