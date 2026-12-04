"""Deterministic citation repair over real fine-tuned MAI-2 r5 contract-policy-analyst responses."""

import json
from pathlib import Path

import pytest

from caliber.repair_citations import repair, supports_signature

CASES = json.loads(
    (Path(__file__).parent / "fixtures" / "repair_citations_r5.json").read_text(encoding="utf-8")
)
POLICY = "evidence-policy.md#1-evidence-escalation"


def _run(key):
    case = CASES[key]
    res = repair(case["response"], case["retrieved_context"], case["id"])
    return case, res, json.loads(case["response"]), json.loads(res.output_text)


def _rows(doc, suffix):
    return [e for e in doc["evidence"] if e["source_ref"].endswith(suffix)]


@pytest.mark.parametrize("key", ["A", "B", "D"])
def test_repair_keeps_decision_and_non_evidence_fields(key):
    _, res, before, after = _run(key)
    assert res.changed
    assert supports_signature(res.output_text) == supports_signature(json.dumps(before))
    assert {k: v for k, v in after.items() if k != "evidence"} == {
        k: v for k, v in before.items() if k != "evidence"
    }


def test_pattern_a_splits_merged_row_into_policy_rule_and_observations_status():
    case, res, before, after = _run("A")
    assert res.pattern == "A"
    merged = [e for e in _rows(before, POLICY) if "within accepted range" in e["claim"]]
    assert merged, "fixture must contain the merged status row cited to the policy"
    policy = _rows(after, POLICY)
    assert len(policy) == 1
    assert policy[0]["claim"].startswith(
        'The CPA1-F027 evidence policy states: "Conflicting sponsor and provider'
    )
    assert policy[0]["supports"] == "review"
    assert "within accepted range" not in policy[0]["claim"]
    obs = [
        e
        for e in after["evidence"]
        if "-observations.md#" in e["source_ref"] and "quality statuses" in e["claim"]
    ]
    assert obs and "CPA1-F027-L008" in obs[0]["claim"]
    assert obs[0]["supports"] == merged[0]["supports"]


def test_pattern_b_moves_trigger_conclusion_to_inserted_policy_row():
    _, res, before, after = _run("B")
    assert res.pattern == "B"
    assert not _rows(before, POLICY)
    assert len(_rows(after, POLICY)) == 1
    assert len(after["evidence"]) == len(before["evidence"]) + 1
    status = [
        e
        for e in after["evidence"]
        if "observations.md" in e["source_ref"] and "status" in e["claim"]
    ]
    assert status and all(
        not any(w in e["claim"].lower() for w in ("trigger", "escalat")) for e in status
    )
    assert all(not e["claim"].endswith(',".') for e in after["evidence"])


def test_pattern_d_inserts_missing_policy_row_only():
    _, res, before, after = _run("D")
    assert res.pattern == "D" and res.actions == ["D:policy_rule_row_inserted"]
    assert [e for e in after["evidence"] if not e["source_ref"].endswith(POLICY)] == before[
        "evidence"
    ]
    assert _rows(after, POLICY)[0]["classification"] == "standard"


@pytest.mark.parametrize("key", ["C/E", "skip:A_compound", "skip:B_unsplittable"])
def test_out_of_scope_and_ambiguous_rows_are_left_byte_identical(key):
    case, res, _, _ = _run(key)
    assert not res.changed
    assert res.output_text == case["response"]


def test_invalid_json_passes_through():
    res = repair("not json {", CASES["A"]["retrieved_context"], CASES["A"]["id"])
    assert not res.changed and res.output_text == "not json {"
