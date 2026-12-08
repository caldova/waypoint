// The quality story stage, ported from the Alaska "Agent improvements" page: three rungs (Build, Optimize, Train)
// revealed one per step with their pass-rate bar and monthly model cost together, then the payoff band and what-if
// slider. Unrevealed parts keep their space so nothing shifts between steps. Sizes scale with `--u` (see FIT_TO_VIEWPORT
// in the route) so the whole stage fits a 1920×1080 screen without scrolling.
import { useCallback, useEffect, useRef } from "react";
import type { CSSProperties, MouseEvent as ReactMouseEvent } from "react";
import { HiChevronRight, HiOutlineInformationCircle, HiXMark } from "react-icons/hi2";
import { useSearchParams } from "react-router";
import { useTranslation } from "react-i18next";
import {
  costRatio,
  monthlyCost,
  pointsDelta,
  rungById,
  savingsPct,
  type RungView,
  type StoryView,
} from "../../../lib/analystQuality";
import {
  STEPS,
  VOLUME_STEPS,
  openSection,
  parseStep,
  per1k,
  revealed,
  sliderToVolume,
  stageKeyAction,
  stepForAction,
  volumeToSlider,
  type KeyTarget,
  type Section,
} from "../../../lib/qualityStage";
import { useFormat, type Formatters } from "../../i18n/format";
import { confettiBurst, playCheers, preloadCheers, stopCheers } from "./confetti";

/** `px` at 1080 tall, scaled by the page's `--u` so the stage fits shorter viewports. */
const fit = (px: number) => `calc(${px} * var(--u, 1px))`;

/** Tallest possible bar (100 of 100 passed); the axis starts at zero so bar heights are honest. */
const BAR_MAX = 150;
/** Room above the tallest bar for the headline figure. */
const HEADLINE_ROOM = 100;
/** An unrevealed rung's placeholder bar: the same for every rung, so it hints at nothing. */
const PLACEHOLDER = 0.5 * BAR_MAX;
const BAR_W = "min(13rem, 100%)";

const EDITABLE = "input, textarea, select, [contenteditable]";
const INTERACTIVE = "button, summary, a, details, [role='button']";

function keyTarget(target: EventTarget | null): KeyTarget {
  if (!(target instanceof Element)) return "page";
  if (target.closest(EDITABLE)) return "editable";
  if (target.closest("[data-no-advance]")) return "panel";
  if (target.closest("[data-stage-keys]")) return "stage-control";
  if (target.closest(INTERACTIVE)) return "control";
  return "page";
}

/** True when a click belongs to a control or an open card, so it must not also advance the presentation. */
export function isInteractiveTarget(target: EventTarget | null): boolean {
  return keyTarget(target) !== "page";
}

/**
 * Presenter step (`?step=`) and the one open detail card (`?detail=`), both in the URL. Next: → PageDown Space or a click
 * on the stage. Back: ← PageUp. Home/End: the ends. Esc: close the card. `paused` (a lightbox is open) ignores every key.
 */
export function useStepReveal(paused = false) {
  const [params, setParams] = useSearchParams();
  const step = parseStep(params.get("step"));
  const section = openSection(params.get("detail"), step);

  const update = useCallback(
    (fn: (prev: URLSearchParams) => void) =>
      setParams(
        (prev) => {
          const next = new URLSearchParams(prev);
          fn(next);
          return next;
        },
        { replace: true, preventScrollReset: true },
      ),
    [setParams],
  );
  const go = useCallback(
    (target: number) =>
      update((p) => {
        p.set("step", STEPS[target]);
        p.delete("detail");
      }),
    [update],
  );
  const toggle = useCallback(
    (id: Section) => update((p) => (p.get("detail") === id ? p.delete("detail") : p.set("detail", id))),
    [update],
  );
  const close = useCallback(() => update((p) => p.delete("detail")), [update]);

  // Fast clicker presses arrive before the URL re-renders; chain them off the last requested step.
  const latest = useRef(step);
  useEffect(() => {
    latest.current = step;
  }, [step]);

  useEffect(() => {
    if (paused) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.defaultPrevented || e.altKey || e.ctrlKey || e.metaKey || e.shiftKey || e.repeat) return;
      const action = stageKeyAction(e.key, keyTarget(e.target));
      if (action === null) return;
      if (action === "close") {
        if (section === null) return;
        e.preventDefault();
        close();
        return;
      }
      const from = latest.current;
      const target = stepForAction(action, from);
      e.preventDefault();
      if (target === from) return;
      latest.current = target;
      go(target);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [paused, section, go, close]);

  return { step, go, next: () => go(stepForAction("next", latest.current)), section, toggle, close };
}

