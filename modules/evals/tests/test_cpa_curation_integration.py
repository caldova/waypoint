from __future__ import annotations

import hashlib
import importlib.util
import json
import sys
from pathlib import Path
from types import ModuleType, SimpleNamespace

import azure.ai.projects
import azure.ai.projects.models
import azure.identity
import pytest

from caliber import cpa_final_test_guard as guard
from caliber.contract_policy import write_contract_policy_foundry_eval_input
from caliber.contract_policy_analyst_benchmark import study_optimizer_rows
from caliber.foundry_eval import export_eval_output_items
from caliber.optimizer import build_optimizer_plan
from caliber.rft import package_rft_assets


@pytest.fixture
def isolated_registry_path(tmp_path, monkeypatch):
    path = tmp_path / "registry.jsonl"
    monkeypatch.setattr(guard, "REGISTRY_PATH", path)
    return path


@pytest.fixture
def synthetic_holdout(isolated_registry_path):
    guard.initialize_registry()
    name = guard.PREFIX + "synthetic-dataset"
    dataset_id = "dataset_synthetic_heldout_123"
    intent = guard.begin_holdout_resource("dataset", name)
    guard.record_holdout_resource(intent, dataset_id)
    guard.complete_holdout_resource(intent)
    identifiers = {
        "name": name,
        "dataset_id": dataset_id,
        "eval_id": "eval_synthetic_heldout_123",
        "run_id": "run_synthetic_heldout_123",
        "response_id": "resp_synthetic_heldout_456",
        "trace_id": "trace_synthetic_heldout_456",
    }
    guard.register_holdout_artifacts(
        identifiers=[identifiers[key] for key in ("eval_id", "run_id", "response_id", "trace_id")]
    )
    return identifiers


def _synthetic_row(metadata):
    return {
        "id": "case_synthetic_1",
        "messages": [{"role": "user", "content": "Synthetic question"}],
        "expected": {"text": "Synthetic expectation"},
        "ground_truth": "Synthetic answer",
        "metadata": metadata,
    }


def _write_source(path, row):
    path.write_text(json.dumps(row) + "\n", encoding="utf-8")


def _optimizer_plan(tmp_path, *, dataset=None, config=None, agent="contract-policy-analyst"):
    forge = tmp_path / "forge"
    (forge / "agents" / agent).mkdir(parents=True, exist_ok=True)
    return build_optimizer_plan(
        forge_path=forge,
        agent=agent,
        dataset_path=dataset,
        eval_config_path=config,
    )


@pytest.mark.parametrize("identifier_kind", ["name", "dataset_id", "eval_id", "run_id"])
def test_optimizer_dataset_rejects_registered_provenance(
    tmp_path, synthetic_holdout, identifier_kind,
):
    metadata = {
        "source": "foundry_eval",
        "eval_id": "eval_synthetic_allowed",
        "run_id": "run_synthetic_allowed",
    }
    key = "dataset_name" if identifier_kind == "name" else identifier_kind
    metadata[key] = synthetic_holdout[identifier_kind]
    source = tmp_path / "dataset.jsonl"
    _write_source(source, _synthetic_row(metadata))

    with pytest.raises(guard.FinalTestGuardError):
        _optimizer_plan(tmp_path, dataset=source)


@pytest.mark.parametrize("agent", ["contract-policy-analyst", "contract-policy-expert"])
def test_optimizer_rejects_composed_synthetic_holdout_task(tmp_path, synthetic_holdout, agent):
    task = "Synthetic part one\n\nSynthetic part two"
    guard.register_holdout_artifacts(task_sha256s=[hashlib.sha256(task.encode()).hexdigest()])
    row = _synthetic_row({"source": "synthetic"})
    row["messages"] = [
        {"role": "developer", "content": "Synthetic part one"},
        {"role": "user", "content": "Synthetic part two"},
    ]
    source = tmp_path / "dataset.jsonl"
    _write_source(source, row)

    with pytest.raises(guard.FinalTestGuardError, match="held-out task"):
        _optimizer_plan(tmp_path, dataset=source, agent=agent)


