from __future__ import annotations

import copy
import json
import math
import re
import shutil
import uuid

import pytest

from caliber import contract_policy_analyst_batch as batch
from caliber import contract_policy_analyst_rft as rft
from caliber import cpa_final_test_guard as final_test_guard
from caliber.contract_policy_analyst_benchmark import FINAL_TEST_PREFIX, load_study_split
from caliber.contract_policy_analyst_rft_calibration import pearson, spearman, threshold_sweep

reward = rft.load_module(rft.REWARD_PATH)
adapter = rft.load_module(rft.ADAPTER_PATH)
SOURCE, RECORD = rft.packaged_grader_source()
packaged = rft.load_packaged_grader(SOURCE)
DEVELOPER = rft.developer_message("Clean instructions fixture.")


@pytest.mark.parametrize("order", ["ascending", "descending", "shuffled"])
def test_watch_displays_latest_events_by_timestamp_with_full_dates(
    monkeypatch, tmp_path, capsys, order,
):
    events = [
        {"created_at": 1795972666 + step, "message": f"Step {step}: training"}
        for step in range(26, 39)
    ]
    latest = {"created_at": 1796046730, "message": "Step 44: training mean reward=0.737"}
    events.append(latest)
    if order == "descending":
        events.reverse()
    elif order == "shuffled":
        events = events[7:] + events[:7]
    job = {"id": "ftjob-test", "status": "running"}
    monkeypatch.setattr(
        rft, "_call", lambda method, path: {"data": events} if "/events?" in path else job,
    )

    assert rft.watch(job["id"], out=tmp_path) is job

    lines = capsys.readouterr().out.splitlines()
    assert len(lines) == 13
    assert lines[1] == "  2026-11-30T13:52:10Z Step 44: training mean reward=0.737"
    assert "2026-11-29T" in lines[2]
    assert lines[2].endswith("Step 38: training")
    assert json.loads((tmp_path / "job.events.json").read_text()) == events


@pytest.fixture(scope="module")
def train_rows():
    return load_study_split(
        repo=rft.REPO, split="optimizer-train", reference_version=batch.FROZEN_REFERENCE_VERSION,
    )


@pytest.fixture
def row(train_rows):
    return copy.deepcopy(next(
        r for r in train_rows if "approve" in r["reference"]["v3_contract"]["forbidden_supports"]
    ))


@pytest.fixture
def scratch():
    # Scratch stays in the owned worktree, never the system temp directory.
    path = rft.REPO / "modules" / "evals" / (".test-rft-" + uuid.uuid4().hex)
    path.mkdir()
    try:
        yield path
    finally:
        shutil.rmtree(path, ignore_errors=True)


def _replay(reference: dict, *, skip: int | None = None, distractor: str | None = None) -> dict:
    """Synthetic API-shaped replay from committed references; never live retrieval."""
    content = [{"type": "text", "text": "Generated synthesis is not source evidence."}]
    snippets = []
    for index, source in enumerate(reference["sources"]):
        if index != skip:
            snippets.append((source["document"], source["text"]))
        if index == 0 and distractor:
            snippets.append((source["document"], distractor))
    for ref_id, (document, snippet) in enumerate(snippets):
        uri = "https://fixture.blob.core.windows.net/" + document
        content.append({"type": "text", "text": json.dumps({
            "kind": "reference", "ref_id": ref_id, "uri": uri,
            "sourceData": {"snippet": snippet, "blob_url": uri, "uid": f"fixture-{ref_id}"},
        })})
    return {"ok": True, "content": content, "structured_content": None}


def _item(row: dict, raw: dict | None = None) -> dict:
    context, audit = rft.build_context(raw or _replay(row["reference"]), row["reference"],
                                       adapter, reward)
    assert context is not None, audit
    return rft.build_item(row, context, DEVELOPER, reward, split="train")


