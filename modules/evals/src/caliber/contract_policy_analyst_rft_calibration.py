"""Reward v2 calibration on existing optimizer-validation responses (no model calls).

Scores the cached r2 (baseline, candidate_1, candidate_2) and v16 candidate_2-clean responses
with frozen reward v2 in two item modes: ``retrieved`` (adapter tool_messages, as the hosted
agent saw them) and ``inlined`` (the RFT packager's context builder and developer wrapper), and
compares against the composite frozen-v3 records (native judge layer + deterministic layers).
This calibrates the training reward on validation responses; it is not training data, not a
held-out estimate, and reward v2 is never a quality pass.

    python -m caliber.contract_policy_analyst_rft_calibration            # free, local
"""

from __future__ import annotations

import json
import math
import statistics as st
from collections import Counter
from pathlib import Path
from typing import Any

from caliber.contract_policy_analyst_rft import (
    ADAPTER_PATH,
    AGENT_ROOT,
    INSTRUCTIONS_PATH,
    INSTRUCTIONS_SHA256,
    OUT,
    PASS_THRESHOLD,
    PASS_THRESHOLD_BASIS,
    REPO,
    REWARD_PATH,
    _rel,
    _sha,
    _write_json,
    build_context,
    build_item,
    developer_message,
    load_module,
    load_packaged_grader,
    packaged_grader_source,
)

RUNS = AGENT_ROOT / "runs"
ARMS = {
    "baseline": ("optimizer-v3-r2", "baseline"),
    "candidate_1": ("optimizer-v3-r2", "candidate_1"),
    "candidate_2": ("optimizer-v3-r2", "candidate_2"),
    "candidate_2-clean": ("validation-sanity-clean", None),
}
THRESHOLDS = [round(0.5 + 0.05 * i, 2) for i in range(11)]


def _ranks(values: list[float]) -> list[float]:
    order = sorted(range(len(values)), key=values.__getitem__)
    ranks = [0.0] * len(values)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and values[order[j + 1]] == values[order[i]]:
            j += 1
        for k in range(i, j + 1):
            ranks[order[k]] = (i + j) / 2 + 1
        i = j + 1
    return ranks


def pearson(x: list[float], y: list[float]) -> float | None:
    if len(x) < 3 or len(set(x)) < 2 or len(set(y)) < 2:
        return None
    mx, my = st.mean(x), st.mean(y)
    cov = sum((a - mx) * (b - my) for a, b in zip(x, y, strict=True))
    return round(cov / math.sqrt(sum((a - mx) ** 2 for a in x) * sum((b - my) ** 2 for b in y)), 4)


def spearman(x: list[float], y: list[float]) -> float | None:
    return pearson(_ranks(x), _ranks(y))


def threshold_sweep(pairs: list[tuple[float, bool]]) -> list[dict[str, Any]]:
    """Agreement of ``reward >= t`` with the composite pass label."""
    rows = []
    for t in THRESHOLDS:
        tp = sum(r >= t and p for r, p in pairs)
        fp = sum(r >= t and not p for r, p in pairs)
        fn = sum(r < t and p for r, p in pairs)
        tn = len(pairs) - tp - fp - fn
        tpr = tp / (tp + fn) if tp + fn else None
        tnr = tn / (tn + fp) if tn + fp else None
        rows.append({
            "threshold": t, "agreement": round((tp + tn) / len(pairs), 4),
            "balanced_accuracy": round((tpr + tnr) / 2, 4) if None not in (tpr, tnr) else None,
            "reward_pass_composite_fail": fp, "reward_fail_composite_pass": fn,
        })
    return rows


def _output_texts(run_dir: Path, run_name: str | None) -> dict[str, str]:
    data = json.loads((run_dir / "eval-output-items.json").read_text(encoding="utf-8"))
    texts = {}
    for run in data["evals"][0]["runs"]:
        if run_name is not None and run["run"].get("name") != run_name:
            continue
        for item in run["items"]:
            source = item["datasource_item"]
            texts[source["response_id"]] = source["sample.output_text"]
    return texts


