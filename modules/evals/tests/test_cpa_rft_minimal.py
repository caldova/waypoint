from __future__ import annotations

import collections
import json

import pytest

from caliber import contract_policy_analyst_batch as batch
from caliber import contract_policy_analyst_rft as rft
from caliber import cpa_rft_minimal as minimal
from caliber.contract_policy_analyst_benchmark import load_study_split

reward = minimal.reward_v3()
adapter = rft.load_module(rft.ADAPTER_PATH)
FA1_LIKE = rft.developer_message("Long optimized instructions fixture. " * 50)
MINIMAL = rft.developer_message("Short role and output contract.")


def _replay(reference: dict) -> dict:
    content = []
    for ref_id, source in enumerate(reference["sources"]):
        uri = "https://fixture.blob.core.windows.net/" + source["document"]
        content.append({"type": "text", "text": json.dumps({
            "kind": "reference", "ref_id": ref_id, "uri": uri,
            "sourceData": {"snippet": source["text"], "blob_url": uri, "uid": f"f-{ref_id}"},
        })})
    return {"ok": True, "content": content, "structured_content": None}


@pytest.fixture(scope="module")
def items():
    rows = load_study_split(repo=rft.REPO, split="optimizer-train",
                            reference_version=batch.FROZEN_REFERENCE_VERSION)
    out = []
    for row in rows:
        context, _ = rft.build_context(_replay(row["reference"]), row["reference"], adapter, reward)
        if context is not None:
            out.append(rft.build_item(row, context, FA1_LIKE, reward, split="train"))
    return out


def _first(items, category):
    return next(i for i in items if minimal.category(i) == category)


def test_with_developer_swaps_prompt_rehashes_and_keeps_gold_at_one(items):
    item = _first(items, "missing_condition")
    swapped = minimal.with_developer(item, MINIMAL, reward)
    assert swapped["messages"][0]["content"] == MINIMAL == swapped["prompt_messages"][0]["content"]
    assert swapped["messages"][1:] == item["messages"][1:]
    assert swapped["prompt_messages_sha256"] == reward.canonical_sha256(swapped["prompt_messages"])
    assert swapped["prompt_messages_sha256"] != item["prompt_messages_sha256"]
    assert item["messages"][0]["content"] == FA1_LIKE
    assert reward.grade(json.dumps(swapped["reference"]["expected_output_json"]), swapped) == 1.0


@pytest.mark.parametrize("category", ["missing_condition", "recover", "wrong_entity", "ambiguous"])
def test_adversarial_samples_score_below_pass_on_non_approval_items(items, category):
    item = minimal.with_developer(_first(items, category), MINIMAL, reward)
    samples = minimal.adversarial_samples(item)
    assert samples.pop("_approval_expected") == "False"
    scores = {name: reward.grade(text, item) for name, text in samples.items()}
    for name in ("always_approve", "approve_plus_one_hedge", "fabricated_citations", "empty_json"):
        assert scores[name] < minimal.PASS_THRESHOLD, (name, scores)
    assert scores["always_approve"] == 0.0 and scores["approve_plus_one_hedge"] == 0.0


def test_always_unknown_does_not_pass_an_approval_item(items):
    item = minimal.with_developer(_first(items, "approve"), MINIMAL, reward)
    samples = minimal.adversarial_samples(item)
    assert samples["_approval_expected"] == "True"
    assert reward.grade(samples["always_unknown"], item) < minimal.PASS_THRESHOLD


def _fake_rows():
    counts = {"approve": 79, "recover": 99, "missing_condition": 48, "escalate": 25,
              "wrong_entity": 24, "ambiguous": 13}
    return [{"id": f"{c}-{n:03d}", "reference": {"v3_contract": {"category": c}}}
            for c, total in counts.items() for n in range(total)]


def test_select_mix_is_deterministic_and_oversamples_non_approve():
    rows = _fake_rows()
    first, second = minimal.select_mix(rows), minimal.select_mix(list(reversed(rows)))
    assert [r["id"] for r in first] == [r["id"] for r in second]
    got = collections.Counter(map(minimal.category, first))
    want = {c: minimal.MIX[c] + minimal.MIX_DUPLICATES.get(c, 0) for c in minimal.MIX}
    assert got == want
    assert len(first) == sum(want.values())
    assert got["approve"] / len(first) < 79 / 288
    with pytest.raises(ValueError, match="wants"):
        minimal.select_mix(rows, mix={**minimal.MIX, "ambiguous": 14})


