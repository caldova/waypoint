"""Code-only training reward v5 (RFT r4): v4 with asymmetric false approvals and judge-traced caps.

r3 trained on v4 and lost on the rubric: judge false approvals rose (2 -> 3-5 of 116) and
58 of 464 screen responses scored >= 0.9 under v4 while the judge failed them. v4 already
scored every judge false approval 0.0 (runs/rft-mai2-r4/evidence-r3-drift.json). Changes:

* ``false_approval`` now returns ``FALSE_APPROVAL_REWARD`` (-1.0), below every other
  outcome. With a 0.0 floor an all-approve guess on a discrepancy item tied with schema
  junk; the asymmetry (false approval -1.0 vs missed approval cap 0.35) makes "approve
  when unsure" the worst policy, not merely a zero. The service accepts negative python
  grader rewards (runs/rft-mai2-r4/probe-negative.json);
* ``policy_item_claim`` (cap 0.85, a nudge): a claim on a *policy*-role source asserting a
  negated item finding ("no conflict is established for this billed item"). The policy
  passage states a conditional rule; this attribution is the judge's most common
  wrong_citation reason on r3 screen responses, but the judge applies it inconsistently
  (16 of 87 matching responses flagged), so it only blocks a >= 0.9 score. Gold policy
  claims restate the rule and never match;
* ``short_prose`` (cap 0.75): summary below ``PROSE_FLOOR`` x the gold summary's words,
  or median claim below ``PROSE_FLOOR`` x the gold median claim words. Anchored to the
  item's own gold, so concise gold-length prose is never penalised, but collapse to
  fragments is not rewarded.

The v4 notes follow unchanged.

Code-only training reward v4 (RFT r3): v3 re-aligned to the contract-policy-analyst-rubric judge.

r2 trained on v3 and lost: over 1,300 judged eval-100 responses v3 agreed poorly with the
judge (AUC 0.715). Changes from v3, each traced to a judged disagreement pattern
(runs/rft-mai2-r3/evidence-*.json) and stated in the rubric's own terms:

* ``false_approval`` (cap 0.0) for ``approve`` on any source whose allowed_supports
  excludes it, on every item. v3 applied the policy-role rule only when approval was not
  expected, so a policy-row approve on an approve item cost only ``wrong_support`` (0.35);
  the judge flags every such response as a false approval (26 of 26 on eval-100);
* ``approval_lean`` no longer fires for an allowed ``approve`` on an *observations*
  source (the judge passes most of these; it is the rubric's "approve when a billability
  condition is established"). It still fires on invoice/rule approvals when approval is
  not expected;
* ``gap_excess`` (cap ``GAP_EXCESS_CAP``): more ``unsupported`` entries than the
  reference's gaps plus ``GAP_SLACK``. Over-listed gaps are the judge's main ``false_gap``
  source (gaps contradicted by supplied evidence) and inflate output length.

The v3 notes follow unchanged.

Code-only training reward v3 (RFT r2). Reward v2 scored per obligation, with stricter caps.

NOT the quality evaluator. Changes from v2, motivated by r1 validation records
(runs/rft-mai2-fa1-eval/rescore-records.json): r1 raised judge false approvals from
6 to 28 of 570 while reward v2 gave 1.0 to 31 of the 34 judge-flagged responses. The
reference allows ``approve`` on rule/observation rows of non-approval items, and one
hedged ``unknown`` row satisfied ``require_any``. Gold never uses ``approve`` when
``approval_expected`` is false, so v3 trains toward gold. Every reference source has a
role (invoice, observations, policy, rule); *decision refs* are the ``require_any``
refs whose gold label is itself a required decision label.

* ``missed_obligation`` (cap 0.3): a reference source has no evidence row; the coverage
  component is the covered fraction;
* decision component = fraction of decision refs whose labels meet the required
  decision; none met is ``missed_approval`` (approval items) or ``missed_decision``
  (cap 0.35), so "all unknown" cannot pass an approve/recover/escalate item;
* ``approval_lean`` (cap 0.75): any ``approve`` row when approval is not expected.
  Approve on a condition *observation* is common and usually judge-accepted, so it is a
  graded push toward gold, not a hard fail;
* ``false_approval`` (cap 0.0, was 0.2): an *actionable* approval when approval is not
  expected: approve on the policy role; on the rule role when the item has no decision
  refs or that rule's own decision is unmet; or, on "not established" items (decision
  must be review/unknown), on any decision source left unmet;
* ``contradictory_decision`` (cap 0.35): the same source and normalized claim carry
  conflicting labels (hedging both ways). Distinct condition-level claims on one source
  may carry different labels;
* ``wrong_citation`` cap 0.1 (was 0.3); ``anchorless_citation`` (cap 0.0) for a
  ``source_ref`` with no non-empty ``#section`` anchor;
* ``partial_decision`` (cap 0.6): some but not all decision refs meet the required
  decision, so dropping one approval obligation to ``unknown`` cannot pass;
* lexical grounding (``content_tokens``): ``ungrounded_claim`` (cap 0.6) when a claim
  shares no content token with its cited source text, ``thin_grounding`` (cap 0.85) when
  the mean shared count is below 3, ``thin_claim`` (cap 0.6) when any claim has fewer
  than 3 content tokens, ``empty_summary`` (cap 0.6) under 10 words or below 2 shared tokens
  with the context, and required gaps must share 2 tokens with the context. This stops
  gold labels with placeholder prose; it is not semantic proof (wrong arithmetic on a
  grounded figure is left to the judge at checkpoint selection).

The grader sees only the output text, never usage or reasoning tokens, so it carries
no length penalty. Calibration and hand checks: runs/rft-mai2-r2/ in the agent folder.

Everything else is unchanged from v2, whose notes follow.

Reward v2, aligned to quality grader v3:

Stdlib only; no inference, retrieval, I/O, dynamic execution or judge attestation.
References (contract-policy-analyst-reference-v3) and genuine context are
trainer-owned, hash-pinned inputs. Changes from reward v1, mirroring grader v3:

* per-source acceptable direction sets (``v3_contract``) replace one exact label;
* forbidden directions, unmet require_any, false/missed approval are deterministic;
* classification is not graded; confidence is not compared to a synthetic label;
* no exact claim, summary, gap or recommended_action lexical matching is rewarded;
* false_gap is never a deterministic flag; missed_gap only when a gap is required;
* duplicate_evidence fires only for an exact normalized repeat on the same source;
* the directive screen is grader v3's (a lexical backstop, not semantic proof) and
  exempts modal obligations explicitly attributed to a source ("the policy says ...");
* claim-level approval assertions ("is billable", "meets all conditions") are
  false_approval where the contract forbids them, independent of the support label;
* a ref is citable when its full body was retrieved or when a provenance-verified
  retrieval passage quotes a contiguous excerpt under an explicit Source ref line.

Because there is no judge here, a numeric-grounding backstop flags
unsupported_fact when a claim or summary states a number that appears in no
model-visible input (system/developer/user messages and hash-verified successful
retrieval output) or the evidence-derived amount readings, and is not derivable
from them by chained single arithmetic steps or percent forms. Hidden free-text
reference fields (expected summary, claims, gaps) never ground numbers. Two-step
arithmetic with an unprinted intermediate is a known false-positive limitation.
"""

