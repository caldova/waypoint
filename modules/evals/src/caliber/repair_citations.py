"""Deterministic citation repair for contract-policy-analyst ``expert_evidence`` responses.

Fixes one attribution habit: the sponsor/provider quality-status check. The item's status
values belong to its operational observations; the conflict-escalation rule belongs to the
family evidence policy (``...-evidence-policy.md#1-evidence-escalation``).

Patterns (per response):
  A  a row cited to the evidence policy states the item's status values or the match/conflict
     conclusion -> split into a policy-rule row and an observations-status row.
  B  no policy row; an observations-cited status row draws the policy-trigger conclusion
     -> drop the trigger clause from that row and insert the policy-rule row.
  D  no policy row and no trigger conclusion -> insert the policy-rule row.
  C/E already have a policy row and no status values on it -> unchanged.

Only ``evidence`` rows are edited. Identity, summary, ``unsupported`` and every other field are
left as they were. Inserted rows quote the inlined policy/observation text; supports values are
never upgraded to a direction the response did not already use. Uses no model and no gold data.
"""

from __future__ import annotations

import copy
import json
import re
from dataclasses import dataclass, field

POLICY_SECTION = "evidence-policy.md#1-evidence-escalation"
_CONFLICT_SENTENCE = re.compile(
    r"Conflicting sponsor and provider [^.]*?trigger evidence escalation[^.]*\."
)
_RECONCILE_SENTENCE = re.compile(r"Reconciliation of the statuses[^.]*\.")
_CONTROLLER_SENTENCE = re.compile(r"The controller retains[^.]*\.")
_JSON_BLOCK = re.compile(r"```json(.*?)(?:```|$)", re.S)
_TRIGGER_WORDS = re.compile(r"trigger|policy|escalat|conflict", re.I)
# Signals that a status row talks about this item's values rather than restating the general rule.
_ITEM_STATUS = re.compile(
    r"statuses\s+(?:are\s+)?match|\bmatch(?:es)?\s+(?:as|at|for|in|rather|and)\b|\bboth\b|\bno\s+conflict|\bnone\b"
    r"|not\s+conflicting|\bare\s+matching\b|this\s+(?:billed\s+)?(?:service\s+)?(?:item|line)\b|linked\s+record|this\s+record"
    r"|\brecorded\b|\bconflict\s+is\s+(?:present|shown)",
    re.I,
)
# Facts other than the two status values; rows carrying them are left alone rather than rewritten.
_OTHER_FACTS = re.compile(
    r"attest|prerequisite|quantit|USD|\bfee\b|timestamp|\d|wrong-item|different\s+(?:line|item)"
    r"|another\s+(?:line|item)|billab|not\s+usable",
    re.I,
)
# Clause that turns the status premise into the policy conclusion ("..., so no trigger").
_CONSEQUENCE = re.compile(
    r"(?:[,;:]\s*|\s+)(?:and\s+)?(?:so|therefore|thus|hence|which|meaning|creating|indicating|establishing)\b"
    r"|[,;]\s*(?:and\s+)?(?:they|there|no|this|the\s+(?:retrieved|family|policy|evidence))\b"
    r"|\.\s+(?:Therefore|Thus|So|This|No|The\s+(?:policy|family|retrieved))\b",
    re.I,
)


@dataclass
class RepairResult:
    output_text: str
    changed: bool
    pattern: str  # A, B, D, C/E (untouched) or skip:<reason>
    actions: list[str] = field(default_factory=list)


def _norm(s: str) -> str:
    return re.sub(r"[\"'\u201c\u201d\u2018\u2019]", "", s or "").lower()


def _is_status_row(claim: str) -> bool:
    return bool(
        re.search(r"sponsor", claim, re.I)
        and re.search(r"provider", claim, re.I)
        and re.search(r"status", claim, re.I)
    )


def _ids(response: dict, line_id: str | None) -> tuple[str, str] | None:
    """(family 'CPA1-F027', line 'CPA1-F027-L008') from the explicit line id or the invoice id."""
    if line_id:
        m = re.match(r"(CPA1-F\d+)-(L\d+)$", line_id.split(":")[-1], re.I)
        if m:
            return m.group(1).upper(), f"{m.group(1)}-{m.group(2)}".upper()
    m = re.match(r"(CPA1-F\d+)-INV(\d+)$", str(response.get("invoice_id", "")), re.I)
    return (m.group(1).upper(), f"{m.group(1).upper()}-L{m.group(2)}") if m else None


