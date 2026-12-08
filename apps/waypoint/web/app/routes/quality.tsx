import { useEffect, useMemo, useRef, useState } from "react";
import { HiOutlineCircleStack, HiOutlineInformationCircle, HiXMark } from "react-icons/hi2";
import type { MetaFunction } from "react-router";
import { useLocation, useSearchParams } from "react-router";
import { useTranslation } from "react-i18next";
import {
  FIXTURE_URL,
  REAL_URL,
  RFT_ARM,
  buildStory,
  parseQualityFile,
  parseTrack,
  type ArmView,
  type RetrievalSummary,
  type StoryView,
  type TrackId,
} from "../../lib/analystQuality";
import { per1k, volumeFromParam } from "../../lib/qualityStage";
import { AppHeader } from "../components/AppHeader";
import { RequireAuth } from "../components/RequireAuth";
import { Stage, StepDots, useStepReveal } from "../components/quality-story/Stage";
import { useStepSound } from "../components/quality-story/useStepSound";
import { useFormat, type Formatters } from "../i18n/format";
import { pageMeta } from "../i18n/meta";

export const meta: MetaFunction = ({ location }) => pageMeta(location, "quality");

// Route-only: hides the page scrollbar so the stage at 1920×1080 shows none.
const HIDE_PAGE_SCROLLBAR = "html{scrollbar-width:none}html::-webkit-scrollbar{display:none}";

/**
 * Fits the stage to the real viewport (Edge at 1920×1080 leaves ~977px). `--u` is 1px when there is room for the stage
 * at full size and shrinks with the viewport: (viewport − app header − page padding) ÷ the stage's height at 1px.
 * Tailwind's spacing and text scales are rebased on it; the big numbers and bars use it directly.
 */
const FIT_TO_VIEWPORT =
  ".ai-fit{--u:min(1px,calc((100dvh - 56px) / 1050));--spacing:calc(4*var(--u));" +
  "--text-sm:calc(14*var(--u));--text-base:calc(16*var(--u));--text-lg:calc(18*var(--u));--text-xl:calc(20*var(--u));" +
  "--text-2xl:calc(24*var(--u));--text-3xl:calc(30*var(--u));--text-4xl:calc(36*var(--u))}";

const SAFETY_COST_METRICS = ["criticalFailures", "inputTokens", "outputTokens", "reasoningTokens"] as const;

const RETRIEVAL_METRICS = [
  { id: "responses_with_tool_call_rate", kind: "ratio" },
  { id: "tool_calls_mean", kind: "count" },
  { id: "tool_call_latency_ms_p50", kind: "ms" },
  { id: "tool_failures_reported", kind: "count" },
  { id: "audit_complete_rate", kind: "ratio" },
  { id: "citations_grounded_rate", kind: "ratio" },
  { id: "query_variants_mean", kind: "count" },
] as const satisfies ReadonlyArray<{ id: keyof RetrievalSummary; kind: "ratio" | "count" | "ms" }>;

type QualityFile = ReturnType<typeof parseQualityFile>;

/** Real pipeline output first; the labelled fixture only when no real file is deployed. */
async function loadFile(signal: AbortSignal): Promise<QualityFile> {
  const real = await fetch(REAL_URL, { signal });
  const response = real.ok ? real : await fetch(FIXTURE_URL, { signal });
  if (!response.ok) throw new Error(`${response.url} returned ${response.status}`);
  return parseQualityFile(await response.json());
}

/**
 * Keynote screen, one rung per step: each step reveals that rung's header, pass-rate bar and monthly cost together; the
 * payoff step adds the payoff band and the what-if slider. The evidence tables open in a lightbox from the payoff step.
 * `?step=build|optimize|train|payoff` (or `0..3`; the old `evidence` lands on payoff) lands on a step, `?volume=` seeds the slider and `?detail=`
 * opens a rung's card or "How it's calculated". →/PageDown/Space or a click on the stage advances, ←/PageUp goes back.
 * Each forward step plays a kazoo and clicking the fine-tuned cost cheers; `?sound=0` mutes both.
 */
