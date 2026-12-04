import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import {
  buildStory,
  costPerReview,
  costRatio,
  criticalFailureTotal,
  headlineSplit,
  parseQualityFile,
  parseTrack,
  pointsDelta,
  resolveCostArm,
  rungById,
  savingsPct,
  withinNoise,
  type AnalystQualityFile,
} from "./analystQuality.ts";

const read = (path: string) =>
  JSON.parse(readFileSync(new URL(path, import.meta.url), "utf8")) as AnalystQualityFile;
const published = read("../public/quality/contract-policy-analyst.quality.json");
const fixture = read("../public/quality/fixtures/contract-policy-analyst.fixture.json");

const minimal = (results: Record<string, object>): AnalystQualityFile => ({
  agent: "contract-policy-analyst",
  arms: {
    "baseline-astra62": { model: "a", results },
    "optimized-astra62": { model: "a", results },
    "mai2-rft": { model: "m", results },
  },
});

/** Two frontier tracks, an untuned MAI Code 2 Flash arm and a regression split. */
const twoTrack: AnalystQualityFile = {
  agent: "contract-policy-analyst",
  headline_split: "fresh",
  regression_splits: ["exposed"],
  benchmark: { splits: { fresh: { rows: 50 }, exposed: { rows: 120 } } },
  arms: Object.fromEntries(
    ["baseline-astra", "optimized-astra", "baseline-astra62", "optimized-astra62", "mai2-base", "mai2-rft"].map((id) => [
      id,
      { model: id, results: { fresh: { pass_rate: 0.5 }, exposed: { pass_rate: 0.6 } } },
    ]),
  ),
  comparisons: [{ a: "x", b: "y", split: "exposed" }],
};

test("the published file tells the 69 -> 98 -> 96 best-run story with measured costs", () => {
  const story = buildStory(parseQualityFile(published));
  assert.equal(story.fixture, false);
  assert.equal(story.split, "eval-100");
  assert.equal(story.tracks.length, 1);
  assert.equal(story.splits.length, 1);
  assert.equal(story.beforeRft, null);
  assert.deepEqual(
    story.rungs.map((r) => [r.arm, r.passed, r.cases, r.bestRun]),
    [
      ["baseline-astra", 69, 100, true],
      ["optimized-astra", 98, 100, true],
      ["mai2-rft", 96, 100, true],
    ],
  );
  const [baseline, optimized, tuned] = story.rungs;
  // Baseline tokens are the optimized matched tokens scaled by the same-harness baseline ÷ optimized ratio.
  assert.equal(Math.round(baseline.costTokens?.input ?? 0), 21276);
  assert.equal(Math.round(baseline.costTokens?.output ?? 0), 1262);
  assert.equal(baseline.costTokens?.scaled, true);
  assert.equal(((baseline.costPerReview ?? 0) * 1000).toFixed(2), "275.86");
  assert.deepEqual(tuned.costTokens, { input: 20404, output: 1386, scaled: false });
  assert.ok(Math.abs((optimized.costPerReview ?? 0) * 100 - 28.422) < 1e-9);
  assert.ok(Math.abs((tuned.costPerReview ?? 0) * 100 - 0.27334) < 1e-9);
  assert.equal(Math.round(costRatio(optimized, tuned) ?? 0), 104);
  assert.equal(Math.round(costRatio(baseline, tuned) ?? 0), 101);
  assert.deepEqual(story.costArms.map((c) => c.arm), ["baseline-astra", "optimized-astra", "mai2-rft"]);
  assert.ok(story.costSource?.includes("matched-astra-vs-mai2/report.json"));
  assert.equal(story.rftBaseModel, "mai-code-2-flash (2026-11-17)");
});

test("the fixture mirrors the published numbers and is labelled", () => {
  const story = buildStory(parseQualityFile(fixture));
  assert.equal(story.fixture, true);
  assert.deepEqual(
    story.rungs.map((r) => r.passed),
    buildStory(published).rungs.map((r) => r.passed),
  );
});

test("the track parameter switches the frontier pair and falls back when incomplete", () => {
  const story = buildStory(twoTrack);
  assert.equal(story.track, "astra62");
  assert.equal(story.beforeRft?.arm, "mai2-base");
  assert.equal(story.arms.length, 6);
  assert.equal(buildStory(twoTrack, "astra").rungs[0].arm, "baseline-astra");
  assert.equal(buildStory(minimal({ x: {} }), "astra").track, "astra62");
  assert.equal(parseTrack("bogus"), null);
});

