"""Contract-rate check for per-unit supplier invoices.

A port of the Supplier Rate Check prototype's logic: each invoice line is compared against the
contracted unit rate in force on the invoice date (the new rate applies on or after the
effective date). Overbilling is ``(billed - contract) * quantity`` and is never negative.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from .schemas import RateCheckRow, RateCheckSummary

_CENT = Decimal("0.01")


@dataclass(frozen=True)
class RateTerms:
    """Contracted unit rate for one SKU, optionally changing on an effective date."""

    sku: str
    base_rate: Decimal
    new_rate: Decimal | None = None
    effective_date: date | None = None
    unit: str = "unit"
    currency: str = "USD"
    contract_document_id: str | None = None
    contract_title: str | None = None


@dataclass(frozen=True)
class BilledLine:
    """One invoice line billed for the rate-checked SKU."""

    invoice_id: str
    invoice_number: str
    invoice_date: date
    quantity: Decimal
    billed_rate: Decimal
    payment_status: str | None = None


def cents(value: Decimal) -> Decimal:
    return value.quantize(_CENT, rounding=ROUND_HALF_UP)


def contract_rate_on(day: date, terms: RateTerms) -> Decimal:
    """Contracted rate in force on ``day``: the new rate applies on or after the effective date."""

    if (
        terms.new_rate is not None
        and terms.effective_date is not None
        and day >= terms.effective_date
    ):
        return terms.new_rate
    return terms.base_rate


def check_lines(
    lines: Iterable[BilledLine], terms: RateTerms
) -> tuple[list[RateCheckRow], RateCheckSummary | None]:
    """Compare billed lines with the contract rate and summarize the overbilling."""

    ordered = sorted(lines, key=lambda line: (line.invoice_date, line.invoice_number))
    rows: list[RateCheckRow] = []
    for line in ordered:
        contract_rate = contract_rate_on(line.invoice_date, terms)
        difference = cents(line.billed_rate - contract_rate)
        overbilled = cents(difference * line.quantity) if difference > 0 else Decimal("0.00")
        rows.append(
            RateCheckRow(
                invoice_id=line.invoice_id,
                invoice_number=line.invoice_number,
                invoice_date=line.invoice_date,
                quantity=line.quantity,
                billed_rate=line.billed_rate,
                contract_rate=contract_rate,
                rate_difference=difference,
                overbilled_amount=overbilled,
                above_contract=overbilled > 0,
                contract_total=cents(contract_rate * line.quantity),
                billed_total=cents(line.billed_rate * line.quantity),
                payment_status=line.payment_status,
            )
        )
    if not rows:
        return rows, None

    flagged = [row for row in rows if row.above_contract]
    differences = {row.rate_difference for row in flagged}
    latest = rows[-1]
    summary = RateCheckSummary(
        overbilled_amount=cents(sum((row.overbilled_amount for row in flagged), Decimal("0"))),
        overbilled_invoice_count=len({row.invoice_id for row in flagged}),
        overbilled_quantity=sum((row.quantity for row in flagged), Decimal("0")),
        uniform_rate_difference=differences.pop() if len(differences) == 1 else None,
        current_contract_rate=latest.contract_rate,
        current_billed_rate=latest.billed_rate,
        latest_invoice_number=latest.invoice_number,
        first_invoice_date=rows[0].invoice_date,
        latest_invoice_date=latest.invoice_date,
    )
    return rows, summary


def rate_terms_from_metadata(
    raw: Mapping[str, Any],
    *,
    contract_document_id: str | None = None,
    contract_title: str | None = None,
) -> RateTerms | None:
    """Parse ``metadata.rate_terms`` from a seeded contract document; ``None`` when unusable."""

    try:
        sku = str(raw["sku"]).strip()
        base_rate = Decimal(str(raw["base_rate"]))
        new_rate = Decimal(str(raw["new_rate"])) if raw.get("new_rate") is not None else None
        effective = raw.get("effective_date")
        effective_date = date.fromisoformat(str(effective)[:10]) if effective else None
    except (KeyError, ArithmeticError, ValueError, TypeError):
        return None
    if not sku:
        return None
    return RateTerms(
        sku=sku,
        base_rate=base_rate,
        new_rate=new_rate,
        effective_date=effective_date,
        unit=str(raw.get("unit") or "unit"),
        currency=str(raw.get("currency") or "USD"),
        contract_document_id=contract_document_id,
        contract_title=contract_title,
    )
