from __future__ import annotations

import hashlib
import json
import os
import sys
from dataclasses import dataclass
from pathlib import Path
from threading import Thread
from types import ModuleType
from typing import Any

import pytest

from caliber import contract_policy_analyst_rft as rft
from caliber import cpa_final_test_guard as guard


@pytest.fixture
def registry(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    path = tmp_path / "registry.jsonl"
    monkeypatch.setattr(guard, "REGISTRY_PATH", path)
    assert guard.initialize_registry() == path
    return path


def _genesis() -> bytes:
    return b'{"event":"genesis","seq":0,"version":1}\n'


@pytest.mark.parametrize(
    "corrupt",
    [
        b"",
        b"{}\n",
        _genesis() + b'{"event":"intent"',
        _genesis() + b'{"event":"intent","seq":1,"seq":1}\n',
        _genesis() + b'{"event":"complete","seq":2,"intent_id":"bad"}\n',
        _genesis()
        + b'{"event":"artifacts","seq":1,"identifiers":["opaque"],"task_sha256s":[]}\n'
        + b'{"event":"artifacts","seq":2,"identifiers":["opaque"],"task_sha256s":[]}\n',
    ],
)
def test_missing_and_corrupt_registry_fail_closed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, corrupt: bytes,
) -> None:
    path = tmp_path / "registry.jsonl"
    monkeypatch.setattr(guard, "REGISTRY_PATH", path)
    with pytest.raises(guard.FinalTestGuardError, match="missing"):
        guard.assert_curation_allowed("synthetic clean input")
    with pytest.raises(guard.FinalTestGuardError, match="missing"):
        guard.register_holdout_artifacts(identifiers=["opaque"])
    path.write_bytes(corrupt)
    with pytest.raises(guard.FinalTestGuardError, match="corrupt"):
        guard.assert_curation_allowed("synthetic clean input")
    with pytest.raises(guard.FinalTestGuardError, match="corrupt"):
        guard.initialize_registry()
    assert path.read_bytes() == corrupt


def test_registry_initialization_and_lock_are_fail_closed(registry: Path) -> None:
    before = registry.read_bytes()
    assert guard.initialize_registry() == registry
    assert registry.read_bytes() == before
    lock = registry.with_name(registry.name + ".lock")
    lock.write_text("simulated interrupted writer\n", encoding="utf-8")
    with pytest.raises(guard.FinalTestGuardError, match="locked"):
        guard.assert_curation_allowed("clean")
    with pytest.raises(guard.FinalTestGuardError, match="locked"):
        guard.initialize_registry()
    lock.unlink()
    guard.assert_curation_allowed("clean")


@pytest.mark.parametrize("damage", ["truncate", "missing-checkpoint", "missing-registry"])
def test_registry_checkpoint_detects_lost_state(registry: Path, damage: str) -> None:
    genesis = registry.read_bytes()
    guard.begin_holdout_resource("run", guard.PREFIX + "must-not-disappear")
    head = registry.with_name(registry.name + ".head")
    if damage == "truncate":
        registry.write_bytes(genesis)
    elif damage == "missing-checkpoint":
        head.unlink()
    else:
        registry.unlink()
    with pytest.raises(guard.FinalTestGuardError):
        guard.assert_curation_allowed("clean")
    with pytest.raises(guard.FinalTestGuardError):
        guard.initialize_registry()
    if damage == "missing-registry":
        assert not registry.exists()


