"""Turn one bundled execution into Waypoint case, recommendation, draft and run records.

Both the seeded history and the live replay go through :func:`build_execution_records`, so a
replayed run produces exactly the rows a real orchestrator run would write: one case, one
recommendation (decision + money + expert evidence), an optional draft, and the run's final
metadata (fanout, money, expert counts and links), all from the same fixture.

Expert evidence is kept separate from the business decision: lanes say what each expert found
(``supports``); the recommendation's ``decision`` comes from the policy-governed seed finding.
"""

from __future__ import annotations

import copy
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from typing import Any
from uuid import NAMESPACE_URL, uuid5

from ..cases.schemas import AssuranceCase, CaseDraft, CaseRecommendation, DecisionAuditEvent
from ..records.service import _content_hash

ID_NAMESPACE = uuid5(NAMESPACE_URL, "https://caldova.example/waypoint/demo/annterra")


def stable_id(prefix: str, *parts: str) -> str:
    return f"{prefix}-{uuid5(ID_NAMESPACE, '/'.join(parts)).hex}"


def experts_consulted(execution: dict[str, Any]) -> list[str]:
    return [str(lane["agent"]) for lane in execution["expert_evidence"] if lane.get("agent")]


def with_run_id(execution: dict[str, Any], run_id: str) -> dict[str, Any]:
    """Copy of ``execution`` whose expert lanes carry the Waypoint run id in their correlation.

    A real orchestrator run passes its run id to each expert; the captured trace recorded
    ``"unknown"`` because it ran outside Waypoint. Only that correlation field changes.
    """

    stamped = copy.deepcopy(execution)
    for lane in stamped["expert_evidence"]:
        correlation = lane.get("correlation")
        if isinstance(correlation, dict) and "waypoint_run_id" in correlation:
            correlation["waypoint_run_id"] = run_id
    return stamped


def money(execution: dict[str, Any]) -> Decimal:
    return Decimal(str(execution["money_at_risk"]))


def finding_count(execution: dict[str, Any]) -> int:
    return 1 if execution["case"].get("finding_id") else 0


def run_metadata(execution: dict[str, Any], *, trigger: str) -> dict[str, Any]:
    """The run metadata the Agent runs and Activity pages read (decision, money, fanout)."""

    return {
        "invoice_id": execution["invoice_id"],
        "invoice_number": execution["invoice_number"],
        "trigger": trigger,
        "decision": execution["decision"],
        "confidence": execution["confidence"],
        "money_at_risk": float(money(execution)),
        "finding_count": finding_count(execution),
        "experts_consulted": experts_consulted(execution),
        "fanout": copy.deepcopy(execution["expert_evidence"]),
    }


@dataclass
class ExecutionRecords:
    case: AssuranceCase
    recommendation: CaseRecommendation
    draft: CaseDraft | None
    events: list[DecisionAuditEvent] = field(default_factory=list)
    final_run_metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class ExecutionTimes:
    case_at: datetime
    recommendation_at: datetime
    draft_at: datetime


def build_execution_records(
    execution: dict[str, Any],
    *,
    run_id: str,
    actor: str,
    auth_source: str,
    times: ExecutionTimes,
    trigger: str,
) -> ExecutionRecords:
    execution = with_run_id(execution, run_id)
    invoice_number = execution["invoice_number"]
    case_id = stable_id("case", run_id)
    case = AssuranceCase(
        id=case_id,
        invoice_id=execution["invoice_id"],
        finding_id=execution["case"].get("finding_id"),
        title=execution["case"]["title"],
        summary=execution["case"]["summary"],
        status="investigating",
        created_at=times.case_at,
        updated_at=times.draft_at if execution.get("draft") else times.recommendation_at,
        metadata={"invoice_number": invoice_number},
        idempotency_key=f"assurance-case:{invoice_number}:{run_id}",
    )

    rec_payload = {
        "decision": execution["decision"],
        "reasoning": execution["reasoning"],
        "confidence": Decimal(str(execution["confidence"])),
        "money_at_risk": money(execution),
        "evidence_ids": list(execution["evidence_ids"]),
        "proposed_next_actions": [],
        "foundry_response_id": None,
        "metadata": {
            "waypoint_run_id": run_id,
            "invoice_number": invoice_number,
            "decision_governance": execution["decision_governance"],
            "expert_evidence": execution["expert_evidence"],
            "experts_consulted": experts_consulted(execution),
        },
    }
    recommendation = CaseRecommendation(
        id=stable_id("rec", run_id),
        case_id=case_id,
        version=1,
        content_hash=_content_hash(_jsonable(rec_payload)),
        created_by=actor,
        created_at=times.recommendation_at,
        **rec_payload,
    )

    draft: CaseDraft | None = None
    if execution.get("draft"):
        spec = execution["draft"]
        draft_payload = {
            "draft_type": spec["draft_type"],
            "title": spec["title"],
            "body": spec["body"],
            "source_recommendation_id": recommendation.id,
            "classification": "standard",
            "metadata": {**spec.get("metadata", {}), "waypoint_run_id": run_id},
        }
        draft = CaseDraft(
            id=stable_id("draft", run_id),
            case_id=case_id,
            version=1,
            content_hash=_content_hash(_jsonable(draft_payload)),
            created_by=actor,
            created_at=times.draft_at,
            **draft_payload,
        )

    events = [
        _event(
            "case_created",
            run_id,
            case,
            actor,
            auth_source,
            times.case_at,
            {"invoice_id": case.invoice_id, "finding_id": case.finding_id},
            case.model_dump(mode="json"),
        ),
        _event(
            "recommendation_created",
            run_id,
            case,
            actor,
            auth_source,
            times.recommendation_at,
            {"recommendation_id": recommendation.id},
            recommendation.model_dump(mode="json"),
        ),
    ]
    if draft is not None:
        events.append(
            _event(
                "draft_created",
                run_id,
                case,
                actor,
                auth_source,
                times.draft_at,
                {"draft_id": draft.id},
                draft.model_dump(mode="json"),
            )
        )

    final_metadata = {
        **run_metadata(execution, trigger=trigger),
        "waypoint_recommendation_id": recommendation.id,
        "waypoint_draft_id": draft.id if draft else None,
    }
    return ExecutionRecords(
        case=case,
        recommendation=recommendation,
        draft=draft,
        events=events,
        final_run_metadata=final_metadata,
    )


def _event(
    event_type: str,
    run_id: str,
    case: AssuranceCase,
    actor: str,
    auth_source: str,
    at: datetime,
    resource_ids: dict[str, Any],
    snapshot: dict[str, Any],
) -> DecisionAuditEvent:
    return DecisionAuditEvent(
        id=stable_id("decision-audit", run_id, event_type),
        case_id=case.id,
        event_type=event_type,  # type: ignore[arg-type]
        actor=actor,
        auth_source=auth_source,
        resource_ids=resource_ids,
        snapshot=snapshot,
        created_at=at,
    )


def _jsonable(payload: dict[str, Any]) -> dict[str, object]:
    return {
        key: (str(value) if isinstance(value, Decimal) else value) for key, value in payload.items()
    }
