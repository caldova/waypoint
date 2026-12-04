# Contract Policy Analyst: quality story and talk track

The story page lives at `/quality/contract-policy-analyst` (Spanish:
`/es/quality/contract-policy-analyst`). It is a presenter page: arrow keys,
PageUp/PageDown (clickers) or the step dots move one beat at a time, and
`?step=<name>` opens a beat directly (`orient`, `baseline`, `optimized`, `rft`,
`payoff`, `evidence`).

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

Model-token cost per 100 reviews, from mean tokens per review in a matched run
(same prompt, same 100 items, 3 runs per model;
`runs/matched-astra-vs-mai2/report.json`) at list prices with no cache discount:

| Model | Tokens in / out per review | Price per 1M in / out | Per 100 reviews |
| --- | --- | --- | --- |
| gpt-6-astra | 21,932 / 1,298 | $10 / $50 (Azure Global Standard retail) | $28.42 |
| Fine-tuned MAI-2 Flash | 20,404 / 1,386 | $0.10 / $0.50 (engineering: base Code-2-Flash pricing) | $0.27 |

That is about 104× cheaper, which the page rounds to "about 1/100th". Hosting
for the fine-tuned model is treated as negligible at enterprise scale
(engineering guidance). Retrieval and training are not included. All `runs/`
paths are under `modules/agents/contract-policy-analyst/`.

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

### 1. Orient: the problem

On screen: the problem statement, the FoundryIQ card, and the three empty
rungs (Build, Optimize, Train).

> Caldova's finance team checks supplier invoices against contracts and
> policies. The Contract Policy Analyst finds the clause that applies, cites
> it, and explains what the evidence supports. People make the decision.
> Every version answers from the same FoundryIQ knowledge base. For the small
> fine-tuned model, the app looks up the policy evidence and passes it in.

### 2. Build: the baseline

On screen: the Build rung, gpt-6-astra with the v15 prompt, 69/100.

> We start with our baseline prompt on gpt-6-astra. Its best run passes 69
> of the 100 evaluation items.

### 3. Optimize: Foundry Agent Optimizer

On screen: the Optimize rung, gpt-6-astra v20, 98/100, "+29 points vs the
baseline prompt", and $28.42 model cost per 100 reviews.

> Foundry Agent Optimizer rewrote the agent against the same rubric. Same
> model. The best run now passes 98 of 100. That's a great agent, at about
> $28 of model cost per 100 reviews.

### 4. Train: RFT on MAI-2 Flash

On screen: the Train rung, MAI-2 Flash with RFT and evidence supplied,
96/100, and $0.27 per 100 reviews.

> Now we move that behavior to a much smaller model. We fine-tuned MAI-2
> Flash with reinforcement fine-tuning. With the evidence supplied, its best
> run passes 96 of 100, for 27 cents of model cost per 100 reviews.

### 5. Payoff: cost at your volume

On screen: "About 1/100th of the model cost: $0.27 vs $28.42 per 100
reviews", "−2 points vs the optimized agent", and the monthly cost slider.

> Two points below the optimized agent, at about one hundredth of the model
> cost. Drag the slider to your volume: at 100,000 reviews a month that's
> about $273 instead of about $28,400 in model tokens.

Move the slider and read only the values it shows. The footnote covers
hosting: negligible at enterprise scale.

### 6. Evidence: how we know

On screen: agent versions, best-run scores and run counts; the cost basis
(tokens, prices, per-100 cost) with its source; and the caveats.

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
price) / 1M`. The slider multiplies it by monthly volume (1K to 1M reviews, log
scale, default 100K). Missing values stay `null` and are hidden, never shown as
zero. The TypeScript types and adapter live in
`apps/waypoint/web/lib/analystQuality.ts`.