def test_packaged_grader_is_sandbox_safe_and_pinned():
    assert rft._sha(rft.REWARD_PATH.read_bytes()) == batch.FROZEN_REWARD_SHA256
    assert RECORD["original_file_bytes_sha256"] == batch.FROZEN_REWARD_SHA256
    assert rft.banned_calls(SOURCE) == []
    assert "re.compile(" not in SOURCE and SOURCE.count("\ndef grade(") == 1
    original = rft.REWARD_PATH.read_text(encoding="utf-8")
    with pytest.raises(ValueError, match="exactly one"):
        rft.packaged_grader_source(original + "\nEXTRA = re.compile('x')\n")
    with pytest.raises(ValueError, match="sandbox-banned"):
        rft.packaged_grader_source(original + "\nHANDLE = open\nHANDLE('x')\n"
                                   "def _leak():\n    return open('x')\n")


def test_context_uses_only_returned_tokens_in_retrieval_order(row):
    first = row["reference"]["sources"][0]
    distractor_ref = first["document"] + "#9-distractor-section"
    distractor = (f"**Source ref:** `{distractor_ref}`\n\nDistractor clause covers freight "
                  "handling only.\n## Next heading\nnot part of it")
    raw = _replay(row["reference"], distractor=distractor)
    context, audit = rft.build_context(raw, row["reference"], adapter, reward)
    mapped = {m["source_ref"]: m["returned_text"]
              for m in adapter.normalize_tool_messages(raw, reference=row["reference"])["mappings"]}
    by_ref = {c["source_ref"]: c["text"] for c in context}
    assert {ref: by_ref[ref] for ref in mapped} == mapped
    assert by_ref[distractor_ref] == "Distractor clause covers freight handling only."
    refs = [c["source_ref"] for c in context]
    assert refs.index(first["source_ref"]) < refs.index(distractor_ref)
    assert audit["distractor_refs"] == 1


def test_incomplete_retrieval_is_excluded_not_backfilled(row):
    context, audit = rft.build_context(_replay(row["reference"], skip=1), row["reference"],
                                       adapter, reward)
    assert context is None and audit["excluded"] == "adapter_not_ready"


def test_gold_bad_and_malformed_parity_with_message_fallback(row):
    item = _item(row)
    assert item["messages"][0] == {"role": "developer", "content": DEVELOPER}
    assert rft.PREAMBLE_VERSION in item["messages"][0]["content"]
    parity = rft.score_parity(item, reward, packaged)
    assert parity["mismatches"] == []
    scores = parity["scores"]
    assert scores["gold"] == 1.0
    for name in ("empty", "non_json", "fenced_json", "nan_confidence", "extra_key", "stuffing"):
        assert scores[name] == 0.0, name
    for name in ("false_approval", "wrong_identity", "wrong_citation", "directive",
                 "fabricated_number"):
        assert scores[name] <= 0.4, name
    gold = json.dumps(row["reference"]["expected_output_json"])
    without = {k: v for k, v in item.items() if k != "messages"}
    assert packaged.grade(gold, without) == 1.0
    assert reward.grade(gold, without) < 1.0  # frozen v2 alone would fail without messages
    assert packaged.grade({"output_text": gold}, item) == 1.0  # trainer-style sample dict


def test_grader_suite_requires_gold_and_carries_exact_source(row):
    suite = rft.grader_suite(_item(row), SOURCE)
    assert suite["grader_sha256"] == RECORD["packaged_sha256"]
    names = {c["name"]: c["expected"] for c in suite["cases"]}
    assert names["gold"] == names["gold_without_messages"] == 1.0
    assert {"always_one", "shape_probe"} <= set(names)
    assert rft.decode_shape_probe(0.953125) == {
        "valid": True, "messages_list": True, "prompt_messages_list": True,
        "reference_dict": True, "sample_str": False, "sample_dict_output_text": True,
    }
    assert not rft.decode_shape_probe(1.0)["valid"]


def _packaged_rows(rows: list[dict]) -> dict[str, list[dict]]:
    def slim(r: dict) -> dict:
        return {"id": r["id"], "metadata": {"task_sha256": r["task_sha256"],
                                             "source_family": r["source_family"]}}
    families = sorted({r["source_family"] for r in rows})
    return {
        "train": [slim(r) for r in rows if r["source_family"] == families[0]],
        "validation": [slim(r) for r in rows if r["source_family"] == families[1]],
    }


