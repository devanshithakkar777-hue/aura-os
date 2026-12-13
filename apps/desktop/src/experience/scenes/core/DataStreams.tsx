import { useMemo, useRef } from "react";
import { useFrame } from "@react-three/fiber";
import * as THREE from "three";
import { STATE_LOOK, type VisualState } from "../../coreState";

const vert = /* glsl */ `
uniform float uTime;
uniform float uSpeed;
attribute vec3 seed;      // x: angle, y: radius, z: phase
varying float vFade;
void main(){
  float k = fract(seed.z + uTime * uSpeed);           // 0 at the pedestal, 1 at the core
  float ang = seed.x + k * 2.6;                        // spiral inward
  float r = mix(seed.y, 0.25, k * k);
  vec3 p = vec3(cos(ang) * r, mix(-0.85, 0.45, k), sin(ang) * r);
  vFade = sin(k * 3.14159);
  vec4 mv = modelViewMatrix * vec4(p, 1.0);
  gl_PointSize = (2.0 + 3.0 * vFade) * (6.0 / -mv.z);
  gl_Position = projectionMatrix * mv;
}`;
const frag = /* glsl */ `
uniform vec3 uColor;
uniform float uOpacity;
varying float vFade;
void main(){
  vec2 c = gl_PointCoord - 0.5;
  float d = smoothstep(0.5, 0.0, length(c));
  gl_FragColor = vec4(uColor, d * vFade * uOpacity);
}`;

/**
 * Data streams: particles rising from the pedestal and spiralling into the core while AURA is
 * actually doing work (planning, executing, thinking). Animated entirely on the GPU.
 */
export function DataStreams({ state, count, reduced }: { state: VisualState; count: number; reduced: boolean }) {
  const pts = useRef<THREE.Points>(null);
  const geo = useMemo(() => {
    const g = new THREE.BufferGeometry();
    const seed = new Float32Array(count * 3);
    for (let i = 0; i < count; i++) seed.set([Math.random() * Math.PI * 2, 1.0 + Math.random() * 0.45, Math.random()], i * 3);
    g.setAttribute("seed", new THREE.BufferAttribute(seed, 3));
    g.setAttribute("position", new THREE.BufferAttribute(new Float32Array(count * 3), 3));
    g.boundingSphere = new THREE.Sphere(new THREE.Vector3(0, 0, 0), 3);
    return g;
  }, [count]);
  const uniforms = useMemo(() => ({
    uTime: { value: 0 }, uSpeed: { value: 1 }, uOpacity: { value: 0 }, uColor: { value: new THREE.Color(STATE_LOOK.executing.color) },
  }), []);
  const tmp = useMemo(() => new THREE.Color(), []);
  useFrame((_, dt) => {
    const want = state === "executing" ? 0.9 : state === "planning" ? 0.6 : state === "thinking" ? 0.3 : 0;
    uniforms.uOpacity.value += (want - uniforms.uOpacity.value) * 0.05;
    const speed = (state === "executing" ? 0.35 : 0.2) * (reduced ? 0.3 : 1);
    uniforms.uTime.value += Math.min(dt, 0.1) * speed;
    uniforms.uColor.value.lerp(tmp.set(STATE_LOOK[state].color), 0.05);
    if (pts.current) pts.current.visible = uniforms.uOpacity.value > 0.01;
  });
  if (count <= 0) return null;
  return (
    <points ref={pts} geometry={geo} visible={false}>
      <shaderMaterial vertexShader={vert} fragmentShader={frag} uniforms={uniforms} transparent depthWrite={false}
        blending={THREE.AdditiveBlending} />
    </points>
  );
}