@pytest.mark.parametrize("heldout", [False, True])
def test_study_optimizer_checks_source_before_projection(tmp_path, synthetic_holdout, heldout):
    root = (
        tmp_path / "modules" / "evals" / "datasets" / "contract-policy-analyst" / "expanded-v1"
    )
    (root / "references").mkdir(parents=True)
    prompt = {
        "id": "case_synthetic_1",
        "reference_id": "ref_synthetic_1",
        "messages": [{"role": "user", "content": "Synthetic question"}],
        "metadata": {
            "source_family": "synthetic",
            "scenario_family": "synthetic",
            "source_batch": synthetic_holdout["eval_id"] if heldout else "ordinary",
        },
    }
    reference = {"id": "ref_synthetic_1", "answer": "Synthetic answer"}
    artifacts = {
        "optimizer-train.jsonl": prompt,
        "references/optimizer-train.jsonl": reference,
    }
    digests = {}
    for relative, row in artifacts.items():
        content = (json.dumps(row) + "\n").encode()
        root.joinpath(*relative.split("/")).write_bytes(content)
        digests[relative] = hashlib.sha256(content).hexdigest()
    (root / "validation-report.json").write_text(
        json.dumps({"artifact_sha256": digests}), encoding="utf-8",
    )

    if heldout:
        with pytest.raises(guard.FinalTestGuardError, match="identifier"):
            study_optimizer_rows(repo=tmp_path, split="optimizer-train")
    else:
        rows = study_optimizer_rows(repo=tmp_path, split="optimizer-train")
        assert rows[0]["query"] == "Synthetic question"
        assert "metadata" not in rows[0]


def test_optimizer_inline_dataset_checks_original_encoded_provenance(tmp_path, synthetic_holdout):
    row = _synthetic_row({
        "source": "foundry_eval",
        "eval_id": "eval_synthetic_allowed",
        "run_id": "run_synthetic_allowed",
    })
    row["original_source"] = json.dumps({"dataset_id": synthetic_holdout["dataset_id"]})
    config = tmp_path / "eval.yaml"
    config.write_text(json.dumps({
        "optimization_configuration": {
            "evaluation_configuration": {
                "training_set": {"source": {"test_cases": [row]}},
            },
        },
    }), encoding="utf-8")

    with pytest.raises(guard.FinalTestGuardError, match="identifier"):
        _optimizer_plan(tmp_path, config=config)


def test_optimizer_accepts_identified_ordinary_eval_dataset(tmp_path, synthetic_holdout):
    source = tmp_path / "dataset.jsonl"
    _write_source(source, _synthetic_row({
        "source": "foundry_eval",
        "eval_id": "eval_synthetic_allowed",
        "run_id": "run_synthetic_allowed",
    }))

    plan = _optimizer_plan(tmp_path, dataset=source)

    assert plan["dataset"]["exists"]
    assert plan["dataset"]["path"] == str(source)


@pytest.mark.parametrize("source_type", ["eval", "trace"])
def test_optimizer_non_cpa_rejects_registered_source(tmp_path, synthetic_holdout, source_type):
    metadata = (
        {"source": "foundry_eval", "eval_id": synthetic_holdout["eval_id"],
         "run_id": "run_synthetic_allowed"}
        if source_type == "eval"
        else {"source": "foundry_trace", "trace_id": synthetic_holdout["trace_id"]}
    )
    source = tmp_path / "dataset.jsonl"
    _write_source(source, _synthetic_row(metadata))

    with pytest.raises(guard.FinalTestGuardError, match="identifier"):
        _optimizer_plan(tmp_path, dataset=source, agent="contract-policy-expert")


