import { lazy, Suspense, useCallback, useEffect, useRef, useState } from "react";
import { Canvas } from "@react-three/fiber";
import { OrbitControls, PerformanceMonitor } from "@react-three/drei";
import { Bloom, EffectComposer, Vignette } from "@react-three/postprocessing";
import { useAura } from "../../lib/store";
import { useExperience } from "../ExperienceProvider";
import { BACKGROUND_FPS, INFERENCE_FPS, QUALITY, stepQuality } from "../quality";
import { CameraRig, ContextGuard, FpsProbe, FrameCap, HOME_CAMERA, StageFrame, VIEWS, type ViewId } from "./infra";
import { viewFor } from "./view";
import { FallbackCore, SceneBoundary, webglAvailable } from "./SceneBoundary";

// Environments load lazily: a screen's scene code is fetched the first time it is needed.
const CoreEnvironment = lazy(() => import("./core/CoreEnvironment").then((m) => ({ default: m.CoreEnvironment })));
const OperationsEnvironment = lazy(() => import("./operations/OperationsEnvironment").then((m) => ({ default: m.OperationsEnvironment })));
const KnowledgeEnvironment = lazy(() => import("./knowledge/KnowledgeEnvironment").then((m) => ({ default: m.KnowledgeEnvironment })));
const DigitalEnvironment = lazy(() => import("./digital/DigitalEnvironment").then((m) => ({ default: m.DigitalEnvironment })));
const ForgeEnvironment = lazy(() => import("./forge/ForgeEnvironment").then((m) => ({ default: m.ForgeEnvironment })));
const SimulationEnvironment = lazy(() => import("./simulation/SimulationEnvironment").then((m) => ({ default: m.SimulationEnvironment })));
const TaskDeck = lazy(() => import("./realms/TaskDeck").then((m) => ({ default: m.TaskDeck })));
const MemoryArchive = lazy(() => import("./realms/MemoryArchive").then((m) => ({ default: m.MemoryArchive })));
const ControlVault = lazy(() => import("./realms/ControlVault").then((m) => ({ default: m.ControlVault })));
const EngineRoom = lazy(() => import("./realms/EngineRoom").then((m) => ({ default: m.EngineRoom })));
const ConnectionHub = lazy(() => import("./realms/ConnectionHub").then((m) => ({ default: m.ConnectionHub })));
const Identity = lazy(() => import("./realms/Identity").then((m) => ({ default: m.Identity })));
const DreamObservatory = lazy(() => import("./realms/DreamObservatory").then((m) => ({ default: m.DreamObservatory })));
const IntelligenceEnvironment = lazy(() => import("./intelligence/IntelligenceEnvironment").then((m) => ({ default: m.IntelligenceEnvironment })));

const MAX_CONTEXT_RECOVERIES = 3;
const LEAVE_MS = 550;
const SETTLE_MS = 200;

function useWindowActivity() {
  const [s, set] = useState({ hidden: document.hidden, focused: document.hasFocus() });
  useEffect(() => {
    const on = () => set({ hidden: document.hidden, focused: document.hasFocus() });
    document.addEventListener("visibilitychange", on);
    window.addEventListener("focus", on); window.addEventListener("blur", on);
    return () => { document.removeEventListener("visibilitychange", on); window.removeEventListener("focus", on); window.removeEventListener("blur", on); };
  }, []);
  return s;
}

/**
 * Scene Manager. Hosts one WebGL canvas for the whole app and mounts the current screen's
 * environment from the registry. Only the active environment renders continuously; elsewhere the
 * canvas is suspended (last frame kept) and nothing animates. Recovers from WebGL context loss.
 */
export function AuraScene() {
  const aura = useAura();
  const xp = useExperience();
  const [epoch, setEpoch] = useState(0);
  const [lost, setLost] = useState(false);
  const recoveries = useRef(0);
  const timer = useRef(0);
  const remount = useCallback(() => { window.clearTimeout(timer.current); setLost(false); setEpoch((e) => e + 1); }, []);
  const onLost = useCallback(() => {
    setLost(true);
    recoveries.current += 1;
    window.clearTimeout(timer.current);
    // if the browser doesn't hand the context back quickly, start over with a fresh canvas
    timer.current = window.setTimeout(remount, 2500);
  }, [remount]);
  useEffect(() => () => window.clearTimeout(timer.current), []);

  const fallback = (note?: string) => <FallbackCore state={xp.visual} onClick={() => aura.setChatOpen(true)} note={note} />;
  if (!webglAvailable()) return fallback();
  if (recoveries.current > MAX_CONTEXT_RECOVERIES) return fallback("2D mode: the graphics driver reset several times, so AURA switched to 2D for this session");
  return (
    <SceneBoundary fallback={fallback()}>
      <Scene3D key={epoch} onLost={onLost} onRestored={remount} />
      {lost && <div className="absolute inset-0">{fallback("Restoring 3D graphics…")}</div>}
    </SceneBoundary>
  );
}

