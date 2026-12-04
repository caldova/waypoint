from __future__ import annotations

from pathlib import Path
from typing import Any

from .cpa_curation import (
    assert_curation_if_relevant,
    assert_curation_source,
    assert_sources_allowed,
    assert_sources_if_available_or_marked,
    guard_curation_path_if_relevant,
    guard_source_path,
    is_derived_curation_source,
    read_curation_jsonl,
)

OPTIMIZER_PACKAGE = "azure-ai-agentserver-optimization"
REQUIRED_CONTRACT_KEYS = (
    "agent",
    "plane",
    "output_type",
    "correlation",
    "evidence",
    "unsupported",
    "summary",
)


def build_optimizer_plan(
    *,
    forge_path: Path,
    agent: str,
    dataset_path: Path | None = None,
    eval_config_path: Path | None = None,
) -> dict[str, Any]:
    """Inspect a Forge checkout and plan pre-RFT agent optimization steps."""

    root = forge_path.expanduser().resolve()
    if not root.exists():
        raise ValueError(f"Forge path does not exist: {root}")
    if not root.is_dir():
        raise ValueError(f"Forge path is not a directory: {root}")
    if not agent.strip():
        raise ValueError("agent is required")
    if agent.strip().casefold() == "contract-policy-analyst":
        _guard_cpa_inputs(dataset_path=dataset_path, eval_config_path=eval_config_path)
    else:
        assert_sources_if_available_or_marked(agent)
        _guard_shared_sources(dataset_path=dataset_path, eval_config_path=eval_config_path)

    azure_yaml = root / "azure.yaml"
    agent_root = root / "agents" / agent
    agent_yaml = agent_root / "agent.yaml"
    main_py = agent_root / "main.py"
    requirements = agent_root / "requirements.txt"
    prompt = agent_root / "prompt.md"
    baseline_dir = agent_root / ".agent_configs" / "baseline"

    if not agent_root.exists():
        raise ValueError(f"agent root does not exist: {agent_root}")

    azure_text = _read_text(azure_yaml)
    agent_yaml_text = _read_text(agent_yaml)
    main_text = _read_text(main_py)
    requirements_text = _read_text(requirements)
    prompt_text = _read_text(prompt)

    hosted_service = (
        azure_yaml.exists()
        and f"{agent}:" in azure_text
        and "host: azure.ai.agent" in azure_text
    )
    hosted_agent = "kind: hosted" in agent_yaml_text
    optimizer_wired = "load_config" in main_text and OPTIMIZER_PACKAGE in requirements_text
    baseline_ready = all(
        path.exists()
        for path in (
            baseline_dir / "metadata.yaml",
            baseline_dir / "instructions.md",
        )
    )
    prompt_contract = _prompt_contract_status(prompt_text)
    eval_config_status = _file_status(eval_config_path) if eval_config_path else None
    dataset_status = _file_status(dataset_path) if dataset_path else None

    optimizer_ready = hosted_service and hosted_agent and optimizer_wired and baseline_ready
    prompt_repair_ready = prompt.exists()

    checks = [
        _check(
            "azd_hosted_service",
            hosted_service,
            "Forge azure.yaml exposes the agent as an azure.ai.agent service.",
        ),
        _check("hosted_agent_yaml", hosted_agent, "agent.yaml declares kind: hosted."),
        _check(
            "optimizer_sdk_wiring",
            optimizer_wired,
            "main.py uses load_config and requirements include azure-ai-agentserver-optimization.",
        ),
        _check(
            "baseline_config",
            baseline_ready,
            ".agent_configs/baseline contains metadata.yaml and instructions.md.",
        ),
        _check(
            "prompt_contract",
            prompt_contract["aligned"],
            "prompt.md explicitly requires the strict Caliber evidence JSON contract.",
        ),
    ]

    optimizer_commands = [
        (
            f"azd ai agent optimize {agent} "
            "--config <reviewed-eval-yaml> "
            "--eval-model <existing-eval-model-deployment> "
            "--optimize-model <existing-optimization-model-deployment> "
            "--target instruction "
            "--no-wait --no-prompt --output json"
        ),
        "azd ai agent optimize status <operation-id> --watch",
        "azd ai agent optimize apply --candidate <candidate-id>",
    ]
    next_steps = _next_steps(
        optimizer_ready=optimizer_ready,
        hosted_applicable=hosted_service and hosted_agent,
        optimizer_wired=optimizer_wired,
        baseline_ready=baseline_ready,
        prompt_contract_aligned=prompt_contract["aligned"],
    )
    if agent.strip().casefold() == "contract-policy-analyst":
        optimizer_commands = [
            "Direct azd and Castia optimizer commands bypass the repo-local CPA source guard."
        ]
        next_steps = [
            step for step in next_steps if not step.startswith("Run azd ai agent optimize")
        ]
        next_steps.append(
            "Use a guarded CPA optimizer intake; direct azd and Castia commands are not guarded."
        )

    return {
        "agent": agent,
        "forge_path": str(root),
        "agent_root": str(agent_root),
        "dataset": dataset_status,
        "eval_config": eval_config_status,
        "routes": {
            "agent_optimizer": {
                "applicable": hosted_service and hosted_agent,
                "ready": optimizer_ready,
                "why": (
                    "Use Agent Optimizer to improve hosted-agent instructions and non-model assets "
                    "before spending model fine-tuning budget."
                ),
                "commands": optimizer_commands,
            },
            "prompt_agent_repair": {
                "applicable": prompt_repair_ready,
                "ready": prompt_contract["aligned"],
                "why": (
                    "Fix the prompt contract first so eval failures measure grounded reasoning "
                    "instead of response-shape drift."
                ),
                "required_contract_keys": list(REQUIRED_CONTRACT_KEYS),
            },
        },
        "checks": checks,
        "prompt_contract": prompt_contract,
        "next_steps": next_steps,
    }


