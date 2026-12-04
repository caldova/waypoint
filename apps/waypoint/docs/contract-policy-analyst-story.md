# Contract Policy Analyst: quality story and talk track

The story page lives at `/quality/contract-policy-analyst` (Spanish:
`/es/quality/contract-policy-analyst`). It is a stage screen built to fit
1920×1080 (Edge, full screen or not) with no scrollbar. Each step reveals one
rung (header, pass-rate bar and monthly cost together). Unrevealed rungs keep
their space, so nothing shifts. PageDown/PageUp (clickers), the arrow keys,
Space, a click on the stage, or the step dots move one step at a time.

Deep links:

- `?step=` opens a step: `build`, `optimize`, `train`, `payoff`, `evidence`, or
  `0`–`4`. The old names `orient`, `baseline`, `optimized` and `rft` still work.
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
| Train | MAI-2 Flash (`mai-code-2-flash-2026-11-17`), RFT `ckpt-step-16`, with evidence supplied and a small output-format fix | 96/100 (best of 3 runs: 90, 96, 94) | `runs/rft-mai2-r6a-promptrule/eval/judge/ck16-tworow-c*.json` |

Model-token cost per 1K reviews. It comes from mean tokens per review in a
matched run (`runs/matched-astra-vs-mai2/report.json`: same 100 items, 3 runs
per model, using the same fine-tuned ck16 checkpoint as the Train score),
priced at list prices with no cache discount:

| Model | Tokens in / out per review | Price per 1M in / out | Per 1K reviews |
| --- | --- | --- | --- |
| gpt-6-astra (v20) | 21,932 / 1,298 | $10 / $50 (Azure Global Standard retail) | $284.22 |
| Fine-tuned MAI-2 Flash | 20,404 / 1,386 | $0.10 / $0.50 (engineering: base Code-2-Flash pricing) | $2.73 |

That is about 104× lower, or about 99% lower cost. Hosting for the fine-tuned
model is treated as negligible at enterprise scale (engineering guidance).
Retrieval and training are not included.

The Build rung shows no cost. It is the same model as Optimize, and the matched
run has no v15 arm, so the page does not invent a figure. All `runs/` paths are
under `modules/agents/contract-policy-analyst/`.

## Ground rules

- Narration claims only what is on screen. If a number is not visible, do not
  say it.
- Screens stay clean: no red or failed rows, no error panels, no empty panels.
  Caveats live in the evidence beat, in neutral styling.
- Always say "best run" for a score. Never call it an average.
- Describe the MAI-2 stage as "with evidence supplied". The app looks up the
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
run), "v15 prompt", "Same model as Optimize".

> Caldova's Contract Policy Analyst checks supplier invoices against
> contracts and policies, and cites the clause that applies. We start with
> our baseline prompt on gpt-6-astra. Its best run passes 69 of the 100
> evaluation items.

### 2. Optimize: Foundry Agent Optimizer

On screen: the Optimize rung (gpt-6-astra · Agent Optimizer), 98 of 100,
"v20 prompt", $284.22 per 1K reviews, and $284 a month at 1K reviews.

> Foundry Agent Optimizer rewrote the prompt against the same rubric. Same
> model. The best run now passes 98 of 100. That's a great agent, at about
> $284 of model cost per thousand reviews.

### 3. Train: RFT on MAI-2 Flash

On screen: the Train rung (MAI-2 Flash · RFT, "Best value"), 96 of 100,
"Fine-tuned, evidence supplied", $2.73 per 1K reviews, $3 a month at 1K
reviews, and "104× lower cost".

> Now we move that behavior to a much smaller model, fine-tuned with
> reinforcement fine-tuning. With the policy evidence supplied, its best run
> passes 96 of 100, for under $3 per thousand reviews.

### 4. Payoff: cost at your volume

On screen: the payoff band ("~99% lower cost than the optimized agent", "+27
points vs baseline", "$284.22 → $2.73 per 1K reviews · 69 → 98 → 96 of 100
passed") and the what-if slider (20 log steps from 1K to 2M, starting at 1K).

> About 99% lower cost than the optimized agent, and 27 points above where we
> started. Drag the slider to your volume: at 100K reviews a month that's
> $273 instead of $28,422, about $338K a year.

Move the slider and read only the values it shows. "How it's calculated"
opens the token counts, prices and formulas. It also says that Train is 2
points below Optimize and that the policy evidence is supplied. The slider
holds the presenter keys while it has focus; click the stage to hand them
back.

### 5. Evidence: how we know

On screen: agent versions and best-run scores; the cost basis (tokens,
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
| `source`, `notes[]` | Cost-basis source line and caveats |

Cost per review is `(input tokens × input price + output tokens × output
price) / 1M`. The stage shows it per 1K reviews, and the slider multiplies it by
monthly volume (20 log-scale steps from 1K to 2M reviews, default 1K). Missing
values stay `null` and are hidden, never shown as zero. The TypeScript types
and adapter live in `apps/waypoint/web/lib/analystQuality.ts`. The step, key
and slider logic lives in `apps/waypoint/web/lib/qualityStage.ts`, and the stage
UI lives in `apps/waypoint/web/app/components/quality-story/Stage.tsx`.