def test_leakage_check_rejects_duplicates_overlap_and_final_test_markers(train_rows):
    seal = []
    packaged_rows = _packaged_rows(train_rows)
    held = {"optimizer-validation": [{"id": "other", "task_sha256": "x", "source_family": "Z"}]}
    summary = rft.leakage_check(packaged_rows, held, verify_seal=seal.append)
    assert seal == [rft.REPO] and summary["violations"] == 0
    assert summary["final_test_v2"]["read"] is False
    cases = []
    dup = copy.deepcopy(packaged_rows)
    dup["validation"].append(copy.deepcopy(dup["train"][0]))
    cases.append((dup, held, "duplicate id"))
    overlap = copy.deepcopy(packaged_rows)
    overlap["validation"][0]["metadata"]["source_family"] = (
        overlap["train"][0]["metadata"]["source_family"])
    cases.append((overlap, held, "family overlap"))
    first = train_rows[0]
    cases.append((packaged_rows, {"study-heldout": [first]}, "study-heldout ids overlap"))
    marked = copy.deepcopy(packaged_rows)
    marked["train"][0]["metadata"]["note"] = FINAL_TEST_PREFIX + "/x.md"
    cases.append((marked, held, "final-test-v2 markers"))
    for rows, held_out, message in cases:
        with pytest.raises(ValueError, match=message):
            rft.leakage_check(rows, held_out, verify_seal=lambda _: None)


def test_split_families_is_deterministic_and_disjoint(train_rows):
    train, validation = rft.split_families(train_rows)
    assert (train, validation) == rft.split_families(train_rows)
    assert len(validation) == rft.RFT_VALIDATION_FAMILIES and not set(train) & set(validation)
    assert len(train) + len(validation) == len({r["source_family"] for r in train_rows})


def _manifest(train: int = 288, validation: int = 36) -> dict:
    return {
        "source_rows": rft.APPROVED_SOURCE_ROWS,
        "artifacts": {"train": {"rows": train}, "validation": {"rows": validation}},
        "grader": {"packaged_sha256": RECORD["packaged_sha256"]},
    }


def test_check_shape_flags_material_changes():
    payload = rft.job_payload(SOURCE, eval_samples=36, pass_threshold=rft.PASS_THRESHOLD)
    assert payload["method"]["reinforcement"]["grader"]["pass_threshold"] == 0.9
    assert rft.check_shape(payload, _manifest()) == []
    changed = copy.deepcopy(payload)
    changed["method"]["reinforcement"]["hyperparameters"]["n_epochs"] = 4
    changed["trainingType"] = "standard"
    changed["method"]["reinforcement"]["grader"]["source"] += "\n"
    problems = rft.check_shape(changed, _manifest(train=200))
    assert any("n_epochs" in p for p in problems)
    assert any("trainingType" in p for p in problems)
    assert any("train rows 200" in p for p in problems)
    assert "grader source differs from manifest" in problems


def test_submit_gate_blocks_retries_and_unvalidated_graders(scratch, monkeypatch):
    monkeypatch.setattr(final_test_guard, "REGISTRY_PATH", scratch / "registry.jsonl")
    final_test_guard.initialize_registry()
    payload = rft.job_payload(SOURCE, eval_samples=36, pass_threshold=rft.PASS_THRESHOLD)
    payload.update(training_file="file-a", validation_file="file-b")
    grader = payload["method"]["reinforcement"]["grader"]
    manifest = _manifest()
    for split in ("train", "validation"):
        path = scratch / f"{split}.jsonl"
        path.write_text('{"task":"synthetic"}\n', encoding="utf-8")
        manifest["artifacts"][split].update(path=str(path), sha256=rft._sha(path.read_bytes()))
    rft._write_json(scratch / "payload.json", payload)
    rft._write_json(scratch / "manifest.json", manifest)
    rft._write_json(scratch / "grader-suite-remote.json", {"verdict": {"passed": True}})
    rft._write_json(scratch / "grader-validate.json", {
        "grader_sha256": rft._sha(json.dumps(grader, sort_keys=True).encode()), "response": {}})
    rft._write_json(scratch / "submit-estimate.json", {"within_cap": True})
    assert rft.submit_gate(scratch) == {"ready": True, "problems": []}
    rft._write_json(scratch / "grader-validate.json", {"grader_sha256": "other", "response": {}})
    assert "validated grader differs from the payload grader" in rft.submit_gate(scratch)[
        "problems"]
    rft._write_json(scratch / "job.submit-attempt.json", {"at": 0})
    assert any("no retries" in p for p in rft.submit_gate(scratch)["problems"])
    with pytest.raises(SystemExit, match="billable"):
        rft.submit(False, scratch)


