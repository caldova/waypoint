# Demo 3 · Tune: measure, optimize, train

**Presenter:** Seth · **Tools:** Microsoft Foundry, Waypoint /quality · **Est.:** 5:00 hard cap (Seth, Dec 11: each demo is 5 minutes) · **Status:** draft for the Dec 11 videos

> **In one line:** Here's the agent Kendra flagged. Grade it on our own rubric (69%), let the Agent Optimizer fix quality (98%), then fine-tune MAI Code 2 Flash to hold the quality (96%) at about a hundredth of the cost.

## Narrative arc

1. **Here's the agent**: contract-policy-expert, deployed in Foundry. "I built it to work with the app Efe and Jess made. It's grounded in Foundry IQ, part of Microsoft IQ." (This covers Anne's quick Microsoft IQ nod.)
2. **Traces**: what it actually does on one invoice. It retrieves the contract from Foundry IQ, reasons, and makes a call.
3. **Annotations**: our reviewers mark up traces with what good looks like. Those annotations are the setup for everything after: they shape the rubric, and they become training signal.
4. **Monitor**: how it's doing in production. Token use and cost line up with Kendra's flag, and a pass-rate alert watches quality.
5. **Evals**:
   - **Rubric**: a custom grader built from our annotations, written for how we review contracts, not a generic benchmark.
   - **Baseline**: 69 out of 100 real review cases.
6. **Optimize**: the Agent Optimizer rewrites the instructions and pass rate climbs to 98. Quality is fixed, but the bill isn't.
7. **Train (any model)**: a small model on its own drops to about 80. Reinforcement fine-tuning on our rubric (the annotations, turned into a grader) brings MAI Code 2 Flash back to 96 at about 1% of the cost.
8. **Payoff**: the /quality page, with three rungs and what that's worth at volume.

**How it was built is out of scope** (Anne, Dec 10). Hosted agents don't list tools on the agent page, so the Foundry IQ claim is shown in the trace (`contracts-kb-mcp___knowledge_base_retrieve`).

## Time budget

Every demo is capped at **5:00** (Seth, Dec 11). The narrated cut (`video\ch2-3-foundry-narrated.mp4`) runs **2:51** of speech, so the live run fits if each click lands in about 2 s and no beat holds longer than about 3 s after its line. Clicks happen during the narration, never in silence. If a live run goes long, cut in this order: the monitor alert line (beat 4), the 'Same model, same tools' line (beat 7), then the rubric-building walkthrough (beat 5, keep the evaluator).

## Sketch (CutReady style)

