"""Offline demo mode: executor, local document resolver, seeding determinism and guard."""

from __future__ import annotations

import asyncio
import json
import socket
from decimal import Decimal

import fastapi
import pytest
from httpx import ASGITransport, AsyncClient

from app.common.auth import UserContext, require_admin, require_reader
from app.common.settings import Settings
from app.modules.demo.bundle import load_bundle
from app.modules.demo.executor import DemoAssuranceRunsService
from app.modules.demo.guard import DemoModeRefusedError, check_demo_mode_allowed
from app.modules.demo.routes import router as demo_router
from app.modules.demo.runtime import DemoRuntime, set_demo_runtime

LIVE_INVOICE = "INV-ANN-2610"


@pytest.fixture(scope="module")
def bundle():
    return load_bundle()


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    """Any outbound socket connection fails the test: demo mode must stay offline."""

    real_connect = socket.socket.connect

    def guarded_connect(sock, address):
        host = address[0] if isinstance(address, tuple) else address
        # asyncio's Windows self-pipe uses a loopback socketpair; anything else is outbound.
        if host not in ("127.0.0.1", "::1", "localhost"):
            raise AssertionError(f"demo mode attempted a network connection to {address!r}")
        return real_connect(sock, address)

    def refuse(*_args, **_kwargs):
        raise AssertionError("demo mode attempted a network connection")

    monkeypatch.setattr(socket.socket, "connect", guarded_connect)
    monkeypatch.setattr(socket, "create_connection", refuse)


@pytest.fixture
async def runtime(bundle):
    rt = DemoRuntime(bundle, run_seconds=0.2)
    await rt.start()
    try:
        yield rt
    finally:
        await rt.stop()


def _service(rt: DemoRuntime) -> DemoAssuranceRunsService:
    return DemoAssuranceRunsService(rt.repository, Settings(demo_mode=True), rt)


def _live_invoice_id(rt: DemoRuntime) -> str:
    for invoice in rt.repository.invoices.values():
        if invoice.invoice_number == LIVE_INVOICE:
            return invoice.id
    raise AssertionError("live invoice missing from seed")


async def _wait_for_status(rt: DemoRuntime, run_id: str, status: str) -> None:
    for _ in range(100):
        run = await rt.repository.get_agent_run(run_id)
        if run is not None and run.status == status:
            return
        await asyncio.sleep(0.02)
    raise AssertionError(f"run {run_id} never reached {status}")


def _snapshot(rt: DemoRuntime) -> dict[str, list[str]]:
    repo = rt.repository
    return {
        "runs": sorted(
            f"{r.id}|{r.status}|{r.created_at.isoformat()}|{r.updated_at.isoformat()}"
            for r in repo.agent_runs.values()
        ),
        "cases": sorted(
            f"{c.id}|{c.created_at.isoformat()}" for c in repo.assurance_cases.values()
        ),
        "recommendations": sorted(
            f"{r.id}|{r.content_hash}" for r in repo.case_recommendations.values()
        ),
        "drafts": sorted(f"{d.id}|{d.content_hash}" for d in repo.case_drafts.values()),
    }


async def test_seed_is_deterministic_across_resets(runtime):
    first = _snapshot(runtime)
    await runtime.reset()
    second = _snapshot(runtime)

    assert first == second
    assert len(first["runs"]) == len({line.split("|")[0] for line in first["runs"]})
    assert all(run.status == "completed" for run in runtime.repository.agent_runs.values())


async def test_history_runs_carry_consistent_fanout_and_money(runtime):
    repo = runtime.repository
    for run in repo.agent_runs.values():
        meta = run.metadata
        assert isinstance(meta["fanout"], list) and meta["fanout"]
        assert meta["experts_consulted"] == [lane["agent"] for lane in meta["fanout"]]
        rec = repo.case_recommendations[meta["waypoint_recommendation_id"]]
        assert rec.case_id == run.case_id
        assert Decimal(str(meta["money_at_risk"])) == rec.money_at_risk
        assert rec.metadata["expert_evidence"] == meta["fanout"]