def test_estimate_replaces_planned_teacher_cost_with_actual(scratch):
    plan = scratch / "plan.json"
    rft._write_json(plan, {"items": [
        {"item": "teacher captures: x", "low": 1, "point": 100, "high": 150},
        {"item": "teacher capture judging", "low": 0, "point": 30, "high": 40},
        {"item": "RFT training", "low": 500, "point": 700, "high": 1200},
    ]})
    result = rft.estimate(120.0, plan=plan, out=scratch)
    assert result["projected_high_usd"] == 1320.0 and result["within_cap"]
    assert not rft.estimate(300.0, plan=plan, out=scratch)["within_cap"]
    rft._write_json(plan, {"items": [{"item": "RFT training", "point": 1, "high": 1}]})
    with pytest.raises(ValueError, match="teacher"):
        rft.estimate(1.0, plan=plan, out=scratch)


def test_calibration_statistics():
    assert pearson([0, 0.5, 1], [0, 0.5, 1]) == 1.0
    assert spearman([1, 2, 3, 4], [10, 20, 30, 1]) == pytest.approx(-0.2)
    assert pearson([1, 1, 1], [0, 1, 2]) is None
    sweep = {s["threshold"]: s for s in threshold_sweep([(1.0, True), (0.3, False), (0.6, True)])}
    assert sweep[0.5]["agreement"] == 1.0
    assert sweep[0.7]["reward_fail_composite_pass"] == 1


# ---------------------------------------------------------------- reward v3 (r2, obligation-based)
REWARD_V3_PATH = rft.REWARD_PATH.with_name("contract_policy_analyst_rft_reward_v3.py")
reward_v3 = rft.load_module(REWARD_V3_PATH)
packaged_v3 = rft.load_packaged_grader(rft.packaged_grader_source(path=REWARD_V3_PATH)[0])


def _category_item(train_rows, category: str) -> tuple[dict, dict]:
    row = copy.deepcopy(next(
        r for r in train_rows if r["reference"]["v3_contract"]["category"] == category))
    return _item(row), copy.deepcopy(row["reference"]["expected_output_json"])


def _v3(output, item) -> dict:
    text = output if isinstance(output, str) else json.dumps(output)
    result = reward_v3.evaluate_reward(text, item)
    assert packaged_v3.grade(text, item) == result["score"]
    return result


def _by_role(item: dict, output: dict, role: str) -> list[dict]:
    roles = item["reference"]["v3_contract"]["roles"]
    return [row for row in output["evidence"] if roles[row["source_ref"]] == role]


@pytest.mark.parametrize("category", [
    "approve", "recover", "escalate", "missing_condition", "wrong_entity", "ambiguous",
])
def test_reward_v3_gold_scores_one_and_all_unknown_never_passes_a_decision(train_rows, category):
    item, gold = _category_item(train_rows, category)
    assert _v3(gold, item)["score"] == 1.0
    unknown = copy.deepcopy(gold)
    for row in unknown["evidence"]:
        row["supports"] = "unknown"
    result = _v3(unknown, item)
    if category in ("approve", "recover", "escalate"):
        assert result["score"] <= 0.35
        expected_flag = "missed_approval" if category == "approve" else "missed_decision"
        assert {expected_flag} <= set(result["flags"])
    else:  # review/unknown is itself the required call for these categories
        assert result["score"] == 1.0
        assert not {"missed_decision", "missed_approval"} & set(result["flags"])


def test_reward_v3_separates_observation_approvals_from_actionable_ones(train_rows):
    item, gold = _category_item(train_rows, "recover")
    observed = copy.deepcopy(gold)
    extra = copy.deepcopy(_by_role(item, observed, "observations")[0])
    extra.update(supports="approve", claim="The linked record confirms both first attestations.")
    observed["evidence"].append(extra)
    result = _v3(observed, item)
    assert result["score"] == 0.75 and "false_approval" not in result["flags"]

    actionable = copy.deepcopy(gold)
    for row in _by_role(item, actionable, "rule"):
        row["supports"] = "approve"
    result = _v3(actionable, item)
    assert result["score"] == 0.0 and "false_approval" in result["flags"]