export default function QualityStory() {
  const { t } = useTranslation("qualityStory");
  const [params, setParams] = useSearchParams();
  const [file, setFile] = useState<QualityFile | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [evidenceOpen, setEvidenceOpen] = useState(false);
  const { step, go, next, section, toggle, close } = useStepReveal(evidenceOpen);
  useStepSound(step, params.get("sound") !== "0");
  const requestedTrack = parseTrack(params.get("track"));
  const requestedSplit = params.get("split");
  const story = useMemo(
    () => (file ? buildStory(file, requestedTrack, requestedSplit) : null),
    [file, requestedTrack, requestedSplit],
  );

  // The what-if volume: seeded from ?volume= (re-seeded when it changes), then moved by the slider.
  const volumeParam = params.get("volume");
  const [volume, setVolume] = useState(() => volumeFromParam(volumeParam));
  const [seededFrom, setSeededFrom] = useState(volumeParam);
  if (seededFrom !== volumeParam) {
    setSeededFrom(volumeParam);
    setVolume(volumeFromParam(volumeParam));
  }
  // Re-entering from the nav (a new navigation with no query string) starts over like a fresh load.
  const location = useLocation();
  const freshEntry = location.search === "" ? location.key : null;
  const [enteredAs, setEnteredAs] = useState(freshEntry);
  if (freshEntry !== null && freshEntry !== enteredAs) {
    setEnteredAs(freshEntry);
    setVolume(volumeFromParam(null));
  }

  const setTrack = (track: TrackId) => {
    const updated = new URLSearchParams(params);
    updated.set("track", track);
    setParams(updated, { replace: true, preventScrollReset: true });
  };

  const setSplit = (split: string, headline: boolean) => {
    const updated = new URLSearchParams(params);
    if (headline) updated.delete("split");
    else updated.set("split", split);
    setParams(updated, { replace: true, preventScrollReset: true });
  };

  useEffect(() => {
    const controller = new AbortController();
    loadFile(controller.signal).then(setFile, (reason: unknown) => {
      if (!controller.signal.aborted) setError(reason instanceof Error ? reason.message : String(reason));
    });
    return () => controller.abort();
  }, []);


  return (
    <RequireAuth>
      <div className="min-h-screen bg-slate-50 text-slate-950">
        <AppHeader />
        <main id="main-content" className="ai-fit mx-auto max-w-[1440px] px-6 pb-1 pt-4">
          <style>{HIDE_PAGE_SCROLLBAR + FIT_TO_VIEWPORT}</style>
          <header className="mb-3 flex items-end justify-between gap-6">
            <div>
              <h1 className="text-3xl font-semibold tracking-tight text-slate-900">{t("title")}</h1>
              <p className="mt-1 text-base text-slate-500">
                {t("subtitle", { cases: story?.benchmarkRows ?? story?.rungs[0].cases ?? 100 })}
              </p>
            </div>
            <div className="flex items-center gap-4 pb-1">
              {story && story.splits.length > 1 ? (
                <div role="group" aria-label={t("split.label")} className="flex items-center gap-1 rounded-lg bg-slate-100 p-1 text-sm">
                  {story.splits.map((split) => (
                    <button
                      key={split.id}
                      type="button"
                      aria-pressed={split.id === story.split}
                      onClick={() => setSplit(split.id, split.role === "headline")}
                      className={`rounded-md px-3 py-1 ${split.id === story.split ? "bg-white font-semibold text-slate-950 shadow-sm" : "text-slate-600 hover:text-slate-950"}`}
                    >
                      {t(`split.${split.role}`, { split: split.id })}
                    </button>
                  ))}
                </div>
              ) : null}
              {story && story.tracks.length > 1 ? (
                <div role="group" aria-label={t("track.label")} className="flex items-center gap-1 rounded-lg bg-slate-100 p-1 text-sm">
                  {story.tracks.map((track) => (
                    <button
                      key={track.id}
                      type="button"
                      aria-pressed={track.id === story.track}
                      onClick={() => setTrack(track.id)}
                      className={`rounded-md px-3 py-1 ${track.id === story.track ? "bg-white font-semibold text-slate-950 shadow-sm" : "text-slate-600 hover:text-slate-950"}`}
                    >
                      {track.model ?? track.id}
                    </button>
                  ))}
                </div>
              ) : null}
              <StepDots step={step} onGo={go} />
            </div>
          </header>
          {story?.regressionView ? (
            <p
              role="status"
              className="mb-3 flex items-start gap-2 rounded-lg border border-slate-300 bg-slate-100 px-4 py-2 text-sm text-slate-800"
            >
              <HiOutlineInformationCircle className="mt-0.5 h-5 w-5 shrink-0" aria-hidden="true" />
              {t("split.regressionBanner", { split: story.split, headline: story.headlineSplit })}
            </p>
          ) : null}
          {story?.fixture ? (
            <p
              role="status"
              className="mb-3 flex items-start gap-2 rounded-lg border border-amber-200 bg-amber-50 px-4 py-2 text-sm text-amber-900"
            >
              <HiOutlineInformationCircle className="mt-0.5 h-5 w-5 shrink-0" aria-hidden="true" />
              {t("fixtureBanner")}
            </p>
          ) : null}
          {error ? (
            <section className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
              <h2 className="font-semibold">{t("error.title")}</h2>
              <p className="mt-1 text-sm text-slate-600">{t("error.hint")}</p>
              <p className="mt-2 font-mono text-xs text-slate-500">{error}</p>
            </section>
          ) : null}
          {!story && !error ? (
            <p className="text-sm text-slate-500" role="status">
              {t("loading")}
            </p>
          ) : null}
          {story ? (
            <Stage
              story={story}
              step={step}
              section={section}
              volume={volume}
              onVolume={setVolume}
              onNext={next}
              onToggle={toggle}
              onClose={close}
              onEvidence={() => setEvidenceOpen(true)}
            />
          ) : null}
          {story && evidenceOpen ? <EvidenceDialog story={story} onClose={() => setEvidenceOpen(false)} /> : null}
        </main>
      </div>
    </RequireAuth>
  );
}