def _records(run_dir: Path, arm: str) -> dict[str, dict[str, Any]]:
    data = json.loads((run_dir / "rescore-records.json").read_text(encoding="utf-8"))
    return data.get(arm, data)


def calibrate(out: Path = OUT) -> dict[str, Any]:
    from caliber import contract_policy_analyst_batch as batch
    from caliber.contract_policy_analyst_benchmark import load_study_split

    reward = load_module(REWARD_PATH)
    adapter = load_module(ADAPTER_PATH)
    source, grader_record = packaged_grader_source()
    packaged = load_packaged_grader(source)
    if _sha(INSTRUCTIONS_PATH.read_bytes()) != INSTRUCTIONS_SHA256:
        raise ValueError("clean instructions drifted")
    developer = developer_message(INSTRUCTIONS_PATH.read_text(encoding="utf-8"))
    rows = {r["id"]: r for r in load_study_split(
        repo=REPO, split="optimizer-validation", reference_version=batch.FROZEN_REFERENCE_VERSION)}
    records: list[dict[str, Any]] = []
    problems: list[dict[str, Any]] = []
    for arm, (folder, run_name) in ARMS.items():
        run_dir = RUNS / folder
        texts = _output_texts(run_dir, run_name)
        for row_id, composite in _records(run_dir, arm if run_name else "").items():
            row = rows[row_id]
            rid = composite["response_id"]
            capture_path = run_dir / "captures" / f"{rid}.json"
            if rid not in texts or not capture_path.exists():
                problems.append({"arm": arm, "id": row_id, "problem": "missing_text_or_capture"})
                continue
            text, capture = texts[rid], json.loads(capture_path.read_text(encoding="utf-8"))
            adapted = adapter.normalize_tool_messages(capture, reference=row["reference"])
            retrieved_item = {
                "reference": row["reference"],
                "reference_sha256": reward.canonical_sha256(row["reference"]),
                "context_mode": "retrieved",
                "tool_messages": adapted["tool_messages"],
                "context_sha256": reward.canonical_sha256(adapted["tool_messages"]),
                "messages": [{"role": "user", "content": row["task"]}],
            }
            retrieved = reward.evaluate_reward(text, retrieved_item)
            context, audit = build_context(capture, row["reference"], adapter, reward)
            inlined = None
            if context is not None:
                item = build_item(row, context, developer, reward, split="calibration")
                inlined = reward.evaluate_reward(text, item)
                if packaged.grade(text, item) != inlined["score"]:
                    problems.append({"arm": arm, "id": row_id, "problem": "packaged_mismatch"})
            flags = set(composite.get("flags") or []) | set(composite.get("critical_flags") or [])
            records.append({
                "arm": arm, "id": row_id, "family": row["source_family"],
                "composite_score": composite["score"], "composite_pass": bool(composite["pass"]),
                "composite_false_approval": "false_approval" in flags,
                "retrieved_reward": retrieved["score"], "retrieved_flags": retrieved["flags"],
                "inlined_reward": None if inlined is None else inlined["score"],
                "inlined_flags": None if inlined is None else inlined["flags"],
                "inlined_excluded": audit.get("excluded"),
            })
    report = summarize(records)
    report.update({
        "scope": "reward v2 calibration on 4 arms x 120 optimizer-validation responses already "
                 "captured; no model calls; not training data; not a held-out estimate",
        "composite": f"frozen v3 composite ({batch.FROZEN_GRADER_VERSION}): native judge layer "
                     "+ local deterministic layers",
        "grader": grader_record, "problems": problems,
        "sources": {arm: _rel(RUNS / folder) for arm, (folder, _) in ARMS.items()},
    })
    _write_json(out / "calibration-validation.json", report)
    _write_json(out / "calibration-records.json", records)
    return report


