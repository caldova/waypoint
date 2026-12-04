"""r6 RFT reward for contract-policy-analyst: r5 gate x rubric v1 x citation-split term.

r6 clones r5 (same data, gate, rubric judge) and adds one python child, ``cite``
(``graders/contract-policy-analyst/contract_policy_analyst_r6_citation.py``), that rewards the
v20-style two-row split for the sponsor/provider status check. The parent combines them as
``code * judge * (0.5 + 0.5 * cite)``: the gate still only removes reward, and a judge-passing
answer that omits the policy row or merges the status values onto it keeps half its reward.
"""

from __future__ import annotations

import json
from types import ModuleType
from typing import Any

from caliber import contract_policy_analyst_rft as rft
from caliber import cpa_rft_r5 as r5

CITE_PATH = rft.REWARD_PATH.with_name("contract_policy_analyst_r6_citation.py")
PASS_THRESHOLD = r5.PASS_THRESHOLD
CITE_FLOOR = 0.5
CALCULATE_OUTPUT = f"code * judge * ({CITE_FLOOR} + {1 - CITE_FLOOR} * cite)"


def cite_source() -> str:
    source = CITE_PATH.read_text(encoding="utf-8")
    found = rft.banned_calls(source)
    if found:
        raise ValueError(f"citation grader uses sandbox-banned calls: {found}")
    if source.count("\ndef grade(") != 1:
        raise ValueError("citation grader must define exactly one grade()")
    return source


def load_cite() -> ModuleType:
    return rft.load_packaged_grader(cite_source())


def grader(rubric_prompt: str, model: str = "gpt-4.1") -> dict[str, Any]:
    g = r5.grader(rubric_prompt, model)
    g["name"] = "cpa_r6_gate_x_rubric_v1_x_cite"
    g["graders"]["cite"] = {"type": "python", "name": "cite", "image_tag": rft.IMAGE_TAG,
                            "source": cite_source(), "pass_threshold": PASS_THRESHOLD}
    g["calculate_output"] = CALCULATE_OUTPUT
    return g


def local_reward(sample: Any, item: dict[str, Any], judge_score: float) -> float:
    """Offline replica of the service formula with a known judge score."""
    code = r5.load().grade(sample, item)
    cite = load_cite().grade(sample, item)
    return code * judge_score * (CITE_FLOOR + (1 - CITE_FLOOR) * cite)


def grader_sha256(g: dict[str, Any]) -> str:
    return rft._sha(json.dumps(g, sort_keys=True).encode())
