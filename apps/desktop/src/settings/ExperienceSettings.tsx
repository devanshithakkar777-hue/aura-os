import { useExperience } from "../experience/ExperienceProvider";
import type { MotionPref, Quality } from "../experience/settings";

function Seg<T extends string>({ value, options, onChange, label }: { value: T; options: [T, string, string][]; onChange: (v: T) => void; label: string }) {
  return (
    <div className="seg" role="group" aria-label={label}>
      {options.map(([v, l, t]) => <button key={v} type="button" title={t} aria-pressed={value === v} onClick={() => onChange(v)}>{l}</button>)}
    </div>
  );
}

/** Visual quality, motion and performance. */
export function ExperienceSettings() {
  const xp = useExperience();
  const e = xp.experience;
  return (
    <div className="space-y-2.5">
      <div>
        <div className="mb-1 text-[12px] text-slate-300">3D quality</div>
        <Seg<Quality> label="3D quality" value={e.quality} onChange={(quality) => xp.setExperience({ quality })} options={[
          ["performance", "Performance", "No bloom, fewer particles, 1x resolution. Lowest GPU use."],
          ["balanced", "Balanced", "Bloom and moderate particles. Recommended."],
          ["immersive", "Immersive", "Full particles, data streams and resolution."],
        ]} />
      </div>
      <div>
        <div className="mb-1 text-[12px] text-slate-300">Motion</div>
        <Seg<MotionPref> label="Motion" value={e.motion} onChange={(motion) => xp.setExperience({ motion })} options={[
          ["system", "Follow Windows", "Uses Windows Settings > Accessibility > Visual effects > Animation effects"],
          ["reduced", "Reduced", "Slow, minimal motion. No camera moves or flicker."],
          ["full", "Full", "All animation, even if Windows animation effects are off."],
        ]} />
        <div className="mt-1 text-[11px] text-slate-500">Now: {xp.reducedMotion ? "reduced motion" : "full motion"}.</div>
      </div>
      <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={e.yieldToInference}
        onChange={(ev) => xp.setExperience({ yieldToInference: ev.target.checked })} /> Give the GPU to the local model while it works (3D drops to 30 fps)</label>
      <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={e.autoAdapt}
        onChange={(ev) => xp.setExperience({ autoAdapt: ev.target.checked })} /> Lower quality automatically if the frame rate drops</label>
      <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={e.transitions}
        onChange={(ev) => xp.setExperience({ transitions: ev.target.checked })} /> Camera transitions when entering and leaving the Core</label>
      <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={e.showFps}
        onChange={(ev) => xp.setExperience({ showFps: ev.target.checked })} /> Show the measured frame rate</label>
    </div>
  );
}