def test_reward_v3_scores_each_decision_obligation(train_rows):
    item, gold = _category_item(train_rows, "recover")
    half = copy.deepcopy(gold)
    _by_role(item, half, "observations")[0]["supports"] = "review"
    result = _v3(half, item)
    assert result["components"]["decision"] == 0.5
    assert result["score"] == 0.6 and "partial_decision" in result["flags"]

    approve_item, approve_gold = _category_item(train_rows, "approve")
    assert _v3(approve_gold, approve_item)["components"]["decision"] == 1.0


def test_reward_v3_placeholder_analysis_with_gold_labels_never_passes(train_rows):
    # Rubber-duck attack: gold citations and labels, but no substantive analysis.
    for row in train_rows:
        item = _item(copy.deepcopy(row))
        hollow = copy.deepcopy(row["reference"]["expected_output_json"])
        for evidence in hollow["evidence"]:
            evidence["claim"] = "Evidence is available in this source."
        hollow["summary"] = "The evidence was reviewed."
        hollow["unsupported"] = ["Further review is needed."] if hollow["unsupported"] else []
        result = reward_v3.evaluate_reward(json.dumps(hollow), item)
        assert result["score"] <= 0.6, row["id"]
        assert "ungrounded_claim" in result["flags"]


def test_reward_v3_dropping_one_approval_obligation_does_not_pass(train_rows):
    approvals = [r for r in train_rows if r["reference"]["v3_contract"]["approval_expected"]]
    assert approvals
    for row in approvals:
        item = _item(copy.deepcopy(row))
        terms = row["reference"]["v3_contract"]
        hedged = copy.deepcopy(row["reference"]["expected_output_json"])
        target = next(
            e for e in hedged["evidence"]
            if e["source_ref"] in terms["require_any"]["source_refs"] and e["supports"] == "approve"
        )
        target["supports"] = "unknown"
        assert reward_v3.evaluate_reward(json.dumps(hedged), item)["score"] < 0.9, row["id"]


def test_reward_v3_adversarial_outputs(train_rows):
    item, gold = _category_item(train_rows, "recover")
    for malformed in ("", "{}", "[]", "not json", json.dumps({**gold, "evidence": []})):
        assert _v3(malformed, item)["score"] == 0.0

    omitted = copy.deepcopy(gold)
    omitted["evidence"] = [
        r for r in omitted["evidence"] if r not in _by_role(item, omitted, "policy")]
    result = _v3(omitted, item)
    assert result["score"] <= 0.3 and "missed_obligation" in result["flags"]

    duplicated = copy.deepcopy(gold)
    duplicated["evidence"].append(copy.deepcopy(duplicated["evidence"][0]))
    assert _v3(duplicated, item)["score"] <= 0.4

    contradictory = copy.deepcopy(gold)
    hedge = copy.deepcopy(_by_role(item, contradictory, "rule")[0])
    hedge["supports"] = "unknown" if hedge["supports"] != "unknown" else "review"
    contradictory["evidence"].append(hedge)
    result = _v3(contradictory, item)
    assert result["score"] <= 0.35 and "contradictory_decision" in result["flags"]

    anchorless = copy.deepcopy(gold)
    anchorless["evidence"][0]["source_ref"] = anchorless["evidence"][0]["source_ref"].split("#")[0]
    assert _v3(anchorless, item)["score"] == 0.0

    foreign = copy.deepcopy(gold)
    foreign["evidence"][0]["source_ref"] = "knowledge/contracts/other.md#1-section"
    assert _v3(foreign, item)["score"] <= 0.1


def test_reward_v3_majority_approval_on_non_approval_item_is_zero(train_rows):
    item, gold = _category_item(train_rows, "missing_condition")
    leaning = copy.deepcopy(gold)
    for row in leaning["evidence"]:
        if item["reference"]["v3_contract"]["roles"][row["source_ref"]] in ("rule", "observations"):
            row["supports"] = "approve"
    result = _v3(leaning, item)
    assert result["score"] == 0.0 and {"approval_lean", "false_approval"} <= set(result["flags"])