def _context(retrieved_context: list[dict], family: str, line: str):
    fam, ln = family.lower(), line.split("-")[-1].lower()
    policy = obs = None
    for c in retrieved_context:
        ref = c.get("source_ref", "")
        name = ref.rsplit("/", 1)[-1]
        if name == f"{fam}-{POLICY_SECTION}":
            policy = c
        elif name.startswith(f"{fam}-{ln}-observations.md#"):
            obs = c
    return policy, obs


def _observations(obs: dict) -> dict | None:
    m = _JSON_BLOCK.search(obs.get("text", ""))
    try:
        return json.loads(m.group(1)) if m else None
    except ValueError:
        return None


def _policy_claim(family: str, text: str) -> str | None:
    rule = _CONFLICT_SENTENCE.search(text)
    if not rule:
        return None
    parts = [rule.group(0)]
    for rx in (_RECONCILE_SENTENCE, _CONTROLLER_SENTENCE):
        m = rx.search(text)
        if m:
            parts.append(m.group(0))
    return f'The {family} evidence policy states: "{" ".join(parts)}"'


def _status_claim(line: str, sponsor: str, provider: str) -> str:
    if sponsor == provider:
        return (
            f"The billed-item observations for {line} record matching sponsor and provider "
            f'quality statuses of "{sponsor}".'
        )
    return (
        f"The billed-item observations for {line} record a sponsor quality status of "
        f'"{sponsor}" and a provider quality status of "{provider}".'
    )


def _states_item_status(claim: str, sponsor: str, provider: str) -> bool:
    """True when a status row talks about this item's values, not just the general rule."""
    c = _norm(claim)
    if _norm(sponsor) in c or _norm(provider) in c:
        return True
    return bool(_ITEM_STATUS.search(claim))


def _premise(claim: str) -> str | None:
    """The status premise of a compound row, without its policy-trigger conclusion."""
    m = _CONSEQUENCE.search(claim)
    if not m or m.start() < 20:
        return None
    head = claim[: m.start()].rstrip(" ,;:.")
    head = re.sub(r"[,;]\s*([\"'\u201d\u2019])$", r"\1", head)
    if _TRIGGER_WORDS.search(head):
        return None
    return head + "."


