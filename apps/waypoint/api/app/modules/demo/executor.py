"""Demo executor at the assurance-service boundary.

Selected only when ``settings.demo_mode`` is on. It reserves the run exactly like the hosted
path, then hands it to the demo runtime, which replays the bundled execution (case,
recommendation with expert evidence, Finance draft) and finalizes the run. It makes no Foundry
or network calls.
"""

from __future__ import annotations

from uuid import uuid4

from ...common.repository import WaypointRepository
from ...common.settings import Settings
from ...common.tracer import trace
from ..assurance_runs.schemas import AssuranceRunTriggerResult
from ..assurance_runs.service import (
    AssuranceRunsService,
    AssuranceTriggerUnavailableError,
    InvoiceNotFoundError,
)
from ..runs.schemas import AgentRunCreate
from .runtime import LIVE_TRIGGER, DemoRuntime


class DemoAssuranceRunsService(AssuranceRunsService):
    def __init__(
        self,
        repository: WaypointRepository,
        settings: Settings,
        runtime: DemoRuntime,
    ) -> None:
        super().__init__(repository, settings, foundry_client=None)  # type: ignore[arg-type]
        self.runtime = runtime

    @trace
    async def trigger(self, *, invoice_id: str, actor: str) -> AssuranceRunTriggerResult:
        invoice = await self.repository.get_invoice_detail(invoice_id)
        if invoice is None:
            raise InvoiceNotFoundError(f"Invoice '{invoice_id}' not found.")
        if not self.runtime.has_execution(invoice_id):
            raise AssuranceTriggerUnavailableError(
                f"No recorded assurance review is available for invoice '{invoice_id}'."
            )

        run, created = await self.runs.create_or_reuse_agent_run(
            AgentRunCreate(
                name=f"assurance:{invoice_id}",
                status="pending",
                summary=f"Invoice assurance requested for {invoice.invoice_number}.",
                foundry_agent_name=self.runtime.bundle.orchestrator_agent,
                metadata={
                    "invoice_id": invoice_id,
                    "invoice_number": invoice.invoice_number,
                    "trigger": LIVE_TRIGGER,
                },
                idempotency_key=f"user-trigger:{invoice_id}:{uuid4().hex}",
            ),
            actor=actor,
        )
        if created:
            self.runtime.schedule_replay(run, actor=actor, auth_source="local-dev")
        return AssuranceRunTriggerResult(
            run=run,
            reused=not created,
            foundry_response_id=run.foundry_response_id,
        )