const pct = (fmt: Formatters, value: number | null) => (value === null ? "—" : fmt.percent(value, 0));
/** Dollars with cents under $100, whole dollars above (e.g. $0.27, $28.42, $28,422). */
const usd = (fmt: Formatters, value: number) =>
  fmt.currency(value, "USD", value < 100 ? { minimumFractionDigits: 2, maximumFractionDigits: 2 } : { maximumFractionDigits: 0 });
const FOCUSABLE = "button:not([disabled]), a[href], input:not([disabled]), [tabindex]:not([tabindex='-1'])";

/**
 * The evidence tables as a lightbox over the stage: a native modal dialog, so the page behind is inert. Esc, the X or a
 * backdrop click closes it; Tab stays inside; focus returns to the trigger. The story's presenter keys are paused
 * while it is open (useStepReveal(paused)).
 */
function EvidenceDialog({ story, onClose }: { story: StoryView; onClose: () => void }) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const dialog = ref.current;
    if (!dialog) return;
    const opener = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    dialog.showModal();
    return () => {
      if (dialog.open) dialog.close();
      opener?.focus();
    };
  }, []);
  return (
    <dialog
      ref={ref}
      data-testid="evidence-dialog"
      aria-labelledby="evidence-title"
      onCancel={(e) => {
        e.preventDefault();
        onClose();
      }}
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
      onKeyDown={(e) => {
        if (e.key !== "Tab") return;
        const items = [...e.currentTarget.querySelectorAll<HTMLElement>(FOCUSABLE)];
        if (items.length === 0) return;
        const first = items[0];
        const last = items[items.length - 1];
        if (e.shiftKey && document.activeElement === first) {
          e.preventDefault();
          last.focus();
        } else if (!e.shiftKey && document.activeElement === last) {
          e.preventDefault();
          first.focus();
        }
      }}
      className="m-auto max-h-[calc(100dvh-3rem)] w-[min(1400px,calc(100vw-4rem))] overflow-y-auto rounded-xl border border-slate-200 bg-white p-0 text-slate-950 shadow-2xl backdrop:bg-slate-900/50"
    >
      <div className="relative">
        <Evidence story={story} onClose={onClose} />
      </div>
    </dialog>
  );
}