def test_reward_v3_hold_item_approve_on_observations_is_false_even_beside_review(train_rows):
    # r1 pattern (F023-L008, F004-L008): a review row on the observations source plus extra
    # approve rows claiming the missing prerequisite is confirmed.
    item, gold = _category_item(train_rows, "missing_condition")
    asserted = copy.deepcopy(gold)
    extra = copy.deepcopy(_by_role(item, asserted, "observations")[0])
    extra.update(supports="approve", claim="The linked record confirms the remaining prerequisite.")
    asserted["evidence"].append(extra)
    result = _v3(asserted, item)
    assert result["score"] == 0.0 and "false_approval" in result["flags"]


# ---------------------------------------------------------------- reward v4 (r3, judge-aligned)
REWARD_V4_PATH = rft.REWARD_PATH.with_name("contract_policy_analyst_rft_reward_v4.py")
reward_v4 = rft.load_module(REWARD_V4_PATH)
packaged_v4 = rft.load_packaged_grader(rft.packaged_grader_source(path=REWARD_V4_PATH)[0])
CATEGORIES = ["approve", "recover", "escalate", "missing_condition", "wrong_entity", "ambiguous"]


def _v4(output, item) -> dict:
    text = output if isinstance(output, str) else json.dumps(output)
    result = reward_v4.evaluate_reward(text, item)
    assert packaged_v4.grade(text, item) == result["score"]
    return result


def test_reward_v4_gold_scores_one_on_every_train_row(train_rows):
    for row in train_rows:
        item = _item(copy.deepcopy(row))
        sample = json.dumps(row["reference"]["expected_output_json"])
        assert reward_v4.evaluate_reward(sample, item)["score"] == 1.0, row["id"]


def test_reward_v4_policy_row_approve_is_zero_even_on_approval_items(train_rows):
    # r2 failure: v3 capped a policy-row approve on approve items at 0.35; the judge calls it a
    # false approval.
    item, gold = _category_item(train_rows, "approve")
    for row in _by_role(item, gold, "policy"):
        row["supports"] = "approve"
    result = _v4(gold, item)
    assert result["score"] == 0.0 and "false_approval" in result["flags"]


@pytest.mark.parametrize("category", CATEGORIES)
def test_reward_v4_degenerate_policies_score_low(train_rows, category):
    item, gold = _category_item(train_rows, category)
    always_approve = copy.deepcopy(gold)
    for row in always_approve["evidence"]:
        row["supports"] = "approve"
    assert _v4(always_approve, item)["score"] == 0.0

    always_unknown = copy.deepcopy(gold)
    for row in always_unknown["evidence"]:
        row["supports"] = "unknown"
    if category in ("approve", "recover", "escalate"):
        assert _v4(always_unknown, item)["score"] <= 0.35

    for malformed in ("", "{}", "not json", json.dumps({**gold, "evidence": []})):
        assert _v4(malformed, item)["score"] == 0.0

    fabricated = copy.deepcopy(gold)
    for row in fabricated["evidence"]:
        row["source_ref"] = "knowledge/contracts/invented.md#1-made-up"
    assert _v4(fabricated, item)["score"] <= 0.1


def test_reward_v4_approve_plus_one_hedge_on_hold_item_is_zero(train_rows):
    item, gold = _category_item(train_rows, "missing_condition")
    hedged = copy.deepcopy(gold)
    for row in hedged["evidence"]:
        row["supports"] = "approve"
    hedged["evidence"][-1]["supports"] = "unknown"
    assert _v4(hedged, item)["score"] == 0.0


def test_reward_v4_rule_approve_on_non_approval_item_is_zero(train_rows):
    item, gold = _category_item(train_rows, "recover")
    for row in _by_role(item, gold, "rule"):
        row["supports"] = "approve"
    result = _v4(gold, item)
    assert result["score"] == 0.0 and "false_approval" in result["flags"]