/* ---------- formatting ---------- */

export const usd2 = (fmt: Formatters, value: number) =>
  fmt.currency(value, "USD", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const usd0 = (fmt: Formatters, value: number) => fmt.currency(value, "USD", { maximumFractionDigits: 0 });
export const compactCount = (fmt: Formatters, value: number) =>
  fmt.number(value, { notation: "compact", maximumFractionDigits: 1 });
/** Per-review token counts. Chinese compact units start at 萬, so zh-TW shows whole grouped numbers instead. */
const tokenCount = (fmt: Formatters, value: number) =>
  fmt.locale === "zh-TW" ? fmt.number(Math.round(value)) : compactCount(fmt, value);
/** Review volumes: below 萬, zh-TW compact notation drops grouping ("1000"), so group explicitly. */
const volumeCount = (fmt: Formatters, value: number) =>
  fmt.locale === "zh-TW" && value < 10_000 ? fmt.number(value) : compactCount(fmt, value);
const compactUsd = (fmt: Formatters, value: number) =>
  fmt.number(value, { style: "currency", currency: "USD", notation: "compact", maximumSignificantDigits: 3 });

/** The payoff figures, from the Optimize and Train rungs (cost) and the Build and Train rungs (points). */
export function payoffFigures(story: StoryView) {
  const build = rungById(story, "baseline");
  const optimize = rungById(story, "optimized");
  const train = rungById(story, "rft");
  return {
    build,
    optimize,
    train,
    savings: savingsPct(optimize, train),
    ratio: costRatio(optimize, train),
    baseSavings: savingsPct(build, train),
    baseRatio: costRatio(build, train),
    points: pointsDelta(build, train),
    vsOptimize: pointsDelta(optimize, train),
  };
}

const reveal = (shown: boolean) => `transition-opacity duration-500 ${shown ? "opacity-100" : "invisible opacity-0"}`;

/* ---------- step dots ---------- */

export function StepDots({ step, onGo }: { step: number; onGo: (step: number) => void }) {
  const { t } = useTranslation("qualityStory");
  return (
    <div className="flex items-center gap-2" role="group" aria-label={t("nav.label")}>
      {STEPS.map((name, i) => (
        <button
          key={name}
          type="button"
          data-stage-keys
          onClick={() => onGo(i)}
          aria-label={t("nav.step", { n: i + 1, name: t(`steps.${name}`) })}
          aria-current={i === step ? "step" : undefined}
          className={`h-2.5 rounded-full transition-all ${i === step ? "w-6 bg-slate-400" : "w-2.5 bg-slate-200 hover:bg-slate-300"}`}
        />
      ))}
    </div>
  );
}

/* ---------- the stage ---------- */

export function Stage(props: {
  story: StoryView;
  step: number;
  section: Section | null;
  volume: number;
  onVolume: (volume: number) => void;
  onNext: () => void;
  onToggle: (id: Section) => void;
  onClose: () => void;
  onEvidence: () => void;
}) {
  const { story, step, section, volume, onVolume, onNext, onToggle, onClose, onEvidence } = props;
  const { t } = useTranslation("qualityStory");
  return (
    <section
      data-testid="stage"
      aria-label={t("stage.aria")}
      onClick={(e) => {
        if (!isInteractiveTarget(e.target)) onNext();
      }}
      className="relative cursor-pointer select-none rounded-xl border border-slate-200 bg-white px-12 pb-3 pt-4 shadow-sm"
    >
      <div className="grid grid-cols-3 gap-10">
        {story.rungs.map((r) => (
          <RungHeader key={r.id} rung={r} shown={revealed(step, r.stage)} open={section === r.stage} onToggle={() => onToggle(r.stage)} />
        ))}
      </div>

      {section !== null ? <DetailCard story={story} section={section} onClose={onClose} /> : null}

      <div className="mt-3">
        <ClimbChart story={story} step={step} />
      </div>
      <div className="mt-5">
        <CostBeats story={story} step={step} volume={volume} />
      </div>
      <div className="mt-5">
        <PayoffBand story={story} step={step} open={section === "payoff"} onToggle={() => onToggle("payoff")} />
      </div>
      <WhatIfStrip story={story} step={step} volume={volume} onVolume={onVolume} onEvidence={onEvidence} />
    </section>
  );
}

/** A rung's stage title, doubling as the disclosure button for its detail card. Hidden (space kept) until revealed. */
function RungHeader({ rung, shown, open, onToggle }: { rung: RungView; shown: boolean; open: boolean; onToggle: () => void }) {
  const { t } = useTranslation("qualityStory");
  return (
    <h2 aria-hidden={!shown} className={reveal(shown)}>
      <button
        type="button"
        data-stage-keys
        aria-expanded={open}
        onClick={onToggle}
        disabled={!shown}
        className="group -mx-2 rounded-md px-2 py-1 text-left hover:bg-slate-50 focus-visible:outline-2 focus-visible:outline-blue-500"
      >
        <span className="flex items-center gap-2 text-2xl font-semibold text-slate-900">
          {t(`stage.${rung.stage}.title`)}
          <HiChevronRight
            className={`text-xl text-slate-300 transition-transform group-hover:text-slate-500 ${open ? "rotate-90 text-slate-500" : ""}`}
            aria-hidden="true"
          />
          {rung.stage === "train" ? (
            <span className="rounded-full bg-emerald-50 px-3 py-0.5 text-base font-semibold text-emerald-800 ring-1 ring-emerald-200">
              {t("stage.bestValue")}
            </span>
          ) : null}
        </span>
        <span className="mt-0.5 block font-mono text-base font-normal text-slate-400">
          {t(`stage.${rung.stage}.detail`, { model: rung.model ?? "" })}
        </span>
      </button>
    </h2>
  );
}

/**
 * Three pass-rate bars, one revealed per step, each with its headline (items passed of the eval, best run), what changed
 * and its cost per 1K reviews. An unrevealed rung keeps its space as a faint dashed placeholder with no number.
 */
function ClimbChart({ story, step }: { story: StoryView; step: number }) {
  const { t } = useTranslation("qualityStory");
  const fmt = useFormat();
  const shownRungs = story.rungs.filter((r) => revealed(step, r.stage));
  return (
    <div
      role="img"
      aria-label={t("climb.aria", {
        list: shownRungs.map((r) => `${t(`stage.${r.stage}.title`)} ${r.passed ?? ""}/${r.cases ?? ""}`).join(", "),
      })}
      className="grid grid-cols-3 gap-10"
    >
      {story.rungs.map((r) => {
        const shown = revealed(step, r.stage);
        const height = shown ? (r.passRate ?? 0) * BAR_MAX : PLACEHOLDER;
        return (
          <div key={r.id} data-testid={`climb-${r.stage}`} data-revealed={shown} aria-hidden="true">
            <div className="flex flex-col justify-end border-b-2 border-slate-100" style={{ height: fit(BAR_MAX + HEADLINE_ROOM) }}>
              <div className={`flex items-baseline gap-4 whitespace-nowrap ${reveal(shown)}`}>
                <span className="font-bold leading-none tabular-nums text-slate-900" style={{ fontSize: fit(72) }}>
                  {shown ? r.passed : "\u00a0"}
                </span>
                <span className="flex flex-col leading-tight">
                  <span className="text-xl font-semibold text-slate-700">{t("climb.passed", { cases: r.cases ?? "" })}</span>
                  <span className="text-base text-slate-500">{t("climb.bestRun")}</span>
                </span>
              </div>
              <div className="mt-3">
                <div
                  className={`rounded-t-lg border-2 border-b-0 transition-[height,background-color,border-color] duration-500 ${
                    shown ? "border-blue-900 bg-blue-900" : "border-dashed border-slate-200 bg-transparent"
                  }`}
                  style={{ width: BAR_W, height: fit(height) }}
                />
              </div>
            </div>
            <div className={`mt-3 truncate text-2xl font-semibold text-slate-800 ${reveal(shown)}`}>
              {t(`climb.driver.${r.stage}`, { version: r.agentVersion ?? "" })}
            </div>
            <div className={`mt-1 text-2xl tabular-nums text-slate-500 ${reveal(shown)}`}>
              {r.costPerReview !== null ? t("climb.per1k", { cost: usd2(fmt, per1k(r.costPerReview)) }) : "\u00a0"}
            </div>
            <div data-testid={`tokens-${r.stage}`} className={`mt-0.5 text-lg tabular-nums text-slate-400 ${reveal(shown)}`}>
              {r.costTokens
                ? t(r.costTokens.scaled ? "climb.tokensScaled" : "climb.tokens", {
                    input: tokenCount(fmt, r.costTokens.input),
                    output: tokenCount(fmt, r.costTokens.output),
                  })
                : "\u00a0"}
            </div>
          </div>
        );
      })}
    </div>
  );
}

const FIGURE_H = fit(64);

/**
 * Each rung's model cost for a month at the what-if volume, revealed with its rung. Bars share one scale so they never
 * change length between steps. A rung without cost inputs shows no figure or bar, never a zero.
 * Clicking the cheapest figure (the fine-tuned rung) throws confetti and cheers (`?sound=0` keeps the confetti, mutes the cheers).
 */
function CostBeats({ story, step, volume }: { story: StoryView; step: number; volume: number }) {
  const { t } = useTranslation("qualityStory");
  const fmt = useFormat();
  const [params] = useSearchParams();
  const sound = params.get("sound") !== "0";
  useEffect(() => {
    if (!sound) return;
    preloadCheers();
    return stopCheers;
  }, [sound]);
  const costs = story.rungs.map((r) => r.costPerReview).filter((c): c is number => c !== null);
  const maxCost = Math.max(...costs);
  const cheapest = Math.min(...costs);
  const { ratio } = payoffFigures(story);
  const anyShown = story.rungs.some((r) => revealed(step, r.stage));
  const celebrate = (e: ReactMouseEvent<HTMLButtonElement>) => {
    const box = e.currentTarget.getBoundingClientRect();
    confettiBurst(box.left + box.width / 2, box.top + box.height / 2);
    if (sound) playCheers();
  };
  return (
    <div className={anyShown ? "" : "invisible"} aria-hidden={!anyShown}>
      <div className="mb-3 text-lg font-semibold uppercase tracking-[0.12em] text-slate-500" data-testid="cost-heading">
        {t("cost.heading", { volume: volumeCount(fmt, volume) })}
      </div>
      <div className="grid grid-cols-3 gap-10">
        {story.rungs.map((r) => {
          const shown = revealed(step, r.stage);
          const perReview = r.costPerReview;
          const amount = perReview !== null ? usd0(fmt, monthlyCost(perReview, volume)) : null;
          const isCheapest = perReview !== null && perReview === cheapest && costs.length > 1;
          const figureStyle: CSSProperties = { fontSize: FIGURE_H };
          return (
            <div key={r.id} data-testid={`cost-${r.stage}`} aria-hidden={!shown} className={reveal(shown)}>
              <div style={{ width: BAR_W }}>
                <div className="flex items-end" style={{ height: FIGURE_H }}>
                  {amount === null ? (
                    <span aria-hidden="true" />
                  ) : shown && isCheapest ? (
                    <button
                      type="button"
                      data-testid="celebrate"
                      data-stage-keys
                      onClick={celebrate}
                      aria-label={t("cost.celebrate", { amount })}
                      style={figureStyle}
                      className="-mx-2 block cursor-pointer whitespace-nowrap rounded-lg px-2 text-left font-bold leading-none tabular-nums text-slate-900 transition-colors hover:text-emerald-700 focus-visible:outline-2 focus-visible:outline-blue-500"
                    >
                      {amount}
                    </button>
                  ) : (
                    <div style={figureStyle} className="whitespace-nowrap font-bold leading-none tabular-nums text-slate-900">
                      {amount}
                    </div>
                  )}
                </div>
                <div className={`mt-4 h-4 overflow-hidden rounded-full ${perReview === null ? "" : "bg-slate-100"}`}>
                  {perReview !== null ? (
                    <div
                      className={`h-full rounded-full ${isCheapest ? "bg-emerald-500" : "bg-slate-400"}`}
                      style={{ width: `${Math.min(Math.max((perReview / maxCost) * 100, 1.5), 100)}%` }}
                    />
                  ) : null}
                </div>
                <div className="mt-3 h-9">
                  {isCheapest && ratio !== null ? (
                    <span className="inline-block whitespace-nowrap rounded-full bg-emerald-50 px-3 py-1 text-lg font-semibold text-emerald-800 ring-1 ring-emerald-200">
                      {t("cost.lower", { ratio: fmt.number(ratio, { maximumFractionDigits: 0 }) })}
                    </span>
                  ) : (
                    <span className="inline-block py-1 text-lg font-medium text-slate-400">
                      {t(r.stage === "build" ? "cost.baseline" : "cost.frontier")}
                    </span>
                  )}
                </div>
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}

/** The punchline: % more efficient than the optimized agent and points gained over the baseline. */
function PayoffBand({ story, step, open, onToggle }: { story: StoryView; step: number; open: boolean; onToggle: () => void }) {
  const { t } = useTranslation("qualityStory");
  const fmt = useFormat();
  const shown = revealed(step, "payoff");
  const p = payoffFigures(story);
  const big = { fontSize: fit(72) };
  return (
    <div
      data-testid="payoff"
      aria-hidden={!shown}
      className={`rounded-xl bg-gradient-to-r from-emerald-50 to-sky-50 px-10 py-5 ring-1 ring-emerald-200 ${reveal(shown)}`}
    >
      <div className="flex items-baseline gap-x-16">
        {p.savings !== null ? (
          <div className="flex items-baseline gap-4">
            <span className="whitespace-nowrap font-bold leading-none tabular-nums text-emerald-700" style={big}>
              {t("payoff.savingsValue", { pct: fmt.number(Math.round(p.savings * 100)) })}
            </span>
            <span className="text-4xl font-semibold text-slate-900">{t("payoff.savings")}</span>
          </div>
        ) : null}
        {p.points !== null ? (
          <div className="flex items-baseline gap-4">
            <span className="whitespace-nowrap font-bold leading-none tabular-nums text-emerald-700" style={big}>
              {fmt.number(Math.round(p.points), { signDisplay: "always" })}
            </span>
            <span className="text-4xl font-semibold text-slate-900">{t("payoff.points")}</span>
          </div>
        ) : null}
        <h2 className="ml-auto self-center">
          <button
            type="button"
            data-stage-keys
            aria-expanded={open}
            onClick={onToggle}
            disabled={!shown}
            className="flex items-center gap-1.5 whitespace-nowrap rounded-md px-2 py-1 text-base font-medium text-slate-500 hover:text-slate-800 focus-visible:outline-2 focus-visible:outline-blue-500"
          >
            <HiChevronRight className={`transition-transform ${open ? "rotate-90" : ""}`} aria-hidden="true" />
            {t("payoff.how")}
          </button>
        </h2>
      </div>
      {p.optimize.costPerReview !== null && p.train.costPerReview !== null ? (
        <div className="mt-3 text-xl tabular-nums text-slate-500">
          {t(p.baseRatio !== null && p.build.costPerReview !== null ? "payoff.lineWithBase" : "payoff.line", {
            from: usd2(fmt, per1k(p.optimize.costPerReview)),
            to: usd2(fmt, per1k(p.train.costPerReview)),
            base: p.build.costPerReview !== null ? usd2(fmt, per1k(p.build.costPerReview)) : "",
            baseRatio: p.baseRatio !== null ? fmt.number(p.baseRatio, { maximumFractionDigits: 0 }) : "",
            build: p.build.passed ?? "",
            optimize: p.optimize.passed ?? "",
            train: p.train.passed ?? "",
            cases: p.train.cases ?? "",
          })}
        </div>
      ) : null}
    </div>
  );
}

/** What-if volume slider: moves the monthly cost figures and shows the yearly saving against the optimized agent. */
function WhatIfStrip(props: {
  story: StoryView;
  step: number;
  volume: number;
  onVolume: (volume: number) => void;
  onEvidence: () => void;
}) {
  const { story, step, volume, onVolume, onEvidence } = props;
  const { t } = useTranslation("qualityStory");
  const fmt = useFormat();
  const shown = revealed(step, "payoff");
  const { optimize, train } = payoffFigures(story);
  const yearlySaved =
    optimize.costPerReview !== null && train.costPerReview !== null
      ? 12 * (monthlyCost(optimize.costPerReview, volume) - monthlyCost(train.costPerReview, volume))
      : null;
  const volumeText = t("whatIf.volume", { volume: volumeCount(fmt, volume) });
  return (
    <div className="mt-3 border-t border-slate-100 pt-2">
      <div aria-hidden={!shown} className={`flex items-center gap-6 ${reveal(shown)}`}>
        <label htmlFor="what-if-volume" className="whitespace-nowrap text-lg font-semibold uppercase tracking-[0.12em] text-slate-500">
          {t("whatIf.label")}
        </label>
        <input
          id="what-if-volume"
          type="range"
          min={0}
          max={VOLUME_STEPS.length - 1}
          step={1}
          value={volumeToSlider(volume)}
          disabled={!shown}
          onChange={(e) => onVolume(sliderToVolume(Number(e.target.value)))}
          aria-valuetext={volumeText}
          className="h-2 flex-1 cursor-pointer accent-blue-700"
        />
        <span data-testid="what-if-volume" className="w-[calc(300*var(--u,1px))] whitespace-nowrap text-xl font-semibold tabular-nums text-slate-900">
          {volumeText}
        </span>
        {yearlySaved !== null ? (
          <span data-testid="what-if-saved" className="whitespace-nowrap text-right text-xl text-slate-700">
            <b className="font-semibold tabular-nums text-emerald-700">{t("whatIf.savedAmount", { amount: compactUsd(fmt, yearlySaved) })}</b>{" "}
            {t("whatIf.savedSuffix")}
          </span>
        ) : null}
      </div>
      <div className="mt-1 flex items-center justify-end gap-3 text-sm leading-tight text-slate-400">
        <button
          type="button"
          data-testid="evidence-open"
          onClick={onEvidence}
          disabled={!shown}
          aria-hidden={!shown}
          aria-haspopup="dialog"
          className={`flex items-center gap-1 rounded px-1 hover:text-slate-700 hover:underline focus-visible:outline-2 focus-visible:outline-blue-500 ${reveal(shown)}`}
        >
          <HiOutlineInformationCircle className="h-4 w-4" aria-hidden="true" />
          {t("evidence.open")}
        </button>
        <span aria-hidden="true" className={reveal(shown)}>
          ·
        </span>
        <p data-testid="what-if-disclaimer">{t("disclaimer")}</p>
      </div>
    </div>
  );
}

/**
 * A rung's beat-sized detail, or the payoff's "How it's calculated", as a card over the stage so opening it never pushes
 * the layout past the screen. Clicks and presenter keys inside it don't move the presentation; Esc closes it.
 */
function DetailCard({ story, section, onClose }: { story: StoryView; section: Section; onClose: () => void }) {
  const { t } = useTranslation("qualityStory");
  const fmt = useFormat();
  const p = payoffFigures(story);
  const rung = section === "payoff" ? null : story.rungs.find((r) => r.stage === section);
  const buildCost = story.costArms.find((c) => c.arm === p.build.arm);
  const optCost = story.costArms.find((c) => c.arm === p.optimize.arm);
  const trainCost = story.costArms.find((c) => c.arm === p.train.arm);
  const costLine = (cost: typeof optCost) =>
    cost
      ? t(cost.scaled ? "detail.payoff.costLineScaled" : "detail.payoff.costLine", {
          model: cost.model,
          input: fmt.number(Math.round(cost.input_tokens_mean)),
          output: fmt.number(Math.round(cost.output_tokens_mean)),
          inPrice: usd2(fmt, cost.usd_per_mtok_input),
          outPrice: usd2(fmt, cost.usd_per_mtok_output),
          per1k: usd2(fmt, per1k(cost.costPerReview)),
        })
      : null;

  const lines: string[] = rung
    ? [
        t(`detail.${rung.stage}`, {
          model: rung.model ?? "",
          version: rung.agentVersion ?? "",
          runs: rung.runs ?? 1,
          passed: rung.passed ?? "",
          cases: rung.cases ?? "",
          base: story.rftBaseModel ?? rung.model ?? "",
          checkpoint: story.rftCheckpoint ?? "",
        }),
      ]
    : [
        t("detail.payoff.method"),
        ...[costLine(buildCost), costLine(optCost), costLine(trainCost)].filter((l): l is string => l !== null),
        ...(buildCost?.scaled && optCost
          ? [
              t("detail.payoff.baselineTokens", {
                inRatio: fmt.number(buildCost.input_tokens_mean / optCost.input_tokens_mean, { maximumFractionDigits: 4 }),
                outRatio: fmt.number(buildCost.output_tokens_mean / optCost.output_tokens_mean, { maximumFractionDigits: 4 }),
              }),
            ]
          : []),
        ...(p.savings !== null && p.ratio !== null && p.optimize.costPerReview !== null && p.train.costPerReview !== null
          ? [
              t("detail.payoff.savings", {
                to: usd2(fmt, per1k(p.train.costPerReview)),
                from: usd2(fmt, per1k(p.optimize.costPerReview)),
                pct: fmt.number(Math.round(p.savings * 100)),
                ratio: fmt.number(p.ratio, { maximumFractionDigits: 0 }),
              }),
            ]
          : []),
        ...(p.baseSavings !== null && p.baseRatio !== null && p.build.costPerReview !== null && p.train.costPerReview !== null
          ? [
              t("detail.payoff.baseSavings", {
                to: usd2(fmt, per1k(p.train.costPerReview)),
                from: usd2(fmt, per1k(p.build.costPerReview)),
                pct: fmt.number(Math.round(p.baseSavings * 100)),
                ratio: fmt.number(p.baseRatio, { maximumFractionDigits: 0 }),
              }),
            ]
          : []),
        ...(p.points !== null && p.vsOptimize !== null
          ? [
              t("detail.payoff.points", {
                train: p.train.passed ?? "",
                build: p.build.passed ?? "",
                points: fmt.number(Math.round(p.points)),
                below: fmt.number(Math.abs(Math.round(p.vsOptimize))),
                optimize: p.optimize.passed ?? "",
              }),
            ]
          : []),
        t("detail.payoff.evidence"),
        t("detail.payoff.tokens"),
      ];

  return (
    <div
      data-no-advance
      role="region"
      aria-label={section === "payoff" ? t("payoff.how") : t(`stage.${section}.title`)}
      className="absolute inset-x-12 z-10 cursor-default rounded-xl border border-slate-200 bg-white p-6 shadow-xl"
      style={{ top: fit(96) }}
    >
      <div className="flex items-start justify-between gap-6">
        <h3 className="text-2xl font-semibold text-slate-900">
          {section === "payoff" ? t("payoff.how") : t(`stage.${section}.title`)}
        </h3>
        <button
          type="button"
          onClick={onClose}
          aria-label={t("detail.close")}
          className="rounded-md p-1 text-slate-500 hover:bg-slate-100 hover:text-slate-800"
        >
          <HiXMark className="h-6 w-6" aria-hidden="true" />
        </button>
      </div>
      <ul className="mt-3 space-y-2 text-xl leading-relaxed text-slate-700">
        {lines.map((line) => (
          <li key={line}>{line}</li>
        ))}
      </ul>
    </div>
  );
}
