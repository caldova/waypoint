"""Lifespan-owned runtime for offline demo mode.

Owns the in-memory repository, the verified bundle, the pinned business clock, the local document
resolver and the replay tasks. ``reset()`` cancels replay tasks and reloads the same seed and
history, so every reset produces identical rows (ids and timestamps relative to the anchor).
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import time
from collections.abc import Iterator
from datetime import datetime, timedelta
from typing import Any

from ...common import clock
from ...common.repository import InMemoryWaypointRepository
from ..records.schemas import LedgerfieldSeedImport
from ..records.service import WaypointService
from ..runs.schemas import AgentRun, AgentRunUpdate
from ..runs.service import RunsService
from .bundle import DemoBundle
from .documents import LocalDocumentClient
from .records import (
    ExecutionTimes,
    build_execution_records,
    run_metadata,
    stable_id,
    with_run_id,
)

logger = logging.getLogger(__name__)

HISTORY_TRIGGER = "waypoint-batch"
LIVE_TRIGGER = "waypoint-user"

# Fractions of the replay length at which each phase lands.
PHASE_RUNNING = 0.19
PHASE_LANES = (0.44, 0.69)
PHASE_RECORDS = 0.875


class DemoClock:
    """Business time pinned to the bundle anchor, advancing with real elapsed time."""

    def __init__(self, anchor: datetime) -> None:
        self.anchor = anchor
        self._started = time.monotonic()
        self._frozen: datetime | None = None

    def now(self) -> datetime:
        if self._frozen is not None:
            return self._frozen
        return self.anchor + timedelta(seconds=time.monotonic() - self._started)

    def reanchor(self) -> None:
        self._started = time.monotonic()

    @contextlib.contextmanager
    def frozen(self, at: datetime) -> Iterator[None]:
        previous = self._frozen
        self._frozen = at
        try:
            yield
        finally:
            self._frozen = previous


class DemoRuntime:
    def __init__(self, bundle: DemoBundle, *, run_seconds: float = 16.0) -> None:
        self.bundle = bundle
        self.run_seconds = run_seconds
        self.repository = InMemoryWaypointRepository()
        self.documents = LocalDocumentClient(bundle.repo_root, bundle.documents)
        self.clock = DemoClock(bundle.anchor)
        self.generation = 0
        self._lock = asyncio.Lock()
        self._tasks: dict[str, asyncio.Task[None]] = {}

    @property
    def identity(self) -> dict[str, str]:
        return self.bundle.identity

    # -- lifecycle -----------------------------------------------------------------------------

    async def start(self) -> None:
        clock.set_clock_source(self.clock.now)
        await self.reset()

    async def stop(self) -> None:
        await self._cancel_tasks()
        clock.set_clock_source(None)

    async def reset(self) -> dict[str, Any]:
        async with self._lock:
            await self._cancel_tasks()
            self.repository = InMemoryWaypointRepository()
            self.clock.reanchor()
            with self.clock.frozen(self.bundle.anchor):
                await self._seed()
            self.generation += 1
            status = self.status()
            logger.warning(
                "DEMO MODE reset: generation=%s runs=%s cases=%s",
                self.generation,
                status["counts"]["agent_runs"],
                status["counts"]["cases"],
            )
            return status

    def status(self) -> dict[str, Any]:
        repo = self.repository
        return {
            "demo_mode": True,
            "generation": self.generation,
            "manifest_sha256": self.bundle.manifest_sha256,
            "anchor": self.bundle.anchor.isoformat(),
            "now": self.clock.now().isoformat(),
            "identity": self.identity,
            "active_replays": sorted(self._tasks),
            "counts": {
                "invoices": len(repo.invoices),
                "agent_runs": len(repo.agent_runs),
                "cases": len(repo.assurance_cases),
                "recommendations": len(repo.case_recommendations),
                "drafts": len(repo.case_drafts),
                "documents": len(self.bundle.documents),
            },
        }

    async def _cancel_tasks(self) -> None:
        tasks = list(self._tasks.values())
        self._tasks.clear()
        for task in tasks:
            task.cancel()
        for task in tasks:
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await task

    # -- seeding -------------------------------------------------------------------------------

    async def _seed(self) -> None:
        seed = LedgerfieldSeedImport.model_validate(json.loads(json.dumps(self.bundle.seed)))
        await WaypointService(self.repository).import_ledgerfield_seed(seed)
        anchor = self.bundle.anchor
        for execution in self.bundle.history:
            started = anchor - timedelta(minutes=int(execution["started_minutes_before_anchor"]))
            duration = timedelta(seconds=int(execution["duration_seconds"]))
            run_id = stable_id("run", "history", execution["invoice_number"])
            records = build_execution_records(
                execution,
                run_id=run_id,
                actor=self.bundle.orchestrator_agent,
                auth_source="managed-identity",
                times=_times(started, duration),
                trigger=HISTORY_TRIGGER,
            )
            await self._save_records(records)
            await self.repository.create_agent_run(
                AgentRun(
                    id=run_id,
                    case_id=records.case.id,
                    name=f"assurance:{execution['invoice_number']}",
                    status="completed",
                    foundry_agent_name=self.bundle.orchestrator_agent,
                    summary=execution["run_summary"],
                    created_by=self.bundle.orchestrator_agent,
                    created_at=started,
                    updated_at=started + duration,
                    metadata=records.final_run_metadata,
                    idempotency_key=f"batch-trigger:{execution['invoice_number']}",
                )
            )

    async def _save_records(self, records: Any) -> None:
        await self.repository.save_case(records.case)
        await self.repository.save_case_recommendation(records.recommendation)
        if records.draft is not None:
            await self.repository.save_case_draft(records.draft)
        for event in records.events:
            await self.repository.save_decision_audit_event(event)

    # -- live replay ---------------------------------------------------------------------------

    def has_execution(self, invoice_id: str) -> bool:
        return self.bundle.execution_for(invoice_id) is not None

    def schedule_replay(self, run: AgentRun, *, actor: str, auth_source: str) -> None:
        invoice_id = str(run.metadata.get("invoice_id"))
        execution = self.bundle.execution_for(invoice_id)
        if execution is None:
            raise LookupError(f"No bundled execution for invoice '{invoice_id}'.")
        generation = self.generation
        task = asyncio.create_task(
            self._replay(run.id, execution, actor=actor, auth_source=auth_source, gen=generation),
            name=f"demo-replay:{run.id}",
        )
        self._tasks[run.id] = task
        task.add_done_callback(lambda _t, run_id=run.id: self._tasks.pop(run_id, None))

    async def _replay(
        self,
        run_id: str,
        execution: dict[str, Any],
        *,
        actor: str,
        auth_source: str,
        gen: int,
    ) -> None:
        runs = RunsService(self.repository)
        total = self.run_seconds
        elapsed = 0.0

        async def until(fraction: float) -> None:
            nonlocal elapsed
            target = total * fraction
            if target > elapsed:
                await asyncio.sleep(target - elapsed)
                elapsed = target
            if gen != self.generation:
                raise asyncio.CancelledError

        base = run_metadata(with_run_id(execution, run_id), trigger=LIVE_TRIGGER)
        lanes = base.pop("fanout")
        pending_lanes = [{"agent": lane["agent"], "plane": lane["plane"]} for lane in lanes]

        await until(PHASE_RUNNING)
        running_meta = {
            key: base[key]
            for key in (
                "invoice_id",
                "invoice_number",
                "trigger",
                "money_at_risk",
                "finding_count",
                "experts_consulted",
            )
        }
        await runs.update_agent_run(
            run_id,
            AgentRunUpdate(
                status="running",
                summary=f"Consulting {len(lanes)} experts on {execution['invoice_number']}.",
                metadata={**running_meta, "fanout": pending_lanes},
            ),
        )
        for index, fraction in enumerate(PHASE_LANES[: len(lanes)]):
            await until(fraction)
            filled = [*lanes[: index + 1], *pending_lanes[index + 1 :]]
            await runs.update_agent_run(
                run_id, AgentRunUpdate(metadata={**running_meta, "fanout": filled})
            )

        await until(PHASE_RECORDS)
        now = self.clock.now()
        records = build_execution_records(
            execution,
            run_id=run_id,
            actor=actor,
            auth_source=auth_source,
            times=ExecutionTimes(case_at=now, recommendation_at=now, draft_at=now),
            trigger=LIVE_TRIGGER,
        )
        await self._save_records(records)
        existing = await self.repository.get_agent_run(run_id)
        if existing is not None:
            await self.repository.update_agent_run(
                existing.model_copy(update={"case_id": records.case.id})
            )

        await until(1.0)
        await runs.update_agent_run(
            run_id,
            AgentRunUpdate(
                status="completed",
                summary=execution["run_summary"],
                metadata=records.final_run_metadata,
            ),
        )


def _times(started: datetime, duration: timedelta) -> ExecutionTimes:
    return ExecutionTimes(
        case_at=started + duration * 0.55,
        recommendation_at=started + duration * 0.75,
        draft_at=started + duration * 0.85,
    )


_runtime: DemoRuntime | None = None


def get_demo_runtime() -> DemoRuntime | None:
    return _runtime


def set_demo_runtime(runtime: DemoRuntime | None) -> None:
    global _runtime
    _runtime = runtime