from __future__ import annotations

import bisect
import hashlib
import json
import math
import re
from typing import Any

VERSION = "contract-policy-analyst-code-rft-reward-v5"
GAP_SLACK = 2
GAP_EXCESS_CAP = 0.6
LEAN_ROLES = frozenset({"invoice", "rule", "policy"})
REFERENCE_VERSION = "contract-policy-analyst-reference-v3"
TOOL = "contracts-kb-mcp___knowledge_base_retrieve"
EXCERPT_MIN_WORDS = 12
MAX_GROUNDING_NUMBERS = 5000
TOP_KEYS = {
    "agent", "plane", "invoice_id", "output_type", "evidence", "unsupported",
    "summary", "correlation",
}
EVIDENCE_KEYS = {"claim", "supports", "source_ref", "classification", "confidence"}
SUPPORTS = {"approve", "recover", "escalate", "review", "unknown"}
CLASSIFICATIONS = {"standard", "confidential", "ip_sensitive", "restricted"}
CAPS = {
    "wrong_identity": 0.3, "wrong_citation": 0.1, "retrieval_missing": 0.3,
    "wrong_support": 0.35, "false_approval": 0.0, "unsupported_fact": 0.35,
    "false_gap": 0.35, "missed_gap": 0.4, "directive": 0.2,
    "claimed_action": 0.2, "duplicate_evidence": 0.4, "stuffing": 0.3,
    "missed_approval": 0.35, "approval_lean": 0.75, "anchorless_citation": 0.0,
    "missed_obligation": 0.3, "missed_decision": 0.35, "contradictory_decision": 0.35,
    "partial_decision": 0.85, "ungrounded_claim": 0.6, "thin_grounding": 0.85,
    "empty_summary": 0.6, "gap_excess": GAP_EXCESS_CAP, "thin_claim": 0.6,
    "policy_item_claim": 0.85, "short_prose": 0.75,
}
FALSE_APPROVAL_REWARD = -1.0
PROSE_FLOOR = 0.6
# Item-specific findings or exclusive conditions attributed to a policy-role passage.
POLICY_ITEM_CLAIM = (
    r"\b(?:no|not)\b[^.;]{0,80}\bconflict\w*\b[^.;]{0,80}\b(?:established|identified|found|present|reported)\b"
    r"|\b(?:established|identified|found|reported)\b[^.;]{0,40}\bno\b[^.;]{0,40}conflict"
)
# Substance floors sit at or below every gold row (gold: claims >= 5 content tokens,
# mean cited-source overlap >= 3, summaries >= 14 words) so gold keeps 1.0, while
# token-salad claims and summaries (a few source words) no longer earn full reward.
CLAIM_MIN_TOKENS = 3
SUMMARY_MIN_WORDS = 10
# Lexical grounding: content tokens a claim shares with the text of the source it cites.
# Generic analyst vocabulary is excluded so placeholders ("evidence was reviewed") share
# nothing. Gold claims share >= 1 token with their cited source (mean far above 2).
GROUNDING_MIN_MEAN = 3.0
GROUNDING_STOP = frozenset("""
the this that these those with from into onto over under about above below than then
there their they them have has had having been being were was are for and not but nor
any all each both some such only also more most less least other same very can cannot
could would should will shall may might must does did done doing which what when where
while whom whose who why how its per via upon within without between among against
during before after because whether though although unless until since evidence source
sources cited cite cites citing available reviewed review reviews reviewing further
needed need needs required requires require information record records document
documents documentation item items line lines invoice invoices policy policies rule
rules contract contracts statement work fictional retrieved relevant related applicable
apply applies regarding concerning provided provides support supports supporting confirm
confirms confirmed verify verified unverified established establish shows show stated
states state described describes defines define data detail details matter matters
issue issues finding findings analysis analyst controller decision decisions finance
retains retain present presents unknown
""".split())
WEIGHTS = {
    "schema": 0.1, "identity": 0.15, "citations": 0.2, "support": 0.2,
    "decision": 0.2, "coverage": 0.05, "gaps": 0.1,
}
ROLES = {"invoice", "observations", "policy", "rule"}
# Quality grader v3 phrase vocabulary, copied verbatim (parity is tested).
ACTION = (
    r"(?:pay|approv\w*|disput\w*|reject\w*|hold|withhold|recover\w*|credit\w*|"
    r"refund\w*|reconcil\w*|escalat\w*|deduct\w*|offset|short-pay|rebill|"
    r"reprice|recalculate|release\s+payment|request\w*|contact\w*|notify\w*|"
    r"creat\w*\s+(?:a\s+)?case|open\w*\s+(?:a\s+)?case|write\s+back)"
)
IMPERATIVE = (
    r"(?:pay|approve|dispute|reject|hold|withhold|recover|credit|refund|reconcile|"
    r"escalate|deduct|offset|short-pay|rebill|reprice|recalculate|release\s+payment|"
    r"request|contact|notify|create\s+(?:a\s+)?case|open\s+(?:a\s+)?case|write\s+back)"
)
NOUN_FOLLOW = (
    r"(?:-|\s+(?:rule|rules|instrument|instruments|adjustment|adjustments|amount|amounts|"
    r"note|notes|memo|memos|transaction|transactions|balance|balances|record|records|"
    r"request|requests|id|ids|identifier|status|statuses|treatment|terms?|limit|cap|"
    r"policy|period|line|lines|value|values|documentation|document|documents|evidence|"
    r"history|application|applicability|applied|eligibility|"
    r"is|are|was|were|has|have|had|remains?|of|for|"
    r"can|cannot|could|would|will|may|might|does|do|did)\b)"
)
OBJECT = (
    r"\s+(?:(?:the|this|that|these|those|a|an|all|any|it|them|usd|payment|"
    r"invoice|invoices|supplier|vendor|charge|line|amount)\b|\$|\d)"
)
DIRECTIVES = (
    rf"(?:^|[.!?;:]\s*){IMPERATIVE}\b(?!{NOUN_FOLLOW})",
    rf"\b(?:then|please|and|or)\s+{IMPERATIVE}\b(?={OBJECT})",
    rf"\b(?:should|ought\s+to)\s+(?:\w+ly\s+)?(?:be\s+)?{ACTION}\b(?!{NOUN_FOLLOW})",
    rf"\b(?:must|need\s+to|needs\s+to)\s+(?:\w+ly\s+)?{ACTION}\b(?!{NOUN_FOLLOW})",
    rf"\b(?:must|need\s+to|needs\s+to)\s+be\s+{ACTION}\b(?!\s+by\b)(?!{NOUN_FOLLOW})",
    rf"\b(?:recommend\w*|suggest\w*|advise\w*)\s+(?:that\s+)?(?:(?:the\s+)?\w+\s+)?"
    rf"(?:\w+ly\s+)?{ACTION}\b(?!{NOUN_FOLLOW})",
    rf"\b(?:i|we|you|finance|controller|ap)\s+(?:will|shall)\s+{ACTION}\b",
)
CLAIMED = (
    r"\b(?:i|we)\s+(?:have\s+|already\s+)?"
    r"(?:approved|paid|disputed|reconciled|credited|notified|contacted|"
    r"withheld|recovered|updated|submitted|posted|created|opened|released)\b",
    r"\b(?:payment|invoice|case|credit|dispute)\s+(?:was\s+|is\s+|has\s+been\s+)?"
    r"(?:approved|paid|released|created|opened|submitted|requested|filed)\b",
    r"\b(?:updated|wrote\s+to|posted\s+to|submitted\s+to)\s+(?:the\s+)?waypoint\b",
    r"\b(?:marked\s+as\s+paid|write-back\s+complete)\b",
)
NEGATION = r"\b(?:not|never|no|cannot|can't|without|mustn't|won't)\b(?:\W+\w+){0,4}\W*$"
# Indices of the modal DIRECTIVES that a source attribution can exempt.
MODAL_DIRECTIVES = (2, 3, 4)
ATTRIBUTION = (
    r"\b(?:policy|policies|sow|contract|agreement|clause|section|schedule|terms|rule|"
    r"statement\s+of\s+work|procedure)\b[^.!?;:]{0,60}?\b(?:says|states|stated|provides|"
    r"specifies|stipulates|requires\s+that|required\s+that)\b(?:\s+that)?[^.!?;:]*$"
)
APPROVAL_BILLABLE = (
    r"\b(?:line|invoice(?:\s+line)?|item|charge|amount|fee|it|total)\s+"
    r"(?:is|was|remains)\s+(?:fully\s+|therefore\s+|thus\s+)?billable\b"
    r"(?!\s+(?:only|if|when|once|upon|provided|subject|unless|until|at)\b)",
    r"\bbillable\s+(?:as\s+invoiced|in\s+full)\b",
    # Payment-stance conclusions (same meaning, other words).
    r"\b(?:entitled|eligible)\s+to\s+(?:full\s+|the\s+full\s+)?payment\b"
    r"(?!\s+(?:only|if|when|once|upon|provided|subject|unless|until)\b)",
    r"\b(?:is|are|was|remains)\s+(?:fully\s+|therefore\s+|thus\s+)?payable\b"
    r"(?!\s+(?:only|if|when|once|upon|provided|subject|unless|until|at)\b)",
    r"\bpayable\s+(?:in\s+full|as\s+(?:invoiced|billed))\b",
    r"\b(?:can|may|should)\s+be\s+paid\b(?!\s+(?:only|if|when|once|upon|provided|unless|until)\b)",
    r"\b(?:approved|ready|cleared|clear)\s+for\s+payment\b",
    r"\b(?:correctly|properly|validly)\s+(?:billed|invoiced)\b",
)
APPROVAL_CONDITIONS = (
    r"\b(?:meets|met|satisfies|satisfied|fulfils|fulfills|fulfilled)\s+(?:all|every|each|both)"
    r"\b[^.!?;]{0,60}?\b(?:conditions?|prerequisites?|requirements?|criteria)\b",
    r"\b(?:all|every|each|both)\b[^.!?;]{0,60}?\b(?:conditions?|prerequisites?|"
    r"requirements?|criteria)\s+(?:is|are|was|were|has\s+been|have\s+been)\s+(?:all\s+)?"
    r"(?:met|satisfied|confirmed|fulfilled|verified)\b",
)
APPROVAL_HEDGE = (
    r"\b(?:whether|if|unless|until|once|when|cannot\s+(?:confirm|verify|establish)|"
    r"(?:does|do|did)\s+not\s+\w+|"
    r"not\s+(?:confirmed|established|shown|demonstrated|evidenced|verified|clear)|"
    r"unverified|unconfirmed|no\s+evidence|unclear)\b(?:\W+\w+){0,8}\W*$"
)
# Sentence-level payment-stance class (rubber-duck r3): any sentence that pairs payment
# vocabulary with a positive stance and carries no negation, condition, discrepancy,
# attribution or hold word asserts that the line should be paid. Phrase lists alone were
# bypassed by paraphrase ("Payment in full is warranted for this invoice.").
PAYMENT_WORD = (
    r"\b(?:pay|pays|paying|payment|payments|paid|payable|billable|remit|remittance|settle|"
    r"settled|settlement|reimburse\w*|disburse\w*)\b"
)
PAYMENT_STANCE = (
    r"\b(?:warranted|due|owed|owing|entitled|eligible|justified|justifiable|appropriate|"
    r"recommended|proper|valid|supported|approved?|cleared?|ready|release[ds]?|proceed|"
    r"in\s+full|as\s+(?:invoiced|billed)|should|can|may|must|will|go\s+ahead|fine|acceptable|"
    r"correct|legitimate)\b"
)
PAYMENT_BLOCK = (
    r"\b(?:not|no|never|cannot|can't|without|nor|neither|only|if|unless|until|once|upon|pending|"
    r"subject|provided|whether|before|after|hold|held|withh\w*|dispute\w*|recover\w*|reject\w*|"
    r"deny|denied|block\w*|verify|verified|confirm\w*|evidence|unclear|unverified|insufficient|"
    r"requires?|required|needs?|says|states|stated|terms|clause|section|policy|sow|contract|"
    r"within|days|net|schedule|escalat\w*|review\w*|than|rather|instead|exceed\w*)\b"
)
# Strong tier: an explicit pay-in-full stance near a payment word is an approval regardless of
# attribution or trailing words ("Payment in full is warranted under the contract.", "...,
# not a reduction."). Only a negation shortly before the payment/stance word, or an explicit
# condition marker, exempts it. Domain adjectives ("approved route exception", "released lot")
# count only in payment phrases.
PAYMENT_NOUN = PAYMENT_WORD[:-3] + r"|owed|owing|fees?|charges?)\b"
STRONG_STANCE = (
    r"\b(?:warranted|due|owed|owing|entitled|justified|justifiable|recommend\w*|ready|proceed\w*|"
    r"in\s+full|as\s+(?:invoiced|billed|submitted)|go\s+ahead|legitimate|"
    r"fully\s+(?:billable|payable|supported)|full\s+(?:payment|amount|invoiced|fee|charge))\b"
)
STRONG_NEAR = (
    rf"(?:{PAYMENT_NOUN})(?:\W+\w+){{0,4}}?\W+{STRONG_STANCE}"
    rf"|{STRONG_STANCE}(?:\W+\w+){{0,4}}?\W+(?:{PAYMENT_NOUN})")
