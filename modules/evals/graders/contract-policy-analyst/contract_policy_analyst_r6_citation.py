"""r6 citation-split reward term for contract-policy-analyst RFT (stdlib only; packaged as its own python grader).

r5 drifted from the clean two-row citation split (untuned MAI-2: 299/500, r5: 57/500) towards omitting the
evidence-policy row (233/500), because nothing rewarded it (runs/rft-mai2-r5/failure-analysis.md).

When the item's observations carry both sponsor_quality_status and provider_quality_status:
  - 1.0  policy row (the item's own evidence-policy anchor, the rule only) + observations row with the status values
  - 0.75 policy row present, no item status claim anywhere (pattern E), or policy row present while an
         observations row also states the trigger conclusion
  A policy row must paraphrase its own passage (>= 8 words, >= 4 distinct 6+ letter words shared with it).
  - 0.0  policy row missing (D), item status values or match/no-conflict verdict on a policy-cited row (A),
         policy-trigger conclusion on an observations-cited row with no policy row (B)
Always 0.0: unparseable output, no evidence rows, or a cross-item source_ref (another family's or another
line's observations/invoice anchor; F023-L008's only false approval cited cpa1-f021-l011).
Items without the status check (including wrong-entity records, whose statuses belong to another line) score
1.0 unless they cite a cross-item source. The multi grader uses it as code * judge * (0.5 + 0.5 * cite), so a
clean, judge-passing split outranks a passing omission, which still outranks a critical failure.
"""

from __future__ import annotations

import json
import re
from typing import Any

_VERDICT = (
    r"\b(match|matches|matching|matched|agree|agrees|agreeing|identical|consistent|align|aligned|aligns"
    r"|no conflict|not conflict|do not conflict|does not conflict|don't conflict|non-conflicting|nonconflicting"
    r"|not (?:been )?triggered|not trigger|no trigger|does not apply|not applicable|not established|no escalation"
    r"|is not met|are not met|both (?:record|recorded|report|reported|show|shows|are|list|listed)"
    r"|this (?:billed )?(?:service )?item|this line|this invoice)\b"
)
_TRIGGER = r"\b(trigger|triggers|triggered|escalat\w*|policy|polic(?:y|ies)|procedure)\b"
_LINE_REF = r"cpa1-(f\d{3})-(?:l(\d{3})-observations|inv(\d{3}))\b"
_FAMILY_REF = r"cpa1-(f\d{3})-"
_WORD = r"[a-z][a-z-]{5,}"
POLICY_MIN_WORDS = 8
POLICY_MIN_SHARED = 4  # distinct 6+ letter words shared with the cited policy passage


def _text(sample: Any) -> str:
    if isinstance(sample, str):
        return sample
    if isinstance(sample, dict):
        for key in ("output_text", "final_assistant_message"):
            if isinstance(sample.get(key), str):
                return sample[key]
        if isinstance(sample.get("output_json"), dict):
            return json.dumps(sample["output_json"])
    return ""


def _parse(text: str) -> Any:
    try:
        return json.loads(text)
    except (ValueError, TypeError, RecursionError):
        return None


def _status_values(item: dict[str, Any], obs_ref: str) -> list[str]:
    for passage in item.get("retrieved_context") or []:
        if not isinstance(passage, dict) or passage.get("source_ref") != obs_ref:
            continue
        body = passage.get("text") or passage.get("content") or ""
        own = re.search(_LINE_REF, obs_ref, re.IGNORECASE)
        line = re.search(r'"invoice_line_id"\s*:\s*"([^"]+)"', body)
        if not own or not line or line.group(1).strip().lower() != f"cpa1-{own.group(1)}-l{own.group(2)}".lower():
            return []  # wrong-entity record: its statuses are not the billed item's, so the split is not required
        found = {}
        for side in ("sponsor", "provider"):
            m = re.search(r'"%s_quality_status"\s*:\s*"([^"]+)"' % side, body)
            if m:
                found[side] = m.group(1).strip()
        return list(found.values()) if len(found) == 2 else []
    return []


def _policy_text(item: dict[str, Any], ref: str) -> str:
    for passage in item.get("retrieved_context") or []:
        if isinstance(passage, dict) and passage.get("source_ref") == ref:
            return (passage.get("text") or passage.get("content") or "").lower()
    return ""


def _mentions(claim: str, values: list[str], exclude: str = "") -> bool:
    low = claim.lower()
    return any(v.lower() in low and v.lower() not in exclude for v in values)


def _cross_item(refs: list[str], obs_ref: str) -> bool:
    own = re.search(_LINE_REF, obs_ref or "", re.IGNORECASE)
    if not own:
        return False
    family, line = own.group(1).lower(), own.group(2)
    for ref in refs:
        fam = re.search(_FAMILY_REF, ref, re.IGNORECASE)
        if fam and fam.group(1).lower() != family:
            return True
        m = re.search(_LINE_REF, ref, re.IGNORECASE)
        if m and (m.group(2) or m.group(3)) != line:
            return True
    return False


def r6_citation(sample: Any, item: dict[str, Any]) -> dict[str, Any]:
    output = _parse(_text(sample))
    rows = output.get("evidence") if isinstance(output, dict) else None
    if not isinstance(rows, list) or not rows or not all(isinstance(r, dict) for r in rows):
        return {"score": 0.0, "pattern": "invalid"}
    rows = [{"ref": str(r.get("source_ref") or ""), "claim": str(r.get("claim") or "")} for r in rows]
    roles = (((item.get("reference") or {}).get("v3_contract") or {}).get("roles")) or {}
    by_role = {role: ref for ref, role in roles.items()}
    obs_ref, pol_ref = by_role.get("observations", ""), by_role.get("policy", "")
    if _cross_item([r["ref"] for r in rows], obs_ref):
        return {"score": 0.0, "pattern": "cross_item"}
    values = _status_values(item, obs_ref) if pol_ref else []
    if not values:
        return {"score": 1.0, "pattern": "n/a"}
    policy_text = _policy_text(item, pol_ref)
    policy_rows = [r for r in rows if r["ref"] == pol_ref]
    obs_rows = [r for r in rows if r["ref"] == obs_ref]
    if any(_mentions(r["claim"], values, policy_text) or re.search(_VERDICT, r["claim"], re.IGNORECASE) for r in policy_rows):
        return {"score": 0.0, "pattern": "A_status_on_policy"}
    policy_vocab = set(re.findall(_WORD, policy_text))
    rule_rows = [r for r in policy_rows if len(r["claim"].split()) >= POLICY_MIN_WORDS
                 and len(set(re.findall(_WORD, r["claim"].lower())) & policy_vocab) >= POLICY_MIN_SHARED]
    obs_conclusion = any(re.search(_TRIGGER, r["claim"], re.IGNORECASE) for r in obs_rows)
    if not rule_rows:
        if obs_conclusion:
            return {"score": 0.0, "pattern": "B_policy_conclusion_on_observations"}
        return {"score": 0.0, "pattern": "D_policy_omitted"}
    if obs_conclusion:
        return {"score": 0.75, "pattern": "C_with_policy_words_on_observations"}
    if any(_mentions(r["claim"], values) for r in obs_rows):
        return {"score": 1.0, "pattern": "C_clean_split"}
    return {"score": 0.75, "pattern": "E_policy_only"}


def grade(sample: Any, item: dict[str, Any]) -> float:
    return float(r6_citation(sample, item)["score"])
