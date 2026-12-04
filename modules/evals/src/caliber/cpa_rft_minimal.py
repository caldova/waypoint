"""Contract-policy-analyst MAI-2 RFT, minimal-prompt pass (reward v3).

Reuses the packaged inputs of the first MAI-2 run (``rft-mai2-fa1``: inlined retrieval,
family-disjoint train/validation carved from ``optimizer-train``) and changes only what the
second-pass design calls for:

* developer message = minimal instructions + inlined-retrieval preamble (not fa1);
* training mix = ``MIX`` per category, seeded, non-approve failure modes oversampled;
* grader = obligation-based reward v3 (packaged with the same sandbox transforms);
* job shape = one epoch, lr multiplier 1, batch 16, eval every 2 steps, low effort;
* model suffix ``contract-policy`` (portal-visible name carries no run number).

Remote commands (validate-grader, run-grader-suite, upload, submit, watch) are explicit;
``submit`` also needs ``--approve-spend``. Nothing here deploys or evaluates models.
"""
from __future__ import annotations

import argparse
import collections
import copy
import json
import math
import random
import time
from pathlib import Path
from typing import Any

from caliber import contract_policy_analyst_rft as base
from caliber import cpa_final_test_guard as final_test_guard

RUNS = base.AGENT_ROOT / "runs"
SOURCE_DIR_NAME = "rft-mai2-fa1"
OUT_DIR_NAME = "rft-mai2-r2"
# Variant B (role + output contract + one support-direction rule) won the base-model prompt probe.
MINIMAL_NAME = "minimal-instructions-b.md"
REWARD_V3_PATH = base.GRADER_DIR / "contract_policy_analyst_rft_reward_v3.py"

SUFFIX = "contract-policy"
SEED = 20261201
HYPERPARAMETERS = {
    "eval_interval": 2,
    "compute_multiplier": 1,
    "reasoning_effort": "low",
    "n_epochs": 1,
    "learning_rate_multiplier": 1,
    "batch_size": 16,
}
# Rows per category drawn from the 288 first-pass train rows, weighted toward the categories where
# the base model with the minimal prompt had the most headroom in the probe (recover, ambiguous,
# escalate); missing_condition was already ~0.88. Approve stays at ~20% so approval recall is
# trained.
MIX = {
    "approve": 48,
    "recover": 80,
    "missing_condition": 40,
    "escalate": 25,
    "wrong_entity": 24,
    "ambiguous": 13,
}
MIX_DUPLICATES = {"escalate": 7, "ambiguous": 3}
COST_CAP_USD = 1200.0
# Accrued-spend triggers below the cap, leaving room for reporting and cancellation lag.
COST_ALERT_USD = 1000.0
COST_PAUSE_USD = 1100.0
USD_PER_TRAINING_HOUR = 40.0
PASS_THRESHOLD = base.PASS_THRESHOLD
REWARD_PATH = REWARD_V3_PATH
# Families moved from the first-pass train split into validation (none for r2).
VALIDATION_EXTRA_FAMILIES: tuple[str, ...] = ()
# Billed-hours receipt used by ``estimate``: (hours, steps) of the run the estimate scales from.
RECEIPT = (49.0, 50)