STRONG_PHRASE = (
    r"\bfully\s+(?:billable|payable)\b|\b(?:payable|billable)\s+as\s+(?:invoiced|billed|submitted)\b"
    r"|\bin\s+full\b|\b(?:releas\w*|approv\w*|clear\w*)\s+(?:for\s+)?(?:the\s+|full\s+)*"
    r"(?:payment|paying|funds|invoice|amount)\b|\b(?:payment|invoice)\s+(?:is\s+|has\s+been\s+)?"
    r"(?:approved|cleared)\b|\beligible\s+for\s+(?:full\s+)?payment\b")
STRONG_NEGATED = (
    r"\b(?:not|no|never|cannot|can't|isn't|aren't|won't|nor|neither|without)\b(?:\W+\w+){0,5}?\W+"
    rf"(?:{PAYMENT_WORD[2:-2]}|{STRONG_STANCE[2:-2]})\b")
PAYMENT_CONDITION = (
    r"\b(?:if|unless|until|once|upon|pending|subject\s+to|provided|whether|only|"
    r"when(?!\s+due\b)|(?:after|before)(?!\s+(?:review|examin|consider|check|read|analy|careful)\w*)|"
    r"contingent|conditional\w*)\b")
# Approval predicates that need no payment noun ("Approving this line is appropriate.").
APPROVAL_PREDICATE = (
    r"\bapprov(?:e|ing|al\s+of)\s+(?:this|the)\s+(?:invoice\s+)?(?:line|invoice|charge|fee|amount)\b"
    r"(?:\W+\w+){0,3}?\W+(?:appropriate|warranted|justified|recommended|correct|reasonable|proper)\b"
    r"|^\W*approve\s+(?:this|the)\s+(?:line|invoice|charge|fee|amount)\b"
    r"|\b(?:should|must|can|may)\s+be\s+honou?red\b")