def test_optimizer_non_cpa_checks_inline_eval_provenance(tmp_path, synthetic_holdout):
    row = _synthetic_row({
        "source": "foundry_eval",
        "eval_id": synthetic_holdout["eval_id"],
        "run_id": "run_synthetic_allowed",
    })
    config = tmp_path / "eval.yaml"
    config.write_text(json.dumps({
        "optimization_configuration": {
            "evaluation_configuration": {
                "training_set": {"source": {"test_cases": [row]}},
            },
        },
    }), encoding="utf-8")

    with pytest.raises(guard.FinalTestGuardError, match="identifier"):
        _optimizer_plan(tmp_path, config=config, agent="contract-policy-expert")


@pytest.mark.parametrize("agent", ["contract-policy-analyst", "contract-policy-expert"])
@pytest.mark.parametrize("shape", ["typed", "nested"])
@pytest.mark.parametrize("heldout", [False, True])
def test_optimizer_checks_file_content(
    tmp_path, synthetic_holdout, agent, shape, heldout,
):
    trace_id = synthetic_holdout["trace_id"] if heldout else "trace_synthetic_allowed"
    content = [{"item": _synthetic_row({"source": "foundry_trace", "trace_id": trace_id})}]
    source = (
        {"type": "file_content", "content": content}
        if shape == "typed"
        else {"file_content": {"content": content}}
    )
    config = tmp_path / "eval.yaml"
    config.write_text(json.dumps({
        "optimization_configuration": {
            "evaluation_configuration": {"training_set": {"source": source}},
        },
    }), encoding="utf-8")

    if heldout:
        with pytest.raises(guard.FinalTestGuardError, match="identifier"):
            _optimizer_plan(tmp_path, config=config, agent=agent)
    else:
        assert _optimizer_plan(tmp_path, config=config, agent=agent)["eval_config"]["exists"]


@pytest.mark.parametrize("origin", ["synthetic", "retrieval"])
def test_optimizer_non_cpa_unrelated_source_needs_no_registry(
    tmp_path, isolated_registry_path, origin,
):
    source = tmp_path / "dataset.jsonl"
    _write_source(source, _synthetic_row({"source": origin}))

    plan = _optimizer_plan(tmp_path, dataset=source, agent="contract-policy-expert")

    assert plan["dataset"]["exists"]
    assert not isolated_registry_path.exists()


def test_optimizer_non_cpa_rejects_uninspectable_trace_config(tmp_path, isolated_registry_path):
    config = tmp_path / "eval.yaml"
    config.write_text("trace_id: trace_synthetic_allowed\ninvalid: [\n", encoding="utf-8")

    with pytest.raises(ValueError, match="cannot inspect source-derived optimizer config"):
        _optimizer_plan(tmp_path, config=config, agent="contract-policy-expert")


def test_optimizer_non_cpa_rejects_reserved_agent_name(tmp_path, isolated_registry_path):
    with pytest.raises(guard.FinalTestGuardError, match="missing"):
        _optimizer_plan(tmp_path, agent=guard.PREFIX + "synthetic")


@pytest.mark.parametrize("shape", ["argument", "string", "location"])
def test_optimizer_non_cpa_rejects_missing_identified_source(tmp_path, synthetic_holdout, shape):
    source = tmp_path / "source-trace.jsonl"
    config = tmp_path / "eval.yaml"
    if shape != "argument":
        spec = source.name if shape == "string" else {"local_uri": source.name}
        config.write_text(json.dumps({"dataset": spec}), encoding="utf-8")

    with pytest.raises(ValueError, match="lacks locally inspectable content"):
        _optimizer_plan(
            tmp_path,
            dataset=source if shape == "argument" else None,
            config=None if shape == "argument" else config,
            agent="contract-policy-expert",
        )