def _guard_cpa_inputs(*, dataset_path: Path | None, eval_config_path: Path | None) -> None:
    assert_sources_allowed("contract-policy-analyst")
    if dataset_path is not None:
        read_curation_jsonl(dataset_path)
    if eval_config_path is None:
        return

    import yaml

    guard_source_path(eval_config_path)
    text = eval_config_path.read_text(encoding="utf-8")
    config = yaml.safe_load(text)
    assert_sources_allowed(text, config)
    if not isinstance(config, dict):
        raise ValueError("optimizer config must be an object")

    for key in ("dataset", "train_dataset", "validation_dataset"):
        if key in config:
            _guard_dataset_spec(config[key], eval_config_path.parent)
    optimization = config.get("optimization_configuration") or {}
    evaluation = optimization.get("evaluation_configuration") or {}
    for key in ("training_set", "validation_set"):
        if key in evaluation:
            _guard_dataset_spec(evaluation[key], eval_config_path.parent)


def _guard_shared_sources(*, dataset_path: Path | None, eval_config_path: Path | None) -> None:
    if dataset_path is not None:
        guard_curation_path_if_relevant(dataset_path)
        if dataset_path.is_file():
            read_curation_jsonl(dataset_path, source_aware=True)
        elif is_derived_curation_source(None, path=dataset_path):
            raise ValueError("optimizer dataset source lacks locally inspectable content")
    if eval_config_path is None:
        return

    guard_curation_path_if_relevant(eval_config_path)
    if not eval_config_path.is_file():
        return
    import yaml

    text = eval_config_path.read_text(encoding="utf-8")
    assert_sources_if_available_or_marked(text)
    try:
        config = yaml.safe_load(text)
    except yaml.YAMLError as exc:
        if is_derived_curation_source({"source": text}):
            raise ValueError("cannot inspect source-derived optimizer config") from exc
        return
    assert_sources_if_available_or_marked(config)
    if not isinstance(config, dict):
        return
    for key in ("dataset", "train_dataset", "validation_dataset"):
        if key in config:
            _guard_dataset_spec(config[key], eval_config_path.parent, source_aware=True)
    optimization = config.get("optimization_configuration") or {}
    if not isinstance(optimization, dict):
        return
    evaluation = optimization.get("evaluation_configuration") or {}
    if not isinstance(evaluation, dict):
        return
    for key in ("training_set", "validation_set"):
        if key in evaluation:
            _guard_dataset_spec(evaluation[key], eval_config_path.parent, source_aware=True)