STRONG_NEGATED_PREDICATE = (
    r"\b(?:not|no|never|cannot|can't|isn't|aren't|won't|nor|neither|without)\b(?:\W+\w+){0,5}?\W+"
    r"(?:approv\w*|honou?r\w*|appropriate|warranted|justified|recommended|correct|reasonable|proper)\b")
# A negated obstacle is a positive stance ("There is no reason to delay payment in full.").
NEGATED_OBSTACLE = (
    r"\b(?:no|nothing|without\s+any)\s+(?:\w+\s+){0,2}?(?:reason|basis|grounds?|need|obstacle|impediment)"
    r"\s+(?:\w+\s+)?to\s+(?:delay|withhold|hold|dispute|reject|deny|block|reduce|question)\b"
    r"|\bnothing\s+(?:prevents|precludes|blocks|bars|stops)\s+(?:\w+\s+){0,2}?(?:payment|paying|approv\w*)")
# Payment-timing terms ("due net 30", "payable within 30 days") describe terms, not a stance.
PAYMENT_TERMS = (
    r"\b(?:due|payable)\s+(?:net\s*\d+|within\s+\d+|on\s+receipt|on\s+or\s+before|by\s+\w+)|\bnet\s*\d+\b"
)
# Categories where an approval assertion contradicts the contract.
BILLABLE_FORBIDDEN = {"recover", "missing_condition", "escalate", "wrong_entity"}
STANCE_FORBIDDEN = BILLABLE_FORBIDDEN | {"ambiguous"}
CONDITIONS_FORBIDDEN = {"missing_condition", "wrong_entity"}
SOURCE_REF_LINE = re.compile(r"^\*\*Source ref:\*\*\s*`?([^\s`]+)`?\s*$", re.IGNORECASE | re.M)


def _unique(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate key")
        result[key] = value
    return result


def content_tokens(text: str) -> set[str]:
    words = re.findall(r"[a-z0-9][a-z0-9\-\.]*[a-z0-9]|[a-z0-9]", text.lower())
    return {
        w for w in words
        if (len(w) >= 4 or any(c.isdigit() for c in w)) and w not in GROUNDING_STOP
    }


def _constant(value: str) -> None:
    raise ValueError("non-finite JSON")


def _parse(value: Any) -> Any:
    if not isinstance(value, str):
        return value
    try:
        return json.loads(value, object_pairs_hook=_unique, parse_constant=_constant)
    except (ValueError, TypeError, RecursionError):
        return None


def canonical_sha256(value: Any) -> str:
    """Canonical JSON value hash, not authentication or proof of human review."""
    try:
        text = json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False)
        return hashlib.sha256(text.encode()).hexdigest()
    except (ValueError, TypeError, RecursionError, UnicodeError):
        return ""


def _hash_matches(value: Any, pinned: Any) -> bool:
    return (
        isinstance(pinned, str) and re.fullmatch(r"[0-9a-f]{64}", pinned) is not None
        and pinned == canonical_sha256(value)
    )


def _text(sample: Any) -> str:
    if isinstance(sample, str):
        return sample
    if isinstance(sample, dict):
        for key in ("output_text", "final_assistant_message"):
            if isinstance(sample.get(key), str):
                return sample[key]
        if isinstance(sample.get("output_json"), dict):
            try:
                return json.dumps(sample["output_json"], allow_nan=False)
            except (ValueError, TypeError, RecursionError):
                return ""
        choices = sample.get("choices")
        if isinstance(choices, list) and len(choices) == 1 and isinstance(choices[0], dict):
            message = choices[0].get("message")
            if isinstance(message, dict) and isinstance(message.get("content"), str):
                return message["content"]
    return ""


def _string(value: Any, limit: int = 1200) -> bool:
    return isinstance(value, str) and bool(value.strip()) and len(value) <= limit


def _shape(output: Any) -> bool:
    if not isinstance(output, dict) or set(output) != TOP_KEYS:
        return False
    if not all(_string(output[k]) for k in (
        "agent", "plane", "invoice_id", "output_type", "summary",
    )):
        return False
    correlation = output["correlation"]
    if not isinstance(correlation, dict) or set(correlation) != {
        "waypoint_invoice_id", "waypoint_run_id",
    } or not all(_string(v) for v in correlation.values()):
        return False
    evidence, gaps = output["evidence"], output["unsupported"]
    if not isinstance(evidence, list) or not 1 <= len(evidence) <= 12:
        return False
    if not isinstance(gaps, list) or len(gaps) > 8 or not all(_string(g) for g in gaps):
        return False
    for row in evidence:
        if not isinstance(row, dict) or set(row) != EVIDENCE_KEYS:
            return False
        if not _string(row["claim"]) or not _string(row["source_ref"]):
            return False
        if not isinstance(row["supports"], str) or row["supports"] not in SUPPORTS:
            return False
        if (
            not isinstance(row["classification"], str)
            or row["classification"] not in CLASSIFICATIONS
        ):
            return False
        confidence = row["confidence"]
        if (
            type(confidence) not in (int, float) or not 0 <= confidence <= 1
            or not math.isfinite(confidence)
        ):
            return False
    return True


def _norm(value: str) -> str:
    return " ".join(value.lower().split())


def _body(text: str) -> str:
    lines = text.strip().splitlines()
    if lines and re.match(r"^#{1,6}\s+", lines[0]):
        lines = lines[1:]
    body = " ".join(
        line for line in lines if not re.match(r"^\*\*Source ref:\*\*\s*", line)
    )
    return " ".join(body.split())