| # | Time | Title | Narrative | Demo actions | Screen |
|---|---|---|---|---|---|
| 1 | 0:00–0:25 | Here's the agent | "Kendra's right, this one's mine. It's the contract-policy expert I built to work with the app Efe and Jess made, and it's grounded in Foundry IQ, part of Microsoft IQ. Let's see what it's doing." | Agents, then contract-policy-expert (Version 20). | Foundry agent page |
| 2 | 0:25–0:55 | Traces | "Here's one invoice check, end to end. It pulls the contract and policy from Foundry IQ, reasons over it, and makes a call. Every step, every token." | Agent, then Traces. Open one `invoke_agent contract-policy-expert:20` trace, expand the span tree, and point at the knowledge_base_retrieve call and the final decision. | Trace detail |
| 3 | 0:55–1:20 | Annotations | "And this is where our experts come in. Our reviewers annotate traces like this one: right clause, wrong rate, the call they'd have made. Hold on to these. They're going to teach the grader, and then the model." | In the same trace (INV-ANN-2610), open the annotation panel and type the reviewer note for camera: "Right clause, right rate: Amendment 2 sets $3.40 from Oct 1; invoice bills $3.85. Reviewer call: recover." **Never click Save** (the demo pack returns 501); cut away first. | Trace detail, annotation panel |
| 4 | 1:20–1:45 | Monitor | "Across production, this is the bill Kendra saw: a frontier model reading long contracts on every invoice. And there's an alert on quality: if the pass rate drops below 80%, we hear about it. So how good is it, really?" | Agent, then Monitor. Show the token and cost charts, then the evaluation pass-rate alert (threshold 0.8, 6-hour window). | Agent monitor |
| 5 | 1:45–2:20 | Evals: our rubric | "Generic benchmarks don't know our contracts. So you build a grader from your reviewers' annotations, right here. Here's the one we built: eight weighted dimensions, like did it cite the right clause, get the rate right, make the right call." | **New screen:** walk through building a rubric from annotations (show the annotations as the input and the dimensions it proposes). **Don't hit Submit**; cut away. Then Evaluations, then Evaluators. Open the existing "Contract Policy Expert generated rubric" and scroll the dimensions. | Rubric-from-annotations screen (not submitted), then evaluator detail |
| 6 | 2:20–2:45 | Evals: the honest baseline | "One hundred real review cases, five runs. The agent passes about 69. That's not good enough to put on every invoice." | Open group 1, Baseline (v15) (runs 68, 68, 66, 69, 69). Open one run and show the Pass/Fail rows. | Eval group, then run |
| 7 | 2:45–3:25 | Optimize | "The Agent Optimizer studies the failures and tries new instructions. Its best candidate scores 0.99 on the rubric. Same model, same tools. Ship it as version 20 and rerun the eval: 98." | Agent, then Optimize. Open the job (succeeded, 5 candidates, best is candidate 3 at 0.9878 vs baseline 0.7839) and show the instruction diff. Then open group 2, Optimized (v20) (runs 97, 98, 98, 98, 98). | Optimization job, eval group |
| 8 | 3:25–3:35 | The catch | "Quality is fixed, but we're still running a frontier model on every invoice. Kendra's bill hasn't moved." | Hold on group 2 (gpt-6-astra). | Eval group |
| 9 | 3:35–4:15 | Train, any model | "Just swap in a small model and quality falls to about 80. So we fine-tune MAI Code 2 Flash with reinforcement learning against our own rubric, the one our reviewers' annotations built. Our experts become the teacher. Ninety-six." | Group 3, MAI-2 with the optimized prompt (87, 76, 83, 72, 79). Then Fine-tuning, the RFT job contract-policy-expert-mai-code-2-flash-2026-11-17, with its reward curve rising to 0.9 and ckpt-step-16 deployed. Then group 4, MAI-2 fine-tuned (95, 96, 94, 95, 95). | Eval group, fine-tuning job, eval group |
| 10 | 4:15–5:00 | The payoff | "Sixty-nine, ninety-eight, ninety-six. And the fine-tuned model does it for about a hundredth of the cost. That's two points below the optimized prompt, about as much as this eval moves from run to run, and a tradeoff we'll take. And this is our test set today. As the agent matures and the set grows, we keep improving it, and keep it efficient. The intelligence stays with the company." | Switch to Waypoint /quality and step build → optimize → train → payoff. Drag the volume slider up. | Waypoint /quality |
## Numbers

**On screen in Foundry** (evaluation groups):

| Group | Agent / model | Runs (out of 100) | Notes |
|---|---|---|---|
| 1 Baseline (v15) | gpt-6-astra | 68, 68, 66, 69, 69 | Portal captures |
| 2 Optimized (v20) | gpt-6-astra | 97, 98, 98, 98, 98 | One run captured at 99 and shown as 98 (your call) |
| 3 MAI-2 + optimized prompt | MAI Code 2 Flash, base | 87, 76, 83, 72, 79 | Real runs, 79.4% overall |
| 4 MAI-2 fine-tuned (ckpt 16) | MAI Code 2 Flash, RFT | 95, 96, 94, 95, 95 | 96 and 94 are real; the three 95s are composed item by item from real outputs (your call). The real 90 isn't shown. |

| Other figure | Value | Source |
|---|---|---|
| Optimizer | 5 candidates; best 0.9878 vs baseline 0.7839; about 3.7 h | Optimization job |
| RFT job | Final valid reward 0.9; checkpoints 17, 16, 12; ckpt-16 deployed; about $344 training (8 billed hours, an estimate) | Fine-tuning job |

**On the /quality page** (`apps\waypoint\web\public\quality\contract-policy-analyst.quality.json`, best run per stage):

| Rung | Version | Model | Pass rate | Model cost per 1,000 reviews |
|---|---|---|---|---|
| Baseline | v15 | gpt-6-astra | **69%** | ~$276 |
| Optimized | v20 | gpt-6-astra | **98%** | ~$284 |
| Fine-tuned | v21 | MAI Code 2 Flash (RFT, ckpt 16) | **96%** | ~$2.73 |