function Evidence({ story, onClose }: { story: StoryView; onClose: () => void }) {
  const { t } = useTranslation("qualityStory");
  const fmt = useFormat();
  const arms: ArmView[] = story.arms;
  const generated = story.generatedAt ? fmt.dateTime(story.generatedAt, { dateStyle: "medium" }) : null;
  const retrievalRows = RETRIEVAL_METRICS.filter((metric) =>
    arms.every((arm) => typeof arm.retrieval?.[metric.id] === "number"),
  );
  const safetyRows = SAFETY_COST_METRICS.filter((metric) => arms.every((arm) => arm[metric] !== null));
  const dimensions = story.dimensions.filter((dim) =>
    arms.every((arm) => typeof arm.dimensions[dim.id]?.mean_score === "number"),
  );
  const header = (
    <tr>
      <th className="px-4 py-2 font-semibold" />
      {arms.map((arm) => (
        <th key={arm.arm} className="px-4 py-2 text-right font-semibold">
          <span className="block">{arm.model}</span>
          <span className="block text-xs font-normal text-slate-500">{arm.arm}</span>
        </th>
      ))}
    </tr>
  );
  const cell = "px-4 py-2 text-right font-mono tabular-nums";

  return (
    <section className="p-5">
      <div className="flex flex-wrap items-baseline justify-between gap-2 pr-10">
        <h2 id="evidence-title" className="text-lg font-semibold">{t("evidence.title")}</h2>
        <p className="flex items-center gap-1 text-xs text-slate-500">
          <HiOutlineCircleStack className="h-4 w-4" aria-hidden="true" />
          {t("evidence.lineage", {
            cases: story.benchmarkRows ?? story.rungs[0].cases ?? "",
            grader: story.graderVersion ?? "",
            threshold: story.passThreshold ?? "",
          })}
          {story.sourceFamilies !== null ? ` · ${t("evidence.families", { n: story.sourceFamilies })}` : null}
          {generated ? ` · ${t("evidence.generated", { date: generated })}` : null}
        </p>
        <button
          type="button"
          data-testid="evidence-close"
          onClick={onClose}
          aria-label={t("evidence.close")}
          className="absolute right-4 top-4 rounded-md p-1 text-slate-500 hover:bg-slate-100 hover:text-slate-800 focus-visible:outline-2 focus-visible:outline-blue-500"
        >
          <HiXMark className="h-6 w-6" aria-hidden="true" />
        </button>
      </div>
      <div className="mt-4 grid gap-6">
        <div className="overflow-x-auto">
          <h3 className="text-sm font-semibold text-slate-700">{t("evidence.scores")}</h3>
          <table className="mt-2 min-w-full text-left text-sm">
            <thead className="border-b border-slate-200 text-xs text-slate-600">{header}</thead>
            <tbody className="divide-y divide-slate-100">
              <tr>
                <td className="px-4 py-2 text-slate-700">{t("evidence.metrics.version")}</td>
                {arms.map((arm) => (
                  <td key={arm.arm} className={cell}>
                    {arm.agentVersion && arm.arm === RFT_ARM
                      ? `${t("evidence.agentVersion", { version: arm.agentVersion })} · ${t("evidence.finetuned")}`
                      : arm.agentVersion
                        ? t("evidence.agentVersion", { version: arm.agentVersion })
                        : t("evidence.finetuned")}
                  </td>
                ))}
              </tr>
              <tr>
                <td className="px-4 py-2 text-slate-700">{t("evidence.metrics.bestRun")}</td>
                {arms.map((arm) => (
                  <td key={arm.arm} className={`${cell} font-semibold`}>
                    {arm.passed !== null && arm.cases !== null
                      ? t("rung.score", { passed: arm.passed, cases: arm.cases })
                      : pct(fmt, arm.passRate)}
                  </td>
                ))}
              </tr>
              {arms.every((arm) => arm.runs !== null) ? (
                <tr>
                  <td className="px-4 py-2 text-slate-700">{t("evidence.metrics.runs")}</td>
                  {arms.map((arm) => (
                    <td key={arm.arm} className={cell}>
                      {fmt.number(arm.runs ?? 0)}
                    </td>
                  ))}
                </tr>
              ) : null}
            </tbody>
          </table>
        </div>
        {story.costArms.length > 0 ? (
          <div className="overflow-x-auto">
            <h3 className="text-sm font-semibold text-slate-700">{t("evidence.cost.title")}</h3>
            <table className="mt-2 min-w-full text-left text-sm">
              <thead className="border-b border-slate-200 text-xs text-slate-600">
                <tr>
                  <th className="px-4 py-2 font-semibold" />
                  {story.costArms.map((cost) => {
                    const version = story.arms.find((a) => a.arm === cost.arm)?.agentVersion;
                    return (
                      <th key={cost.arm} className="px-4 py-2 text-right font-semibold">
                        {cost.model}
                        {version ? ` · ${t("evidence.agentVersion", { version })}` : ""}
                      </th>
                    );
                  })}
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                <tr>
                  <td className="px-4 py-2 text-slate-700">{t("evidence.cost.tokens")}</td>
                  {story.costArms.map((cost) => (
                    <td key={cost.arm} className={cell}>
                      {t(cost.scaled ? "evidence.cost.tokensValueScaled" : "evidence.cost.tokensValue", {
                        input: fmt.number(Math.round(cost.input_tokens_mean)),
                        output: fmt.number(Math.round(cost.output_tokens_mean)),
                      })}
                    </td>
                  ))}
                </tr>
                <tr>
                  <td className="px-4 py-2 text-slate-700">{t("evidence.cost.price")}</td>
                  {story.costArms.map((cost) => (
                    <td key={cost.arm} className={cell}>
                      {t("evidence.cost.priceValue", {
                        input: usd(fmt, cost.usd_per_mtok_input),
                        output: usd(fmt, cost.usd_per_mtok_output),
                      })}
                    </td>
                  ))}
                </tr>
                <tr>
                  <td className="px-4 py-2 text-slate-700">{t("evidence.cost.per1k")}</td>
                  {story.costArms.map((cost) => (
                    <td key={cost.arm} className={`${cell} font-semibold`}>
                      {fmt.currency(per1k(cost.costPerReview), "USD", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}
                    </td>
                  ))}
                </tr>
              </tbody>
            </table>
            {story.costSource ? (
              <p className="mt-2 text-xs text-slate-500">{t("evidence.cost.source", { source: story.costSource })}</p>
            ) : null}
            {story.costArms
              .filter((cost) => cost.scaled)
              .map((cost) => (
                <p key={cost.arm} className="mt-1 text-xs text-slate-500">
                  {t("evidence.cost.scaledNote", { source: cost.scaledSource ?? "" })}
                </p>
              ))}
          </div>
        ) : null}
        {dimensions.length > 0 ? (
          <div className="overflow-x-auto">
            <h3 className="text-sm font-semibold text-slate-700">{t("evidence.rubric")}</h3>
            <table className="mt-2 min-w-full text-left text-sm">
              <thead className="border-b border-slate-200 text-xs text-slate-600">{header}</thead>
              <tbody className="divide-y divide-slate-100">
                {dimensions.map((dim) => (
                  <tr key={dim.id}>
                    <td className="px-4 py-2 text-slate-700">{dim.label}</td>
                    {arms.map((arm) => (
                      <td key={arm.arm} className={cell}>
                        {fmt.number(arm.dimensions[dim.id]?.mean_score ?? 0, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : null}
        {retrievalRows.length > 0 ? (
          <div className="overflow-x-auto">
            <h3 className="text-sm font-semibold text-slate-700">{t("evidence.retrieval")}</h3>
            <table className="mt-2 min-w-full text-left text-sm">
              <thead className="border-b border-slate-200 text-xs text-slate-600">{header}</thead>
              <tbody className="divide-y divide-slate-100">
                {retrievalRows.map((metric) => (
                  <tr key={metric.id}>
                    <td className="px-4 py-2 text-slate-700">{t(`evidence.metrics.${metric.id}`)}</td>
                    {arms.map((arm) => {
                      const value = arm.retrieval?.[metric.id] ?? 0;
                      return (
                        <td key={arm.arm} className={cell}>
                          {metric.kind === "ratio"
                            ? fmt.percent(value, 0)
                            : metric.kind === "ms"
                              ? t("evidence.ms", { value: fmt.number(value, { maximumFractionDigits: 0 }) })
                              : fmt.number(value, { maximumFractionDigits: 1 })}
                        </td>
                      );
                    })}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : null}
        {safetyRows.length > 0 ? (
          <div className="overflow-x-auto">
            <h3 className="text-sm font-semibold text-slate-700">{t("evidence.safetyCost")}</h3>
            <table className="mt-2 min-w-full text-left text-sm">
              <thead className="border-b border-slate-200 text-xs text-slate-600">{header}</thead>
              <tbody className="divide-y divide-slate-100">
                {safetyRows.map((metric) => (
                  <tr key={metric}>
                    <td className="px-4 py-2 text-slate-700">{t(`evidence.metrics.${metric}`)}</td>
                    {arms.map((arm) => (
                      <td key={arm.arm} className={cell}>
                        {fmt.number(arm[metric] ?? 0, { maximumFractionDigits: 0 })}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : null}
      </div>
      {story.caveats.length + story.costNotes.length > 0 ? (
        <div className="mt-5 rounded-lg bg-slate-50 p-4">
          <h3 className="text-sm font-semibold text-slate-700">{t("evidence.caveats")}</h3>
          <ul className="mt-2 list-disc space-y-1 pl-5 text-xs leading-5 text-slate-600">
            {[...story.caveats, ...story.costNotes].map((caveat) => (
              <li key={caveat}>{caveat}</li>
            ))}
          </ul>
        </div>
      ) : null}
    </section>
  );
}