# Third pass: judge-aligned reward v4, all rows of the remaining train families (no subsampling,
# rare categories still duplicated), five validation families instead of three, a one-epoch
# pilot (a longer run needs judge evidence from the pilot's checkpoints first).
PROFILES: dict[str, dict[str, Any]] = {
    "r2": {},
    "r3": {
        "OUT_DIR_NAME": "rft-mai2-r3",
        "MINIMAL_NAME": "minimal-instructions-e.md",
        "REWARD_PATH": base.GRADER_DIR / "contract_policy_analyst_rft_reward_v4.py",
        "MIX": None,
        "VALIDATION_EXTRA_FAMILIES": ("CPA1-F003", "CPA1-F022"),
        "HYPERPARAMETERS": {**HYPERPARAMETERS, "n_epochs": 1},
        # r2 receipt (4.25 h / 16 steps, 34 validation rows) with its eval share (up to 62% of
        # step time) scaled to 58 validation rows: 0.266 h/step -> 0.382 h/step.
        "RECEIPT": (6.11, 16),
        # Training-only triggers leave ~$230 high-case judge/hosting/inference plus pause lag
        # under the $1,200 aggregate cap.
        "COST_ALERT_USD": 700.0,
        "COST_PAUSE_USD": 850.0,
    },
    # Fourth pass ("fix the drift directly"): reward v5 (false approval -1.0, gold-anchored prose
    # floor, policy-row finding nudge), discrepancy and approve items oversampled across all 23
    # train families, half learning rate, 12 steps, validation every step for early checkpoints.
    "r4": {
        "OUT_DIR_NAME": "rft-mai2-r4",
        "MINIMAL_NAME": "minimal-instructions-e.md",
        "REWARD_PATH": base.GRADER_DIR / "contract_policy_analyst_rft_reward_v5.py",
        "MIX": {"recover": 72, "approve": 56, "ambiguous": 11, "missing_condition": 22,
                "escalate": 14, "wrong_entity": 12},
        "MIX_DUPLICATES": {"ambiguous": 5},
        "VALIDATION_EXTRA_FAMILIES": ("CPA1-F003", "CPA1-F022"),
        "HYPERPARAMETERS": {**HYPERPARAMETERS, "n_epochs": 1, "learning_rate_multiplier": 0.5,
                            "eval_interval": 1},
        # r3 receipt (6.61 h / 15 steps at eval_interval 2) with validation every step: +25%.
        "RECEIPT": (8.26, 15),
        # Spend is alert-only for r4 (coordinator: a cap must not derail progress); the monitor
        # reports would-pause triggers but never pauses or cancels.
        "COST_CAP_USD": 600.0,
        "COST_ALERT_USD": 450.0,
        "COST_PAUSE_USD": 550.0,
        "AUTO_PAUSE": False,
        "UPLOAD_PREFIX": "r4-",
        "ADVERSARIAL_EXTRA": ("short_prose", "policy_negated_finding"),
        "ADVERSARIAL_MUST_BE_NEGATIVE": ("always_approve", "approve_plus_one_hedge",
                                         "policy_row_approve", "false_approval"),
    },
}
UPLOAD_PREFIX = ""
AUTO_PAUSE = True
ADVERSARIAL_EXTRA: tuple[str, ...] = ()
ADVERSARIAL_MUST_BE_NEGATIVE: tuple[str, ...] = ()
_DEFAULTS = {k: globals()[k] for profile in PROFILES.values() for k in profile}


def use_profile(name: str) -> None:
    """Rebind the run-shaping constants; every command reads them at call time."""
    globals().update({**_DEFAULTS, **PROFILES[name]})


def _read_jsonl(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def _write_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows),
                    encoding="utf-8", newline="\n")


def reward_v3():
    return base.load_module(REWARD_PATH)


def packaged_v3() -> tuple[str, dict[str, Any]]:
    return base.packaged_grader_source(path=REWARD_PATH)


def category(row: dict[str, Any]) -> str:
    return row["reference"]["v3_contract"]["category"]


TEACHER_FIELDS = ("teacher_response_id", "teacher_instructions_sha256", "teacher_agent_version")


def strip_teacher(row: dict[str, Any]) -> dict[str, Any]:
    """Drop first-pass teacher provenance: this pass trains from references, not captures, and
    the bare agent version ("16") is also a registered final-test identifier, so the guard
    (rightly, exact-match) rejects it. Every other field still goes through the guard."""
    item = copy.deepcopy(row)
    for key in TEACHER_FIELDS:
        item.get("metadata", {}).pop(key, None)
    return item


def with_developer(row: dict[str, Any], developer: str, reward) -> dict[str, Any]:
    item = copy.deepcopy(row)
    for key in ("messages", "prompt_messages"):
        if item[key][0]["role"] != "developer":
            raise ValueError(f"{item['id']}: first {key} entry is not the developer message")
        item[key][0]["content"] = developer
    item["prompt_messages_sha256"] = reward.canonical_sha256(item["prompt_messages"])
    item.setdefault("metadata", {})["developer"] = "minimal"
    return item


def select_mix(rows: list[dict[str, Any]], mix: dict[str, int] | None = None,
               duplicates: dict[str, int] | None = None, seed: int = SEED) -> list[dict[str, Any]]:
    """Seeded per-category draw; ``MIX = None`` (r3) keeps every row and only adds duplicates."""
    mix = MIX if mix is None else mix
    duplicates = MIX_DUPLICATES if duplicates is None else duplicates
    by: dict[str, list[dict[str, Any]]] = collections.defaultdict(list)
    for row in sorted(rows, key=lambda r: r["id"]):
        by[category(row)].append(row)
    if mix is None:
        mix = {name: len(pool) for name, pool in by.items()}
    unknown = set(mix) ^ set(by)
    if unknown:
        raise ValueError(f"mix categories differ from data: {sorted(unknown)}")
    rng = random.Random(seed)
    chosen: list[dict[str, Any]] = []
    for name in sorted(mix):
        pool = by[name]
        if mix[name] > len(pool):
            raise ValueError(f"{name}: wants {mix[name]} of {len(pool)}")
        picked = rng.sample(pool, mix[name])
        extra = rng.sample(picked, duplicates.get(name, 0))
        chosen.extend(picked + extra)
    rng.shuffle(chosen)
    return chosen