@pytest.mark.parametrize("split", ["train", "validation"])
@pytest.mark.parametrize("source_type", ["eval", "trace"])
def test_rft_non_cpa_rejects_source_before_packaging(
    tmp_path, synthetic_holdout, split, source_type,
):
    source = tmp_path / "train.jsonl"
    validation = tmp_path / "validation.jsonl"
    ordinary = _synthetic_row({"source": "synthetic"})
    if source_type == "eval":
        heldout = _synthetic_row({
            "source": "foundry_eval",
            "eval_id": "eval_synthetic_allowed",
            "run_id": "run_synthetic_allowed",
        })
        heldout["original_item"] = {"eval_id": synthetic_holdout["eval_id"]}
    else:
        heldout = _synthetic_row({
            "source": "foundry_trace",
            "trace_id": "trace_synthetic_allowed",
        })
        heldout["original_span"] = {"response_id": synthetic_holdout["response_id"]}
    _write_source(source, heldout if split == "train" else ordinary)
    _write_source(validation, heldout if split == "validation" else ordinary)
    out = tmp_path / "package"

    with pytest.raises(guard.FinalTestGuardError, match="identifier"):
        package_rft_assets(
            train_path=source,
            validation_path=validation,
            grader_path=tmp_path / "unused.py",
            out_dir=out,
            agent="contract-policy-expert",
            base_model="synthetic",
        )

    assert not out.exists()


def test_rft_non_cpa_checks_optimizer_provenance(tmp_path, synthetic_holdout):
    source = tmp_path / "train.jsonl"
    _write_source(source, _synthetic_row({"source": "synthetic"}))

    with pytest.raises(guard.FinalTestGuardError, match="identifier"):
        package_rft_assets(
            train_path=source,
            validation_path=source,
            grader_path=tmp_path / "unused.py",
            out_dir=tmp_path / "package",
            agent="contract-policy-expert",
            base_model="synthetic",
            optimizer_job_id=synthetic_holdout["eval_id"],
        )

    assert not (tmp_path / "package").exists()


def _package_synthetic(tmp_path, row):
    source, validation = tmp_path / "train.jsonl", tmp_path / "validation.jsonl"
    _write_source(source, row)
    _write_source(validation, row)
    grader = tmp_path / "grader.py"
    grader.write_text(
        "from typing import Any\n\ndef grade(sample, item):\n    return 1.0\n",
        encoding="utf-8",
    )
    return package_rft_assets(
        train_path=source,
        validation_path=validation,
        grader_path=grader,
        out_dir=tmp_path / "package",
        agent="contract-policy-expert",
        base_model="synthetic",
    )


@pytest.mark.parametrize("origin", ["synthetic", "retrieval"])
def test_rft_non_cpa_unrelated_source_needs_no_registry(
    tmp_path, isolated_registry_path, origin,
):
    _package_synthetic(tmp_path, _synthetic_row({"source": origin}))

    assert (tmp_path / "package" / "contract-policy-expert-rft-train.jsonl").exists()
    assert not isolated_registry_path.exists()


@pytest.mark.parametrize("source_type", ["eval", "trace"])
def test_rft_non_cpa_accepts_identified_ordinary_source(tmp_path, synthetic_holdout, source_type):
    metadata = (
        {"source": "foundry_eval", "eval_id": "eval_synthetic_allowed",
         "run_id": "run_synthetic_allowed"}
        if source_type == "eval"
        else {"source": "foundry_trace", "response_id": "resp_synthetic_allowed"}
    )
    _package_synthetic(tmp_path, _synthetic_row(metadata))

    assert (tmp_path / "package" / "contract-policy-expert-rft-train.jsonl").exists()