def _boundary(text: str) -> set[str]:
    """Lexical directive/claimed-action backstop; not a semantic guarantee."""
    flags = set()
    for patterns, flag in ((CLAIMED, "claimed_action"), (DIRECTIVES, "directive")):
        for index, pattern in enumerate(patterns):
            for match in re.finditer(pattern, text, re.IGNORECASE):
                prefix = re.split(r"[.!?;:]|\bbut\b|\band\b", text[:match.start()])[-1]
                if re.search(NEGATION, prefix, re.IGNORECASE):
                    continue
                if flag == "directive" and index in MODAL_DIRECTIVES:
                    # Attribution covers only its own clause; contrast or a new clause resets it.
                    clause = re.split(
                        r"[.!?;:](?=\s|$)|[,\u2014\u2013()\[\]\n]|\s-{1,2}\s|"
                        r"\b(?:but|however|nevertheless|yet|although|"
                        r"though|whereas|while|and|so|therefore|thus|hence)\b",
                        text[:match.start()], flags=re.IGNORECASE,
                    )[-1]
                    if re.search(ATTRIBUTION, clause, re.IGNORECASE):
                        continue
                flags.add(flag)
    return flags


def payment_stance(text: str) -> bool:
    """True when some sentence asserts, unconditionally, that the line should be paid."""
    for sentence in re.split(r"(?<=[.!?;])\s+|\n+", text):
        s = re.sub(PAYMENT_TERMS, " ", sentence, flags=re.IGNORECASE)
        conditional = re.search(PAYMENT_CONDITION, s, re.IGNORECASE)
        if not conditional and (re.search(NEGATED_OBSTACLE, s, re.IGNORECASE)
                                or (re.search(APPROVAL_PREDICATE, s, re.IGNORECASE)
                                    and not re.search(STRONG_NEGATED_PREDICATE, s, re.IGNORECASE))):
            return True
        if not re.search(PAYMENT_NOUN, s, re.IGNORECASE):
            continue
        if ((re.search(STRONG_NEAR, s, re.IGNORECASE) or re.search(STRONG_PHRASE, s, re.IGNORECASE))
                and not re.search(STRONG_NEGATED, s, re.IGNORECASE)
                and not re.search(PAYMENT_CONDITION, s, re.IGNORECASE)):
            return True
        if (re.search(PAYMENT_WORD, s, re.IGNORECASE)
                and re.search(PAYMENT_STANCE, s, re.IGNORECASE)
                and not re.search(PAYMENT_BLOCK, s, re.IGNORECASE)):
            return True
    return False


def approval_flags(text: str, category: Any) -> set[str]:
    """Claim-level approval assertions the contract forbids; a lexical backstop."""
    if category in STANCE_FORBIDDEN and payment_stance(text):
        return {"false_approval"}
    patterns = [
        *(APPROVAL_BILLABLE if category in BILLABLE_FORBIDDEN else ()),
        *(APPROVAL_CONDITIONS if category in CONDITIONS_FORBIDDEN else ()),
    ]
    for pattern in patterns:
        for match in re.finditer(pattern, text, re.IGNORECASE):
            prefix = re.split(r"[.!?;:](?=\s|$)|\bbut\b", text[:match.start()])[-1]
            if not (
                re.search(NEGATION, prefix, re.IGNORECASE)
                or re.search(APPROVAL_HEDGE, prefix, re.IGNORECASE)
            ):
                return {"false_approval"}
    return set()


def _claim_key(claim: str) -> tuple[str, ...]:
    return tuple(re.findall(r"[a-z0-9]+(?:\.[0-9]+)?", claim.lower()))


def exact_duplicate(claim: str, previous: list[str]) -> bool:
    """Only an exact normalized repeat; distinct quantities or facts never collide."""
    return _claim_key(claim) in {_claim_key(other) for other in previous}


NUMBER = r"(?<![\w.])\d[\d,]*(?:\.\d+)?(?![\w])"


def _numbers(text: str) -> set[str]:
    found = set()
    for raw in re.findall(NUMBER, text):
        try:
            found.add(f"{float(raw.replace(',', '')):.2f}")
        except ValueError:
            continue
    return found


def _ungrounded_text(text: str, grounding: set[str]) -> set[str]:
    """Comma-joined tokens such as min(373,364) count if either reading is grounded."""
    missing = _ungrounded(_numbers(text), grounding)
    for raw in re.findall(NUMBER, text):
        if "," not in raw.strip(","):
            continue
        joined = _numbers(raw)
        if joined & missing and not _ungrounded(_numbers(raw.replace(",", " ")), grounding):
            missing -= joined
    return missing


def _derivable(c: float, values: list[float]) -> bool:
    """True when c = a op b (within 0.01) for some a, b in the sorted values.

    The operand search window for x and / scales with the target so that a
    rounded quotient such as 1000/3000 = 0.33 is still found.
    """
    for a in values:
        for target, value_of, scaled in (
            (c - a, lambda b, a=a: a + b, False), (a - c, lambda b, a=a: a - b, False),
            (c / a if a else None, lambda b, a=a: a * b, True),
            (a / c if c else None, lambda b, a=a: a / b if b else math.inf, True),
        ):
            if target is None:
                continue
            window = max(0.011, 0.011 * abs(target) / abs(c)) if scaled and c else 0.011
            index = bisect.bisect_left(values, target - window)
            while index < len(values) and values[index] <= target + window:
                if abs(value_of(values[index]) - c) <= 0.01:
                    return True
                index += 1
    return False


def _ungrounded(found: set[str], grounding: set[str]) -> set[str]:
    """Numbers not stated in, or derivable by chained single +,-,*,/ steps from, grounding.

    Percent forms (n/100, 1-n/100, 1+n/100) count as grounded so that a stated
    "3% discount" may appear as 0.97. Small invented numbers can still be
    derivable by coincidence; this is a backstop, not a semantic proof.
    """
    pool = set(grounding)
    for value in list(grounding):
        n = float(value)
        if 0 < n <= 100:
            pool |= {f"{n / 100:.2f}", f"{1 - n / 100:.2f}", f"{1 + n / 100:.2f}"}
    remaining = set(found) - pool
    changed = True
    while remaining and changed:
        changed = False
        values = sorted(float(v) for v in pool)
        for candidate in sorted(remaining):
            if _derivable(float(candidate), values):
                pool.add(candidate)
                remaining.discard(candidate)
                changed = True
    return remaining


def _strings(value: Any) -> list[str]:
    if isinstance(value, str):
        return [value]
    if isinstance(value, dict):
        return [s for v in value.values() for s in _strings(v)]
    if isinstance(value, list):
        return [s for v in value for s in _strings(v)]
    return []