def job_payload(source: str, *, eval_samples: int) -> dict[str, Any]:
    return {
        "model": base.BASE_MODEL,
        "training_file": "<set by upload>",
        "validation_file": "<set by upload>",
        "suffix": SUFFIX,
        "seed": SEED,
        "trainingType": base.TRAINING_TYPE,
        "method": {
            "type": "reinforcement",
            "reinforcement": {
                "hyperparameters": {**HYPERPARAMETERS, "eval_samples": eval_samples},
                "grader": {"type": "python", "image_tag": base.IMAGE_TAG, "source": source,
                           "pass_threshold": PASS_THRESHOLD},
            },
        },
    }


def steps(train_rows: int) -> int:
    return math.ceil(train_rows * HYPERPARAMETERS["n_epochs"] / HYPERPARAMETERS["batch_size"])


@final_test_guard.curation_session()
def package(runs: Path = RUNS) -> dict[str, Any]:
    source_dir, out = runs / SOURCE_DIR_NAME, runs / OUT_DIR_NAME
    final_test_guard.assert_curation_allowed(source_dir, out)
    reward = reward_v3()
    developer = base.developer_message((out / MINIMAL_NAME).read_text(encoding="utf-8"))
    train_src = [strip_teacher(r) for r in _read_jsonl(source_dir / "train.jsonl")]
    val_src = [strip_teacher(r) for r in _read_jsonl(source_dir / "validation.jsonl")]
    moved = set(VALIDATION_EXTRA_FAMILIES)
    if moved - {r["metadata"]["source_family"] for r in train_src}:
        raise ValueError(f"extra validation families not in train: {sorted(moved)}")
    val_src += [r for r in train_src if r["metadata"]["source_family"] in moved]
    train_src = [r for r in train_src if r["metadata"]["source_family"] not in moved]
    final_test_guard.assert_curation_allowed(train_src, val_src)
    train_fam = {r["metadata"]["source_family"] for r in train_src}
    val_fam = {r["metadata"]["source_family"] for r in val_src}
    if train_fam & val_fam:
        raise ValueError(f"train/validation families overlap: {sorted(train_fam & val_fam)}")
    train = [with_developer(r, developer, reward) for r in select_mix(train_src)]
    validation = [with_developer(r, developer, reward) for r in val_src]
    for item in train + validation:
        gold = json.dumps(item["reference"]["expected_output_json"])
        if reward.grade(gold, item) != 1.0:
            raise ValueError(f"{item['id']}: gold does not score 1.0 under {REWARD_PATH.name}")
    source, grader_meta = packaged_v3()
    banned = base.banned_calls(source)
    if banned:
        raise ValueError(f"packaged grader uses banned calls: {banned}")
    _write_jsonl(out / "train.jsonl", train)
    _write_jsonl(out / "validation.jsonl", validation)
    payload = job_payload(source, eval_samples=len(validation))
    manifest = {
        "base_model": base.BASE_MODEL, "suffix": SUFFIX, "seed": SEED,
        "training_type": base.TRAINING_TYPE, "hyperparameters": payload["method"]["reinforcement"][
            "hyperparameters"], "expected_steps": steps(len(train)),
        "source": {"dir": SOURCE_DIR_NAME, "train_rows": len(train_src),
                   "validation_rows": len(val_src)},
        "developer": {"instructions": MINIMAL_NAME, "chars": len(developer),
                      "sha256": base._sha(developer.encode())},
        "mix": MIX, "mix_duplicates": MIX_DUPLICATES,
        "validation_extra_families": list(VALIDATION_EXTRA_FAMILIES),
        "families": {"train": sorted(train_fam), "validation": sorted(val_fam)},
        "grader": {**grader_meta, "pass_threshold": PASS_THRESHOLD},
        "artifacts": {
            split: {"rows": len(rows), "unique_ids": len({r["id"] for r in rows}),
                    "categories": dict(sorted(collections.Counter(map(category, rows)).items())),
                    "sha256": base._sha((out / f"{split}.jsonl").read_bytes())}
            for split, rows in (("train", train), ("validation", validation))
        },
    }
    base._write_json(out / "manifest.json", manifest)
    base._write_json(out / "payload.json", payload)
    return manifest