function Scene3D({ onLost, onRestored }: { onLost: () => void; onRestored: () => void }) {
  const aura = useAura();
  const xp = useExperience();
  const win = useWindowActivity();
  const [step, setStep] = useState(0);
  const quality = xp.experience.autoAdapt ? stepQuality(xp.experience.quality, step) : xp.experience.quality;
  const q = QUALITY[quality];
  const transitions = xp.experience.transitions && !xp.reducedMotion;

  // environment switching: dive out of the current place, swap, pull back into the next one
  const want = viewFor(aura.screen, xp.experience.listView, true);
  const [shown, setShown] = useState<ViewId>(want);
  const [phase, setPhase] = useState<"idle" | "leaving" | "settling">("idle");
  useEffect(() => {
    if (want === shown) { setPhase("idle"); return; }
    const timers: number[] = [];
    const swap = () => {
      setShown(want); setPhase("settling");
      timers.push(window.setTimeout(() => setPhase("idle"), SETTLE_MS));
    };
    if (transitions) { setPhase("leaving"); timers.push(window.setTimeout(swap, LEAVE_MS)); } else swap();
    return () => timers.forEach((t) => window.clearTimeout(t));
  }, [want]); // eslint-disable-line react-hooks/exhaustive-deps

  // frame policy: full rate in a 3D environment; capped while local inference runs or the window is
  // in the background; suspended behind 2D screens and when hidden
  const active = (shown !== "backdrop" || phase !== "idle") && !win.hidden;
  const cap = !active ? 0 : xp.inferenceBusy && xp.experience.yieldToInference ? INFERENCE_FPS : !win.focused ? BACKGROUND_FPS : null;
  const frameloop = cap === null ? "always" : "demand";
  const preset = VIEWS[shown];
  const interactive = shown !== "backdrop" && phase === "idle";

  return (
    <div className="absolute inset-0" data-aura-view={shown}>
    <Canvas className="!absolute inset-0" frameloop={frameloop} dpr={q.dpr} camera={{ position: (shown === "core" ? HOME_CAMERA : preset.pos).toArray(), fov: 48 }}
      gl={{ antialias: q.antialias, powerPreference: quality === "performance" ? "low-power" : "high-performance" }}
      aria-hidden>
      <ContextGuard onLost={onLost} onRestored={onRestored} />
      {cap !== null && cap > 0 && <FrameCap fps={cap} />}
      {xp.experience.showFps && <FpsProbe />}
      {xp.experience.autoAdapt && frameloop === "always" && (
        <PerformanceMonitor flipflops={3} onDecline={() => setStep((s) => Math.max(-2, s - 1))}
          onIncline={() => setStep((s) => Math.min(0, s + 1))} onFallback={() => setStep(-2)} />
      )}
      <fog attach="fog" args={["#070726", preset.fog[0], preset.fog[1]]} />
      <ambientLight intensity={0.25} />
      <Suspense fallback={null}>
        {(shown === "core" || shown === "backdrop") && <CoreEnvironment q={q} home={shown === "core"} />}
        {shown === "operations" && <OperationsEnvironment q={q} />}
        {shown === "intelligence" && <IntelligenceEnvironment q={q} />}
        {shown === "knowledge" && <KnowledgeEnvironment q={q} />}
        {shown === "digital-env" && <DigitalEnvironment q={q} />}
        {shown === "forge" && <ForgeEnvironment q={q} />}
        {shown === "simulation" && <SimulationEnvironment q={q} />}
        {shown === "tasks" && <TaskDeck q={q} />}
        {shown === "archive" && <MemoryArchive q={q} />}
        {shown === "vault" && <ControlVault q={q} />}
        {shown === "engine-room" && <EngineRoom q={q} />}
        {shown === "hub" && <ConnectionHub q={q} />}
        {shown === "identity" && <Identity q={q} />}
        {shown === "dream" && <DreamObservatory q={q} />}
      </Suspense>
      <OrbitControls makeDefault enablePan={false} minDistance={4} maxDistance={shown === "operations" ? 28 : 20} maxPolarAngle={Math.PI * 0.56}
        target={preset.target.toArray()} enabled={interactive} enableDamping />
      <StageFrame enabled={shown !== "core" && shown !== "backdrop"} />
      <CameraRig view={shown} leaving={phase === "leaving"} enabled={transitions} />
      {q.bloom && (
        <EffectComposer>
          <Bloom intensity={1.15} luminanceThreshold={0.15} luminanceSmoothing={0.8} mipmapBlur />
          {q.vignette ? <Vignette eskil={false} offset={0.25} darkness={0.75} /> : <></>}
        </EffectComposer>
      )}
      <pointLight position={[0, 4, 4]} intensity={2} color={xp.look.color} />
    </Canvas>
    </div>
  );
}
