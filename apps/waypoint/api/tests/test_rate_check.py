"""Rate-check logic ported from the Supplier Rate Check prototype, on its Annterra cases."""

import json
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from app.common.repository import InMemoryWaypointRepository
from app.modules.records.rate_check import (
    BilledLine,
    RateTerms,
    check_lines,
    contract_rate_on,
    rate_terms_from_metadata,
)
from app.modules.records.schemas import LedgerfieldSeedImport
from app.modules.records.service import WaypointService

AMENDMENT_2 = RateTerms(
    sku="TRX-20-30",
    base_rate=Decimal("3.85"),
    new_rate=Decimal("3.40"),
    effective_date=date(2026, 10, 1),
    unit="bottle",
)

# Annterra invoice export (Finance): every invoice billed at $3.85 per bottle.
ANNTERRA_INVOICES = [
    ("INV-ANN-2606", date(2026, 6, 30), 39_000),
    ("INV-ANN-2607", date(2026, 7, 31), 41_000),
    ("INV-ANN-2608", date(2026, 8, 31), 40_000),
    ("INV-ANN-2609", date(2026, 9, 30), 43_000),
    ("INV-ANN-2610", date(2026, 10, 31), 40_000),
    ("INV-ANN-2611", date(2026, 11, 30), 42_000),
    ("INV-ANN-2612", date(2026, 12, 31), 38_000),
]

SEED_PATH = (
    Path(__file__).resolve().parents[4]
    / "modules"
    / "corpus"
    / "data"
    / "waypoint"
    / "waypoint-seed.json"
)


def _line(number: str, day: date, bottles: int, billed: str = "3.85") -> BilledLine:
    return BilledLine(
        invoice_id=number,
        invoice_number=number,
        invoice_date=day,
        quantity=Decimal(bottles),
        billed_rate=Decimal(billed),
    )


def test_contract_rate_switches_on_the_effective_date():
    assert contract_rate_on(date(2026, 9, 30), AMENDMENT_2) == Decimal("3.85")
    assert contract_rate_on(date(2026, 10, 1), AMENDMENT_2) == Decimal("3.40")
    assert contract_rate_on(date(2026, 12, 31), AMENDMENT_2) == Decimal("3.40")


def test_annterra_invoices_are_overbilled_54000_since_october():
    lines = [_line(*row) for row in reversed(ANNTERRA_INVOICES)]

    rows, summary = check_lines(lines, AMENDMENT_2)

    assert [row.invoice_number for row in rows] == [row[0] for row in ANNTERRA_INVOICES]
    assert [row.overbilled_amount for row in rows] == [
        Decimal("0.00"),
        Decimal("0.00"),
        Decimal("0.00"),
        Decimal("0.00"),
        Decimal("18000.00"),
        Decimal("18900.00"),
        Decimal("17100.00"),
    ]
    assert [row.above_contract for row in rows] == [False] * 4 + [True] * 3
    assert summary is not None
    assert summary.overbilled_amount == Decimal("54000.00")
    assert summary.overbilled_invoice_count == 3
    assert summary.overbilled_quantity == Decimal(120_000)
    assert summary.uniform_rate_difference == Decimal("0.45")
    assert summary.current_contract_rate == Decimal("3.40")
    assert summary.current_billed_rate == Decimal("3.85")
    assert summary.latest_invoice_number == "INV-ANN-2612"


def test_billing_below_contract_never_counts_as_negative_overbilling():
    rows, summary = check_lines(
        [
            _line("INV-LOW", date(2026, 11, 30), 10_000, billed="3.10"),
            _line("INV-HIGH", date(2026, 12, 31), 1_000, billed="3.50"),
        ],
        AMENDMENT_2,
    )

    assert rows[0].rate_difference == Decimal("-0.30")
    assert rows[0].overbilled_amount == Decimal("0.00")
    assert rows[0].above_contract is False
    assert summary is not None
    assert summary.overbilled_amount == Decimal("100.00")
    assert summary.overbilled_invoice_count == 1


def test_mixed_differences_have_no_uniform_rate_difference():
    _, summary = check_lines(
        [
            _line("INV-A", date(2026, 10, 31), 100, billed="3.85"),
            _line("INV-B", date(2026, 11, 30), 100, billed="3.60"),
        ],
        AMENDMENT_2,
    )

    assert summary is not None
    assert summary.uniform_rate_difference is None
    assert summary.overbilled_amount == Decimal("65.00")


def test_no_lines_have_no_summary():
    assert check_lines([], AMENDMENT_2) == ([], None)


def test_rate_terms_parse_from_contract_metadata():
    terms = rate_terms_from_metadata(
        {
            "sku": "TRX-20-30",
            "base_rate": "3.85",
            "new_rate": "3.40",
            "effective_date": "2026-10-01",
        }
    )
    assert terms is not None
    assert terms.new_rate == Decimal("3.40")
    assert terms.effective_date == date(2026, 10, 1)
    assert rate_terms_from_metadata({"base_rate": "3.85"}) is None
    assert rate_terms_from_metadata({"sku": "X", "base_rate": "n/a"}) is None


@pytest.mark.asyncio
async def test_seeded_annterra_invoice_rate_check_matches_the_prototype():
    seed = LedgerfieldSeedImport.model_validate(json.loads(SEED_PATH.read_text(encoding="utf-8")))
    repository = InMemoryWaypointRepository()
    await repository.import_seed(seed)
    service = WaypointService(repository)

    result = await service.get_rate_check("INV-ANN-2611")

    assert result is not None and result.applicable
    assert result.supplier_display_id == "SUP-0417"
    assert result.sku == "TRX-20-30"
    assert result.effective_date == date(2026, 10, 1)
    assert result.contract_document_id == "contract-sup-016-annterra-pharma-msa-amendment-2"
    assert len(result.rows) == 7
    assert result.rows[5].payment_status == "Approved for payment"
    assert result.summary is not None
    assert result.summary.overbilled_amount == Decimal("54000.00")
    assert result.summary.overbilled_invoice_count == 3
    assert result.summary.overbilled_quantity == Decimal(120_000)

    other = await service.get_rate_check("INV-2026-08140")
    assert other is not None and other.applicable is False and other.rows == []
    assert await service.get_rate_check("INV-MISSING") is None
