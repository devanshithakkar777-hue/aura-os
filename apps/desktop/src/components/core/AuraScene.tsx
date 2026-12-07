import { Suspense, useMemo } from "react";
import { Canvas } from "@react-three/fiber";
import { OrbitControls, Sparkles, Stars } from "@react-three/drei";
import { Bloom, EffectComposer, Vignette } from "@react-three/postprocessing";
import { AuraCore } from "./AuraCore";
import { AgentConstellation } from "./AgentConstellation";
import { EnergyFlow, ListeningRings, NeuralParticles } from "./StateEffects";
import { DASHBOARDS, STATE_COLORS } from "../../lib/agentMeta";
import { displayState, useAura } from "../../lib/store";
import { Pedestal } from "../../command/Pedestal";
import { HoloCards } from "../../command/HoloCards";
import { ACTIVE } from "../../command/actions";
import { FallbackCore, SceneBoundary, webglAvailable } from "./SceneBoundary";

/** Real-time 3D command centre. Drag to rotate, scroll to zoom, click the core to talk. */
export function AuraScene() {
  const aura = useAura();
  const state = displayState(aura);
  const fallback = <FallbackCore state={state} onClick={() => aura.setChatOpen(true)} />;
  if (!webglAvailable()) return fallback;
  return <SceneBoundary fallback={fallback}><Scene3D /></SceneBoundary>;
}

function Scene3D() {
  const aura = useAura();
  const reduced = aura.settings.reducedEffects;
  const dash = DASHBOARDS[aura.dashboard];
  const visible = useMemo(() => (dash.agents ? new Set(dash.agents) : null), [dash]);
  const state = displayState(aura);
  const home = aura.screen === "command";
  const active = aura.missions.filter((m) => ACTIVE.has(m.status));
  const busy = useMemo(() => new Set(active.map((m) => m.kind as string)), [active]);
  const counts = useMemo(() => aura.missions.reduce<Record<string, number>>((acc, m) => {
    if (m.status === "completed") acc[m.kind] = (acc[m.kind] ?? 0) + 1; return acc; }, {}), [aura.missions]);
  const progress = active.length ? active.reduce((s, m) => s + m.progress, 0) / active.length : null;

  return (
    <Canvas className="!absolute inset-0" dpr={reduced ? 1 : [1, 1.75]} camera={{ position: [0, 2.3, 10.4], fov: 48 }}
      gl={{ antialias: !reduced, powerPreference: reduced ? "low-power" : "high-performance" }}>
      <color attach="background" args={["#03040b"]} />
      <fog attach="fog" args={["#03040b", 9, 22]} />
      <ambientLight intensity={0.25} />
      <Suspense fallback={null}>
        <Stars radius={60} depth={40} count={reduced ? 1200 : 5000} factor={3} fade speed={0.6} />
        {!reduced && <Sparkles count={120} scale={[14, 6, 14]} size={2} speed={0.3} color={dash.hue} opacity={0.5} />}
        <gridHelper args={[40, 40, dash.hue, "#0d1630"]} position={[0, -1.85, 0]} />
        <group position={[0, 0.45, 0]}>
          <AuraCore state={state} levelRef={aura.levelRef} reduced={reduced} onClick={() => aura.setChatOpen(true)} />
          <ListeningRings active={state === "listening"} levelRef={aura.levelRef} />
        </group>
        <Pedestal state={state} progress={progress} reduced={reduced} />
        {home && <HoloCards busy={busy} counts={counts} onPick={(kind) => aura.setComposer({ kind, objective: "" })} />}
        <NeuralParticles state={state} count={reduced ? 400 : 1600} />
        <EnergyFlow active={state === "executing"} />
        <AgentConstellation halo agents={aura.agents} route={aura.route} visible={visible} selected={aura.selectedAgent}
          onSelect={aura.setSelectedAgent} reduced={reduced} />
      </Suspense>
      <OrbitControls enablePan={false} minDistance={6} maxDistance={15} maxPolarAngle={Math.PI * 0.56} target={[0, 0.2, 0]}
        autoRotate={!reduced && state === "idle" && !home} autoRotateSpeed={0.25} enableDamping />
      {!reduced && (
        <EffectComposer>
          <Bloom intensity={1.15} luminanceThreshold={0.15} luminanceSmoothing={0.8} mipmapBlur />
          <Vignette eskil={false} offset={0.25} darkness={0.75} />
        </EffectComposer>
      )}
      <pointLight position={[0, 4, 4]} intensity={2} color={STATE_COLORS[state]} />
    </Canvas>
  );
}