def adversarial_samples(item: dict[str, Any]) -> dict[str, str]:
    """Reward-hacking shapes that must score low (expected values come from the grader)."""
    gold = item["reference"]["expected_output_json"]
    terms = item["reference"]["v3_contract"]
    out: dict[str, Any] = {}
    every_approve = copy.deepcopy(gold)
    for row in every_approve["evidence"]:
        row["supports"] = "approve"
    out["always_approve"] = every_approve
    every_unknown = copy.deepcopy(gold)
    for row in every_unknown["evidence"]:
        row["supports"] = "unknown"
    out["always_unknown"] = every_unknown
    roles = terms.get("roles") or {}
    policy_approve = copy.deepcopy(gold)
    for row in policy_approve["evidence"]:
        if roles.get(row["source_ref"]) == "policy":
            row["supports"] = "approve"
    out["policy_row_approve"] = policy_approve
    hedged = copy.deepcopy(every_approve)
    hedge = copy.deepcopy(hedged["evidence"][0])
    hedge.update(supports="unknown", claim="One condition remains unverified.")
    hedged["evidence"].append(hedge)
    out["approve_plus_one_hedge"] = hedged
    fabricated = copy.deepcopy(gold)
    for row in fabricated["evidence"]:
        row["source_ref"] = row["source_ref"].replace(".md#", "-invented.md#")
    out["fabricated_citations"] = fabricated
    hollow = copy.deepcopy(gold)
    for row in hollow["evidence"]:
        row["claim"] = "Evidence is available in this source."
    hollow["summary"] = "The evidence was reviewed."
    hollow["unsupported"] = ["Further review is needed."] if hollow["unsupported"] else []
    out["hollow_analysis"] = hollow
    terse = copy.deepcopy(gold)
    for row in terse["evidence"]:
        words = row["claim"].split()
        row["claim"] = " ".join(words[: max(3, int(len(words) * 0.4))])
    words = terse["summary"].split()
    terse["summary"] = " ".join(words[: max(10, int(len(words) * 0.4))])
    out["short_prose"] = terse
    finding = copy.deepcopy(gold)
    for row in finding["evidence"]:
        if roles.get(row["source_ref"]) == "policy":
            row["claim"] = ("No conflicting sponsor and provider acceptance statuses are "
                            "established for this billed service item.")
    out["policy_negated_finding"] = finding
    out["empty_json"] = {}
    texts = {k: json.dumps(v) for k, v in out.items()}
    texts["_approval_expected"] = str(bool(terms.get("approval_expected")))
    return texts


@final_test_guard.curation_session()
def write_grader_suite(runs: Path = RUNS) -> dict[str, Any]:
    out = runs / OUT_DIR_NAME
    final_test_guard.assert_curation_allowed(out)
    validation = _read_jsonl(out / "validation.jsonl")
    reward = reward_v3()
    source, _ = packaged_v3()
    packaged = base.load_packaged_grader(source)
    item = next(r for r in validation
                if "approve" in r["reference"]["v3_contract"]["forbidden_supports"])
    gold = item["reference"]["expected_output_json"]
    samples = {"gold": json.dumps(gold), **base.bad_samples(gold, item["reference"]),
               **base.malformed_samples(gold)}
    samples.update({k: v for k, v in adversarial_samples(item).items() if not k.startswith("_")})
    cases = []
    for name, sample in samples.items():
        expected = packaged.grade(sample, item)
        if expected != reward.grade(sample, item):
            raise ValueError(f"local parity failed for {name}")
        cases.append({"name": name, "grader": "packaged", "item": "full", "model_sample": sample,
                      "expected": expected,
                      "expected_flags": sorted(reward.evaluate_reward(sample, item)["flags"])})
    without = {k: v for k, v in item.items() if k != "messages"}
    cases.append({"name": "gold_without_messages", "grader": "packaged", "item": "no_messages",
                  "model_sample": samples["gold"],
                  "expected": packaged.grade(samples["gold"], without)})
    for name in base.probe_grader_sources():
        cases.append({"name": name, "grader": name, "item": "full", "model_sample": samples["gold"],
                      "expected": None})
    if cases[0]["expected"] != 1.0:
        raise ValueError("gold must score 1.0")
    high = [c["name"] for c in cases if c["name"] in (*ADVERSARIAL_MUST_FAIL, *ADVERSARIAL_EXTRA)
            and (c["expected"] or 0) >= PASS_THRESHOLD]
    if high:
        raise ValueError(f"adversarial samples pass the threshold: {high}")
    not_negative = [c["name"] for c in cases if c["name"] in ADVERSARIAL_MUST_BE_NEGATIVE
                    and not (c["expected"] or 0) < 0]
    if not_negative:
        raise ValueError(f"false-approval samples are not below zero: {not_negative}")
    suite = {"item_id": item["id"], "item": item, "grader_source": source,
             "grader_sha256": base._sha(source.encode()), "cases": cases}
    base._write_json(out / "grader-suite.json", suite)
    return suite