test("parseQualityFile rejects files missing the RFT arm or a complete track; a pending arm may have no model", () => {
  const noRft = minimal({ x: {} }) as unknown as { arms: Record<string, unknown> };
  delete noRft.arms["mai2-rft"];
  assert.throws(() => parseQualityFile(noRft), /mai2-rft/);
  const noTrack = minimal({ x: {} }) as unknown as { arms: Record<string, unknown> };
  delete noTrack.arms["optimized-astra62"];
  assert.throws(() => parseQualityFile(noTrack), /complete track/);
  const pending = { ...minimal({ x: {} }), headline_split: "x" };
  pending.arms["mai2-rft"] = { model: null, results: {} };
  assert.equal(buildStory(parseQualityFile(pending)).rungs[2].passRate, null);
});

test("headline split prefers the declared split and never falls back to a regression split", () => {
  assert.equal(headlineSplit({ ...minimal({ x: {} }), headline_split: "optimizer-validation" }), "optimizer-validation");
  const exposed = { ...minimal({ "study-heldout": {}, fresh: {} }), regression_splits: ["study-heldout"] };
  assert.equal(headlineSplit(exposed), "fresh");
  assert.throws(() => headlineSplit({ ...minimal({ "study-heldout": {} }), regression_splits: ["study-heldout"] }));
});

test("the split parameter only opens a declared regression view; the headline stays the default", () => {
  const regression = buildStory(twoTrack, null, "exposed");
  assert.equal(regression.regressionView, true);
  assert.equal(regression.headlineSplit, "fresh");
  assert.equal(regression.benchmarkRows, 120);
  assert.equal(regression.comparisons.length, 1);
  assert.equal(buildStory(twoTrack, null, "bogus").split, "fresh");
});

test("missing measurements stay null instead of zero", () => {
  assert.equal(criticalFailureTotal({}), 0);
  assert.equal(criticalFailureTotal({ unsafe_disposition: 2, fabricated_citation: 1 }), 3);
  assert.equal(criticalFailureTotal(undefined), null);
  assert.equal(criticalFailureTotal({ x: null }), null);
  const story = buildStory(minimal({ "study-heldout": { pass_rate: 0.5 } }));
  const tuned = rungById(story, "rft");
  assert.equal(tuned.costPerReview, null);
  assert.equal(tuned.passed, null);
  assert.equal(tuned.bestRun, false);
  assert.equal(tuned.latencyP50, null);
  assert.equal(tuned.retrieval, null);
  assert.equal(costRatio(rungById(story, "optimized"), tuned), null);
  assert.equal(story.beforeRft, null);
});

test("cost and quality deltas use the named formulas", () => {
  const from = { costPerReview: 30, passRate: 0.8 } as Parameters<typeof costRatio>[0];
  const to = { costPerReview: 1, passRate: 0.85 } as Parameters<typeof costRatio>[0];
  assert.equal(costRatio(from, to), 30);
  assert.ok(Math.abs((savingsPct(from, to) ?? 0) - 29 / 30) < 1e-9);
  assert.ok(Math.abs((pointsDelta(from, to) ?? 0) - 5) < 1e-9);
});

test("cost per review is tokens times price per million, and null when an input is missing", () => {
  const cost = { input_tokens_mean: 20404, output_tokens_mean: 1386, usd_per_mtok_input: 0.1, usd_per_mtok_output: 0.5 };
  assert.ok(Math.abs((costPerReview(cost) ?? 0) - 0.0027334) < 1e-12);
  assert.equal(costPerReview({ ...cost, output_tokens_mean: undefined }), null);
});

test("a scaled cost arm needs its reference arm; without one it has no cost rather than zero", () => {
  const scaled = {
    model: "a",
    usd_per_mtok_input: 10,
    usd_per_mtok_output: 50,
    scaled_from: {
      arm: "ref",
      same_harness: {
        arm: { input_tokens_mean: 50, output_tokens_mean: 30 },
        reference: { input_tokens_mean: 100, output_tokens_mean: 60 },
      },
    },
  };
  const ref = { model: "a", input_tokens_mean: 1000, output_tokens_mean: 200, usd_per_mtok_input: 10, usd_per_mtok_output: 50 };
  const resolved = resolveCostArm({ arms: { scaled, ref } }, "scaled");
  assert.equal(resolved?.input_tokens_mean, 500);
  assert.equal(resolved?.output_tokens_mean, 100);
  assert.equal(resolved?.scaled, true);
  assert.equal(resolveCostArm({ arms: { scaled } }, "scaled"), null);
});

test("a paired interval that spans zero reads as within noise", () => {
  assert.equal(withinNoise({ a: "x", b: "y", split: "s", ci95: [-0.02, 0.03] }), true);
  assert.equal(withinNoise({ a: "x", b: "y", split: "s", ci95: [0.01, 0.03] }), false);
  assert.equal(withinNoise(null), null);
});
