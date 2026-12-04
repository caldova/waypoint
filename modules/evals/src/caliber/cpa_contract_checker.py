"""Deterministic contract checker for contract-policy-analyst outputs.

Offline diagnostic: scores one response against the item's reference ``v3_contract`` (per-row
allowed/forbidden supports, require_any decision, required gaps, source_ref correctness,
identity, numeric grounding) by reusing reward v5's evaluation, then applies a strict pass rule.

``passed`` is one-sided by design: a failed check predicts a rubric (judge) failure with high
precision, while a passed check is necessary but not sufficient for a rubric pass (the judge also
grades semantic arithmetic, gap wording and prose grounding). It is never a judge substitute.
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterable
from decimal import Decimal, InvalidOperation
from typing import Any

from caliber import contract_policy_analyst_rft as rft

REWARD_V5_PATH = rft.REWARD_PATH.with_name("contract_policy_analyst_rft_reward_v5.py")
_V5 = rft.load_module(REWARD_V5_PATH)

# Selected on r3 calib TRAIN outputs only (600 judged MAI-2 responses): each flag individually
# predicted a judge failure with precision >= 0.97 there. Held-out agreement is reported, not tuned.
HARD_FLAGS = frozenset({
    "invalid_json_or_shape", "wrong_identity",
    "wrong_support", "missed_decision", "missed_approval", "contradictory_decision",
    "wrong_citation", "anchorless_citation",
    "missed_gap", "unsupported_fact", "stuffing", "missing_expected_amount",
})
CHECKS = {
    "schema": {"invalid_json_or_shape", "stuffing"},
    "identity": {"wrong_identity"},
    "supports": {"wrong_support", "contradictory_decision"},
    "decision": {"missed_decision", "missed_approval"},
    "citations": {"wrong_citation", "anchorless_citation"},
    "gaps": {"missed_gap"},
    "grounding": {"unsupported_fact"},
    "amount": {"missing_expected_amount"},
}


_MONEY = re.compile(
    r"(?:USD|US\$|\$)\s*([0-9][0-9,]*(?:\.[0-9]+)?)"
    r"|(?<![\w.])([0-9][0-9,]*\.[0-9]{2})(?![0-9])"
)


def _dec(value: Any) -> Decimal | None:
    try:
        return Decimal(str(value).replace(",", "")).quantize(Decimal("0.01"))
    except (InvalidOperation, ValueError):
        return None


def _strings(value: Any) -> Iterable[str]:
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for v in value.values():
            yield from _strings(v)
    elif isinstance(value, list):
        for v in value:
            yield from _strings(v)


def amount_flags(output: Any, item: dict[str, Any]) -> list[str]:
    """Recover items with a definite amount discrepancy must state an amount_readings value.

    Validated offline (diag-mai2-gap/amount-check.json): combined with ``check`` it lifts held-out
    eval-100 kappa 0.61 -> 0.67 and AUC 0.74 -> 0.79. A broader "any unsupported amount" rule was
    rejected: it fails 22% of judge-passed astra outputs that state legitimately derived numbers.
    """
    contract = item["reference"]["v3_contract"]
    if contract.get("category") != "recover" or not contract.get("definite_amount_discrepancy"):
        return []
    readings = {_dec(v) for v in (contract.get("amount_readings") or {}).values()} - {None}
    if not readings:
        return []
    try:
        text = "\n".join(_strings(json.loads(output) if isinstance(output, str) else output))
    except (json.JSONDecodeError, TypeError):
        text = output if isinstance(output, str) else ""
    stated = {_dec(m.group(1) or m.group(2)) for m in _MONEY.finditer(text)}
    return [] if stated & readings else ["missing_expected_amount"]


def check(output: Any, item: dict[str, Any], *, amount: bool = False) -> dict[str, Any]:
    text = output if isinstance(output, str) else json.dumps(output)
    result = _V5.evaluate_reward(text, item)
    flags = set(result["flags"])
    if amount:
        flags |= set(amount_flags(text, item))
    hard = sorted(flags & HARD_FLAGS)
    if not result["components"] and not hard:
        hard = sorted(flags) or ["invalid_item"]
    return {
        "passed": not hard,
        "hard_flags": hard,
        "flags": sorted(flags),
        "checks": {name: not (flags & names) for name, names in CHECKS.items()},
        "v5_score": result["score"],
    }


def agreement(rows: Iterable[tuple[bool, bool, float]]) -> dict[str, Any]:
    """rows: (checker_passed, judge_passed, continuous_score) -> agreement statistics."""
    rows = list(rows)
    tp = sum(c and j for c, j, _ in rows)
    tn = sum(not c and not j for c, j, _ in rows)
    fp = sum(c and not j for c, j, _ in rows)
    fn = sum(not c and j for c, j, _ in rows)
    n = len(rows)
    po = (tp + tn) / n if n else 0.0
    pe = (((tp + fp) * (tp + fn)) + ((tn + fn) * (tn + fp))) / (n * n) if n else 0.0
    pos = [s for _, j, s in rows if j]
    neg = [s for _, j, s in rows if not j]
    auc = (sum((p > q) + 0.5 * (p == q) for p in pos for q in neg) / (len(pos) * len(neg))
           if pos and neg else None)
    return {
        "n": n, "judge_pass_rate": round((tp + fn) / n, 3) if n else None,
        "checker_pass_rate": round((tp + fp) / n, 3) if n else None,
        "agreement": round(po, 3),
        "cohen_kappa": round((po - pe) / (1 - pe), 3) if pe < 1 else None,
        "keep_judge_pass": round(tp / (tp + fn), 3) if tp + fn else None,
        "catch_judge_fail": round(tn / (tn + fp), 3) if tn + fp else None,
        "fail_precision": round(tn / (tn + fn), 3) if tn + fn else None,
        "pass_precision": round(tp / (tp + fp), 3) if tp + fp else None,
        "auc_continuous": round(auc, 3) if auc is not None else None,
    }