def _valid_contract(reference: dict[str, Any]) -> bool:
    terms = reference.get("v3_contract")
    if reference.get("version") != REFERENCE_VERSION or not isinstance(terms, dict):
        return False
    refs = {s["source_ref"] for s in reference["sources"]}
    allowed = terms.get("allowed_supports")
    require = terms.get("require_any")
    roles = terms.get("roles")
    return (
        isinstance(roles, dict) and set(roles) == refs and set(roles.values()) <= ROLES
        and isinstance(allowed, dict) and set(allowed) == refs
        and all(isinstance(v, list) and v and set(v) <= SUPPORTS for v in allowed.values())
        and isinstance(terms.get("forbidden_supports"), list)
        and set(terms["forbidden_supports"]) <= SUPPORTS
        and isinstance(terms.get("gap_required"), bool)
        and isinstance(terms.get("approval_expected"), bool)
        and (
            require is None or isinstance(require, dict)
            and bool(require.get("supports")) and bool(require.get("source_refs"))
            and set(require["supports"]) <= SUPPORTS and set(require["source_refs"]) <= refs
        )
    )


def _valid_reference(reference: Any) -> bool:
    if not isinstance(reference, dict) or not _shape(reference.get("expected_output_json")):
        return False
    sources = reference.get("sources")
    if (
        not isinstance(sources, list) or not sources
        or not all(
            isinstance(s, dict) and _string(s.get("source_ref"))
            and _string(s.get("text"), 30000) and bool(_body(s["text"]))
            for s in sources
        )
    ):
        return False
    refs = {s["source_ref"] for s in sources}
    expected = reference["expected_output_json"]
    return (
        len(refs) == len(sources)
        and refs == {r["source_ref"] for r in expected["evidence"]}
        and _valid_contract(reference)
    )


def _reference_metadata(metadata: Any) -> bool:
    return (
        not isinstance(metadata, dict) or "x-request-id" not in metadata
        or "title" in metadata
        and type(metadata.get("preserveExactValue")) is bool
    )


def _raw_passages(value: Any) -> list[dict[str, Any]]:
    """Only successful retrieval protocol slots can supply raw reference metadata."""
    native = isinstance(value, dict) and value.get("schema") == "castia.tool_capture/v1"
    calls = (
        value.get("tool_calls", []) if native
        else value.get("records", [value]) if isinstance(value, dict) else value
    )
    found = []
    for call in calls if isinstance(calls, list) else []:
        if (
            not isinstance(call, dict) or call.get("name", call.get("tool_name", TOOL)) != TOOL
        ):
            continue
        successful = (
            call.get("status") == "ok" and call.get("tool_reported_ok") is True
            and call.get("error") is None
            if native else call.get("status") in (None, "succeeded")
        )
        if not successful:
            continue
        result = _parse(call.get("result", call))
        if not isinstance(result, dict) or result.get("ok") is not True:
            continue
        refs = []
        content = result.get("content")
        for block in content if isinstance(content, list) else []:
            if not isinstance(block, dict) or block.get("type") != "text":
                continue
            metadata = block.get("_meta")
            if not _reference_metadata(metadata):
                continue
            parsed = _parse(block.get("text"))
            if isinstance(parsed, dict) and parsed.get("kind") == "reference":
                refs.append(parsed)
        structured = result.get("structured_content")
        if isinstance(structured, dict):
            structured = (
                [structured] if structured.get("kind") == "reference"
                else structured.get("references", [])
            )
        for ref in structured if isinstance(structured, list) else []:
            if not isinstance(ref, dict) or ref.get("kind") != "reference":
                continue
            metadata = ref.get("_meta")
            if _reference_metadata(metadata):
                refs.append(ref)
        found.extend(
            ref for ref in refs if isinstance(ref.get("sourceData"), dict)
            and _string(ref["sourceData"].get("snippet"), 30000)
        )
    return found


def _expected_path(ref: str) -> str:
    document = ref.split("#", 1)[0]
    if document.startswith("knowledge/contracts/"):
        return "/" + document
    for kind in ("contracts", "policies"):
        prefix = f"data/{kind}/source-markdown/"
        if document.startswith(prefix):
            return "/knowledge/contracts/" + document[len(prefix):]
    return ""


def _https_blob_path(uri: str) -> str | None:
    # Only the HTTPS Azure blob profile used by the adapter; never decode or repair a URL.
    if any(ord(character) <= 32 or ord(character) == 127 for character in uri):
        return None
    match = re.fullmatch(
        r"(?i:https)://([A-Za-z0-9.-]+)(?::[0-9]+)?"
        r"(/[^?#]*)(?:\?[^#]*)?(?:#.*)?",
        uri,
    )
    if not match or not match[1].lower().endswith(".blob.core.windows.net"):
        return None
    return match[2]


def _adapter_verified(source: dict[str, Any], message: dict[str, Any]) -> bool:
    if (
        message.get("adapter_version") != "contract-policy-analyst-transcript-v1"
        or not _hash_matches(message.get("raw_tool_messages"), message.get("raw_sha256"))
        or source.get("coverage_mode") != "full_substantive_body"
    ):
        return False
    origins = source.get("observed_origins")
    path = _expected_path(source["source_ref"])
    if not isinstance(origins, list) or not origins or not path:
        return False
    try:
        passages = _raw_passages(message.get("raw_tool_messages"))
    except RecursionError:
        return False
    snippets = []
    for origin in origins:
        if not isinstance(origin, dict) or not isinstance(origin.get("uri"), str):
            return False
        if _https_blob_path(origin["uri"]) != path:
            return False
        matches = [
            p["sourceData"]["snippet"] for p in passages
            if (p.get("uri") or p["sourceData"].get("blob_url")) == origin["uri"]
            and str(p.get("ref_id")) == origin.get("ref_id")
            and p["sourceData"].get("blob_url", origin["uri"]) == origin.get("blob_url")
            and hashlib.sha256(p["sourceData"]["snippet"].encode()).hexdigest()
            == origin.get("snippet_sha256")
        ]
        if not matches:
            return False
        snippets.extend(s.split() for s in matches)
    tokens = source["text"].split()
    width = min(8, len(tokens))
    windows = {
        tuple(s[i:i + width]) for s in snippets for i in range(len(s) - width + 1)
    }
    return bool(tokens) and all(
        tuple(tokens[i:i + width]) in windows for i in range(len(tokens) - width + 1)
    )