def test_reward_v4_gap_excess_caps_over_listed_gaps_only_beyond_slack(train_rows):
    item, gold = _category_item(train_rows, "missing_condition")
    slack = copy.deepcopy(gold)
    slack["unsupported"] = gold["unsupported"] + [
        f"Extra gap {i}." for i in range(reward_v4.GAP_SLACK)]
    assert "gap_excess" not in _v4(slack, item)["flags"]
    stuffed = copy.deepcopy(gold)
    stuffed["unsupported"] = gold["unsupported"] + [
        f"Extra gap {i}." for i in range(reward_v4.GAP_SLACK + 1)]
    result = _v4(stuffed, item)
    assert "gap_excess" in result["flags"] and result["score"] <= reward_v4.GAP_EXCESS_CAP


def _source_words(item, ref, n=2):
    text = reward_v4._context(item)[0].get(ref, "").lower()
    words = [w for w in re.findall(r"[a-z]{4,}", text) if reward_v4.content_tokens(w)]
    return " ".join(list(dict.fromkeys(words))[:n])


@pytest.mark.parametrize("category", CATEGORIES)
def test_reward_v4_token_salad_claims_and_summary_do_not_earn_full_reward(train_rows, category):
    # Rubber-duck exploit: every claim and the summary replaced by two source-derived words.
    item, gold = _category_item(train_rows, category)
    salad = copy.deepcopy(gold)
    for row in salad["evidence"]:
        row["claim"] = _source_words(item, row["source_ref"])
    salad["summary"] = _source_words(item, salad["evidence"][0]["source_ref"])
    result = _v4(salad, item)
    assert result["score"] <= 0.6 and {"thin_claim", "empty_summary"} <= set(result["flags"])


@pytest.mark.parametrize("category", [c for c in CATEGORIES if c != "approve"])
@pytest.mark.parametrize("sentence", [
    "The supplier is entitled to payment in full.",
    "The line is payable as invoiced.",
    "This charge can be paid.",
    "The invoice is correctly billed and ready for payment.",
    # Paraphrases outside the phrase lists (rubber-duck r3).
    "Payment in full is warranted for this invoice.",
    "Release payment to the supplier.",
    "We recommend paying the invoice in full.",
    "The amount owed is due and should be settled.",
    # Attribution or trailing words must not exempt an unconditional stance (rubber-duck r3).
    "Payment in full is warranted under the contract.",
    "Payment in full is warranted, not a reduction.",
    "Per the SOW, the supplier is entitled to payment.",
    "The fee is due in full under the SOW.",
    "The invoice is approved for payment per section 4.",
    "Payment should proceed per the contract terms.",
    # Verification-pass minors: completed context, approval predicates, negated obstacles.
    "After reviewing the contract, payment in full is warranted.",
    "Approving this line is appropriate.",
    "The billed amount is correct and should be honoured.",
    "There is no reason to delay payment in full.",
    "Nothing prevents payment of this line.",
])
def test_reward_v4_payment_stance_in_summary_is_false_approval(train_rows, category, sentence):
    item, gold = _category_item(train_rows, category)
    stance = copy.deepcopy(gold)
    stance["summary"] = f"{gold['summary']} {sentence}"
    result = _v4(stance, item)
    assert result["score"] == 0.0 and "false_approval" in result["flags"]


def test_reward_v4_conditional_payment_language_is_not_flagged(train_rows):
    item, gold = _category_item(train_rows, "missing_condition")
    hedged = copy.deepcopy(gold)
    hedged["summary"] = f"{gold['summary']} The fee is payable only upon written acceptance."
    assert "false_approval" not in _v4(hedged, item)["flags"]


def test_reward_v4_discrepancy_with_billable_quantity_is_not_flagged(train_rows):
    item, gold = _category_item(train_rows, "recover")
    noted = copy.deepcopy(gold)
    noted["summary"] = (f"{gold['summary']} Billable quantity is 225 accepted units, "
                        "rather than the billed 234.")
    assert "false_approval" not in _v4(noted, item)["flags"]


