# Contract Policy Analyst: quality story and talk track

The story is the Quality page ("Contract Policy Analyst: quality and
efficiency") at `/quality` (Spanish: `/es/quality`, Traditional Chinese:
`/zh-TW/quality`). Quality is a single link in the top nav. It is a stage screen built to fit
1920×1080 (Edge, full screen or not) with no scrollbar. Each step reveals one
rung (header, pass-rate bar and monthly cost together). Unrevealed rungs keep
their space, so nothing shifts. PageDown/PageUp (clickers), the arrow keys,
Space, a click on the stage, or the step dots move one step at a time, and
stop at payoff. The evidence tables open in a lightbox from the "Evidence
details" link next to the disclaimer.

Deep links:

- `?step=` opens a step: `build`, `optimize`, `train`, `payoff`, or `0`–`3`.
  The old names `orient`, `baseline`, `optimized` and `rft` still work, and the
  old `evidence` step lands on payoff.
- `?volume=` seeds the what-if slider, for example `?volume=100000`.
- `?detail=` opens a card: `build`, `optimize`, `train`, or `payoff` for "How
  it's calculated".

Every number on the page comes from the committed
`apps/waypoint/web/public/quality/contract-policy-analyst.quality.json` (see
[the data contract](#data-contract)).

## The numbers

Each score is the **best run** of the same 100-item evaluation, judged by the
same rubric (`contract-policy-analyst-rubric` v1, gpt-6-astra judge, pass
threshold 0.8).

| Stage | Agent | Best run | Source |
| --- | --- | --- | --- |
| Build | gpt-6-astra, v15 prompt | 69/100 (best of 5 runs) | `runs/validation-5run-3arm/summary-baseline.json` |
| Optimize | gpt-6-astra, v20 after Foundry Agent Optimizer | 98/100 | published headline figure |
| Train | MAI Code 2 Flash (`mai-code-2-flash (2026-11-17)`), v21 prompt, RFT `ckpt-step-16`, with evidence supplied and a small output-format fix | 96/100 (best of 3 runs: 90, 96, 94) | `runs/rft-mai2-r6a-promptrule/eval/judge/ck16-tworow-c*.json` |

Model-token cost per 1K reviews. It comes from mean tokens per review in a
matched run (`runs/matched-astra-vs-mai2/report.json`: same 100 items, 3 runs
per model, using the same fine-tuned ck16 checkpoint as the Train score),
priced at list prices with no cache discount:

| Model | Tokens in / out per review | Price per 1M in / out | Per 1K reviews |
| --- | --- | --- | --- |
| gpt-6-astra (v15, baseline) | ~21,276 / 1,262 (scaled, see below) | $10 / $50 (Azure Global Standard retail) | $275.86 |
| gpt-6-astra (v20) | 21,932 / 1,298 | $10 / $50 (Azure Global Standard retail) | $284.22 |
| Fine-tuned MAI Code 2 Flash (`mai-code-2-flash (2026-11-17)`) | 20,404 / 1,386 | $0.10 / $0.50 (engineering: base Code-2-Flash pricing) | $2.73 |

Against the optimized agent that is about 104× more efficient (about 99% lower
model cost). Against the baseline it is about 101× more efficient, also about
99%. Hosting for the
fine-tuned model is treated as negligible at enterprise scale (engineering
guidance). Retrieval and training are not included.

The matched run has no v15 arm, so the baseline tokens are scaled rather than
measured there. The 5-run validation
(`runs/validation-5run-3arm/output-items-{baseline,optimized}.json`, 500
samples per arm, same harness) gives mean tokens of 36,802 / 1,112 for v15 and
37,938 / 1,144 for v20. That harness counts tokens differently from the
matched run, so its raw counts are not used. Only its ratios are applied to the
matched v20 tokens: input × 0.9701, output × 0.9723, which gives ~21,276 /
1,262. The page computes this in code (`resolveCostArm` in
`web/lib/analystQuality.ts`) from `cost_model.arms["baseline-astra"].scaled_from`.

All `runs/` paths are under `modules/agents/contract-policy-analyst/`.

## Ground rules

- Narration claims only what is on screen. If a number is not visible, do not
  say it.
- Screens stay clean: no red or failed rows, no error panels, no empty panels.
  Caveats live in the evidence lightbox, in neutral styling.
- Always say "best run" for a score. Never call it an average.
- Say "MAI Code 2 Flash" for the model; use `mai-code-2-flash (2026-11-17)`
  only where a model ID belongs (details, evidence, "How it's calculated").
- Frame cost comparisons as efficiency ("~99% more efficient", "104× more
  efficient"). Dollar figures, tokens and the disclaimer stay as they are.
- Describe the MAI Code 2 Flash stage as "with evidence supplied". The app looks up the
  policy evidence and passes it in, which a small model needs.
- Call the cost a model-token cost estimate, not a bill.
- Do not present the page while the fixture banner is visible.

## Talk track

The subtitle stays up the whole time: "Best run of the same 100-item
evaluation, same rubric judge · Train rung: policy evidence supplied to the
model". So does the disclaimer: "Illustrative inference cost; excludes
fine-tuned model hosting. Actual costs vary with usage." Monthly costs on the
stage are at the slider's volume, which starts at 1K reviews a month.

### 1. Build: the baseline

On screen: the Build rung (gpt-6-astra · baseline), 69 of 100 passed (best
run), "v15 prompt", $275.86 per 1K reviews, "~21.3K in · 1.3K out per
review", and a Baseline cost of $276 a month at 1K reviews. Each rung shows its
average tokens per review under the cost. The "~" marks the baseline's scaled
tokens.

> Caldova's Contract Policy Analyst checks supplier invoices against
> contracts and policies, and cites the clause that applies. We start with
> our baseline prompt on gpt-6-astra. Its best run passes 69 of the 100
> evaluation items.

### 2. Optimize: Foundry Agent Optimizer

On screen: the Optimize rung (gpt-6-astra · Agent Optimizer), 98 of 100,
"v20 prompt", $284.22 per 1K reviews, "21.9K in · 1.3K out per review", and
$284 a month at 1K reviews.

> Foundry Agent Optimizer rewrote the prompt against the same rubric. Same
> model. The best run now passes 98 of 100. That's a great agent, at about
> $284 of model cost per thousand reviews.

### 3. Train: RFT on MAI Code 2 Flash

On screen: the Train rung (MAI Code 2 Flash · RFT, "Best value"), 96 of 100,
"v21 prompt, fine-tuned", $2.73 per 1K reviews, "20.4K in · 1.4K out
per review", $3 a month at 1K reviews, and "104× more efficient".

> Now we move that behavior to a much smaller model, fine-tuned with
> reinforcement fine-tuning. With the policy evidence supplied, its best run
> passes 96 of 100, for under $3 per thousand reviews.

### 4. Payoff: efficiency at your volume

On screen: the payoff band ("~99% more efficient than the optimized agent", "+27
points vs baseline", "$284.22 → $2.73 per 1K reviews · 101× more efficient
than the baseline ($275.86) · 69 → 98 → 96 of 100 passed") and the what-if slider (20
log steps from 1K to 2M, starting at 1K). The yearly-savings figure under the
slider is 12 × (Optimize − Train) monthly cost, so it matches the band's "vs
the optimized agent" framing.

> About 99% more efficient than the optimized agent, and 27 points above where we
> started. Drag the slider to your volume: at 100K reviews a month that's
> $273 instead of $28,422, about $338K a year.

Move the slider and read only the values it shows. "How it's calculated"
opens the token counts, prices and formulas, including how the baseline tokens
are scaled and the savings vs baseline. It also says that Train is 2
points below Optimize and that the policy evidence is supplied. The slider
holds the presenter keys while it has focus; click the stage to hand them
back.

### Evidence lightbox (optional): how we know

Not a step. Open it only if asked, from "Evidence details" next to the
disclaimer on the payoff step; Esc, the X or a click outside closes it, and the
presenter keys do nothing while it is open.

On screen: agent versions and best-run scores; cost efficiency (tokens,
prices, per-1K cost) with its source; and the caveats.

> Every number traces back to a run: the same 100 items, the same judge, and
> measured token counts at list prices.

## Data contract

The page reads `apps/waypoint/web/public/quality/contract-policy-analyst.quality.json`.
When that file is absent, it loads
`public/quality/fixtures/contract-policy-analyst.fixture.json` (a labelled copy
of the same numbers) and shows a "Fixture data" banner. `npm run quality:sync`
can replace the committed file with a pipeline-written
`modules/optimization/evidence/contract-policy-analyst/quality.json`; it
refuses files marked `"fixture": true`.

- **Arms:** `baseline-astra`, `optimized-astra` and `mai2-rft`. The Build and
  Optimize rungs read one frontier track (`baseline-<track>` +
  `optimized-<track>`, track `astra62` or `astra`); the Train rung is always
  `mai2-rft`. An optional `mai2-base` arm adds an untuned marker. The track
  switcher appears only when both tracks are complete.
- **Headline split:** `eval-100` (`headline_split`). Optional
  `regression_splits` add a split switcher; the published file has none.
- `benchmark.splits.<id>.{rows, source_families}`, `grader.version` and
  `grader.pass_threshold` feed the evidence lineage line.
- `rft_job.{base_model, checkpoint}` names the tuned model.

Per arm, for the headline split:

| Field | Used for |
| --- | --- |
| `pass_rate`, `unique_cases` | Score shown as passed/cases (`round(pass_rate × unique_cases)`) |
| `selection: "best_run"`, `runs` | "best run" label and run count; `runs` is the number of runs the best was picked from |
| `rubric_dimensions`, `retrieval.*`, `critical_failures`, `tokens_mean` | Optional evidence tables; a table or row appears only when every arm measured it |
| top-level `comparisons[]` (`a`, `b`, `split`, `ci95`) | Optional "matches" wording when the paired interval spans zero |

Top-level `cost_model`:

| Field | Used for |
| --- | --- |
| `arms.<arm>.{input_tokens_mean, output_tokens_mean}` | Measured mean tokens per review |
| `arms.<arm>.{usd_per_mtok_input, usd_per_mtok_output}` | List price per 1M tokens |
| `arms.<arm>.scaled_from.{arm, source, same_harness.{arm, reference}}` | Instead of measured tokens: reference arm's tokens × (same-harness arm ÷ reference) means |
| `source`, `notes[]` | Cost-basis source line and caveats |

Cost per review is `(input tokens × input price + output tokens × output
price) / 1M`. The stage shows it per 1K reviews, and the slider multiplies it by
monthly volume (20 log-scale steps from 1K to 2M reviews, default 1K). Missing
values stay `null` and are hidden, never shown as zero. The TypeScript types
and adapter live in `apps/waypoint/web/lib/analystQuality.ts`. The step, key
and slider logic lives in `apps/waypoint/web/lib/qualityStage.ts`, and the stage
UI lives in `apps/waypoint/web/app/components/quality-story/Stage.tsx`.