@pytest.mark.parametrize("entry_point", ["optimizer", "rft"])
@pytest.mark.parametrize("registry_state", ["missing", "unresolved", "corrupt"])
@pytest.mark.parametrize("source_type", ["eval", "trace"])
def test_non_cpa_derived_source_requires_registry(
    tmp_path, isolated_registry_path, entry_point, registry_state, source_type,
):
    if registry_state == "unresolved":
        guard.initialize_registry()
        guard.begin_holdout_resource("run", guard.PREFIX + "synthetic-pending")
    elif registry_state == "corrupt":
        isolated_registry_path.write_text("invalid\n", encoding="utf-8")
    source = tmp_path / "dataset.jsonl"
    metadata = (
        {"source": "foundry_eval", "eval_id": "eval_synthetic_allowed",
         "run_id": "run_synthetic_allowed"}
        if source_type == "eval"
        else {"source": "foundry_trace", "trace_id": "trace_synthetic_allowed"}
    )
    _write_source(source, _synthetic_row(metadata))

    with pytest.raises(guard.FinalTestGuardError, match=registry_state):
        if entry_point == "optimizer":
            _optimizer_plan(tmp_path, dataset=source, agent="contract-policy-expert")
        else:
            package_rft_assets(
                train_path=source,
                validation_path=source,
                grader_path=tmp_path / "unused.py",
                out_dir=tmp_path / "package",
                agent="contract-policy-expert",
                base_model="synthetic",
            )

    assert isolated_registry_path.exists() == (registry_state != "missing")
    assert not (tmp_path / "package").exists()


@pytest.mark.parametrize("entry_point", ["optimizer", "rft"])
@pytest.mark.parametrize("source_type", ["eval", "trace"])
def test_non_cpa_derived_source_requires_provenance(
    tmp_path, synthetic_holdout, entry_point, source_type,
):
    source = tmp_path / "dataset.jsonl"
    _write_source(source, _synthetic_row({"source": f"foundry_{source_type}"}))

    source_label = "evaluation" if source_type == "eval" else "trace"
    with pytest.raises(ValueError, match=f"{source_label}-derived"):
        if entry_point == "optimizer":
            _optimizer_plan(tmp_path, dataset=source, agent="contract-policy-expert")
        else:
            package_rft_assets(
                train_path=source,
                validation_path=source,
                grader_path=tmp_path / "unused.py",
                out_dir=tmp_path / "package",
                agent="contract-policy-expert",
                base_model="synthetic",
            )

    assert not (tmp_path / "package").exists()


@pytest.mark.parametrize(
    ("metadata", "kind"),
    [
        ({"eval_id": None}, "evaluation"),
        ({"response_id": None}, "trace"),
        ({"trace_id": ""}, "trace"),
    ],
)
def test_non_cpa_empty_provenance_identifies_derived_source(
    tmp_path, synthetic_holdout, metadata, kind,
):
    source = tmp_path / "dataset.jsonl"
    _write_source(source, _synthetic_row(metadata))

    with pytest.raises(ValueError, match=f"{kind}-derived source lacks"):
        _optimizer_plan(tmp_path, dataset=source, agent="contract-policy-expert")


@pytest.fixture
def sdk_optimizer(monkeypatch):
    agentserver = ModuleType("azure.ai.agentserver")
    agentserver.__path__ = []
    optimization = ModuleType("azure.ai.agentserver.optimization")
    optimization.load_config = lambda **_: None
    monkeypatch.setitem(sys.modules, agentserver.__name__, agentserver)
    monkeypatch.setitem(sys.modules, optimization.__name__, optimization)

    class Model:
        def __init__(self, **kwargs):
            self.values = kwargs

        def as_dict(self):
            return self.values

    for name in (
        "AgentOptimizationDatasetItem", "AgentOptimizationEvaluatorRef",
        "AgentOptimizationInlineDatasetInput", "AgentOptimizationJob",
        "AgentOptimizationJobInputs", "AgentOptimizationOptions", "OptimizedAgentIdentifier",
    ):
        monkeypatch.setattr(azure.ai.projects.models, name, Model, raising=False)
    script = (
        Path(__file__).resolve().parents[2] / "agents" / "contract-policy-expert"
        / "scripts" / "submit-foundry-optimizer-sdk.py"
    )
    spec = importlib.util.spec_from_file_location("synthetic_optimizer_sdk", script)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize("source_type", ["eval", "trace"])