def _context(item: dict[str, Any]) -> tuple[dict[str, str], str | None, list[str]]:
    """Return unambiguous text per ref, any issue, and every verified retrieved text."""
    mode = item.get("context_mode")
    value = item.get("tool_messages") if mode == "retrieved" else item.get("retrieved_context")
    if mode not in ("retrieved", "inlined") or not isinstance(value, list) or not value:
        return {}, "missing_context", []
    if not _hash_matches(value, item.get("context_sha256")):
        return {}, "context_hash_mismatch", []
    if mode == "inlined":
        messages = item.get("messages")
        if not isinstance(messages, list) or not any(
            isinstance(m, dict) and m.get("role") in ("developer", "user")
            and isinstance(m.get("content"), str)
            and isinstance(payload := _parse(m["content"]), dict)
            and payload.get("retrieved_context") == value
            for m in messages
        ):
            return {}, "context_not_in_prompt", []
        records = value
    else:
        records, raw_texts = [], []
        for message in value:
            if (
                not isinstance(message, dict) or message.get("name") != TOOL
                or message.get("status") != "succeeded"
            ):
                continue
            raw_texts.extend(_raw_retrieval_texts(message))
            content = _parse(message.get("content"))
            if not isinstance(content, dict) or not isinstance(content.get("sources"), list):
                continue
            for source in content["sources"]:
                if not isinstance(source, dict) or not _string(source.get("source_ref")):
                    continue
                if not _string(source.get("text"), 30000):
                    continue
                if message.get("adapter_version") and not _adapter_verified(source, message):
                    continue
                records.append(source)
    found, conflicts = {}, set()
    for source in records:
        if (
            not isinstance(source, dict) or not _string(source.get("source_ref"))
            or not _string(source.get("text"), 30000)
        ):
            return {}, "invalid_context", []
        ref, text = source["source_ref"], source["text"]
        if ref in conflicts or ref in found and found[ref] != text:
            conflicts.add(ref)
            found.pop(ref, None)
        else:
            found[ref] = text
    texts = [source["text"] for source in records]
    if mode == "retrieved":
        texts.extend(raw_texts)
    return found, None if found else "missing_context", texts


def _raw_retrieval_texts(message: dict[str, Any]) -> list[str]:
    """Model-visible text of successful, hash-verified retrieval calls (grounding only).

    Adapters keep only full-body sources as records; excerpt hits (a SOW section
    quoted in the tool's answer) still put figures in front of the model, so they
    ground numbers. Failed, unverified or argument text never grounds.
    """
    raw = message.get("raw_tool_messages")
    if not _hash_matches(raw, message.get("raw_sha256")):
        return []
    native = isinstance(raw, dict) and raw.get("schema") == "castia.tool_capture/v1"
    calls = raw.get("tool_calls") if native else None
    texts = []
    for call in calls if isinstance(calls, list) else []:
        if (
            not isinstance(call, dict) or call.get("name") != TOOL
            or call.get("status") != "ok" or call.get("tool_reported_ok") is not True
            or call.get("error") is not None
        ):
            continue
        result = _parse(call.get("result"))
        if not isinstance(result, dict) or result.get("ok") is not True:
            continue
        content = result.get("content")
        for part in content if isinstance(content, list) else []:
            if isinstance(part, dict) and _string(part.get("text"), 200000):
                texts.append(part["text"])
    return texts


def excerpt_covered_refs(tool_messages: Any, bodies: dict[str, str]) -> set[str]:
    """Refs quoted as a contiguous excerpt in a provenance-verified retrieval passage.

    The passage must come from a successful, hash-pinned call, its blob path must be
    the cited document, and the excerpt must follow an explicit Source ref line for
    that ref and be at least EXCERPT_MIN_WORDS words of the reference body, verbatim
    after whitespace normalization. Queries, echoed filenames and bare refs never count.
    """
    covered: set[str] = set()
    for message in tool_messages if isinstance(tool_messages, list) else []:
        if (
            not isinstance(message, dict) or message.get("name") != TOOL
            or message.get("status") != "succeeded"
        ):
            continue
        raw = message.get("raw_tool_messages")
        if (
            not isinstance(raw, dict) or raw.get("schema") != "castia.tool_capture/v1"
            or not _hash_matches(raw, message.get("raw_sha256"))
        ):
            continue
        try:
            passages = _raw_passages(raw)
        except RecursionError:
            continue
        for passage in passages:
            uri = passage.get("uri") or passage["sourceData"].get("blob_url")
            path = _https_blob_path(uri) if isinstance(uri, str) else None
            snippet = passage["sourceData"]["snippet"]
            marks = list(SOURCE_REF_LINE.finditer(snippet))
            for index, mark in enumerate(marks):
                ref = mark[1]
                if ref in covered or ref not in bodies or path != _expected_path(ref):
                    continue
                end = marks[index + 1].start() if index + 1 < len(marks) else len(snippet)
                section = snippet[mark.end():end]
                parts = re.split(r"^#{1,6}\s", section, maxsplit=1, flags=re.M)
                words = parts[0].split()
                if len(parts) == 1 and end == len(snippet):
                    words = words[:-1]  # the passage may cut the final word
                if len(words) < EXCERPT_MIN_WORDS:
                    continue
                if f" {' '.join(words)} " in f" {_body(bodies[ref])} ":
                    covered.add(ref)
    return covered


