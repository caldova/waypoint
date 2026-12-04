// Presenter logic for the quality story stage, ported from the Alaska "Agent improvements" page: one rung per step,
// then the payoff and what-if slider, then the evidence tables as an appendix. Step, open detail and volume live in
// the URL (`?step=`, `?detail=`, `?volume=`) so review links and screen captures land exactly.

/** Rung steps are named for the rung stages (RungView.stage), so `revealed(step, rung.stage)` works directly. */
export const STEPS = ["build", "optimize", "train", "payoff", "evidence"] as const;
export type StepId = (typeof STEPS)[number];
export const LAST_STEP = STEPS.length - 1;

/** Earlier step names still land on the matching rung. */
const LEGACY_STEPS: Record<string, StepId> = {
  orient: "build",
  baseline: "build",
  optimized: "optimize",
  rft: "train",
};

export function clampStep(step: number): number {
  return Math.min(Math.max(Math.trunc(step), 0), LAST_STEP);
}

export function stepIndex(id: StepId): number {
  return STEPS.indexOf(id);
}

/** `?step=` accepts a step name (or a legacy one) or an index; anything else is the first step. */
export function parseStep(value: string | null | undefined): number {
  if (value == null || value.trim() === "") return 0;
  const name = value.trim();
  const named = (STEPS as readonly string[]).indexOf(LEGACY_STEPS[name] ?? name);
  if (named >= 0) return named;
  const n = Number(name);
  return Number.isFinite(n) ? clampStep(n) : 0;
}

export function revealed(step: number, id: StepId): boolean {
  return step >= stepIndex(id);
}

/** Sections that expand a beat-sized card: a rung header or the payoff's "How it's calculated". */
export const SECTIONS = ["build", "optimize", "train", "payoff"] as const;
export type Section = (typeof SECTIONS)[number];

/** `?detail=` names the one open section; it only counts once its step is revealed, so detail never shows early. */
export function openSection(value: string | null | undefined, step: number): Section | null {
  const id = (value ?? "").trim();
  if (!(SECTIONS as readonly string[]).includes(id)) return null;
  return revealed(step, id as Section) && step < stepIndex("evidence") ? (id as Section) : null;
}

export type KeyTarget = "page" | "control" | "stage-control" | "panel" | "editable";
export type StageKeyAction = "next" | "prev" | "first" | "last" | "close";

/**
 * Presenter keys: clickers send PageDown/PageUp or arrows. Nothing fires in text fields or the slider, and only Escape
 * inside an open detail card. Stage controls (rung headers, step dots) keep the presenter keys; Space still activates
 * them, so it only advances on the page itself.
 */
export function stageKeyAction(key: string, target: KeyTarget): StageKeyAction | null {
  if (target === "editable") return null;
  if (key === "Escape") return "close";
  if (target === "panel") return null;
  if (key === " ") return target === "page" ? "next" : null;
  if (target === "control") return null;
  if (key === "ArrowRight" || key === "PageDown") return "next";
  if (key === "ArrowLeft" || key === "PageUp") return "prev";
  if (key === "Home") return "first";
  if (key === "End") return "last";
  return null;
}

export function stepForAction(action: Exclude<StageKeyAction, "close">, step: number): number {
  if (action === "next") return clampStep(step + 1);
  if (action === "prev") return clampStep(step - 1);
  return action === "first" ? 0 : LAST_STEP;
}

/* ---------- what-if volume ---------- */

/** Stepped log-scale slider: each position is a round monthly review volume from 1K to 2M. */
export const VOLUME_STEPS: readonly number[] = [
  1_000, 2_000, 3_000, 5_000, 7_500, 10_000, 15_000, 20_000, 30_000, 50_000, 75_000, 100_000, 150_000, 200_000,
  300_000, 500_000, 750_000, 1_000_000, 1_500_000, 2_000_000,
];
/** The slider's low end (1K, the per-1K cost unit), so the presenter drags it upward. */
export const VOLUME_DEFAULT = 1_000;

export function sliderToVolume(position: number): number {
  const index = Math.min(Math.max(Math.round(position), 0), VOLUME_STEPS.length - 1);
  return VOLUME_STEPS[index];
}

/** The nearest slider position on a log scale. */
export function volumeToSlider(volume: number): number {
  let best = 0;
  for (let i = 1; i < VOLUME_STEPS.length; i++) {
    if (Math.abs(Math.log(VOLUME_STEPS[i] / volume)) < Math.abs(Math.log(VOLUME_STEPS[best] / volume))) best = i;
  }
  return best;
}

/** `?volume=` snapped to the nearest slider step; anything unparseable gives the default. */
export function volumeFromParam(raw: string | null | undefined): number {
  const value = raw == null ? NaN : Number(raw.replace(/[,_]/g, ""));
  return Number.isFinite(value) && value > 0 ? sliderToVolume(volumeToSlider(value)) : VOLUME_DEFAULT;
}

/** USD per 1,000 reviews from USD per review. */
export const per1k = (perReview: number) => perReview * 1_000;