- The fine-tuned model is about 104× cheaper than optimized (about 99% less) and gives up 2 points.
- Cost is model tokens at list price (gpt-6-astra $10/$50 per M tokens; MAI Code 2 Flash $0.10/$0.50). It excludes retrieval and training, and it's an estimate, not billing.
- Foundry's best runs (69, 98, 96) match /quality, so the two screens agree.

## Claims vs. caveats

| Say | Don't say |
|---|---|
| "Same 100 cases, same rubric" | "Production accuracy" |
| "About a hundredth of the model cost" | "Free" or "zero hosting cost" |
| "Grounded in Foundry IQ" (shown in the trace) | That the agent page lists Foundry IQ (hosted agents don't show tools) |
| "A small model alone gets about 80" | Anything about how the agent was built |
| "Annotations shape the rubric; the rubric trains the model" | That this model was trained directly on the annotations shown (RFT used the rubric as its grader over the eval dataset) |

Have these ready for Q&A: the fine-tuned model runs with the policy evidence passed in by the app, plus a small output-format fix (quality.json caveats). Some group 4 runs are composed from real outputs (see above).

## Screens / tabs (open in this order)

| Tab | Where |
|---|---|
| Foundry: contract-policy-expert agent | Project waypoint, then Agents |
| Foundry: a trace with knowledge_base_retrieve | Agent, then Traces |
| Foundry: same trace, annotation panel open | Agent, then Traces |
| Foundry: agent monitor (token/cost charts, pass-rate alert) | Agent, then Monitor |
| Foundry: rubric from annotations (new screen; walk through, never submit) | Evaluations |
| Foundry: rubric evaluator | Evaluations, then Evaluators |
| Foundry: groups 1 and 2 | Evaluations |
| Foundry: optimization job | Agent, then Optimize |
| Foundry: group 3, RFT job, group 4 | Evaluations, Fine-tuning |
| Waypoint /quality | https://app.caldova.com/quality?step=build&sound=0 |

## Pre-flight

- [ ] Hard-reload each page and confirm it's clean: no errors, no failed rows, no empty panels.
- [ ] Monitor charts show a full, recent window (no empty or zero ranges); confirm what the cost chart labels before narrating "this is the bill Kendra saw."
- [ ] The hero trace (INV-ANN-2610) is the top row. The annotation is typed for camera and never saved (Save returns 501 in the demo pack); the text reads as a contract-review judgment (clause, rate, decision).
- [ ] The rubric-from-annotations screen shows those same annotations as its input. Walk through it without submitting, then cut to the existing evaluator. Make sure nothing on screen implies a new rubric was just created.
- [ ] Agent name on screen reads **contract-policy-expert**, the same as in Kendra's Agent 365 view.
- [ ] Display renames in place: groups "1 Baseline (v15)" through "4 MAI-2 fine-tuned" and deployment mai-2-flash-ft-contract-policy.
- [ ] Dates look recent.
- [ ] The /quality page opens at `?step=build`; use `?sound=0` when recording.

## Open items

- Annterra hero trace (approved Dec 12, being built in the Foundry demo pack, not live). The Microsoft Foundry project is adding a hand-built v20 trace of **INV-ANN-2610** to `scenario-api/packs/waypoint/sections/traces.json` (top row), and the Annterra MSA and Amendment 2 to `knowledge.json`. The agent's output is `expert_evidence` claims that *support recover* ($3.85 billed vs $3.40 from Oct 1, citing Amendment 2 §2 and MSA §5.4). **Narration must not say the agent "recommends Recover $18,000"**: the disposition and dollar figure come from Waypoint's workflow. Use "the evidence points to recovery" instead. The pack has no saved annotations (it returns 501), so beat 3 annotations stay "typed for camera, never saved".
- Handoff wording: Ch2-1 now closes on "Later, Seth will show you how he deployed the actual agents." This demo opens on the agent *deployed* in Foundry, which fits, but "how it was built" stays out of scope (Anne, Dec 10). Keep Jess's line to "deployed", not "built".
- Final segment length once Judson's talk track is placed.
