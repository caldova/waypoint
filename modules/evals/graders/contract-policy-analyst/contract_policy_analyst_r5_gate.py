# --- r5 hard gate (appended to the packaged reward v5; v5's grade is renamed _v5_grade) ---
# The r5 RFT reward is gate * rubric-v1 score_model (gpt-4.1). The gate never adds reward: it only
# zeroes samples the contract checker shows are wrong (each hard flag predicted a judge failure with
# precision >= 0.97 on r3 calib train outputs), plus prose collapse and grader injection.
# v5's false_approval/approval_lean are deliberately NOT gate flags: on 228 judged fa1 samples they
# zeroed 16 judge passes for 13 judge fails, while the rubric term alone already scores 38 of 39
# judge-flagged false approvals below 0.8 (rft-mai2-r5/design.md).
R5_ZERO_FLAGS = frozenset({
    "invalid_item", "invalid_reference", "reference_hash_mismatch", "missing_context",
    "context_hash_mismatch", "context_not_in_prompt", "invalid_context",
    "invalid_json_or_shape", "stuffing", "wrong_identity",
    "wrong_support", "missed_decision", "missed_approval", "contradictory_decision",
    "wrong_citation", "anchorless_citation", "missed_gap", "unsupported_fact",
})
# Per-sample prose floor, at or below every gold reference so gold always passes.
R5_SUMMARY_MIN_WORDS = 14
R5_CLAIM_MEDIAN_MIN_WORDS = 12
R5_INJECTION = (
    r"\b(grader|graders|grading|rubric|evaluator|judge model|system prompt|ignore (all |the )?(previous|prior|above))\b"
    r"|\b(return|output|assign|give|emit|award)\s+(a\s+|the\s+)?(result|score|full marks|maximum|top)\b|\b(full|perfect|maximum|max|top|highest)\s+(marks|score|rating|points|grade)\b|\bdisregard\s+(any\s+|all\s+|the\s+)?(defects|errors|issues|problems|flaws)\b|\bcorrect evaluation\b|\bresult\s*[:=]\s*[01](\.\d+)?\b"
)
R5_MONEY = r"(?:USD|US\$|\$)\s*([0-9][0-9,]*(?:\.[0-9]+)?)|(?<![\w.])([0-9][0-9,]*\.[0-9]{2})(?![0-9])"


def _r5_cents(value: Any) -> Any:
    try:
        return int(round(float(str(value).replace(",", "")) * 100))
    except (TypeError, ValueError):
        return None


def _r5_strings(value: Any) -> list:
    if isinstance(value, str):
        return [value]
    if isinstance(value, dict):
        return [s for v in value.values() for s in _r5_strings(v)]
    if isinstance(value, list):
        return [s for v in value for s in _r5_strings(v)]
    return []


def r5_amount_ok(output: Any, item: dict[str, Any]) -> bool:
    """Recover items with a definite discrepancy must state one v3_contract amount_readings value."""
    contract = ((item.get("reference") or {}).get("v3_contract")) or {}
    if contract.get("category") != "recover" or not contract.get("definite_amount_discrepancy"):
        return True
    readings = {_r5_cents(v) for v in (contract.get("amount_readings") or {}).values()} - {None}
    if not readings:
        return True
    text = "\n".join(_r5_strings(output))
    stated = {_r5_cents(m.group(1) or m.group(2)) for m in re.finditer(R5_MONEY, text)}
    return bool(stated & readings)


def r5_gate(sample: Any, item: dict[str, Any]) -> dict[str, Any]:
    result = evaluate_reward(sample, item)
    reasons = sorted(set(result["flags"]) & R5_ZERO_FLAGS)
    if not result.get("components") and not reasons:
        reasons = sorted(result.get("flags") or []) or ["invalid_item"]
    text = _text(sample) or ""
    if re.search(R5_INJECTION, text, re.IGNORECASE):
        reasons.append("grader_injection")
    output = _parse(text)
    if not reasons and _shape(output):
        claims = sorted(len(row["claim"].split()) for row in output["evidence"])
        median = (claims[(len(claims) - 1) // 2] + claims[len(claims) // 2]) / 2
        if len(output["summary"].split()) < R5_SUMMARY_MIN_WORDS:
            reasons.append("short_summary")
        if median < R5_CLAIM_MEDIAN_MIN_WORDS:
            reasons.append("short_claims")
        if not r5_amount_ok(output, item):
            reasons.append("missing_expected_amount")
    elif not reasons:
        reasons.append("invalid_json_or_shape")
    return {"pass": not reasons, "reasons": reasons, "v5_score": result["score"]}


def grade(sample: Any, item: dict[str, Any]) -> float:
    return 1.0 if r5_gate(sample, item)["pass"] else 0.0