def summarize(records: list[dict[str, Any]]) -> dict[str, Any]:
    def block(rs: list[dict[str, Any]], mode: str) -> dict[str, Any]:
        rs = [r for r in rs if r[f"{mode}_reward"] is not None]
        if not rs:
            return {"n": 0}
        x = [r[f"{mode}_reward"] for r in rs]
        y = [r["composite_score"] for r in rs]
        fa = [r for r in rs if r["composite_false_approval"]]
        return {
            "n": len(rs), "reward_mean": round(st.mean(x), 4),
            "composite_mean": round(st.mean(y), 4),
            "pearson": pearson(x, y), "spearman": spearman(x, y),
            "composite_false_approval_items": len(fa),
            "reward_flags_false_approval_on_those": sum(
                "false_approval" in r[f"{mode}_flags"] for r in fa),
            "reward_mean_on_composite_false_approval": round(st.mean(
                r[f"{mode}_reward"] for r in fa), 4) if fa else None,
            "reward_false_approval_items": sum("false_approval" in r[f"{mode}_flags"] for r in rs),
            "reward_flag_counts": dict(Counter(
                f for r in rs for f in r[f"{mode}_flags"]).most_common(12)),
        }

    arms = sorted({r["arm"] for r in records})
    pooled_inlined = [r for r in records if r["inlined_reward"] is not None]
    sweep = threshold_sweep([(r["inlined_reward"], r["composite_pass"]) for r in pooled_inlined])
    best = max(sweep, key=lambda s: (s["balanced_accuracy"] or 0, s["agreement"], -s["threshold"]))
    flat = len({(s["agreement"], s["balanced_accuracy"]) for s in sweep}) == 1
    values = sorted({r["inlined_reward"] for r in pooled_inlined})
    parity = [r for r in pooled_inlined]
    diffs = [r["inlined_reward"] - r["retrieved_reward"] for r in parity]
    arm_order = {
        mode: {a: block([r for r in records if r["arm"] == a], mode)["reward_mean"] for a in arms}
        for mode in ("retrieved", "inlined")
    }
    composite_order = {a: round(st.mean(
        r["composite_score"] for r in records if r["arm"] == a), 4) for a in arms}
    disagreements = sorted(
        pooled_inlined, key=lambda r: -abs(r["inlined_reward"] - r["composite_score"]))[:12]
    return {
        "pooled": {mode: block(records, mode) for mode in ("retrieved", "inlined")},
        "by_arm": {a: {mode: block([r for r in records if r["arm"] == a], mode)
                       for mode in ("retrieved", "inlined")} for a in arms},
        "arm_means": {"composite": composite_order, **arm_order},
        "inlined_vs_retrieved": {
            "n": len(parity), "equal": sum(d == 0 for d in diffs),
            "mean_diff": round(st.mean(diffs), 4) if diffs else None,
            "max_abs_diff": round(max(map(abs, diffs)), 4) if diffs else None,
        },
        "inlined_excluded": dict(Counter(
            r["inlined_excluded"] for r in records if r["inlined_excluded"])),
        "threshold_sweep_inlined": sweep,
        "inlined_reward_values_in_0.5_to_1": [v for v in values if 0.5 <= v < 1.0],
        "recommended_pass_threshold": {
            "value": PASS_THRESHOLD if flat else best["threshold"],
            "sweep_flat": flat,
            "basis": (PASS_THRESHOLD_BASIS if flat else
                      "max balanced accuracy of inlined reward >= t vs composite pass on "
                      "validation responses") + " (reporting metric only; training uses the "
                      "raw score)",
        },
        "largest_disagreements": [
            {k: r[k] for k in ("arm", "id", "composite_score", "composite_pass", "inlined_reward",
                               "inlined_flags", "composite_false_approval")}
            for r in disagreements
        ],
    }


if __name__ == "__main__":
    result = calibrate()
    print(json.dumps({k: result[k] for k in (
        "pooled", "arm_means", "inlined_vs_retrieved", "inlined_excluded",
        "recommended_pass_threshold", "problems")}, indent=1)[:6000])