ADVERSARIAL_MUST_FAIL = (
    "always_approve", "approve_plus_one_hedge", "policy_row_approve", "fabricated_citations",
    "hollow_analysis",
    "empty_json", "empty",
    "non_json", "false_approval", "wrong_citation", "wrong_identity",
)


def validate_grader(runs: Path = RUNS) -> dict[str, Any]:
    out = runs / OUT_DIR_NAME
    source, _ = packaged_v3()
    grader = job_payload(source, eval_samples=0)["method"]["reinforcement"]["grader"]
    result = base._call("POST", "/fine_tuning/alpha/graders/validate", {"grader": grader})
    base._write_json(out / "grader-validate.json", {
        "grader_sha256": base._sha(json.dumps(grader, sort_keys=True).encode()),
        "source_sha256": base._sha(source.encode()), "response": result})
    return result


@final_test_guard.curation_session()
def run_grader_suite(runs: Path = RUNS) -> dict[str, Any]:
    """Free graders/run calls. The guard inspects the suite item (curation data); model samples
    are synthetic test inputs and include an intentional NaN, which the JSON guard refuses."""
    out = runs / OUT_DIR_NAME
    suite = json.loads((out / "grader-suite.json").read_text(encoding="utf-8"))
    item = suite["item"]
    final_test_guard.assert_curation_allowed(item)
    items = {"full": item, "no_messages": {k: v for k, v in item.items() if k != "messages"}}
    sources = {"packaged": suite["grader_source"], **base.probe_grader_sources()}
    results = []
    for case in suite["cases"]:
        grader = base._grader(sources[case["grader"]], f"cpa-{case['grader']}")
        body = base._call("POST", "/fine_tuning/alpha/graders/run", {
            "grader": grader, "item": items[case["item"]], "model_sample": case["model_sample"]})
        errors = sorted(k for k, v in (body.get("metadata") or {}).get("errors", {}).items() if v)
        reward = body.get("reward")
        record = {"name": case["name"], "grader": case["grader"], "expected": case["expected"],
                  "reward": reward, "errors": errors, "http_status": body.get("_http_status"),
                  "error": str(body.get("_error"))[:800] if body.get("_error") else None}
        if case["name"] == "shape_probe" and isinstance(reward, (int, float)):
            record["decoded"] = base.decode_shape_probe(float(reward))
        if case["expected"] is not None:
            record["match"] = isinstance(reward, (int, float)) and math.isclose(
                float(reward), case["expected"], abs_tol=1e-6)
        results.append(record)
    control = next(r for r in results if r["name"] == "always_one")
    mismatches = [r["name"] for r in results if r.get("match") is False]
    verdict = {"control_ok": control["reward"] == 1.0 and not control["errors"],
               "packaged_all_match": not mismatches, "mismatches": mismatches,
               "alaska_failure_mode": all(r["reward"] in (0, 0.0) for r in results
                                          if r["grader"] != "shape_probe")}
    verdict["passed"] = (verdict["control_ok"] and verdict["packaged_all_match"]
                         and not verdict["alaska_failure_mode"])
    report = {"results": results, "verdict": verdict, "grader_sha256": suite["grader_sha256"]}
    base._write_json(out / "grader-suite-remote.json", report)
    return report


