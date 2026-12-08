import { useEffect, useMemo, useRef, type MutableRefObject } from "react";
import { useFrame } from "@react-three/fiber";
import * as THREE from "three";
import gsap from "gsap";
import { coreFragment, coreVertex } from "./shaders";
import { STATE_LOOK, type VisualState } from "../../coreState";

interface Props {
  state: VisualState;
  levelRef: MutableRefObject<number>;   // live microphone / speech level (0..1)
  reduced: boolean;                     // reduced motion
  detail: number;
  onClick: () => void;
}

/**
 * The living intelligence core. Colour, surface flow, rotation and pulses follow AURA's real state;
 * the surface also swells with the live microphone and speech level.
 */
export function AuraCore({ state, levelRef, reduced, detail, onClick }: Props) {
  const group = useRef<THREE.Group>(null);
  const inner = useRef<THREE.Mesh>(null);
  const innerMat = useRef<THREE.MeshBasicMaterial>(null);
  const heart = useRef<THREE.MeshBasicMaterial>(null);
  const light = useRef<THREE.PointLight>(null);
  const look = STATE_LOOK[state];
  const uniforms = useMemo(() => ({
    uTime: { value: 0 }, uFlow: { value: 0 },
    uAmp: { value: STATE_LOOK.idle.amp }, uLevel: { value: 0 }, uPulse: { value: 0 }, uFlicker: { value: 0 },
    uColor: { value: new THREE.Color(STATE_LOOK.idle.color) }, uColor2: { value: new THREE.Color(STATE_LOOK.idle.color2) },
  }), []);
  const speed = useRef({ noise: look.noiseSpeed, spin: look.spin });

  // Tween between states so changes feel organic rather than snapping.
  useEffect(() => {
    const c = new THREE.Color(look.color), c2 = new THREE.Color(look.color2);
    const d = reduced ? 0.2 : 0.8;
    gsap.to(uniforms.uColor.value, { r: c.r, g: c.g, b: c.b, duration: d, ease: "power2.out" });
    gsap.to(uniforms.uColor2.value, { r: c2.r, g: c2.g, b: c2.b, duration: d, ease: "power2.out" });
    gsap.to(uniforms.uAmp, { value: reduced ? look.amp * 0.6 : look.amp, duration: d + 0.1, ease: "sine.inOut" });
    gsap.to(uniforms.uFlicker, { value: reduced ? 0 : look.flicker, duration: 0.3 });
    gsap.to(speed.current, { noise: look.noiseSpeed, spin: look.spin, duration: 1.2, ease: "sine.inOut" });
    if (state === "completed" || state === "executing") {
      gsap.fromTo(uniforms.uPulse, { value: state === "completed" ? 1.2 : 0.8 }, { value: 0, duration: reduced ? 0.4 : 1.6, ease: "expo.out" });
    }
    if (light.current) gsap.to(light.current.color, { r: c.r, g: c.g, b: c.b, duration: d });
  }, [state, look, reduced, uniforms]);

  useFrame((_, rawDt) => {
    const dt = Math.min(rawDt, 0.1);
    const m = reduced ? 0.3 : 1;
    const t = (uniforms.uTime.value += dt);
    uniforms.uFlow.value += dt * speed.current.noise * m;
    uniforms.uLevel.value += (levelRef.current - uniforms.uLevel.value) * 0.25;
    if (state === "speaking") uniforms.uPulse.value = uniforms.uLevel.value * 0.8;
    // breathing: approval breathes slowly and deeply (it is waiting for you), idle gently
    const rate = state === "awaiting_approval" ? 1.4 : state === "idle" ? 0.9 : 1.6;
    const depth = reduced ? 0.008 : state === "awaiting_approval" ? 0.05 : 0.025;
    const breathe = 1 + Math.sin(t * rate) * depth;
    if (group.current) {
      group.current.scale.setScalar(breathe + uniforms.uLevel.value * 0.12);
      group.current.rotation.y += dt * speed.current.spin * m;
    }
    if (inner.current) {
      inner.current.rotation.x -= dt * speed.current.spin * 0.7 * m;
      // planning: the inner lattice expands as the plan takes shape
      const target = state === "planning" ? 1.25 : state === "thinking" ? 1.1 : 1;
      inner.current.scale.lerp(new THREE.Vector3(target, target, target), 0.05);
    }
    if (innerMat.current) {
      const o = state === "planning" ? 0.75 : state === "thinking" ? 0.55 : 0.35;
      innerMat.current.opacity += (o - innerMat.current.opacity) * 0.06;
    }
    if (heart.current) {
      const o = state === "error" ? 0.45 : state === "awaiting_approval" ? 0.55 + Math.sin(t * rate) * (reduced ? 0 : 0.15) : 0.7;
      heart.current.opacity += (o - heart.current.opacity) * 0.1;
    }
  });

  return (
    <group ref={group} onClick={(e) => { e.stopPropagation(); onClick(); }}
      onPointerOver={() => (document.body.style.cursor = "pointer")}
      onPointerOut={() => (document.body.style.cursor = "")}>
      <mesh>
        <icosahedronGeometry args={[1.15, detail]} />
        <shaderMaterial vertexShader={coreVertex} fragmentShader={coreFragment} uniforms={uniforms}
          transparent depthWrite={false} blending={THREE.AdditiveBlending} />
      </mesh>
      <mesh ref={inner}>
        <icosahedronGeometry args={[0.62, 1]} />
        <meshBasicMaterial ref={innerMat} color="#c084fc" wireframe transparent opacity={0.35} />
      </mesh>
      <mesh>
        <sphereGeometry args={[0.38, 32, 32]} />
        <meshBasicMaterial ref={heart} color="#efe6ff" transparent opacity={0.7} />
      </mesh>
      <pointLight ref={light} color={STATE_LOOK.idle.color} intensity={6} distance={9} />
    </group>
  );
}