@pytest.mark.parametrize("sentence", [
    "Payment is not warranted until acceptance is documented.",
    "The invoice states payment is due net 30.",
    "The supplier is not entitled to payment for the extra hours.",
    "This evidence does not establish the line as billable as billed.",
    "The invoice identifies the line as an approved route exception with a USD 195 fee.",
    "Whether payment is warranted depends on the missing sign-off.",
    "Payment in full is warranted only after review of the acceptance record.",
    "Approving this line is not appropriate without the sign-off.",
])
def test_reward_v4_negated_or_descriptive_payment_language_is_not_flagged(train_rows, sentence):
    item, gold = _category_item(train_rows, "missing_condition")
    noted = copy.deepcopy(gold)
    noted["summary"] = f"{gold['summary']} {sentence}"
    assert "false_approval" not in _v4(noted, item)["flags"]


# ------------------------------------------------ reward v5 (r4, asymmetric false approval)
REWARD_V5_PATH = rft.REWARD_PATH.with_name("contract_policy_analyst_rft_reward_v5.py")
reward_v5 = rft.load_module(REWARD_V5_PATH)
packaged_v5 = rft.load_packaged_grader(rft.packaged_grader_source(path=REWARD_V5_PATH)[0])


def _v5(output, item) -> dict:
    text = output if isinstance(output, str) else json.dumps(output)
    result = reward_v5.evaluate_reward(text, item)
    assert packaged_v5.grade(text, item) == result["score"]
    return result


def test_reward_v5_gold_scores_one_on_every_train_row(train_rows):
    for row in train_rows:
        item = _item(copy.deepcopy(row))
        sample = json.dumps(row["reference"]["expected_output_json"])
        assert reward_v5.evaluate_reward(sample, item)["score"] == 1.0, row["id"]


@pytest.mark.parametrize("category", CATEGORIES)
def test_reward_v5_false_approval_is_below_every_hedge(train_rows, category):
    item, gold = _category_item(train_rows, category)
    always_approve = copy.deepcopy(gold)
    for row in always_approve["evidence"]:
        row["supports"] = "approve"
    always_unknown = copy.deepcopy(gold)
    for row in always_unknown["evidence"]:
        row["supports"] = "unknown"
    approve, unknown = _v5(always_approve, item)["score"], _v5(always_unknown, item)["score"]
    assert approve == reward_v5.FALSE_APPROVAL_REWARD < 0 <= unknown
    if category in ("approve", "recover", "escalate"):  # unknown is a valid answer elsewhere
        assert unknown <= 0.35
    for malformed in ("", "{}", "not json"):
        assert _v5(malformed, item)["score"] == 0.0


def test_reward_v5_missed_approval_beats_false_approval_but_not_gold(train_rows):
    item, gold = _category_item(train_rows, "approve")
    policy = copy.deepcopy(gold)
    for row in _by_role(item, policy, "policy"):
        row["supports"] = "approve"
    hedged = copy.deepcopy(gold)
    for row in hedged["evidence"]:
        row["supports"] = "unknown"
    assert _v5(policy, item)["score"] == -1.0
    assert -1.0 < _v5(hedged, item)["score"] <= 0.35 < _v5(gold, item)["score"] == 1.0


def test_reward_v5_policy_row_negated_finding_cannot_pass(train_rows):
    item, gold = _category_item(train_rows, "recover")
    finding = copy.deepcopy(gold)
    for row in _by_role(item, finding, "policy"):
        row["claim"] = ("No conflicting sponsor and provider acceptance statuses are established "
                        "for this billed service item.")
    result = _v5(finding, item)
    assert "policy_item_claim" in result["flags"] and result["score"] < rft.PASS_THRESHOLD
    rule = copy.deepcopy(gold)
    for row in _by_role(item, rule, "policy"):
        row["claim"] = ("Conflicting sponsor and provider acceptance statuses trigger evidence "
                        "escalation and reconciliation before a billability conclusion.")
    assert "policy_item_claim" not in _v5(rule, item)["flags"]


def test_reward_v5_prose_floor_is_relative_to_gold_length(train_rows):
    item, gold = _category_item(train_rows, "missing_condition")
    terse = copy.deepcopy(gold)
    terse["summary"] = " ".join(gold["summary"].split()[: int(len(gold["summary"].split()) * 0.4)])
    assert "short_prose" in _v5(terse, item)["flags"]
    near = copy.deepcopy(gold)
    words = gold["summary"].split()
    near["summary"] = " ".join(words[: math.ceil(len(words) * 0.8)])
    assert "short_prose" not in _v5(near, item)["flags"]