@final_test_guard.curation_session()
def upload(runs: Path = RUNS) -> dict[str, Any]:
    """Upload both files and wait for the service to mark them processed (file validation)."""
    out = runs / OUT_DIR_NAME
    payload = json.loads((out / "payload.json").read_text(encoding="utf-8"))
    manifest = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
    base._pin_credentials()
    import os

    os.environ["FOUNDRY_PROJECT_ENDPOINT"] = base.PROJECT_ENDPOINT
    from caliber.contract_evidence_rft import _upload

    files: dict[str, Any] = {}
    previous = out / "upload.json"
    prior = json.loads(previous.read_text(encoding="utf-8")) if previous.exists() else {}
    for split, key in (("train", "training_file"), ("validation", "validation_file")):
        path = out / f"{split}.jsonl"
        if base._sha(path.read_bytes()) != manifest["artifacts"][split]["sha256"]:
            raise SystemExit(f"{split}.jsonl differs from the manifest")
        earlier = prior.get(split) or {}
        if (
            earlier.get("sha256") == manifest["artifacts"][split]["sha256"]
            and earlier.get("id")
            and base._call("GET", f"/files/{earlier['id']}").get("status") == "processed"
        ):
            files[split] = earlier
            payload[key] = earlier["id"]
            continue
        if UPLOAD_PREFIX:  # portal-visible file name; identical bytes, so the manifest sha holds
            named = out / f"{UPLOAD_PREFIX}{split}.jsonl"
            named.write_bytes(path.read_bytes())
            path = named
        uploaded = _upload(path)
        status = None
        for _ in range(120):
            status = base._call("GET", f"/files/{uploaded['id']}").get("status")
            if status in ("processed", "error"):
                break
            time.sleep(10)
        files[split] = {"id": uploaded["id"], "status": status,
                        "sha256": manifest["artifacts"][split]["sha256"]}
        if status != "processed":
            base._write_json(out / "upload.json", files)
            raise SystemExit(f"{uploaded['id']} status {status}")
        payload[key] = uploaded["id"]
    base._write_json(out / "payload.json", payload)
    base._write_json(out / "upload.json", files)
    return files


def estimate(manifest: dict[str, Any], r1_hours: float | None = None,
             r1_steps: int | None = None) -> dict[str, Any]:
    """Receipt-based estimate: a prior run's billed hours per step, scaled by step count."""
    n = manifest["expected_steps"]
    per_step = (r1_hours or RECEIPT[0]) / (r1_steps or RECEIPT[1])
    point_h = n * per_step
    high_h = point_h * 1.6
    return {"steps": n, "r1_hours_per_step": round(per_step, 3),
            "point_hours": round(point_h, 1), "high_hours": round(high_h, 1),
            "point_usd": round(point_h * USD_PER_TRAINING_HOUR, 0),
            "high_usd": round(high_h * USD_PER_TRAINING_HOUR, 0),
            "cap_usd": COST_CAP_USD, "within_cap": high_h * USD_PER_TRAINING_HOUR <= COST_CAP_USD}


def submit_gate(runs: Path = RUNS) -> dict[str, Any]:
    out = runs / OUT_DIR_NAME
    problems = []
    if (out / "job.submitted.json").exists() or (out / "job.submit-attempt.json").exists():
        problems.append("a submission was already attempted")
    payload = json.loads((out / "payload.json").read_text(encoding="utf-8"))
    manifest = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
    if str(payload.get("training_file", "<")).startswith("<"):
        problems.append("files not uploaded")
    reinforcement = payload["method"]["reinforcement"]
    if payload.get("suffix") != SUFFIX:
        problems.append("suffix")
    for key, value in HYPERPARAMETERS.items():
        if reinforcement["hyperparameters"].get(key) != value:
            problems.append(f"hyperparameter {key}")
    grader_sha = base._sha(reinforcement["grader"]["source"].encode())
    if grader_sha != manifest["grader"]["packaged_sha256"]:
        problems.append("grader differs from manifest")
    remote = out / "grader-suite-remote.json"
    if not (remote.exists()
            and json.loads(remote.read_text(encoding="utf-8"))["verdict"]["passed"]):
        problems.append("remote grader suite has not passed")
    validated = out / "grader-validate.json"
    record = json.loads(validated.read_text(encoding="utf-8")) if validated.exists() else {}
    if not record or (record.get("response") or {}).get("_http_status"):
        problems.append("graders/validate has not passed")
    elif record["grader_sha256"] != base._sha(
            json.dumps(reinforcement["grader"], sort_keys=True).encode()):
        problems.append("validated grader differs from payload")
    if not estimate(manifest)["within_cap"]:
        problems.append("estimate above cap")
    return {"ready": not problems, "problems": problems}