def test_sdk_optimizer_non_cpa_rejects_source_before_credentials(
    tmp_path, synthetic_holdout, sdk_optimizer, monkeypatch, source_type,
):
    source = tmp_path / "dataset.jsonl"
    metadata = (
        {"source": "foundry_eval", "eval_id": synthetic_holdout["eval_id"],
         "run_id": "run_synthetic_allowed"}
        if source_type == "eval"
        else {"source": "foundry_trace", "response_id": synthetic_holdout["response_id"]}
    )
    _write_source(source, _synthetic_row(metadata))
    monkeypatch.setattr(sdk_optimizer, "_credential", lambda: pytest.fail("credential requested"))
    monkeypatch.setattr(sys, "argv", [
        "submit", "--project-endpoint", "https://example.invalid",
        "--agent-name", "contract-policy-expert", "--dataset", str(source),
        "--eval-config", str(tmp_path / "unused.yaml"),
    ])

    with pytest.raises(guard.FinalTestGuardError, match="identifier"):
        sdk_optimizer.main()


def test_sdk_optimizer_non_cpa_unrelated_source_needs_no_registry(
    tmp_path, isolated_registry_path, sdk_optimizer,
):
    source = tmp_path / "dataset.jsonl"
    row = _synthetic_row({"source": "synthetic"})
    _write_source(source, row)

    assert sdk_optimizer._read_jsonl(
        source, max_items=1, agent_name="contract-policy-expert",
    ) == [row]
    assert not isolated_registry_path.exists()


def test_sdk_optimizer_checks_full_source_before_item_limit(
    tmp_path, synthetic_holdout, sdk_optimizer,
):
    source = tmp_path / "dataset.jsonl"
    rows = [
        _synthetic_row({"source": "synthetic"}),
        _synthetic_row({"source": "foundry_trace", "trace_id": synthetic_holdout["trace_id"]}),
    ]
    source.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")

    with pytest.raises(guard.FinalTestGuardError, match="identifier"):
        sdk_optimizer._load_inline_dataset(source, max_items=1, agent_name="contract-policy-expert")


def test_sdk_optimizer_checks_cli_identifiers_before_credentials(
    tmp_path, isolated_registry_path, sdk_optimizer, monkeypatch,
):
    source = tmp_path / "dataset.jsonl"
    _write_source(source, _synthetic_row({"source": "synthetic"}))
    monkeypatch.setattr(sdk_optimizer, "_credential", lambda: pytest.fail("credential requested"))
    monkeypatch.setattr(sys, "argv", [
        "submit", "--project-endpoint", "https://example.invalid",
        "--agent-name", "contract-policy-expert", "--dataset", str(source),
        "--eval-config", str(tmp_path / "unused.yaml"),
        "--evaluator-name", guard.PREFIX + "synthetic",
    ])

    with pytest.raises(guard.FinalTestGuardError, match="missing"):
        sdk_optimizer.main()


@pytest.mark.parametrize("registry_state", ["missing", "unresolved"])
def test_sdk_optimizer_non_cpa_trace_requires_registry_before_credentials(
    tmp_path, isolated_registry_path, sdk_optimizer, monkeypatch, registry_state,
):
    if registry_state == "unresolved":
        guard.initialize_registry()
        guard.begin_holdout_resource("run", guard.PREFIX + "synthetic-pending")
    source = tmp_path / "dataset.jsonl"
    _write_source(source, _synthetic_row({
        "source": "foundry_trace",
        "trace_id": "trace_synthetic_allowed",
    }))
    monkeypatch.setattr(sdk_optimizer, "_credential", lambda: pytest.fail("credential requested"))
    monkeypatch.setattr(sys, "argv", [
        "submit", "--project-endpoint", "https://example.invalid",
        "--agent-name", "contract-policy-expert", "--dataset", str(source),
        "--eval-config", str(tmp_path / "unused.yaml"),
    ])

    with pytest.raises(guard.FinalTestGuardError, match=registry_state):
        sdk_optimizer.main()


