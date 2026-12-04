"""Check CPA curation inputs before their provenance or content is discarded."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any


def assert_sources_allowed(*sources: Any) -> None:
    # Import lazily so unrelated Caliber commands do not depend on the CPA guard.
    from .cpa_final_test_guard import assert_curation_allowed

    assert_curation_allowed(*sources)


def guard_source_path(path: Path) -> None:
    paths = (str(path), str(path.resolve()))
    assert_sources_allowed(*paths)
    if any("final-test-v2" in value.lower() for value in paths):
        raise ValueError("final-test-v2 source paths are not permitted for curation")


def _registry_present() -> bool:
    from .cpa_final_test_guard import REGISTRY_PATH

    return REGISTRY_PATH.exists() or REGISTRY_PATH.is_symlink()


def _has_holdout_marker(source: Any) -> bool:
    pending = [source]
    seen = set()
    while pending:
        value = pending.pop()
        if isinstance(value, str):
            if "final-test-v2" in value.casefold():
                return True
        elif isinstance(value, (dict, list, tuple)):
            if id(value) in seen:
                continue
            seen.add(id(value))
            if isinstance(value, dict):
                pending.extend(value.keys())
                pending.extend(value.values())
            else:
                pending.extend(value)
    return False


def is_derived_curation_source(source: Any, *, path: Path | None = None) -> bool:
    info: dict[str, Any] = {"eval": False, "trace": False, "ids": set()}
    _collect_provenance(source, info)
    return bool(
        _path_kind(path) or info["eval"] or info["trace"]
        or {"eval", "response", "trace"} & info["ids"] or _has_holdout_marker(source)
    )


def guard_curation_path_if_relevant(path: Path, *, source: bool = True) -> None:
    paths = (str(path), str(path.resolve()))
    if (
        (source and _path_kind(path))
        or _has_holdout_marker(paths)
        or _registry_present()
    ):
        guard_source_path(path)


def assert_sources_if_available_or_marked(*sources: Any) -> None:
    if _registry_present() or _has_holdout_marker(sources):
        assert_sources_allowed(*sources)


def assert_curation_if_relevant(
    source: Any,
    *,
    provenance: dict[str, Any] | None = None,
    kind: str | None = None,
    path: Path | None = None,
) -> bool:
    identified = bool(
        kind or is_derived_curation_source(source, path=path)
        or is_derived_curation_source(provenance or {})
    )
    if identified or _registry_present():
        assert_curation_source(source, provenance=provenance, kind=kind, path=path)
        return True
    return False


def assert_curation_source(
    source: Any,
    *,
    provenance: dict[str, Any] | None = None,
    kind: str | None = None,
    path: Path | None = None,
) -> None:
    """Check untouched source data and require identifiable eval/trace provenance."""
    assert_sources_allowed(
        source, provenance, str(path) if path is not None else "", _composed_tasks(source),
    )
    _check_provenance(source, provenance or {}, kind or _path_kind(path))


def _composed_tasks(source: Any) -> list[str]:
    """Include the benchmark's blank-line-joined message task in hash checks."""
    tasks = []
    pending = [source]
    seen = set()
    while pending:
        value = pending.pop()
        if isinstance(value, str):
            stripped = value.strip()
            if stripped.startswith(("{", "[", '"')):
                try:
                    decoded = json.loads(stripped)
                except json.JSONDecodeError:
                    continue
                if decoded != value:
                    pending.append(decoded)
            continue
        if not isinstance(value, (dict, list, tuple)) or id(value) in seen:
            continue
        seen.add(id(value))
        if isinstance(value, dict):
            messages = value.get("messages")
            if isinstance(messages, list) and messages and all(
                isinstance(message, dict) and isinstance(message.get("content"), str)
                for message in messages
            ):
                tasks.append("\n\n".join(message["content"] for message in messages))
            pending.extend(value.values())
        else:
            pending.extend(value)
    return tasks


def read_curation_jsonl(path: Path, *, source_aware: bool = False) -> list[dict[str, Any]]:
    rows, _ = read_curation_jsonl_with_content(path, source_aware=source_aware)
    return rows


def read_curation_jsonl_with_content(
    path: Path, *, source_aware: bool = False,
) -> tuple[list[dict[str, Any]], bytes]:
    if source_aware:
        guard_curation_path_if_relevant(path)
    else:
        guard_source_path(path)
    content = path.read_bytes()
    text = content.decode("utf-8")
    rows = []
    for line_number, line in enumerate(text.splitlines(), 1):
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError as exc:
            raise ValueError(f"{path}:{line_number}: invalid JSONL row") from exc
        if not isinstance(row, dict):
            raise ValueError(f"{path}:{line_number}: dataset row must be an object")
        rows.append(row)
    if source_aware:
        if assert_curation_if_relevant(rows, path=path):
            assert_sources_allowed(text)
    else:
        assert_sources_allowed(text)
        assert_curation_source(rows, path=path)
    return rows, content