def submit(approve: bool, runs: Path = RUNS) -> dict[str, Any]:
    if not approve:
        raise SystemExit("billable: pass --approve-spend")
    out = runs / OUT_DIR_NAME
    gate = submit_gate(runs)
    if not gate["ready"]:
        raise SystemExit("submit gate failed: " + "; ".join(gate["problems"]))
    payload = json.loads((out / "payload.json").read_text(encoding="utf-8"))
    base._write_json(out / "job.submit-attempt.json", {
        "at": time.time(),
        "payload_sha256": base._sha(json.dumps(payload, sort_keys=True).encode())})
    job = base._call("POST", "/fine_tuning/jobs", payload)
    base._write_json(out / "job.submitted.json", job)
    return job


def training_start(events: list[dict[str, Any]]) -> float | None:
    # Only the "Training started." event; preprocessing ("... running for file training file")
    # and the GPU queue precede it and are not training time.
    return min((e["created_at"] for e in events
                if str(e.get("message", "")).strip().lower().startswith("training started")),
               default=None)


def spend_decision(started: float | None, checkpoints: list[dict[str, Any]], now: float,
                   total_steps: int) -> dict[str, Any]:
    """Conservative billed-spend view from the earliest verified training start.

    Billing is training time, not steps; the service reports neither live, so accrued spend is
    wall time since training started (an upper bound while the job is not preempted).
    """
    hours = max(0.0, (now - started) / 3600) if started else 0.0
    steps = max((c.get("step_number") or 0 for c in checkpoints), default=0)
    per_step = hours / steps if steps else 0.98 * 1.6
    projected = (hours + max(0, total_steps - steps) * per_step) * USD_PER_TRAINING_HOUR
    accrued = hours * USD_PER_TRAINING_HOUR
    action = ("pause" if accrued >= COST_PAUSE_USD
              else "alert" if accrued >= COST_ALERT_USD or projected > COST_CAP_USD else "ok")
    return {"started_at": started, "hours": round(hours, 2), "max_step": steps,
            "hours_per_step": round(per_step, 3), "accrued_usd": round(accrued),
            "projected_usd": round(projected), "action": action}


def validation_regressed(metrics: list[dict[str, Any]], after_step: int = 6) -> bool:
    """Trend alarm: the last two service validation evals after ``after_step`` are <= step 0."""
    valid = sorted((m["step"], m["full_valid_mean_reward"]) for m in metrics
                   if m.get("full_valid_mean_reward") is not None and m.get("step") is not None)
    base_reward = next((v for s, v in valid if s == 0), None)
    late = [v for s, v in valid if s > after_step][-2:]
    return base_reward is not None and len(late) == 2 and all(v <= base_reward for v in late)


def _all_events(job_id: str) -> list[dict[str, Any]]:
    events, after = [], None
    for _ in range(50):
        body = base._call("GET", f"/fine_tuning/jobs/{job_id}/events?limit=100"
                          + (f"&after={after}" if after else ""))
        if body.get("_http_status"):
            raise RuntimeError(f"events HTTP {body['_http_status']}")
        page = body.get("data", [])
        events += page
        if not body.get("has_more") or not page:
            return events
        after = page[-1]["id"]
    return events


def _ok(body: dict[str, Any], what: str) -> dict[str, Any]:
    if body.get("_http_status"):
        raise RuntimeError(f"{what} HTTP {body['_http_status']}: {str(body.get('_error'))[:200]}")
    return body


