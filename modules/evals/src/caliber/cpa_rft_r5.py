"""r5 RFT reward for contract-policy-analyst.

Hard gate (reward v5 + contract checker rules) x rubric v1.

The packaged python grader is reward v5 with its ``grade`` renamed ``_v5_grade`` and the r5 gate
appended; it returns 1.0 or 0.0. The service-side multi grader multiplies it by a ``score_model``
running the registered rubric v1 text, so the gate can only remove reward, never add it.
"""

from __future__ import annotations

import json
from pathlib import Path
from types import ModuleType
from typing import Any

from caliber import contract_policy_analyst_rft as rft

V5_PATH = rft.REWARD_PATH.with_name("contract_policy_analyst_rft_reward_v5.py")
GATE_PATH = rft.REWARD_PATH.with_name("contract_policy_analyst_r5_gate.py")
PASS_THRESHOLD = 0.8
_V5_GRADE = "\ndef grade(sample: Any, item: dict[str, Any]) -> float:\n"
_PLACEHOLDERS = (
    ("{{query}}", "{{item.judge.query}}"),
    ("{{response}}", "{{sample.output_text}}"),
    ("{{ground_truth}}", "{{item.judge.ground_truth}}"),
)


def gate_source() -> str:
    v5 = V5_PATH.read_text(encoding="utf-8")
    if v5.count(_V5_GRADE) != 1:
        raise ValueError("reward v5 must define exactly one grade()")
    renamed = v5.replace(
        _V5_GRADE, "\ndef _v5_grade(sample: Any, item: dict[str, Any]) -> float:\n")
    return renamed + "\n\n" + GATE_PATH.read_text(encoding="utf-8")


def packaged() -> tuple[str, dict[str, Any]]:
    source, meta = rft.packaged_grader_source(original=gate_source(), path=V5_PATH)
    meta["gate_path"] = rft._rel(GATE_PATH)
    meta["gate_sha256"] = rft._sha(GATE_PATH.read_bytes())
    return source, meta


def load() -> ModuleType:
    return rft.load_packaged_grader(packaged()[0])


def judge_template(rubric_prompt: str) -> str:
    for old, new in _PLACEHOLDERS:
        if old not in rubric_prompt:
            raise ValueError(f"rubric prompt lacks {old}")
        rubric_prompt = rubric_prompt.replace(old, new)
    return rubric_prompt


def grader(rubric_prompt: str, model: str = "gpt-4.1") -> dict[str, Any]:
    """Multi grader; pass_threshold sits on each child because the service drops the parent's."""
    return {
        "type": "multi", "name": "cpa_r5_gate_x_rubric_v1",
        "graders": {
            "code": {"type": "python", "name": "code", "image_tag": rft.IMAGE_TAG,
                     "source": packaged()[0], "pass_threshold": PASS_THRESHOLD},
            "judge": {"type": "score_model", "name": "judge", "model": model,
                      "pass_threshold": PASS_THRESHOLD,
                      "input": [{"role": "user", "content": judge_template(rubric_prompt)}],
                      "range": [0, 1], "sampling_params": {"temperature": 0, "seed": 42}},
        },
        "calculate_output": "code * judge",
    }


def grader_sha256(g: dict[str, Any]) -> str:
    return rft._sha(json.dumps(g, sort_keys=True).encode())


def rubric_prompt_from(path: Path) -> str:
    return json.loads(path.read_text(encoding="utf-8"))["definition"]["prompt_text"]