def test_sdk_optimizer_non_cpa_accepts_identified_trace_offline(
    tmp_path, synthetic_holdout, sdk_optimizer, monkeypatch, capsys,
):
    source = tmp_path / "dataset.jsonl"
    _write_source(source, _synthetic_row({
        "source": "foundry_trace",
        "response_id": "resp_synthetic_allowed",
    }))
    submitted = []

    class FakeProjectClient:
        def __init__(self, **_kwargs):
            self.beta = SimpleNamespace(agents=SimpleNamespace(
                begin_create_optimization_job=self.submit,
            ))

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def submit(self, *, job):
            submitted.append(job)
            return SimpleNamespace(
                details=SimpleNamespace(job_id="synthetic-job"),
                status=lambda: "accepted",
            )

    monkeypatch.setattr(sdk_optimizer, "AIProjectClient", FakeProjectClient)
    monkeypatch.setattr(sdk_optimizer, "_credential", lambda: object())
    monkeypatch.setattr(sdk_optimizer, "load_config", lambda **_: SimpleNamespace(
        instructions="Synthetic baseline", tool_definitions=[], skills=[],
    ))
    monkeypatch.setattr(sys, "argv", [
        "submit", "--project-endpoint", "https://example.invalid",
        "--agent-name", "contract-policy-expert", "--dataset", str(source),
        "--eval-config", str(tmp_path / "unused.yaml"), "--evaluator-version", "1",
    ])

    sdk_optimizer.main()

    assert len(submitted) == 1
    assert json.loads(capsys.readouterr().out)["job_id"] == "synthetic-job"


@pytest.mark.parametrize("mode", ["input", "precomputed"])
def test_precomputed_non_cpa_rejects_source_before_credentials(
    tmp_path, synthetic_holdout, monkeypatch, mode,
):
    script = (
        Path(__file__).resolve().parents[2] / "agents" / "contract-policy-expert"
        / "scripts" / "run-foundry-precomputed-eval.py"
    )
    spec = importlib.util.spec_from_file_location("synthetic_precomputed_eval", script)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    source, out = tmp_path / "input.jsonl", tmp_path / "output.jsonl"
    arguments = [
        "precomputed", "--project-endpoint", "https://example.invalid",
        "--agent-name", "contract-policy-expert", "--input", str(source), "--output", str(out),
    ]
    if mode == "input":
        _write_source(source, _synthetic_row({
            "source": "foundry_eval",
            "eval_id": synthetic_holdout["eval_id"],
            "run_id": "run_synthetic_allowed",
        }))
    else:
        _write_source(out, {"query": "synthetic", "response_id": synthetic_holdout["response_id"]})
        arguments.append("--skip-invoke")
    monkeypatch.setattr(module, "_credential", lambda: pytest.fail("credential requested"))
    monkeypatch.setattr(sys, "argv", arguments)

    with pytest.raises(guard.FinalTestGuardError, match="identifier"):
        module.main()


@pytest.mark.parametrize("identifier_kind", ["trace_id", "response_id"])
def test_trace_curation_rejects_registered_id_before_dropping_provenance(
    tmp_path, synthetic_holdout, identifier_kind,
):
    row = _synthetic_row({
        "source": "foundry_trace",
        "trace_id": "trace_synthetic_allowed",
    })
    row["original_span"] = {identifier_kind: synthetic_holdout[identifier_kind]}
    source, out = tmp_path / "source.jsonl", tmp_path / "curated.jsonl"
    _write_source(source, row)

    with pytest.raises(guard.FinalTestGuardError, match="identifier"):
        write_contract_policy_foundry_eval_input(source=source, out=out)

    assert not out.exists()


def test_trace_curation_accepts_identified_ordinary_source(tmp_path, synthetic_holdout):
    row = _synthetic_row({
        "source": "foundry_trace",
        "response_id": "resp_synthetic_allowed",
        "review_status": "approved",
    })
    source, out = tmp_path / "source.jsonl", tmp_path / "curated.jsonl"
    _write_source(source, row)

    result = write_contract_policy_foundry_eval_input(source=source, out=out)

    curated = json.loads(out.read_text(encoding="utf-8"))
    assert result["rows"] == 1
    assert curated["query"] == "Synthetic question"
    assert curated["metadata"] == row["metadata"]


