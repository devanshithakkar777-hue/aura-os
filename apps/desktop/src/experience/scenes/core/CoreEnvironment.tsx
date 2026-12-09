import { useMemo } from "react";
import { Sparkles, Stars } from "@react-three/drei";
import { AuraCore } from "./AuraCore";
import { AgentConstellation } from "./AgentConstellation";
import { DataStreams } from "./DataStreams";
import { HoloCards } from "./HoloCards";
import { MissionOrbits } from "./MissionOrbits";
import { Pedestal } from "./Pedestal";
import { EnergyFlow, Gyro, ListeningRings, NeuralParticles, StateHalo } from "./StateEffects";
import { ACTIVE } from "../../../command/actions";
import { DASHBOARDS } from "../../../lib/agentMeta";
import { useAura } from "../../../lib/store";
import { useExperience } from "../../ExperienceProvider";
import type { QualityProfile } from "../../quality";

/**
 * AURA Home: The Core. The intelligence core on its pedestal, live mission orbits, data streams,
 * the agent halo and the mission cards. Every moving part is driven by real state.
 */
export function CoreEnvironment({ q, home }: { q: QualityProfile; home: boolean }) {
  const aura = useAura();
  const xp = useExperience();
  const state = xp.visual;
  const reduced = xp.reducedMotion;
  const dash = DASHBOARDS[aura.dashboard];
  const visible = useMemo(() => (dash.agents ? new Set(dash.agents) : null), [dash]);
  const active = useMemo(() => aura.missions.filter((m) => ACTIVE.has(m.status)), [aura.missions]);
  const busy = useMemo(() => new Set(active.map((m) => m.kind as string)), [active]);
  const counts = useMemo(() => aura.missions.reduce<Record<string, number>>((acc, m) => {
    if (m.status === "completed") acc[m.kind] = (acc[m.kind] ?? 0) + 1; return acc; }, {}), [aura.missions]);
  const progress = active.length ? active.reduce((s, m) => s + m.progress, 0) / active.length : null;
  const openMission = (id: string) => { aura.setFocusMission(id); aura.setScreen("missions"); };

  return (
    <>
      <Stars radius={60} depth={40} count={q.stars} factor={3} fade speed={reduced ? 0 : 0.6} />
      {q.sparkles > 0 && <Sparkles count={q.sparkles} scale={[14, 6, 14]} size={2} speed={reduced ? 0.05 : 0.3} color={dash.hue} opacity={0.5} />}
      <gridHelper args={[40, 40, dash.hue, "#1a1450"]} position={[0, -1.85, 0]} />
      <group position={[0, 0.45, 0]}>
        <AuraCore state={state} levelRef={aura.levelRef} reduced={reduced} detail={q.detail} onClick={() => aura.setChatOpen(true)} />
        <ListeningRings active={state === "listening"} levelRef={aura.levelRef} />
        <Gyro state={state} reduced={reduced} />
        <StateHalo state={state} reduced={reduced} />
        <MissionOrbits missions={active} reduced={reduced} onOpen={openMission} />
      </group>
      <DataStreams state={state} count={q.streams} reduced={reduced} />
      <Pedestal state={state} progress={progress} reduced={reduced} lowDetail={q.detail < 48} />
      {home && <HoloCards busy={busy} counts={counts} onPick={(kind) => aura.setComposer({ kind, objective: "" })} />}
      <NeuralParticles state={state} count={q.particles} reduced={reduced} />
      <EnergyFlow active={state === "executing"} reduced={reduced} />
      <AgentConstellation halo agents={aura.agents} route={aura.route} visible={visible} selected={aura.selectedAgent}
        onSelect={aura.setSelectedAgent} reduced={!q.labels} />
    </>
  );
}
