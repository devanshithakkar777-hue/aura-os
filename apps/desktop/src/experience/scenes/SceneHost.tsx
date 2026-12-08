import { lazy, Suspense, useCallback, useEffect, useRef, useState } from "react";
import { Canvas } from "@react-three/fiber";
import { OrbitControls, PerformanceMonitor } from "@react-three/drei";
import { Bloom, EffectComposer, Vignette } from "@react-three/postprocessing";
import { useAura } from "../../lib/store";
import { useExperience } from "../ExperienceProvider";
import { BACKGROUND_FPS, INFERENCE_FPS, QUALITY, stepQuality } from "../quality";
import { CameraRig, ContextGuard, FpsProbe, FrameCap, HOME_CAMERA } from "./infra";
import { FallbackCore, SceneBoundary, webglAvailable } from "./SceneBoundary";

// Environments load lazily: a screen's scene code is fetched the first time it is needed.
const CoreEnvironment = lazy(() => import("./core/CoreEnvironment").then((m) => ({ default: m.CoreEnvironment })));

const MAX_CONTEXT_RECOVERIES = 3;
const LEAVE_MS = 700;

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
  const home = aura.screen === "command";
  const [step, setStep] = useState(0);
  const quality = xp.experience.autoAdapt ? stepQuality(xp.experience.quality, step) : xp.experience.quality;
  const q = QUALITY[quality];
  const transitions = xp.experience.transitions && !xp.reducedMotion;

  // keep rendering briefly after leaving the Core so the exit transition plays, then suspend
  const [leaving, setLeaving] = useState(false);
  const prevHome = useRef(home);
  useEffect(() => {
    if (prevHome.current && !home) {
      setLeaving(true);
      const id = window.setTimeout(() => setLeaving(false), transitions ? LEAVE_MS : 50);
      prevHome.current = home;
      return () => window.clearTimeout(id);
    }
    prevHome.current = home;
  }, [home, transitions]);

  // frame policy: full rate on the Core; capped while local inference runs or the window is in the
  // background; suspended when hidden or on another screen
  const active = (home || leaving) && !win.hidden;
  const cap = !active ? 0 : xp.inferenceBusy && xp.experience.yieldToInference ? INFERENCE_FPS : !win.focused ? BACKGROUND_FPS : null;
  const frameloop = cap === null ? "always" : "demand";

  return (
    <Canvas className="!absolute inset-0" frameloop={frameloop} dpr={q.dpr} camera={{ position: HOME_CAMERA.toArray(), fov: 48 }}
      gl={{ antialias: q.antialias, powerPreference: quality === "performance" ? "low-power" : "high-performance" }}
      aria-hidden>
      <ContextGuard onLost={onLost} onRestored={onRestored} />
      {cap !== null && cap > 0 && <FrameCap fps={cap} />}
      {xp.experience.showFps && <FpsProbe />}
      {xp.experience.autoAdapt && frameloop === "always" && (
        <PerformanceMonitor flipflops={3} onDecline={() => setStep((s) => Math.max(-2, s - 1))}
          onIncline={() => setStep((s) => Math.min(0, s + 1))} onFallback={() => setStep(-2)} />
      )}
      <fog attach="fog" args={["#070726", 10, 24]} />
      <ambientLight intensity={0.25} />
      <Suspense fallback={null}>
        <CoreEnvironment q={q} home={home} />
      </Suspense>
      <OrbitControls makeDefault enablePan={false} minDistance={4} maxDistance={18} maxPolarAngle={Math.PI * 0.56}
        target={[0, 0.2, 0]} enabled={home} enableDamping />
      <CameraRig home={home} enabled={transitions} />
      {q.bloom && (
        <EffectComposer>
          <Bloom intensity={1.15} luminanceThreshold={0.15} luminanceSmoothing={0.8} mipmapBlur />
          {q.vignette ? <Vignette eskil={false} offset={0.25} darkness={0.75} /> : <></>}
        </EffectComposer>
      )}
      <pointLight position={[0, 4, 4]} intensity={2} color={xp.look.color} />
    </Canvas>
  );
}