def test_interrupted_checkpoint_update_blocks_curation(
    registry: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    def interrupt(*args: Any, **kwargs: Any) -> None:
        raise OSError("simulated interruption")

    with monkeypatch.context() as patch:
        patch.setattr(os, "replace", interrupt)
        with pytest.raises(guard.FinalTestGuardError, match="checkpoint"):
            guard.begin_holdout_resource("run", guard.PREFIX + "interrupted")
    with pytest.raises(guard.FinalTestGuardError, match="corrupt"):
        guard.assert_curation_allowed("clean")


def test_curation_session_excludes_concurrent_holdout_creation(registry: Path) -> None:
    errors: list[str] = []

    def create_intent() -> None:
        try:
            guard.begin_holdout_resource("run", guard.PREFIX + "concurrent")
        except guard.FinalTestGuardError as exc:
            errors.append(str(exc))

    with guard.curation_session():
        guard.assert_curation_allowed("clean")
        thread = Thread(target=create_intent)
        thread.start()
        thread.join(timeout=5)
        assert not thread.is_alive()
        assert errors and "locked" in errors[0]
    guard.begin_holdout_resource("run", guard.PREFIX + "concurrent")
    with pytest.raises(guard.FinalTestGuardError, match="unresolved"):
        guard.assert_curation_allowed()


@pytest.mark.parametrize("kind", ["eval", "run", "dataset", "response-batch"])
def test_intent_lifecycle_is_durable_and_idempotent(registry: Path, kind: str) -> None:
    name = guard.PREFIX + kind + "-synthetic"
    intent = guard.begin_holdout_resource(kind, name)
    with pytest.raises(guard.FinalTestGuardError, match="unresolved"):
        guard.assert_curation_allowed("clean")
    with pytest.raises(guard.FinalTestGuardError, match="no recorded provider ID"):
        guard.complete_holdout_resource(intent)
    provider_id = "provider-" + kind + "-123456789"
    guard.record_holdout_resource(intent, provider_id)
    before = registry.read_bytes()
    guard.record_holdout_resource(intent, provider_id)
    assert registry.read_bytes() == before
    with pytest.raises(guard.FinalTestGuardError, match="unresolved"):
        guard.assert_curation_allowed("clean")
    with pytest.raises(guard.FinalTestGuardError, match="Conflicting"):
        guard.record_holdout_resource(intent, "other-provider-123456789")
    guard.register_holdout_artifacts(identifiers=[provider_id, "response-extra-123456789"])
    before = registry.read_bytes()
    guard.register_holdout_artifacts(identifiers=[provider_id, "response-extra-123456789"])
    assert registry.read_bytes() == before
    guard.complete_holdout_resource(intent)
    before = registry.read_bytes()
    guard.complete_holdout_resource(intent)
    guard.record_holdout_resource(intent, provider_id)
    assert registry.read_bytes() == before
    guard.assert_curation_allowed("clean")
    with pytest.raises(guard.FinalTestGuardError, match="identifier"):
        guard.assert_curation_allowed({"response": "response-extra-123456789"})
    with pytest.raises(guard.FinalTestGuardError, match="already been used"):
        guard.begin_holdout_resource(kind, name)
    other = guard.begin_holdout_resource("run", guard.PREFIX + kind + "-other")
    with pytest.raises(guard.FinalTestGuardError, match="another holdout intent"):
        guard.record_holdout_resource(other, provider_id)
    guard.abandon_holdout_resource(other, status=400, request_id="synthetic-request-id")


def test_only_authoritative_rejections_can_abandon(registry: Path) -> None:
    intent = guard.begin_holdout_resource("response-batch", guard.PREFIX + "batch")
    before = registry.read_bytes()
    for status in (0, 399, 408, 409, 429, 500, True):
        with pytest.raises(guard.FinalTestGuardError, match="HTTP 4xx"):
            guard.abandon_holdout_resource(intent, status=status)
    assert registry.read_bytes() == before
    with pytest.raises(guard.FinalTestGuardError, match="unresolved"):
        guard.assert_curation_allowed()
    guard.abandon_holdout_resource(intent, status=403, request_id="request-123")
    before = registry.read_bytes()
    guard.abandon_holdout_resource(intent, status=403, request_id="request-123")
    assert registry.read_bytes() == before
    with pytest.raises(guard.FinalTestGuardError, match="cannot be abandoned"):
        guard.abandon_holdout_resource(intent, status=404)
    guard.assert_curation_allowed("clean")
    second = guard.begin_holdout_resource("run", guard.PREFIX + "created")
    guard.record_holdout_resource(second, "known-created-id")
    with pytest.raises(guard.FinalTestGuardError, match="cannot be abandoned"):
        guard.abandon_holdout_resource(second, status=400)
    with pytest.raises(guard.FinalTestGuardError, match="unresolved"):
        guard.assert_curation_allowed()


def test_resource_names_may_contain_spaces(registry: Path) -> None:
    name = guard.PREFIX + "synthetic eval name"
    intent = guard.begin_holdout_resource("eval", name)
    guard.record_holdout_resource(intent, "synthetic-provider-id")
    guard.register_holdout_artifacts(identifiers=["Synthetic evaluation run name"])
    guard.complete_holdout_resource(intent)
    with pytest.raises(guard.FinalTestGuardError, match="identifier"):
        guard.assert_curation_allowed("from Synthetic evaluation run name")
    rft._guard_curation_input({"source": "foundry_trace", "eval_name": "ordinary eval name"})


def test_aliases_identifiers_hashes_and_encoded_sources(registry: Path) -> None:
    task = "Synthetic held-out task, not a real prompt."
    digest = hashlib.sha256(task.encode()).hexdigest()
    opaque = "opaque-trace-id-123456789"
    guard.register_holdout_artifacts(identifiers=[opaque, "x7"], task_sha256s=[digest])
    before = registry.read_bytes()
    guard.register_holdout_artifacts(identifiers=[opaque, "x7"], task_sha256s=[digest.upper()])
    assert registry.read_bytes() == before
    assert task.encode() not in before
    blocked: list[Any] = [
        {"source": guard.PREFIX.upper() + "sample"},
        {"source": "contract-policy-analyst-final-test-v2"},
        {"source": "contains FINAL-TEST-V2 marker"},
        {"nested": json.dumps({"payload": json.dumps({"trace_id": opaque.upper()})})},
        {"nested": [task]},
        {"task_sha256": digest},
        {"key-" + opaque: "value"},
        "x7",
    ]
    for source in blocked:
        with pytest.raises(guard.FinalTestGuardError) as failure:
            guard.assert_curation_allowed(source)
        assert task not in str(failure.value)
        assert opaque not in str(failure.value)
    ambiguous_json = '{"task": ' + json.dumps(task) + ', "task": "ordinary"}'
    with pytest.raises(guard.FinalTestGuardError, match="JSON"):
        guard.assert_curation_allowed(ambiguous_json)
    guard.assert_curation_allowed({"text": "a longer string containing x7 is not an exact ID"})


def test_nested_objects_cycles_and_uninspectable_sources(registry: Path) -> None:
    @dataclass(slots=True)
    class Source:
        metadata: Any

    guard.register_holdout_artifacts(identifiers=["opaque-response-123456789"])
    source = Source(metadata={})
    source.metadata["self"] = source
    guard.assert_curation_allowed(source)
    source.metadata["id"] = "opaque-response-123456789"
    with pytest.raises(guard.FinalTestGuardError, match="identifier"):
        guard.assert_curation_allowed(source)
    with pytest.raises(guard.FinalTestGuardError, match="Cannot inspect"):
        guard.assert_curation_allowed(object())


def test_each_json_encoded_sibling_is_inspected(registry: Path) -> None:
    opaque = "opaque-encoded-id-123456789"
    guard.register_holdout_artifacts(identifiers=[opaque])
    siblings = [json.dumps({"identifier": opaque})] + [
        json.dumps({"safe": index}) for index in range(8)
    ]
    with pytest.raises(guard.FinalTestGuardError, match="identifier"):
        guard.assert_curation_allowed(siblings)
    trace_siblings = [json.dumps({"source": "foundry_trace"})] + [
        json.dumps({"safe": index}) for index in range(8)
    ]
    with pytest.raises(guard.FinalTestGuardError, match="provenance"):
        rft._guard_curation_input(trace_siblings)


def test_nested_eval_provenance_requires_an_identifier(registry: Path) -> None:
    with pytest.raises(guard.FinalTestGuardError, match="provenance"):
        rft._guard_curation_input({"eval": {"score": 0.1}})
    rft._guard_curation_input({"eval": {"id": "ordinary-eval-id"}})
    rft._guard_curation_input({"source": "foundry_trace", "provenance": {"id": "ordinary-id"}})


@pytest.mark.parametrize(
    "source",
    ["foundry_trace\nextra", "foundry_trace" + "x" * 200, "x" * 200 + " foundry_trace"],
)
def test_long_and_multiline_trace_sources_require_provenance(registry: Path, source: str) -> None:
    with pytest.raises(guard.FinalTestGuardError, match="provenance"):
        rft._guard_curation_input({"source": source})


def test_symlink_target_is_checked_before_reading(
    registry: Path, tmp_path: Path,
) -> None:
    target = tmp_path / "synthetic-final-test-v2-directory"
    target.mkdir()
    link = tmp_path / "innocent-directory"
    try:
        link.symlink_to(target, target_is_directory=True)
    except OSError:
        pytest.skip("Directory symlinks are unavailable on this machine")
    with pytest.raises(guard.FinalTestGuardError, match="held-out"):
        guard.assert_curation_allowed(link)


def test_mutations_use_append_and_fsync(registry: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    open_flags: list[int] = []
    syncs: list[int] = []
    original_open = os.open
    original_fsync = os.fsync

    def tracking_open(path: Any, flags: int, *args: Any, **kwargs: Any) -> int:
        if isinstance(path, (str, Path)) and Path(path) == registry:
            open_flags.append(flags)
        return original_open(path, flags, *args, **kwargs)

    def tracking_fsync(fd: int) -> None:
        syncs.append(fd)
        original_fsync(fd)

    monkeypatch.setattr(os, "open", tracking_open)
    monkeypatch.setattr(os, "fsync", tracking_fsync)
    guard.begin_holdout_resource("eval", guard.PREFIX + "durability")
    assert open_flags and all(flags & os.O_APPEND for flags in open_flags)
    assert len(syncs) >= 2  # lock and appended record


def test_packager_rejects_trace_and_missing_provenance_without_io(
    registry: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    opaque = "opaque-eval-id-123456789"
    guard.register_holdout_artifacts(identifiers=[opaque])
    monkeypatch.setattr(rft, "packaged_grader_source", lambda: pytest.fail("ingested input"))
    monkeypatch.setattr(rft, "_call", lambda *args, **kwargs: pytest.fail("cloud call"))
    captures = {
        "synthetic": {
            "capture": {"source": "foundry_trace", "provenance": {"trace_id": opaque}},
            "provenance": {"trace_id": opaque},
        }
    }
    with pytest.raises(guard.FinalTestGuardError, match="identifier"):
        rft.package(captures, out=tmp_path / "output", pass_threshold=0.9, threshold_basis="test")
    captures["synthetic"] = {"capture": {"source": "foundry_trace"}, "provenance": {}}
    with pytest.raises(guard.FinalTestGuardError, match="provenance"):
        rft.package(captures, out=tmp_path / "output", pass_threshold=0.9, threshold_basis="test")
    assert not (tmp_path / "output").exists()


def _write_package(out: Path, validation: dict[str, Any]) -> None:
    out.mkdir()
    artifacts: dict[str, dict[str, Any]] = {}
    for split, row in (("train", {"task": "ordinary synthetic task"}), ("validation", validation)):
        path = out / (split + ".jsonl")
        data = (json.dumps(row) + "\n").encode()
        path.write_bytes(data)
        artifacts[split] = {"path": str(path), "sha256": hashlib.sha256(data).hexdigest()}
    rft._write_json(out / "manifest.json", {"artifacts": artifacts})
    rft._write_json(out / "payload.json", {"training_file": "<set>", "validation_file": "<set>"})


def test_upload_checks_both_splits_before_any_network_call(
    registry: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    opaque = "opaque-trace-resource-123456789"
    guard.register_holdout_artifacts(identifiers=[opaque])
    out = tmp_path / "package"
    _write_package(out, {"metadata": {"source": "foundry_trace", "trace_id": opaque}})
    calls: list[str] = []
    fake = ModuleType("caliber.contract_evidence_rft")
    fake._upload = lambda path: calls.append(str(path))  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "caliber.contract_evidence_rft", fake)
    monkeypatch.setattr(rft, "_call", lambda *args, **kwargs: pytest.fail("cloud call"))
    with pytest.raises(guard.FinalTestGuardError, match="identifier"):
        rft.upload(out)
    assert calls == []


def test_clean_upload_and_later_submit_recheck_are_offline(
    registry: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    out = tmp_path / "package"
    _write_package(out, {"metadata": {"source": "teacher_capture"}, "task": "ordinary"})
    calls: list[str] = []
    fake = ModuleType("caliber.contract_evidence_rft")

    def fake_upload(path: Path) -> dict[str, str]:
        with pytest.raises(guard.FinalTestGuardError, match="locked"):
            guard.begin_holdout_resource("run", guard.PREFIX + "during-upload")
        calls.append(path.stem)
        return {"id": "fake-file-" + path.stem + "-123456789"}

    fake._upload = fake_upload  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "caliber.contract_evidence_rft", fake)
    monkeypatch.setattr(rft, "_call", lambda *args, **kwargs: {"status": "processed"})
    files = rft.upload(out)
    assert calls == ["train", "validation"]
    assert files["validation"]["status"] == "processed"
    guard.register_holdout_artifacts(identifiers=[files["train"]["id"]])
    monkeypatch.setattr(rft, "_call", lambda *args, **kwargs: pytest.fail("cloud call"))
    with pytest.raises(guard.FinalTestGuardError, match="identifier"):
        rft.submit(True, out)
    assert not (out / "job.submit-attempt.json").exists()


def test_submit_does_not_record_an_attempt_when_final_guard_blocks(
    registry: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    out = tmp_path / "package"
    _write_package(out, {"task": "ordinary synthetic validation"})
    monkeypatch.setattr(rft, "submit_gate", lambda out: {"ready": True, "problems": []})
    monkeypatch.setattr(rft, "_call", lambda *args, **kwargs: pytest.fail("cloud call"))
    original = guard.assert_curation_allowed

    def reject_final_check(*sources: Any) -> None:
        if (
            len(sources) == 3
            and isinstance(sources[2], dict)
            and set(sources[2]) == {"train", "validation"}
            and all(isinstance(value, Path) for value in sources[2].values())
        ):
            raise guard.FinalTestGuardError("Simulated lock contention")
        original(*sources)

    monkeypatch.setattr(guard, "assert_curation_allowed", reject_final_check)
    with pytest.raises(guard.FinalTestGuardError, match="lock contention"):
        rft.submit(True, out)
    assert not (out / "job.submit-attempt.json").exists()