def test_trace_curation_rejects_missing_provenance(tmp_path, synthetic_holdout):
    source, out = tmp_path / "source.jsonl", tmp_path / "curated.jsonl"
    _write_source(source, _synthetic_row({"source": "foundry_trace"}))

    with pytest.raises(ValueError, match="trace-derived source lacks"):
        write_contract_policy_foundry_eval_input(source=source, out=out)

    assert not out.exists()


def test_trace_curation_checks_original_source_path(tmp_path, synthetic_holdout):
    marked_directory = tmp_path / (guard.PREFIX + "synthetic")
    marked_directory.mkdir()
    original = tmp_path / "source.jsonl"
    _write_source(original, _synthetic_row({"source": "synthetic"}))
    alias = marked_directory / ".." / original.name
    out = tmp_path / "curated.jsonl"

    with pytest.raises(guard.FinalTestGuardError):
        write_contract_policy_foundry_eval_input(source=alias, out=out)

    assert not out.exists()


@pytest.mark.parametrize("entry_point", ["optimizer", "trace"])
@pytest.mark.parametrize("registry_state", ["missing", "unresolved"])
def test_intake_blocks_missing_or_unresolved_registry(
    tmp_path, isolated_registry_path, entry_point, registry_state,
):
    if registry_state == "unresolved":
        guard.initialize_registry()
        intent = guard.begin_holdout_resource("eval", guard.PREFIX + "synthetic-unresolved")
        guard.record_holdout_resource(intent, "eval_synthetic_unresolved_789")
    source, out = tmp_path / "source.jsonl", tmp_path / "curated.jsonl"
    _write_source(source, _synthetic_row({
        "source": "foundry_trace",
        "trace_id": "trace_synthetic_allowed",
    }))

    with pytest.raises(guard.FinalTestGuardError, match=registry_state):
        if entry_point == "optimizer":
            _optimizer_plan(tmp_path, dataset=source)
        else:
            write_contract_policy_foundry_eval_input(source=source, out=out)

    assert not out.exists()


@pytest.mark.parametrize("heldout", [False, True])
def test_eval_export_checks_original_response_and_preserves_provenance(
    tmp_path, synthetic_holdout, monkeypatch, heldout,
):
    response_id = synthetic_holdout["response_id"] if heldout else "resp_synthetic_allowed"
    items = [
        {
            "id": "item_1",
            "datasource_item": {"id": "case_1", "response_id": response_id},
            "sample": {"input": "synthetic input", "output": []},
            "results": [],
        }
    ]
    calls = []

    class FakeProjectClient:
        def __init__(self, **_kwargs):
            pass

        def get_openai_client(self):
            def list_items(run_id, *, eval_id, limit):
                calls.append((eval_id, run_id, limit))
                return iter(items)

            return SimpleNamespace(
                evals=SimpleNamespace(
                    runs=SimpleNamespace(output_items=SimpleNamespace(list=list_items))
                )
            )

    monkeypatch.setattr(azure.ai.projects, "AIProjectClient", FakeProjectClient)
    monkeypatch.setattr(azure.identity, "DefaultAzureCredential", lambda: object())
    output = tmp_path / "export.jsonl"
    arguments = {
        "project_endpoint": "https://example.invalid",
        "eval_id": "eval_synthetic_allowed",
        "run_id": "evalrun_synthetic_allowed",
        "out_path": output,
    }

    if heldout:
        with pytest.raises(guard.FinalTestGuardError, match="held-out identifier"):
            export_eval_output_items(**arguments)
        assert not output.exists()
    else:
        result = export_eval_output_items(**arguments)
        row = json.loads(output.read_text(encoding="utf-8"))
        assert result["rows"] == 1
        assert row["provenance"]["eval_id"] == arguments["eval_id"]
        assert row["provenance"]["run_id"] == arguments["run_id"]
        assert row["provenance"]["source_identifiers"]["datasource_item.response_id"] == response_id

    assert calls == [(arguments["eval_id"], arguments["run_id"], 100)]