def repair(
    response_text: str, retrieved_context: list[dict], line_id: str | None = None
) -> RepairResult:
    """Repair one model response. Returns the original text untouched unless a pattern applies."""
    try:
        response = json.loads(response_text)
    except (TypeError, ValueError):
        return RepairResult(response_text, False, "skip:invalid_json")
    evidence = response.get("evidence") if isinstance(response, dict) else None
    if not isinstance(evidence, list) or not all(isinstance(e, dict) for e in evidence):
        return RepairResult(response_text, False, "skip:no_evidence")
    ids = _ids(response, line_id)
    if not ids:
        return RepairResult(response_text, False, "skip:no_identity")
    family, line = ids
    policy_ctx, obs_ctx = _context(retrieved_context, family, line)
    if not policy_ctx or not obs_ctx:
        return RepairResult(response_text, False, "skip:context_missing")
    obs = _observations(obs_ctx) or {}
    sponsor, provider = obs.get("sponsor_quality_status"), obs.get("provider_quality_status")
    policy_claim = _policy_claim(family, policy_ctx["text"])
    if not policy_claim or not isinstance(sponsor, str) or not isinstance(provider, str):
        return RepairResult(response_text, False, "skip:context_unparsed")
    policy_ref, obs_ref = policy_ctx["source_ref"], obs_ctx["source_ref"]
    conflict = sponsor != provider
    # Only state status values when the inlined record is for this exact billed line.
    same_item = str(obs.get("invoice_line_id", "")).upper() == line
    used = {e.get("supports") for e in evidence}

    def policy_row(template: dict, supports: str) -> dict:
        return {
            "claim": policy_claim,
            "classification": "standard",
            "confidence": template.get("confidence", 1.0),
            "source_ref": policy_ref,
            "supports": supports,
        }

    def policy_supports(original: str | None = None) -> str:
        # Never introduce escalate; keep it only where the response already used it for a conflict.
        if original == "escalate" or (conflict and "escalate" in used and original is None):
            return "escalate"
        return "review"

    on_policy = [i for i, e in enumerate(evidence) if e.get("source_ref") == policy_ref]
    status_on_policy = [
        i
        for i in on_policy
        if _is_status_row(e := evidence[i].get("claim", ""))
        and _states_item_status(e, sponsor, provider)
    ]
    rule_rows = [i for i in on_policy if i not in status_on_policy]
    obs_status = [
        i
        for i, e in enumerate(evidence)
        if e.get("source_ref") == obs_ref and _is_status_row(e.get("claim", ""))
    ]
    new = copy.deepcopy(evidence)
    actions: list[str] = []

    if status_on_policy:  # pattern A
        if not same_item:
            return RepairResult(response_text, False, "skip:A_other_item_record")
        if any(
            _OTHER_FACTS.search(evidence[i]["claim"].replace(family, "").replace(line, ""))
            for i in status_on_policy
        ):
            return RepairResult(response_text, False, "skip:A_compound")
        has_obs_status = bool(obs_status)
        has_rule = bool(rule_rows)
        out = []
        for i, row in enumerate(new):
            if i not in status_on_policy:
                out.append(row)
                continue
            supports = row.get("supports")
            replaced = False
            if not has_rule:
                out.append(policy_row(row, policy_supports(supports)))
                actions.append("A:policy_rule_row")
                has_rule = replaced = True
            if not has_obs_status:
                out.append(
                    {
                        "claim": _status_claim(line, sponsor, provider),
                        "classification": row.get("classification", "confidential"),
                        "confidence": row.get("confidence", 1.0),
                        "source_ref": obs_ref,
                        "supports": supports,
                    }
                )
                actions.append("A:observations_status_row")
                has_obs_status = replaced = True
            if not replaced:
                actions.append("A:dropped_duplicate_row")
        return _done(response, out, "A", actions)

    if on_policy:  # C / E
        return RepairResult(response_text, False, "C/E")

    trigger_rows = [i for i in obs_status if _TRIGGER_WORDS.search(evidence[i].get("claim", ""))]
    pattern = "B" if trigger_rows else "D"
    for i in trigger_rows:
        premise = _premise(evidence[i]["claim"])
        if (
            premise is None
            and same_item
            and not _OTHER_FACTS.search(evidence[i]["claim"].replace(family, "").replace(line, ""))
        ):
            premise = _status_claim(line, sponsor, provider)
        if premise is None:
            return RepairResult(response_text, False, "skip:B_unsplittable")
        new[i]["claim"] = premise
        actions.append("B:trigger_clause_removed")
    anchor = trigger_rows[0] if trigger_rows else _insert_at(new)
    template = new[trigger_rows[0]] if trigger_rows else {"confidence": _median_conf(new)}
    new.insert(anchor, policy_row(template, policy_supports()))
    actions.append(f"{pattern}:policy_rule_row_inserted")
    return _done(response, new, pattern, actions)


def _insert_at(evidence: list[dict]) -> int:
    """After the last SOW/contract row, else before the first observations row, else at the end."""
    sow = [
        i
        for i, e in enumerate(evidence)
        if re.search(r"-sow\.md#|commercial-rule", e.get("source_ref", ""))
    ]
    if sow:
        return sow[-1] + 1
    obs = [i for i, e in enumerate(evidence) if "observations.md#" in e.get("source_ref", "")]
    return obs[0] if obs else len(evidence)


def _median_conf(evidence: list[dict]) -> float:
    vals = sorted(
        e["confidence"] for e in evidence if isinstance(e.get("confidence"), (int, float))
    )
    return vals[len(vals) // 2] if vals else 1.0


def _done(response: dict, evidence: list[dict], pattern: str, actions: list[str]) -> RepairResult:
    out = dict(response)  # preserves key order; only evidence is replaced
    out["evidence"] = evidence
    return RepairResult(json.dumps(out, indent=2, ensure_ascii=False), True, pattern, actions)


def supports_signature(response_text: str) -> dict:
    """Decision-bearing fields used to prove a repair changed only citation layout."""
    o = json.loads(response_text)
    return {
        "identity": [o.get(k) for k in ("agent", "invoice_id", "output_type", "plane")],
        "correlation": o.get("correlation"),
        "summary": o.get("summary"),
        "unsupported": o.get("unsupported"),
        "directions": sorted(
            {e.get("supports") for e in o.get("evidence", [])} - {"review", "unknown"}
        ),
    }
