# Caliber evaluations

Caliber is Waypoint's shared evaluation and fine-tuning support package. It
combines Foundry-native evaluation with local datasets, deterministic graders,
calibration, telemetry harvesting, and RFT/RLE planning.

The current quality target is the hosted `contract-policy-expert`. Historical
`assurance-analyst` artifacts are calibration history, not an active runtime
target.

## Monorepo inputs

| Input | Path |
| --- | --- |
| Hosted agent source and eval contracts | `modules/agents` |
| Contract, policy, invoice, and scenario corpus | `modules/corpus` |
| Shared Caliber package, datasets, and graders | `modules/evals` |
| Optimization plans and promotion artifacts | `modules/optimization` |

Caliber reads these paths and writes generated run artifacts only under ignored
output directories.

## Setup

```bash
cd modules/evals
uv sync
uv run caliber doctor
uv run caliber manifest
```

## Quality workflow

1. Build reviewed train, validation, and evaluation datasets from the corpus.
2. Generate and run the Foundry-native baseline evaluation.
3. Export Foundry output items.
4. Calibrate deterministic Caliber graders.
5. Run Foundry Agent Optimizer and review candidate changes.
6. Use Caliber RFT/RLE planning only after the quality target is stable.
7. Re-evaluate before promotion.

Example planning commands from the repository root:

```bash
uv --directory modules/evals run caliber datasets contract-policy build \
  --ledgerfield-path modules/corpus \
  --agent contract-policy-expert \
  --variants-per-scenario 8

uv --directory modules/evals run caliber optimizer plan \
  --forge-path modules/agents \
  --agent contract-policy-expert \
  --dataset modules/evals/datasets/contract-policy-expert/contract-policy-expert-eval.jsonl

uv --directory modules/evals run caliber rft plan \
  --train modules/evals/datasets/contract-policy-expert/contract-policy-expert-train.jsonl \
  --validation modules/evals/datasets/contract-policy-expert/contract-policy-expert-validation.jsonl \
  --grader modules/evals/graders/contract-policy-expert/contract_policy_evidence_grader.py \
  --base-model <candidate-model> \
  --project-endpoint <foundry-project-endpoint>
```

RFT commands validate and package inputs before any cloud submission. A plan or
package is not evidence that a model was trained or promoted.

## Layout

```text
modules/evals/
├── src/caliber/   # Python package and CLI
├── datasets/      # reviewed seed and evaluation JSONL
├── graders/       # deterministic reward and quality graders
├── docs/          # process and historical continuation notes
├── runs/          # generated eval/job artifacts, ignored
└── outputs/       # generated artifacts, ignored
```

## Guardrails

- Keep train, validation, and evaluation splits separate.
- Preserve stable source references in grounded examples.
- Keep generated output and tenant-specific IDs out of git.
- Review optimizer candidates before changing runtime agent instructions.
- Treat historical agent names and runs as provenance only.
- P2M is retired; do not reintroduce it as an evaluation path.

### Contract Policy Analyst final-test isolation

The repo-local guard consults `runs/cpa-final-test-v2-denylist/registry.jsonl`
and rejects registered final-test identifiers or task hashes. CPA-targeted
optimizer and RFT intake always require a valid registry. For other targets,
shared optimizer plan, SDK optimizer, and RFT package intake require it for
identifiable eval-history or trace sources; when the registry exists, they
check other inspectable inputs too. Eval-history sources require both eval and
run IDs; trace sources require a response or trace ID.

The shared precomputed-eval script, `caliber eval export-output-items`,
`caliber datasets contract-policy foundry-eval-input`, and `caliber rft
prepare-prompts` require the registry for all agents. The output-item exporter
checks IDs before connecting, checks the complete item before reducing it, and
retains source identifiers. `study_optimizer_rows` and selected historical
optimizer and teacher-capture scripts in the local ignored `runs/` tree also
check their inputs; other scripts there do not. Local ignored-script changes
are not distributed with a fresh checkout.

These are local intake checks, not a platform-wide access control. Direct
`azd`, `python -m castia`, SDK/REST calls outside the guarded wrappers, and
other repo entry points and historical scripts can bypass them. Remote dataset
references cannot always be inspected, and material whose origin was stripped
before intake cannot always be identified, especially when the registry is
missing. Checks are point-in-time: replacing inputs or changing the registry
between a check and an external submission can race them. Freeze inputs and
avoid concurrent final-test provisioning during curation. Do not use
final-test data for training, optimization, or candidate selection through
any route.

See
[Foundry traces and fine-tuning](../optimization/docs/FOUNDRY_TRACES_AND_FINE_TUNING.md)
and
[contract-policy-expert process](docs/CONTRACT_POLICY_EXPERT_PROCESS.md).