async def test_live_invoice_starts_unreviewed(runtime):
    invoice_id = _live_invoice_id(runtime)
    assert not any(
        case.invoice_id == invoice_id for case in runtime.repository.assurance_cases.values()
    )


async def test_executor_replays_full_workflow_and_finalizes_run(runtime, bundle):
    invoice_id = _live_invoice_id(runtime)
    result = await _service(runtime).trigger(invoice_id=invoice_id, actor="efe@caldova.com")
    assert result.reused is False
    assert result.run.status == "pending"

    await _wait_for_status(runtime, result.run.id, "completed")
    run = await runtime.repository.get_agent_run(result.run.id)
    assert run is not None and run.case_id is not None
    repo = runtime.repository
    rec = repo.case_recommendations[run.metadata["waypoint_recommendation_id"]]
    draft = repo.case_drafts[run.metadata["waypoint_draft_id"]]

    assert rec.decision == "recover"
    assert rec.money_at_risk == Decimal("18000.00")
    assert draft.created_by == "efe@caldova.com"
    assert draft.case_id == run.case_id

    # Expert evidence is the Foundry trace output, unchanged, and is not the disposition.
    fixture_path = bundle.repo_root / "demo/annterra/fixtures/expert-evidence-inv-ann-2610.json"
    fixture = json.loads(fixture_path.read_text(encoding="utf-8"))
    policy_lane = next(
        lane
        for lane in rec.metadata["expert_evidence"]
        if lane["agent"] == "contract-policy-expert"
    )
    # Only the correlation's run id is stamped with the real run; the evidence is unchanged.
    assert policy_lane["correlation"]["waypoint_run_id"] == run.id
    assert policy_lane == {
        **fixture,
        "correlation": {**fixture["correlation"], "waypoint_run_id": run.id},
    }
    assert "decision" not in policy_lane
    assert {item["supports"] for item in policy_lane["evidence"]} == {"recover"}
    assert len(policy_lane["evidence"]) == 5


async def test_duplicate_trigger_reuses_active_run(runtime):
    invoice_id = _live_invoice_id(runtime)
    service = _service(runtime)
    first = await service.trigger(invoice_id=invoice_id, actor="efe@caldova.com")
    second = await service.trigger(invoice_id=invoice_id, actor="efe@caldova.com")

    assert second.reused is True
    assert second.run.id == first.run.id
    assert runtime.status()["active_replays"] == [first.run.id]


async def test_reset_mid_run_cancels_replay_and_restores_seed(runtime):
    baseline = _snapshot(runtime)
    runtime.run_seconds = 30
    result = await _service(runtime).trigger(
        invoice_id=_live_invoice_id(runtime), actor="efe@caldova.com"
    )
    await asyncio.sleep(0.05)

    status = await runtime.reset()

    assert status["active_replays"] == []
    assert await runtime.repository.get_agent_run(result.run.id) is None
    assert _snapshot(runtime) == baseline


async def test_trigger_errors_for_unknown_or_unbundled_invoice(runtime, monkeypatch):
    from app.modules.assurance_runs.service import (
        AssuranceTriggerUnavailableError,
        InvoiceNotFoundError,
    )

    service = _service(runtime)
    with pytest.raises(InvoiceNotFoundError):
        await service.trigger(invoice_id="inv-does-not-exist", actor="efe@caldova.com")

    monkeypatch.setattr(runtime, "has_execution", lambda _invoice_id: False)
    with pytest.raises(AssuranceTriggerUnavailableError):
        await service.trigger(invoice_id=_live_invoice_id(runtime), actor="efe@caldova.com")


def test_manifest_money_invariant(bundle):
    manifest = json.loads((bundle.root / "manifest.json").read_text(encoding="utf-8"))
    flagged = {
        inv["invoice_number"]: inv
        for inv in manifest["invoices"]
        if inv["invoice_number"] in manifest["totals"]["flagged_invoices"]
    }
    assert {k: v["bottles"] for k, v in flagged.items()} == {
        "INV-ANN-2610": 40000,
        "INV-ANN-2611": 42000,
        "INV-ANN-2612": 38000,
    }
    for inv in flagged.values():
        expected = (Decimal(inv["unit_price_billed"]) - Decimal("3.40")) * inv["bottles"]
        assert Decimal(inv["overbilled"]) == expected
    by_disposition = {"recover": Decimal(0), "review": Decimal(0)}
    for inv in flagged.values():
        by_disposition[inv["disposition"]] += Decimal(inv["overbilled"])
    assert by_disposition == {"recover": Decimal("36900.00"), "review": Decimal("17100.00")}
    assert sum(by_disposition.values()) == Decimal(manifest["totals"]["overbilled"]) == 54000


