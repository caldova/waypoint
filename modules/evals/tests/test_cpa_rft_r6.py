from __future__ import annotations

import copy
import json
import re

import pytest
from test_cpa_contract_checker import _item, train_rows  # noqa: F401

from caliber import cpa_rft_r6 as r6


def _status_item(rows):
    cite = r6.load_cite()
    for raw in rows:
        if raw["reference"]["v3_contract"]["category"] == "wrong_entity":
            continue
        row = _item(copy.deepcopy(raw))
        roles = row["reference"]["v3_contract"]["roles"]
        by = {v: k for k, v in roles.items()}
        values = cite._status_values(row, by.get("observations", ""))
        if values and by.get("policy"):
            row["reference"].setdefault(
                "expected_output_json", raw["reference"]["expected_output_json"])
            return cite, row, by, values
    pytest.skip("no train row with a same-item sponsor/provider status check")


def _outputs(row, by, values):
    gold = row["reference"]["expected_output_json"]
    base = [e for e in gold["evidence"]
            if e["source_ref"] not in (by["policy"], by["observations"])]
    pol = {"claim": "The family evidence policy treats conflicting sponsor and provider acceptance "
                    "statuses for the same billed service item as an evidence escalation trigger.",
           "source_ref": by["policy"], "supports": "review", "classification": "standard",
           "confidence": 0.8}
    obs = {"claim": f"The observations record sponsor quality status {values[0]} and provider "
                    f"quality status {values[1]}.",
           "source_ref": by["observations"], "supports": "unknown",
           "classification": "confidential", "confidence": 0.8}
    merged = {**pol, "claim": f"Sponsor and provider statuses both read {values[0]}, so the "
                              "policy escalation trigger is not established."}
    conclusion = {**obs, "claim": f"The statuses ({values[0]} / {values[1]}) do not conflict, "
                                  "so no policy escalation trigger applies."}
    return {
        "C": {**gold, "evidence": base + [pol, obs]},
        "E": {**gold, "evidence": base + [pol]},
        "A": {**gold, "evidence": base + [merged]},
        "B": {**gold, "evidence": base + [conclusion]},
        "D": {**gold, "evidence": base + [obs]},
        "stub": {**gold, "evidence": base + [{**pol, "claim": "Policy."}, obs]},
        "off_topic": {**gold, "evidence": base + [
            {**pol, "claim": "The cited document is relevant background for "
                             "this review of the invoice line."}, obs]},
        "cross_family": {**gold, "evidence": base + [pol, obs, {**obs, "source_ref": re.sub(
            r"cpa1-f\d{3}", "cpa1-f999", obs["source_ref"])}]},
        "cross_line": {**gold, "evidence": base + [pol, obs, {**obs, "source_ref": re.sub(
            r"-l\d{3}-", "-l999-", obs["source_ref"])}]},
    }


def test_citation_term_rewards_clean_split_only(train_rows):  # noqa: F811
    cite, row, by, values = _status_item(train_rows)
    expected = {"C": 1.0, "E": 0.75, "A": 0.0, "B": 0.0, "D": 0.0, "stub": 0.0, "off_topic": 0.0,
                "cross_family": 0.0, "cross_line": 0.0}
    got = {name: cite.grade(json.dumps(out), row)
           for name, out in _outputs(row, by, values).items()}
    assert got == expected
    assert cite.grade({"output_text": json.dumps(_outputs(row, by, values)["C"])}, row) == 1.0


@pytest.mark.parametrize(
    "text", ["", "{}", "[]", "not json", '{"evidence": []}', '{"evidence": ["x"]}'])
def test_citation_term_always_zero_for_empty_or_invalid(train_rows, text):  # noqa: F811
    cite, row, _, _ = _status_item(train_rows)
    assert cite.grade(text, row) == 0.0


def test_wrong_entity_record_does_not_require_the_split(train_rows):  # noqa: F811
    cite, row, by, _ = _status_item(train_rows)
    other = copy.deepcopy(row)
    for passage in other["retrieved_context"]:
        if passage["source_ref"] == by["observations"]:
            passage["text"] = re.sub(
                r'("invoice_line_id"\s*:\s*")([^"]+)"', r'\1\2-OTHER"', passage["text"])
    gold = json.dumps(row["reference"]["expected_output_json"])
    assert cite.grade(gold, other) == 1.0


def test_multi_grader_shape_and_formula():
    g = r6.grader("Q {{query}} R {{response}} G {{ground_truth}}")
    assert set(g["graders"]) == {"code", "judge", "cite"}
    assert g["calculate_output"] == "code * judge * (0.5 + 0.5 * cite)"
    assert {c["pass_threshold"] for c in g["graders"].values()} == {r6.PASS_THRESHOLD}