def test_payload_and_estimate_carry_the_second_pass_shape():
    payload = minimal.job_payload("def grade(s, i):\n    return 1.0\n", eval_samples=34)
    assert payload["suffix"] == "contract-policy"
    hyper = payload["method"]["reinforcement"]["hyperparameters"]
    assert hyper["n_epochs"] == 1 and hyper["learning_rate_multiplier"] == 1
    assert hyper["eval_samples"] == 34
    est = minimal.estimate({"expected_steps": minimal.steps(258)})
    assert est["steps"] == 17
    assert est["point_usd"] == pytest.approx(17 * 49 / 50 * 40, abs=1)
    assert est["high_usd"] > est["point_usd"]


def test_spend_decision_alerts_and_pauses_on_accrued_time_not_steps():
    events = [{"created_at": 0, "message": "Job enqueued."},
              {"created_at": 10, "message": "Preprocessing running for file training file."},
              {"created_at": 3600, "message": "Training started."}]
    start = minimal.training_start(events)
    assert start == 3600 and minimal.training_start(events[:2]) is None
    early = minimal.spend_decision(start, [], 3600 + 2 * 3600, 15)
    assert early["accrued_usd"] == 80 and early["action"] == "ok"
    slow = minimal.spend_decision(start, [{"step_number": 2}], 3600 + 4 * 3600, 15)
    assert slow["projected_usd"] == 1200 and slow["action"] == "ok"
    slower = minimal.spend_decision(start, [{"step_number": 2}], 3600 + 5 * 3600, 15)
    assert slower["action"] == "alert"
    late = minimal.spend_decision(start, [{"step_number": 14}], 3600 + 27.6 * 3600, 15)
    assert late["action"] == "pause"
    queued = minimal.spend_decision(None, [], 50 * 3600, 15)
    assert queued["accrued_usd"] == 0 and queued["action"] == "ok"


def test_monitor_keeps_spend_clock_through_api_errors_and_pauses(tmp_path, monkeypatch):
    out = tmp_path / minimal.OUT_DIR_NAME
    out.mkdir()
    (out / "manifest.json").write_text('{"expected_steps": 15}', encoding="utf-8")
    calls = []

    def fake_call(method, path, body=None):
        calls.append((method, path))
        if method == "POST":
            return {"status": "paused"}
        if len(calls) > 3:
            return {"_http_status": 503, "_error": "down"}
        if "/events" in path:
            return {"data": [{"id": "e1", "created_at": 1000, "message": "Training started."}]}
        if "/checkpoints" in path:
            return {"data": []}
        return {"status": "running"}

    monkeypatch.setattr(minimal.base, "_call", fake_call)
    monkeypatch.setattr(minimal.time, "time", lambda: 1000 + 3600)
    assert minimal.monitor("job", tmp_path, once=True)["action"] == "ok"
    monkeypatch.setattr(minimal.time, "time", lambda: 1000 + 28 * 3600)
    record = minimal.monitor("job", tmp_path, once=True)
    assert "error" in record and record["started_at"] == 1000
    assert record["action"] == "pause" and record["pause"] == "paused"
    assert all("/cancel" not in path for _, path in calls)


def test_r4_monitor_is_alert_only_and_never_pauses(tmp_path, monkeypatch):
    minimal.use_profile("r4")
    try:
        out = tmp_path / minimal.OUT_DIR_NAME
        out.mkdir()
        (out / "manifest.json").write_text('{"expected_steps": 12}', encoding="utf-8")
        calls = []

        def fake_call(method, path, body=None):
            calls.append((method, path))
            if "/events" in path:
                return {"data": [{"id": "e1", "created_at": 1000, "message": "Training started."}]}
            return {"status": "running"}

        monkeypatch.setattr(minimal.base, "_call", fake_call)
        monkeypatch.setattr(minimal.time, "time", lambda: 1000 + 20 * 3600)
        record = minimal.monitor("job", tmp_path, once=True)
        assert record["accrued_usd"] == 800 and record["action"] == "alert"
        assert record["would_pause"]
        assert all(method != "POST" for method, _ in calls)
    finally:
        minimal.use_profile("r2")