def test_every_cited_source_ref_resolves_to_real_content(runtime, bundle):
    cited: set[str] = set()
    for rec in runtime.repository.case_recommendations.values():
        for lane in rec.metadata["expert_evidence"]:
            for item in lane.get("evidence", []):
                if item.get("source_ref"):
                    cited.add(item["source_ref"])
    for execution in bundle.live.values():
        for lane in execution["expert_evidence"]:
            for item in lane.get("evidence", []):
                if item.get("source_ref"):
                    cited.add(item["source_ref"])
    assert cited

    for ref in sorted(cited):
        document = runtime.documents.lookup(ref)
        assert document is not None, ref
        if document.media_type == "application/pdf":
            assert document.path.read_bytes().startswith(b"%PDF"), ref
        else:
            text = runtime.documents.read_text(ref)
            assert text and text.strip(), ref


def test_resolver_ignores_unknown_refs(runtime):
    resolved = runtime.documents.resolve_document("knowledge/not-bundled.md#x", "contract")
    assert resolved.text is None
    assert runtime.documents.lookup(None) is None


async def test_source_document_routes(runtime):
    app = fastapi.FastAPI()
    app.include_router(demo_router, prefix="/api")
    user = UserContext(email="efe@caldova.com", source="local-dev", roles={"reader", "admin"})
    app.dependency_overrides[require_reader] = lambda: user
    app.dependency_overrides[require_admin] = lambda: user
    set_demo_runtime(runtime)
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            index = (await client.get("/api/source-documents/index")).json()
            assert index
            ref = (
                "knowledge/contracts/policy-expert-v1/annterra-msa-amendment-2.md"
                "#2-unit-price-change"
            )
            doc = (await client.get("/api/source-documents", params={"ref": ref})).json()
            assert "USD 3.40" in doc["text"]
            assert "## 2. Unit price change" in doc["text"]
            corpus_ref = (
                "data/contracts/source-markdown/sup-016-annterra-pharma-msa-amendment-2.md"
                "#2-unit-price-change"
            )
            corpus = (await client.get("/api/source-documents", params={"ref": corpus_ref})).json()
            assert corpus["text"] == doc["text"]
            missing = await client.get("/api/source-documents", params={"ref": "nope.md"})
            assert missing.status_code == 404
            clock = (await client.get("/api/clock")).json()
            assert clock["now"].startswith("2027-01-05")
            assert clock["time_zone"] == "America/Toronto"
    finally:
        set_demo_runtime(None)


def _local_settings(**overrides) -> Settings:
    return Settings(demo_mode=True, local_auth_enabled=True, **overrides)


def test_guard_allows_loopback_local_demo():
    check_demo_mode_allowed(_local_settings(), {"APP_DEMO_BIND_HOST": "127.0.0.1"})


@pytest.mark.parametrize(
    ("settings_overrides", "environ", "reason"),
    [
        ({}, {}, "loopback"),
        ({}, {"APP_DEMO_BIND_HOST": "0.0.0.0"}, "loopback"),
        ({"api_key_auth_enabled": True}, {"APP_DEMO_BIND_HOST": "127.0.0.1"}, "API_KEY"),
        (
            {},
            {"APP_DEMO_BIND_HOST": "127.0.0.1", "WEBSITE_SITE_NAME": "waypoint"},
            "hosted-environment",
        ),
    ],
)
def test_guard_refuses_non_local_environments(settings_overrides, environ, reason):
    with pytest.raises(DemoModeRefusedError, match=reason):
        check_demo_mode_allowed(_local_settings(**settings_overrides), environ)