def _path_kind(path: Path | None) -> str | None:
    if path is None:
        return None
    name = path.name.lower().replace("_", "-")
    parts = {part.lower() for part in path.parts}
    if "eval-history" in name or "output-items" in name:
        return "eval"
    if (
        parts & {"traces", "captures"}
        or set(re.split(r"[^a-z0-9]+", name)) & {"trace", "traces", "capture", "captures"}
    ):
        return "trace"
    return None


def _check_provenance(source: Any, context: dict[str, Any], kind: str | None) -> None:
    if isinstance(source, list):
        if not source and kind in {"eval", "trace"}:
            _check_provenance({}, context, kind)
        for item in source:
            _check_provenance(item, context, kind)
        return
    if isinstance(source, dict) and isinstance(source.get("evals"), list):
        if not source["evals"]:
            _check_provenance({}, context, kind or "eval")
        for evaluation in source["evals"]:
            if not isinstance(evaluation, dict):
                raise ValueError("evaluation history lacks eval/run provenance")
            eval_record = evaluation.get("eval")
            eval_id = eval_record.get("id") if isinstance(eval_record, dict) else None
            runs = evaluation.get("runs")
            if not eval_id or not isinstance(runs, list) or not runs:
                raise ValueError("evaluation history lacks eval/run provenance")
            for entry in runs:
                run_record = entry.get("run") if isinstance(entry, dict) else None
                run_id = run_record.get("id") if isinstance(run_record, dict) else None
                if not run_id:
                    raise ValueError("evaluation history lacks eval/run provenance")
                run_context = {**context, "eval_id": eval_id, "run_id": run_id}
                _check_provenance(
                    entry,
                    run_context,
                    "eval",
                )
                for item in entry.get("items") or []:
                    _check_provenance(item, run_context, "eval")
        return

    info: dict[str, Any] = {"eval": False, "trace": False, "ids": set()}
    _collect_provenance(context, info)
    _collect_provenance(source, info)
    ids = info["ids"]
    if (kind == "eval" or info["eval"]) and not {"eval", "run"} <= ids:
        raise ValueError("evaluation-derived source lacks eval and run provenance")
    if (kind == "trace" or info["trace"]) and not ({"response", "trace"} & ids):
        raise ValueError("trace-derived source lacks response or trace provenance")


def _collect_provenance(value: Any, info: dict[str, Any]) -> None:
    if isinstance(value, list):
        for item in value:
            _collect_provenance(item, info)
        return
    if isinstance(value, str):
        stripped = value.strip()
        if stripped.startswith(("{", "[", '"')):
            try:
                decoded = json.loads(stripped)
            except json.JSONDecodeError:
                return
            if decoded != value:
                _collect_provenance(decoded, info)
        return
    if not isinstance(value, dict):
        return

    if ("sample" in value and "results" in value) or (
        "final_assistant_message" in value and "tool_messages" in value
    ) or isinstance(value.get("evals"), list):
        info["eval"] = True
    for key, item in value.items():
        normalized = re.sub(r"[^a-z0-9]", "", str(key).lower())
        if normalized in {"evalid", "evaluationid", "evalrunid", "evaluationrunid"}:
            info["eval"] = True
        if normalized in {
            "harvestrule", "harvesttime", "spanid", "responseid", "genairesponseid",
            "traceid", "operationid", "genaitraceid",
        }:
            info["trace"] = True
        if isinstance(item, str) and item.strip():
            if normalized in {"evalid", "evaluationid"}:
                info["ids"].add("eval")
            elif normalized in {"runid", "evalrunid", "evaluationrunid"}:
                info["ids"].add("run")
            elif normalized in {"responseid", "genairesponseid"}:
                info["ids"].add("response")
            elif normalized in {"traceid", "operationid", "genaitraceid"}:
                info["ids"].add("trace")
            if normalized in {"source", "sourcetype", "origin", "kind", "schema", "type"}:
                marker = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", item)
                tokens = set(re.split(r"[^a-z0-9]+", marker.casefold()))
                if tokens & {
                    "trace", "traces", "tracing", "capture", "captures", "foundrytrace",
                    "traceharvest", "tracecapture",
                }:
                    info["trace"] = True
                if tokens & {
                    "eval", "evals", "evaluation", "evaluations", "evalhistory",
                    "evaluationhistory", "evalrun", "evaluationrun",
                }:
                    info["eval"] = True
        if (
            normalized in {"eval", "evaluation", "run"}
            and isinstance(item, dict)
        ):
            if normalized != "run":
                info["eval"] = True
            if isinstance(item.get("id"), str) and item["id"].strip():
                info["ids"].add("run" if normalized == "run" else "eval")
        _collect_provenance(item, info)
