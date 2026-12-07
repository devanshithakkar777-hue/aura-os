import { useEffect, useMemo, useRef, type MutableRefObject } from "react";
import { useFrame } from "@react-three/fiber";
import * as THREE from "three";
import gsap from "gsap";
import { coreFragment, coreVertex } from "./shaders";
import { STATE_COLORS } from "../../lib/agentMeta";
import type { CoreState } from "../../lib/types";

const STATE_AMP: Record<CoreState, number> = {
  idle: 0.07, listening: 0.12, thinking: 0.16, executing: 0.14, speaking: 0.1, error: 0.2,
};

interface Props {
  state: CoreState;
  levelRef: MutableRefObject<number>;
  reduced: boolean;
  onClick: () => void;
}

/** The living AI core. Reacts to AURA's state and to live microphone / speech levels. */
export function AuraCore({ state, levelRef, reduced, onClick }: Props) {
  const group = useRef<THREE.Group>(null);
  const shell = useRef<THREE.Mesh>(null);
  const inner = useRef<THREE.Mesh>(null);
  const uniforms = useMemo(() => ({
    uTime: { value: 0 },
    uAmp: { value: STATE_AMP.idle },
    uLevel: { value: 0 },
    uPulse: { value: 0 },
    uFlicker: { value: 0 },
    uColor: { value: new THREE.Color(STATE_COLORS.idle) },
    uColor2: { value: new THREE.Color("#1b2bff") },
  }), []);

  // GSAP tweens between states so transitions feel organic rather than snapping.
  useEffect(() => {
    const target = new THREE.Color(STATE_COLORS[state]);
    gsap.to(uniforms.uColor.value, { r: target.r, g: target.g, b: target.b, duration: 0.8, ease: "power2.out" });
    gsap.to(uniforms.uAmp, { value: STATE_AMP[state], duration: 0.9, ease: "sine.inOut" });
    gsap.to(uniforms.uFlicker, { value: state === "error" ? 0.35 : 0, duration: 0.3 });
    if (state === "executing") gsap.fromTo(uniforms.uPulse, { value: 1 }, { value: 0, duration: 1.4, ease: "expo.out" });
  }, [state, uniforms]);

  useFrame((_, dt) => {
    const t = (uniforms.uTime.value += dt);
    const level = levelRef.current;
    uniforms.uLevel.value += (level - uniforms.uLevel.value) * 0.25;
    if (state === "speaking") uniforms.uPulse.value = uniforms.uLevel.value * 0.8;
    const breathe = 1 + Math.sin(t * (state === "idle" ? 0.9 : 1.6)) * 0.025;
    const spin = state === "thinking" ? 0.9 : state === "executing" ? 0.6 : 0.15;
    if (group.current) {
      group.current.scale.setScalar(breathe + uniforms.uLevel.value * 0.12);
      group.current.rotation.y += dt * spin;
    }
    if (inner.current) inner.current.rotation.x -= dt * spin * 0.7;
  });

  const detail = reduced ? 24 : 64;
  return (
    <group ref={group} onClick={(e) => { e.stopPropagation(); onClick(); }}
      onPointerOver={() => (document.body.style.cursor = "pointer")}
      onPointerOut={() => (document.body.style.cursor = "")}>
      <mesh ref={shell}>
        <icosahedronGeometry args={[1.15, detail]} />
        <shaderMaterial vertexShader={coreVertex} fragmentShader={coreFragment} uniforms={uniforms}
          transparent depthWrite={false} blending={THREE.AdditiveBlending} />
      </mesh>
      <mesh ref={inner}>
        <icosahedronGeometry args={[0.62, 1]} />
        <meshBasicMaterial color={STATE_COLORS[state]} wireframe transparent opacity={0.35} />
      </mesh>
      <mesh>
        <sphereGeometry args={[0.38, 32, 32]} />
        <meshBasicMaterial color="#ffffff" transparent opacity={0.85} />
      </mesh>
      <pointLight color={STATE_COLORS[state]} intensity={6} distance={9} />
    </group>
  );
}