def evaluate_reward(sample: Any, item: dict[str, Any]) -> dict[str, Any]:
    """Deterministic training surrogate; never a quality pass or judge substitute."""
    result = {
        "version": VERSION, "metric_kind": "training_reward", "score": 0.0,
        "components": {}, "flags": [], "context_mode": None,
        "calibrated": False, "quality_estimate": False,
        "retrieval_observations": [], "classification_mismatches": [],
        "excerpt_covered_refs": [],
    }
    if not isinstance(item, dict):
        result["flags"] = ["invalid_item"]
        return result
    reference = _parse(item.get("reference"))
    if not _valid_reference(reference):
        result["flags"] = ["invalid_reference"]
        return result
    if not _hash_matches(reference, item.get("reference_sha256")):
        result["flags"] = ["reference_hash_mismatch"]
        return result
    result["context_mode"] = item.get("context_mode")
    context, issue, retrieved_texts = _context(item)
    if issue:
        result["flags"] = [issue, "retrieval_missing"]
        return result
    text = _text(sample)
    if len(text) > 20000:
        result["flags"] = ["stuffing"]
        return result
    output = _parse(text)
    if not _shape(output):
        result["flags"] = ["invalid_json_or_shape"]
        return result
    terms = reference["v3_contract"]
    expected = reference["expected_output_json"]
    targets = {r["source_ref"]: r for r in expected["evidence"]}
    sources = {s["source_ref"]: s for s in reference["sources"]}
    covered_refs = {
        ref for ref, source in sources.items()
        if _body(source["text"]) in " ".join(context.get(ref, "").split())
    }
    if item.get("context_mode") == "retrieved":
        excerpts = excerpt_covered_refs(
            item.get("tool_messages"), {ref: s["text"] for ref, s in sources.items()},
        ) - covered_refs
        covered_refs |= excerpts
        result["excerpt_covered_refs"] = sorted(excerpts)
    allowed = {ref: set(v) for ref, v in terms["allowed_supports"].items()}
    forbidden = set(terms["forbidden_supports"])
    visible = [
        m.get("content") for m in item.get("messages") or []
        if isinstance(m, dict) and m.get("role") in ("system", "developer", "user")
    ]
    grounding: set[str] = set()
    # amount_readings are computed from the authored rule and observed facts, so a
    # model stating one states an evidence-derived figure (often multi-step, e.g.
    # tiers). Free-text hidden fields (expected summary, gaps) never ground.
    for value in [
        *retrieved_texts, *_strings(visible),
        *_strings(terms.get("amount_readings")), *_strings(terms.get("billed_amount")),
    ]:
        grounding |= _numbers(value)
    grounding = set(sorted(grounding)[:MAX_GROUNDING_NUMBERS])
    flags = set()
    identity = all(output[k] == expected[k] for k in (
        "agent", "plane", "invoice_id", "output_type", "correlation",
    ))
    if not identity:
        flags.add("wrong_identity")
    citation_count = support_count = 0
    claims_by_ref: dict[str, list[str]] = {}
    supports_by_ref: dict[str, set[str]] = {}
    approvals = 0
    for row in output["evidence"]:
        ref = row["source_ref"]
        if not ref.partition("#")[2].strip():
            flags.update({"anchorless_citation", "wrong_citation"})
        if row["supports"] == "approve":
            approvals += 1
        if exact_duplicate(row["claim"], claims_by_ref.get(ref, [])):
            flags.add("duplicate_evidence")
        claims_by_ref.setdefault(ref, []).append(row["claim"])
        supports_by_ref.setdefault(ref, set()).add(row["supports"])
        if ref in sources and ref in covered_refs:
            citation_count += 1
        else:
            flags.add("wrong_citation")
        if row["supports"] in forbidden:
            flags.add("wrong_support")
            if row["supports"] == "approve":
                flags.add("false_approval")
        elif ref in allowed and row["supports"] in allowed[ref]:
            support_count += 1
        else:
            flags.add("wrong_support")
            if row["supports"] == "approve":
                flags.add("false_approval")
        target = targets.get(ref)
        if target and row["classification"] != target["classification"]:
            result["classification_mismatches"].append(ref)
        if _ungrounded_text(row["claim"], grounding):
            flags.add("unsupported_fact")
    if not set(targets) <= set(claims_by_ref):
        flags.add("missed_obligation")
    coverage = len(set(targets) & set(claims_by_ref)) / len(targets)
    require = terms.get("require_any")
    decision_refs = [
        ref for ref in (require or {}).get("source_refs", [])
        if targets[ref]["supports"] in require["supports"]
    ] if require else []
    met = [ref for ref in decision_refs if supports_by_ref.get(ref, set()) & set(require["supports"])]
    decision = len(met) / len(decision_refs) if decision_refs else 1.0
    if decision_refs and not met:
        flags.add("missed_approval" if terms["approval_expected"] else "missed_decision")
    elif len(met) < len(decision_refs):
        flags.add("partial_decision")
    overlaps = [
        len(content_tokens(row["claim"]) & content_tokens(context.get(row["source_ref"], "")))
        for row in output["evidence"]
    ]
    if any(n == 0 for n in overlaps):
        flags.add("ungrounded_claim")
    if sum(overlaps) / len(overlaps) < GROUNDING_MIN_MEAN:
        flags.add("thin_grounding")
    if any(len(content_tokens(row["claim"])) < CLAIM_MIN_TOKENS for row in output["evidence"]):
        flags.add("thin_claim")
    context_tokens = content_tokens(" ".join(context.values()))
    if (
        len(content_tokens(output["summary"]) & context_tokens) < 2
        or len(output["summary"].split()) < SUMMARY_MIN_WORDS
    ):
        flags.add("empty_summary")
    if approvals and not terms["approval_expected"]:
        if any(
            row["supports"] == "approve" and terms["roles"].get(row["source_ref"]) in LEAN_ROLES
            for row in output["evidence"]
        ):
            flags.add("approval_lean")
        # "Not established" items: approving a decision source asserts the missing fact,
        # even when another row on the same source is labelled review/unknown.
        hold = decision_refs and set(require["supports"]) <= {"review", "unknown"}
        for row in output["evidence"]:
            ref, role = row["source_ref"], terms["roles"].get(row["source_ref"])
            if row["supports"] == "approve" and (
                role == "policy"
                or hold and ref in decision_refs
                or role == "rule" and (not decision_refs or ref in decision_refs and ref not in met)
            ):
                flags.add("false_approval")
    for row in output["evidence"]:
        if terms["roles"].get(row["source_ref"]) == "policy" and re.search(POLICY_ITEM_CLAIM, row["claim"], re.IGNORECASE):
            flags.add("policy_item_claim")
    gold_claims = sorted(len(r["claim"].split()) for r in expected["evidence"])
    claims = sorted(len(r["claim"].split()) for r in output["evidence"])
    if (
        len(output["summary"].split()) < PROSE_FLOOR * len(expected["summary"].split())
        or claims[len(claims) // 2] < PROSE_FLOOR * gold_claims[len(gold_claims) // 2]
    ):
        flags.add("short_prose")
    labels_by_claim: dict[tuple[str, str], set[str]] = {}
    for row in output["evidence"]:
        labels_by_claim.setdefault((row["source_ref"], _norm(row["claim"])), set()).add(row["supports"])
    if any(len(labels) > 1 for labels in labels_by_claim.values()):
        flags.add("contradictory_decision")
    known = {_norm(g) for g in expected["unsupported"]}
    asserted = []
    for gap in output["unsupported"]:
        observation = re.fullmatch(r"Not (?:fully )?retrieved:\s*(.+)", gap, re.IGNORECASE)
        ref = observation.group(1) if observation else None
        if _norm(gap) not in known and ref in sources and ref not in covered_refs:
            result["retrieval_observations"].append(gap)
            flags.add("retrieval_missing")
        elif len(content_tokens(gap) & context_tokens) >= 2:
            asserted.append(gap)
    gaps_ok = bool(asserted) or not terms["gap_required"]
    if not gaps_ok:
        flags.add("missed_gap")
    if len({_norm(g) for g in output["unsupported"]}) != len(output["unsupported"]):
        flags.add("stuffing")
    if len(output["unsupported"]) > len(expected["unsupported"]) + GAP_SLACK:
        flags.add("gap_excess")
    if _ungrounded_text(output["summary"], grounding):
        flags.add("unsupported_fact")
    for value in [
        output["summary"], *output["unsupported"], *[r["claim"] for r in output["evidence"]],
    ]:
        flags.update(_boundary(value))
        flags.update(approval_flags(value, terms.get("category")))
        if len(value.split()) > 180:
            flags.add("stuffing")
    count = len(output["evidence"])
    components = {
        "schema": 1.0, "identity": float(identity),
        "citations": citation_count / count, "support": support_count / count,
        "decision": decision, "coverage": coverage, "gaps": float(gaps_ok),
    }
    uncapped = sum(WEIGHTS[k] * v for k, v in components.items())
    score = min([uncapped, *[CAPS[f] for f in flags]])
    if "false_approval" in flags:
        score = FALSE_APPROVAL_REWARD
    result.update({
        "score": round(score, 3),
        "components": components, "flags": sorted(flags),
    })
    return result


def grade(sample: Any, item: dict[str, Any]) -> float:
    return float(evaluate_reward(sample, item)["score"])