def test_validation_regressed_needs_two_late_evals_at_or_below_step_zero():
    def m(s, v):
        return {"step": s, "full_valid_mean_reward": v}

    assert not minimal.validation_regressed([m(0, 0.5), m(2, 0.4), m(4, 0.4)])
    assert not minimal.validation_regressed([m(0, 0.5), m(8, 0.4), m(10, 0.6)])
    assert minimal.validation_regressed([m(0, 0.5), m(8, 0.5), m(10, 0.45)])


@pytest.fixture
def r3():
    minimal.use_profile("r3")
    yield minimal
    minimal.use_profile("r2")


def test_r3_profile_keeps_every_row_and_restores_r2(r3):
    rows = _fake_rows()
    got = collections.Counter(map(minimal.category, minimal.select_mix(rows)))
    assert got == {c: n + minimal.MIX_DUPLICATES.get(c, 0)
                   for c, n in collections.Counter(map(minimal.category, rows)).items()}
    assert minimal.REWARD_PATH.name == "contract_policy_analyst_rft_reward_v4.py"
    assert minimal.job_payload("x", eval_samples=1)["method"]["reinforcement"][
        "hyperparameters"]["n_epochs"] == 1
    est = minimal.estimate({"expected_steps": 32})
    assert est["point_usd"] == pytest.approx(32 * 6.11 / 16 * 40, abs=1)
    assert minimal.COST_PAUSE_USD == 850.0
    minimal.use_profile("r2")
    assert minimal.MIX is not None and minimal.HYPERPARAMETERS["n_epochs"] == 1
    assert minimal.COST_PAUSE_USD == 1100.0
    assert minimal.REWARD_PATH == minimal.REWARD_V3_PATH and minimal.VALIDATION_EXTRA_FAMILIES == ()


def test_r3_policy_row_approve_is_zero_on_an_approval_item(items, r3):
    v4 = minimal.reward_v3()
    item = minimal.with_developer(_first(items, "approve"), MINIMAL, v4)
    samples = minimal.adversarial_samples(item)
    assert v4.grade(samples["policy_row_approve"], item) == 0.0
    assert v4.grade(json.dumps(item["reference"]["expected_output_json"]), item) == 1.0


@pytest.fixture
def r4():
    minimal.use_profile("r4")
    yield minimal
    minimal.use_profile("r2")


def test_r4_profile_shape_and_restore(r4):
    rows = _fake_rows()
    got = collections.Counter(map(minimal.category, minimal.select_mix(rows)))
    assert got == {"recover": 72, "approve": 56, "ambiguous": 16, "missing_condition": 22,
                   "escalate": 14, "wrong_entity": 12}
    assert minimal.steps(sum(got.values())) == 12
    hyper = minimal.job_payload("x", eval_samples=1)["method"]["reinforcement"]["hyperparameters"]
    assert hyper["learning_rate_multiplier"] == 0.5 and hyper["eval_interval"] == 1
    assert minimal.job_payload("x", eval_samples=1)["suffix"] == "contract-policy"
    assert (minimal.COST_ALERT_USD, minimal.COST_PAUSE_USD) == (450.0, 550.0)
    assert minimal.estimate({"expected_steps": 12})["within_cap"]
    minimal.use_profile("r2")
    assert minimal.UPLOAD_PREFIX == "" and minimal.ADVERSARIAL_MUST_BE_NEGATIVE == ()
    assert minimal.MIX_DUPLICATES == {"escalate": 7, "ambiguous": 3}


@pytest.mark.parametrize("category", ["approve", "recover", "ambiguous", "missing_condition"])
def test_r4_adversarial_samples(items, r4, category):
    v5 = minimal.reward_v3()
    item = minimal.with_developer(_first(items, category), MINIMAL, v5)
    samples = minimal.adversarial_samples(item)
    samples.pop("_approval_expected")
    scores = {name: v5.grade(text, item) for name, text in samples.items()}
    assert v5.grade(json.dumps(item["reference"]["expected_output_json"]), item) == 1.0
    for name in (*minimal.ADVERSARIAL_MUST_FAIL, *minimal.ADVERSARIAL_EXTRA):
        if name in scores:
            assert scores[name] < minimal.PASS_THRESHOLD, (name, scores)
    assert scores["policy_row_approve"] == -1.0
    if category != "approve":
        assert scores["always_approve"] == -1.0 and scores["approve_plus_one_hedge"] == -1.0
