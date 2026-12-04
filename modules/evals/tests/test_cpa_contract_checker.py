from __future__ import annotations

import copy
import json

import pytest
from test_contract_policy_analyst_rft import DEVELOPER, _replay, adapter, reward

from caliber import contract_policy_analyst_batch as batch
from caliber import contract_policy_analyst_rft as rft
from caliber import cpa_contract_checker as checker
from caliber.contract_policy_analyst_benchmark import load_study_split


@pytest.fixture(scope="module")
def train_rows():
    return load_study_split(
        repo=rft.REPO, split="optimizer-train", reference_version=batch.FROZEN_REFERENCE_VERSION,
    )


def _item(row: dict) -> dict:
    context, audit = rft.build_context(_replay(row["reference"]), row["reference"], adapter, reward)
    assert context is not None, audit
    return rft.build_item(row, context, DEVELOPER, reward, split="train")


def _case(train_rows, category: str) -> tuple[dict, dict]:
    row = copy.deepcopy(next(
        r for r in train_rows if r["reference"]["v3_contract"]["category"] == category))
    return _item(row), copy.deepcopy(row["reference"]["expected_output_json"])


@pytest.mark.parametrize(
    "category",
    ["approve", "recover", "missing_condition", "escalate", "wrong_entity", "ambiguous"],
)
def test_gold_passes_and_adversarial_outputs_fail(train_rows, category):
    item, gold = _case(train_rows, category)
    assert checker.check(gold, item)["passed"]
    always_approve = copy.deepcopy(gold)
    for row in always_approve["evidence"]:
        row["supports"] = "approve"
    fabricated = copy.deepcopy(gold)
    fabricated["evidence"][0]["source_ref"] = "knowledge/contracts/policy-analyst-v1/made-up.md#1-x"
    for bad in (fabricated, "", "{}", "not json"):
        result = checker.check(bad, item)
        assert not result["passed"], (category, bad if isinstance(bad, str) else "fabricated")
    if category != "approve":
        checks = checker.check(always_approve, item)["checks"]
        assert "supports" in [k for k, ok in checks.items() if not ok]


def test_missing_decision_direction_fails_decision_check(train_rows):
    item, gold = _case(train_rows, "recover")
    hedged = copy.deepcopy(gold)
    for row in hedged["evidence"]:
        row["supports"] = "unknown" if row["supports"] == "recover" else row["supports"]
    result = checker.check(hedged, item)
    assert not result["passed"] and not result["checks"]["decision"]


def test_amount_rule_requires_expected_amount_on_recover(train_rows):
    row = copy.deepcopy(next(
        r for r in train_rows
        if r["reference"]["v3_contract"]["category"] == "recover"
        and r["reference"]["v3_contract"].get("definite_amount_discrepancy")
    ))
    item, gold = _item(row), copy.deepcopy(row["reference"]["expected_output_json"])
    assert checker.check(gold, item, amount=True)["passed"]
    readings = list(item["reference"]["v3_contract"]["amount_readings"].values())
    text = json.dumps(gold)
    for value in readings:
        text = text.replace(value, "<amount>")
    assert checker.amount_flags(text, item) == ["missing_expected_amount"]
    assert not checker.check(text, item, amount=True)["checks"]["amount"]
    approve_item, approve_gold = _case(train_rows, "approve")
    assert checker.amount_flags(approve_gold, approve_item) == []


def test_missed_approval_fails(train_rows):
    item, gold = _case(train_rows, "approve")
    hedged = copy.deepcopy(gold)
    for row in hedged["evidence"]:
        row["supports"] = "unknown"
    assert "missed_approval" in checker.check(hedged, item)["hard_flags"]


def test_agreement_statistics():
    stats = checker.agreement(
        [(True, True, 1.0), (False, False, 0.0), (True, False, 0.5), (False, True, 0.5)])
    assert stats["agreement"] == 0.5 and stats["cohen_kappa"] == 0.0
    assert stats["fail_precision"] == 0.5 and stats["auc_continuous"] == 0.875
    assert json.dumps(stats)