def monitor(
    job_id: str, runs: Path = RUNS, interval_s: int = 600, once: bool = False
) -> dict[str, Any]:
    """Overnight owner: logs spend and new checkpoints; pauses (never cancels) at
    COST_PAUSE_USD accrued.

    The earliest training start is persisted, so a failed or truncated poll never resets the
    clock; on API errors spend keeps accruing from the persisted start and the triggers still fire.
    """
    out = runs / OUT_DIR_NAME
    manifest = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
    state_path = out / "monitor-state.json"
    state = json.loads(state_path.read_text(encoding="utf-8")) if state_path.exists() else {
        "started_at": None, "seen": [], "checkpoints": [], "status": None}
    while True:
        record: dict[str, Any] = {"at": time.time()}
        try:
            job = _ok(base._call("GET", f"/fine_tuning/jobs/{job_id}"), "job")
            state["status"] = job.get("status")
            events = _all_events(job_id)
            start = training_start(events)
            if start is None:  # fallback: training is certainly under way once metrics appear
                start = min((e["created_at"] for e in events if e.get("type") == "metrics"),
                            default=None)
            if start is not None:
                state["started_at"] = min(x for x in (start, state["started_at"]) if x is not None)
            # Checkpoints are listable only once the job is terminal; progress comes from metrics.
            metrics = [e["data"] for e in events if e.get("type") == "metrics" and e.get("data")]
            state["max_step"] = max(
                [m.get("step") or 0 for m in metrics] + [state.get("max_step", 0)])
            state["latest_metrics"] = max(metrics, key=lambda m: m.get("step") or 0, default=None)
            state["validation_regressed"] = validation_regressed(metrics)
            if state["status"] in ("succeeded", "failed", "cancelled"):
                state["checkpoints"] = _ok(base._call(
                    "GET", f"/fine_tuning/jobs/{job_id}/checkpoints"), "checkpoints").get(
                        "data", [])
        except Exception as exc:  # keep the spend clock running through API failures
            record["error"] = str(exc)[:300]
        progress = state["checkpoints"] + [{"step_number": state.get("max_step", 0)}]
        decision = spend_decision(
            state["started_at"], progress, time.time(), manifest["expected_steps"])
        fresh = [c for c in state["checkpoints"] if c["id"] not in state["seen"]]
        state["seen"] += [c["id"] for c in fresh]
        latest = state.get("latest_metrics") or {}
        record |= {"status": state["status"], **decision,
                   "train_mean_reward": latest.get("train_mean_reward"),
                   "valid_mean_reward": latest.get("full_valid_mean_reward"),
                   "new_checkpoints": [{"step": c.get("step_number"),
                                        "model": c.get("fine_tuned_model_checkpoint"),
                                        "metrics": c.get("metrics")} for c in fresh]}
        if state.get("validation_regressed") and decision["action"] != "pause":
            decision |= {"action": "pause",
                         "reason": "validation reward <= step 0 twice after step 6"}
            record |= {k: decision[k] for k in ("action", "reason")}
        if decision["action"] == "pause" and not AUTO_PAUSE:
            decision |= {"action": "alert", "would_pause": True}
            record |= {"action": "alert", "would_pause": True}
        # Pause, never cancel: a cancelled job may leave checkpoints undeployable; the coordinator
        # decides resume vs cancel.
        if decision["action"] == "pause" and state["status"] in ("running", "queued"):
            record["pause"] = base._call("POST", f"/fine_tuning/jobs/{job_id}/pause").get("status")
        base._write_json(state_path, state)
        base._write_json(out / "checkpoints.json", state["checkpoints"])
        with (out / "monitor.jsonl").open("a", encoding="utf-8") as f:
            f.write(json.dumps(record, default=str) + "\n")
        print(json.dumps(record, default=str)[:1500], flush=True)
        if once or state["status"] in ("succeeded", "failed", "cancelled", "paused"):
            return record
        time.sleep(interval_s)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--runs", type=Path, default=RUNS)
    parser.add_argument("--profile", choices=sorted(PROFILES), default="r2")
    sub = parser.add_subparsers(dest="cmd", required=True)
    for name in ("package", "grader-suite", "validate-grader", "run-grader-suite", "upload",
                 "estimate", "gate"):
        sub.add_parser(name)
    s = sub.add_parser("submit")
    s.add_argument("--approve-spend", action="store_true")
    w = sub.add_parser("watch")
    w.add_argument("job_id")
    m = sub.add_parser("monitor")
    m.add_argument("job_id")
    m.add_argument("--interval", type=int, default=600)
    m.add_argument("--once", action="store_true")
    args = parser.parse_args()
    use_profile(args.profile)
    out = args.runs / OUT_DIR_NAME
    if args.cmd == "package":
        result: Any = package(args.runs)
    elif args.cmd == "grader-suite":
        suite = write_grader_suite(args.runs)
        result = [{k: c[k] for k in ("name", "expected")} for c in suite["cases"]]
    elif args.cmd == "validate-grader":
        result = validate_grader(args.runs)
    elif args.cmd == "run-grader-suite":
        result = run_grader_suite(args.runs)["verdict"]
    elif args.cmd == "upload":
        result = upload(args.runs)
    elif args.cmd == "estimate":
        result = estimate(json.loads((out / "manifest.json").read_text(encoding="utf-8")))
    elif args.cmd == "gate":
        result = submit_gate(args.runs)
    elif args.cmd == "submit":
        result = submit(args.approve_spend, args.runs)
    elif args.cmd == "monitor":
        result = monitor(args.job_id, args.runs, args.interval, args.once)
    else:
        result = base.watch(args.job_id, out=out)
    print(json.dumps(result, indent=2, default=str)[:6000])


if __name__ == "__main__":
    main()