def _guard_dataset_spec(spec: Any, base: Path, *, source_aware: bool = False) -> bool:
    if source_aware:
        assert_curation_if_relevant(spec)
    else:
        assert_sources_allowed(spec)
    if isinstance(spec, list):
        if not source_aware:
            assert_curation_source(spec)
        return True
    if isinstance(spec, str):
        path = base / spec
        if not source_aware or path.is_file():
            read_curation_jsonl(path, source_aware=source_aware)
            return True
        else:
            guard_curation_path_if_relevant(path)
            if is_derived_curation_source(spec, path=path):
                raise ValueError("optimizer dataset source lacks locally inspectable content")
        return False
    if not isinstance(spec, dict):
        if not source_aware:
            raise ValueError("optimizer dataset source must be locally inspectable")
        return False

    inspected = False
    for key in ("local_uri", "file_path", "path"):
        location = spec.get(key)
        if isinstance(location, str) and location:
            path = base / location
            if not source_aware or path.is_file():
                read_curation_jsonl(path, source_aware=source_aware)
                inspected = True
            else:
                guard_curation_path_if_relevant(path)
                if is_derived_curation_source(location, path=path):
                    raise ValueError("optimizer dataset source lacks locally inspectable content")
    inline_keys = ("items", "dataset_items", "test_cases")
    if spec.get("type") == "file_content":
        inline_keys += ("content",)
    for key in inline_keys:
        if key in spec:
            if not isinstance(spec[key], list):
                raise ValueError("optimizer inline dataset must be a list")
            if source_aware:
                assert_curation_if_relevant(spec[key])
            else:
                assert_curation_source(spec[key])
            inspected = True
    file_content = spec.get("file_content")
    if file_content is not None:
        if not isinstance(file_content, dict) or not isinstance(file_content.get("content"), list):
            raise ValueError("optimizer file_content must contain a list")
        if source_aware:
            assert_curation_if_relevant(file_content["content"])
        else:
            assert_curation_source(file_content["content"])
        inspected = True
    if isinstance(spec.get("source"), (dict, list)) or (
        isinstance(spec.get("source"), str) and not inspected
    ):
        inspected = _guard_dataset_spec(
            spec["source"], base, source_aware=source_aware,
        ) or inspected
    if not inspected and (not source_aware or is_derived_curation_source(spec)):
        raise ValueError("optimizer dataset source lacks locally inspectable content")
    return inspected


def _read_text(path: Path) -> str:
    if not path.exists():
        return ""
    return path.read_text(encoding="utf-8")


def _file_status(path: Path) -> dict[str, Any]:
    return {
        "path": str(path),
        "exists": path.exists(),
        "bytes": path.stat().st_size if path.exists() else 0,
    }


def _check(name: str, ok: bool, message: str) -> dict[str, Any]:
    return {"name": name, "ok": ok, "message": message}


def _prompt_contract_status(prompt_text: str) -> dict[str, Any]:
    present = [key for key in REQUIRED_CONTRACT_KEYS if key in prompt_text]
    missing = [key for key in REQUIRED_CONTRACT_KEYS if key not in prompt_text]
    has_json_instruction = "json" in prompt_text.lower()
    aligned = not missing and has_json_instruction
    return {
        "aligned": aligned,
        "present_keys": present,
        "missing_keys": missing,
        "has_json_instruction": has_json_instruction,
        "recommended_change": (
            "Replace or gate the demo text response shape with a strict JSON evidence contract "
            "for assurance-evidence tasks, while preserving concise status answers for pure "
            "Waypoint status questions."
        ),
    }


def _next_steps(
    *,
    optimizer_ready: bool,
    hosted_applicable: bool,
    optimizer_wired: bool,
    baseline_ready: bool,
    prompt_contract_aligned: bool,
) -> list[str]:
    steps: list[str] = []
    if not prompt_contract_aligned:
        steps.append(
            "Patch the Forge hosted agent prompt.md to emit the strict Caliber evidence JSON "
            "contract for invoice-assurance evidence questions."
        )
    if not hosted_applicable:
        steps.append(
            "Use a Forge checkout that includes the hosted azure.ai.agent service for this "
            "candidate before submitting an Agent Optimizer job."
        )
    if hosted_applicable and not optimizer_wired:
        steps.append(
            "Scaffold Agent Optimizer wiring in Forge: add azure-ai-agentserver-optimization "
            "and call load_config() in main.py."
        )
    if hosted_applicable and not baseline_ready:
        steps.append(
            "Create the Forge hosted agent .agent_configs\\baseline\\metadata.yaml and "
            "instructions.md from the reviewed prompt baseline."
        )
    if optimizer_ready:
        steps.append(
            "Run azd ai agent optimize with a reviewed eval.yaml and apply the selected "
            "candidate locally for source review before deploy."
        )
    steps.append(
        "Rerun the contract-grounding rubric and Caliber grader calibration after optimizer. "
        "Use RFT afterward to preserve optimized behavior on a cheaper model."
    )
    return steps
