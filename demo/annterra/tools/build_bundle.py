"""Build (or --check) the canonical Annterra bundle from its pinned sources.

Sources (all pinned by SHA-256 in ``sources/sources.json``):
  * Efe's Finance workbook ``sources/Annterra invoice export - Finance.xlsx`` (captured, unchanged)
  * the Waypoint corpus seed ``modules/corpus/data/waypoint/waypoint-seed.json`` (captured)
  * the Foundry pack Annterra trace + knowledge docs ``sources/foundry-pack-7553321/`` (authored
    upstream; copied unchanged)

Outputs (every one is a pure function of the sources):
  * ``manifest.json`` + ``manifest.sha256``: the single source of truth for the story's facts
  * ``docs/``: invoice markdown + PDF, operational record notes (authored from seed text)
  * ``email/``: Efe's email as JSON + markdown (a Work IQ style result)
  * ``fixtures/expert-evidence-inv-ann-2610.json``: the trace's expert_evidence output, verbatim
  * ``generated/demo-state.json``: what Waypoint demo mode seeds and replays

Usage (from the repo root):
  uv run --with openpyxl python demo/annterra/tools/build_bundle.py          # write
  uv run --with openpyxl python demo/annterra/tools/build_bundle.py --check  # fail on drift
"""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
import sys
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from pdf import render_pdf  # noqa: E402

BUNDLE = Path(__file__).resolve().parents[1]
REPO = BUNDLE.parents[1]
BUNDLE_REL = BUNDLE.relative_to(REPO).as_posix()
MANIFEST_VERSION = "1.0.0"

WORKBOOK_NAME = "Annterra invoice export - Finance.xlsx"
SEED_REL = "modules/corpus/data/waypoint/waypoint-seed.json"
PACK_REL = f"{BUNDLE_REL}/sources/foundry-pack-7553321"
AMENDMENT_URI = "data/contracts/source-markdown/sup-016-annterra-pharma-msa-amendment-2.md"
AMENDMENT_KNOWLEDGE_REF = "knowledge/contracts/policy-expert-v1/annterra-msa-amendment-2.md"
AMENDMENT_DOC_REL = "docs/contracts/sup-016-annterra-pharma-msa-amendment-2.md"
TRACE_ID = "839fc4e7ff9ac2ebe559a33a354c15ee"

ANNTERRA_SUPPLIER_ID = "sup-016"
BASE_RATE = Decimal("3.85")
AMENDED_RATE = Decimal("3.40")
AMENDMENT_EFFECTIVE = date(2026, 10, 1)
VOLUME_CAP = 46_000
LIVE_INVOICE = "INV-ANN-2610"

# Business clock: Tuesday 5 January 2027, 09:00 in Toronto.
CLOCK_ANCHOR = "2027-01-05T14:00:00Z"
CLOCK_TIMEZONE = "America/Toronto"

EFE = {"email": "efe@caldova.com", "name": "Efe Abugo", "title": "Sourcing Lead (Supply Chain)"}

WORKBOOK_STATUS_TO_SEED = {
    "Paid": "paid",
    "Approved for payment": "approved_for_payment",
    "Received \u2013 pending approval": "received",
}
FINDING_STATUS_TO_DECISION = {
    "approved": "approve",
    "recover": "recover",
    "review": "review",
    "escalate": "escalate",
}
DECISION_CONFIDENCE = {"approve": 0.95, "recover": 0.93, "review": 0.9, "escalate": 0.88}
ADAPTED_CLAIM_CONFIDENCE = 0.86


class BundleError(RuntimeError):
    pass


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    return sha256_bytes(path.read_bytes())


def sha256_text_file(path: Path) -> str:
    """Hash a text file with LF newlines so CRLF checkouts (core.autocrlf) hash the same."""

    return sha256_bytes(path.read_bytes().replace(b"\r\n", b"\n"))


def dumps(value: object) -> str:
    return json.dumps(value, indent=2, ensure_ascii=False, sort_keys=False) + "\n"


def money(value: Decimal) -> str:
    return f"{value.quantize(Decimal('0.01'))}"


def usd(value: Decimal | float) -> str:
    return f"${Decimal(str(value)).quantize(Decimal('0.01')):,}"


# ── sources ──────────────────────────────────────────────────────────────────


def load_sources() -> dict:
    pins = json.loads((BUNDLE / "sources" / "sources.json").read_text(encoding="utf-8"))
    workbook_path = BUNDLE / "sources" / WORKBOOK_NAME
    checks = {
        "workbook": workbook_path,
        "corpus_seed": REPO / SEED_REL,
        "foundry_trace": REPO / PACK_REL / f"trace-{TRACE_ID}.json",
    }
    for key, path in checks.items():
        actual = sha256_file(path) if key == "workbook" else sha256_text_file(path)
        if actual != pins[key]["sha256"]:
            raise BundleError(f"{key} hash drifted: {path} is {actual}, pinned {pins[key]['sha256']}")
    for doc in pins["foundry_knowledge"]:
        path = REPO / PACK_REL / "knowledge" / doc["file"]
        if sha256_text_file(path) != doc["sha256"]:
            raise BundleError(f"knowledge doc drifted: {path}")
    return pins


def read_workbook(path: Path) -> tuple[list[dict], dict]:
    try:
        import openpyxl
    except ImportError as exc:  # pragma: no cover - tool usage error
        raise BundleError("openpyxl is required: uv run --with openpyxl python ...") from exc

    workbook = openpyxl.load_workbook(path, data_only=False)
    sheet = workbook["Invoices"]
    rows = list(sheet.iter_rows(values_only=True))
    header = [str(cell) for cell in rows[0]]
    invoices = []
    for row_number, row in enumerate(rows[1:], start=2):
        record = dict(zip(header, row, strict=True))
        expected_formula = f"=H{row_number}*I{row_number}"
        if record["Line Total (USD)"] != expected_formula:
            raise BundleError(f"Workbook row {row_number}: unexpected line total {record['Line Total (USD)']}")
        invoice_date: datetime = record["Invoice Date"]
        bottles = int(record["Bottles"])
        unit = Decimal(str(record["Unit Price Billed (USD)"]))
        invoices.append(
            {
                "invoice_number": record["Invoice Number"],
                "invoice_date": invoice_date.date().isoformat(),
                "supplier": record["Supplier"],
                "supplier_display_id": record["Supplier ID"],
                "purchase_order": record["PO Number"],
                "product": record["Product"],
                "sku": record["SKU"],
                "bottles": bottles,
                "unit_price_billed": money(unit),
                "line_total": money(unit * bottles),
                "currency": record["Currency"],
                "payment_terms": record["Payment Terms"],
                "workbook_status": record["Status"],
                "workbook_cell": f"Invoices!A{row_number}:M{row_number}",
            }
        )
    info_rows = list(workbook["Export Info"].iter_rows(values_only=True))[1:]
    export_info = {str(key): str(value) for key, value in info_rows}
    return invoices, export_info


# ── cross-check ──────────────────────────────────────────────────────────────


def contracted_rate(invoice_date: str) -> Decimal:
    return AMENDED_RATE if date.fromisoformat(invoice_date) >= AMENDMENT_EFFECTIVE else BASE_RATE


def cross_check(workbook_invoices: list[dict], seed: dict, trace_output: dict) -> list[str]:
    """Return the list of checks performed; raise on any numeric/date/status conflict."""

    performed: list[str] = []
    seed_by_number = {item["invoice_number"]: item for item in seed["invoices"]}
    annterra_seed = {k: v for k, v in seed_by_number.items() if v["supplier_id"] == ANNTERRA_SUPPLIER_ID}
    numbers = [row["invoice_number"] for row in workbook_invoices]
    if sorted(numbers) != sorted(annterra_seed):
        raise BundleError(f"Workbook invoices {numbers} != seed Annterra invoices {sorted(annterra_seed)}")
    performed.append("invoice set: workbook == corpus seed (7 Annterra invoices)")
    for row in workbook_invoices:
        number = row["invoice_number"]
        item = annterra_seed[number]
        line = item["lines"][0]
        checks = {
            "invoice_date": (row["invoice_date"], item["invoice_date"]),
            "status": (WORKBOOK_STATUS_TO_SEED[row["workbook_status"]], item["status"]),
            "quantity": (Decimal(row["bottles"]), Decimal(line["quantity"])),
            "unit_price": (Decimal(row["unit_price_billed"]), Decimal(line["unit_price"])),
            "line_total": (Decimal(row["line_total"]), Decimal(line["amount"])),
            "invoice_total": (Decimal(row["line_total"]), Decimal(item["total_amount"])),
            "sku": (row["sku"], line["sku"]),
            "purchase_order": (row["purchase_order"], line["purchase_order"]),
            "product": (row["product"], line["description"]),
            "currency": (row["currency"], item["currency"]),
            "supplier_display_id": (row["supplier_display_id"], item["metadata"]["supplier_display_id"]),
            "payment_terms": (row["payment_terms"], item["metadata"]["payment_terms"]),
        }
        for field, (left, right) in checks.items():
            if left != right:
                raise BundleError(f"CONFLICT {number}.{field}: workbook={left!r} seed={right!r}")
        rate = contracted_rate(row["invoice_date"])
        over = (Decimal(row["unit_price_billed"]) - rate) * row["bottles"]
        finding = item["findings"][0]
        if Decimal(finding["overpayment_amount"]) != over:
            raise BundleError(
                f"CONFLICT {number}.overbilled: computed={over} seed={finding['overpayment_amount']}"
            )
        if row["bottles"] > VOLUME_CAP:
            raise BundleError(f"CONFLICT {number}: {row['bottles']} bottles exceeds the {VOLUME_CAP} cap")
    performed.append("per invoice: date, status, bottles, unit price, totals, SKU, PO, product, terms")
    performed.append("per invoice: overbilled = (billed - contracted) x bottles == seed finding")
    performed.append(f"per invoice: bottles <= monthly cap {VOLUME_CAP:,}")

    if trace_output.get("invoice_id") != LIVE_INVOICE:
        raise BundleError("Foundry trace is not about INV-ANN-2610")
    claims = " ".join(item["claim"] for item in trace_output["evidence"])
    for needle in ("40,000", "3.85", "3.40", "PO-CAL-24-1183", "2026-10-31"):
        if needle not in claims:
            raise BundleError(f"Foundry trace claims do not mention {needle}")
    if {item["supports"] for item in trace_output["evidence"]} != {"recover"}:
        raise BundleError("Foundry trace evidence no longer uniformly supports recover")
    performed.append("Foundry trace: INV-ANN-2610, 40,000 x $3.85 vs $3.40, PO and date match")
    return performed


# ── documents ────────────────────────────────────────────────────────────────


def aligned_amendment(corpus_text: str) -> str:
    """Corpus Amendment 2 with the Foundry trace's section numbering (§2 Unit price change).

    The corpus splits the change across "§1 Rate change" and "§2 Effective date"; the Foundry
    trace cites "§2 Unit price change". Every sentence is kept verbatim; only the headings and
    the split between sections 1 and 2 change, so both citations open the same section.
    """

    text = corpus_text.replace("\r\n", "\n")
    schedule = "Schedule A of the Master Supply Agreement CAL-MSA-ANN-2024-07 is amended."
    price = "The unit price for SKU TRX-20-30 changes from USD 3.85 per bottle to USD 3.40 per bottle."
    effective = (
        "The new unit price applies to product delivered on or after 1 October 2026. Invoices for "
        "product delivered on or after that date must be billed at USD 3.40 per bottle."
    )
    old = f"## 1. Rate change\n\n{schedule} {price}\n\n## 2. Effective date\n\n{effective}\n"
    new = f"## 1. Amended schedule\n\n{schedule}\n\n## 2. Unit price change\n\n{price} {effective}\n"
    if text.count(old) != 1:
        raise BundleError("Corpus Amendment 2 sections 1-2 changed; update aligned_amendment()")
    note = (
        "\n> Provenance: adapted. Corpus Amendment 2 with sections 1-2 renumbered to match the "
        "Foundry trace's \"§2 Unit price change\". The wording is unchanged.\n"
    )
    return text.replace(old, new).rstrip("\n") + "\n" + note


def invoice_doc_lines(invoice: dict, supplier: dict) -> list[str]:
    meta = invoice.get("metadata", {})
    lines = [
        f"Supplier: {supplier['name']} ({meta.get('supplier_display_id', supplier['id'])})",
        "Bill to: Caldova, Accounts Payable",
        f"Invoice date: {invoice['invoice_date']}",
        f"Due date: {invoice.get('due_date') or 'n/a'}",
    ]
    if meta.get("payment_terms"):
        lines.append(f"Payment terms: {meta['payment_terms']}")
    if meta.get("delivery_period"):
        lines.append(f"Delivery period: {meta['delivery_period']}")
    lines.append(f"Currency: {invoice['currency']}")
    lines.append("")
    for line in invoice["lines"]:
        sku = f" (SKU {line['sku']})" if line.get("sku") else ""
        po = f", PO {line['purchase_order']}" if line.get("purchase_order") else ""
        quantity = Decimal(line["quantity"])
        quantity_text = f"{quantity:,.0f}" if quantity == quantity.to_integral() else f"{quantity:,}"
        lines.append(
            f"{line['id']}: {line['description']}{sku}{po}. "
            f"{quantity_text} x {usd(Decimal(line['unit_price']))} = {usd(Decimal(line['amount']))}"
        )
    lines.append("")
    lines.append(f"Invoice total: {usd(Decimal(invoice['total_amount']))} {invoice['currency']}")
    return lines


def invoice_markdown(invoice: dict, supplier: dict) -> str:
    body = invoice_doc_lines(invoice, supplier)
    head = [f"# Invoice {invoice['invoice_number']}", ""]
    rendered = []
    for line in body:
        rendered.append(f"- {line}" if line and not line.startswith("Invoice total") else line)
    tail = ["", "> Provenance: authored. Rendered by demo/annterra/tools/build_bundle.py from the corpus seed."]
    return "\n".join(head + rendered + tail) + "\n"


def record_markdown(evidence: dict, invoice: dict, finding: dict) -> str:
    label = evidence["metadata"].get("source_label", evidence["evidence_type"])
    lines = [
        f"# {evidence['title']}",
        "",
        f"- Record type: {label}",
        f"- Invoice: {invoice['invoice_number']} ({invoice['invoice_date']})",
        f"- Finding: {finding['id']} ({finding['category']})",
        "",
        "## Excerpt",
        "",
        evidence["excerpt"],
        "",
        "> Provenance: authored. The excerpt is the corpus seed's evidence text, unchanged; this note",
        "> stands in for the operational record, which the corpus does not ship.",
    ]
    return "\n".join(lines) + "\n"


# ── agent output (history + live) ────────────────────────────────────────────


def decision_for(finding: dict) -> str:
    return FINDING_STATUS_TO_DECISION[finding["status"]]


def annterra_lanes(invoice: dict, finding: dict, decision: str, wb_row: dict) -> list[dict]:
    """Adapted from the stage script: every claim quotes the corpus seed or the workbook."""

    rate = contracted_rate(invoice["invoice_date"])
    after = rate == AMENDED_RATE
    bottles = wb_row["bottles"]
    over = (BASE_RATE - rate) * bottles
    contract_msa = "data/contracts/source-markdown/sup-016-annterra-pharma-master-supply-agreement.md"
    contract_a2 = "data/contracts/source-markdown/sup-016-annterra-pharma-msa-amendment-2.md"
    foundry = [
        {
            "claim": "Schedule A sets USD 3.85 per bottle for TRX-20-30; prices change only by a written amendment.",
            "classification": "confidential",
            "confidence": ADAPTED_CLAIM_CONFIDENCE,
            "source_ref": f"{contract_msa}#3-pricing-schedule-a",
            "supports": decision,
        },
        {
            "claim": "Amendment 2 sets USD 3.40 per bottle for product delivered on or after 1 October 2026.",
            "classification": "confidential",
            "confidence": ADAPTED_CLAIM_CONFIDENCE,
            "source_ref": f"{contract_a2}#2-unit-price-change",
            "supports": decision,
        },
    ]
    if after:
        foundry.append(
            {
                "claim": "Clause 5.4: overbilled amounts are credited within 30 days of written notice; "
                "disputed amounts may be withheld pending resolution.",
                "classification": "confidential",
                "confidence": ADAPTED_CLAIM_CONFIDENCE,
                "source_ref": f"{contract_msa}#5-payment-terms",
                "supports": decision,
            }
        )
    fabric = [
        {
            "claim": f"{invoice['invoice_number']} bills {bottles:,} bottles of TRX-20-30 at $3.85 against "
            f"PO-CAL-24-1183; the contracted rate for {invoice['invoice_date']} is ${rate}"
            + (f", {usd(over)} over." if after else ", within contract."),
            "classification": "standard",
            "confidence": ADAPTED_CLAIM_CONFIDENCE,
            "source_ref": invoice["html_uri"],
            "supports": decision,
        },
        {
            "claim": f"Accounts Payable status: {wb_row['workbook_status']}.",
            "classification": "standard",
            "confidence": ADAPTED_CLAIM_CONFIDENCE,
            "source_ref": f"ledgerfield://operational-evidence/{invoice['invoice_number']}/po",
            "supports": decision,
        },
    ]
    return [
        {
            "agent": "contract-policy-expert",
            "plane": "foundryiq",
            "summary": "Amendment 2 sets $3.40 per bottle from 1 Oct 2026." if after
            else "The MSA rate of $3.85 per bottle was in force on this invoice date.",
            "evidence": foundry,
            "unsupported": [],
        },
        {
            "agent": "operations-data-expert",
            "plane": "fabriciq",
            "summary": "Invoice line and PO match on SKU and quantity; only the unit price differs." if after
            else "Invoice line and PO match on SKU, quantity and unit price.",
            "evidence": fabric,
            "unsupported": [],
        },
    ]


def generic_lanes(invoice: dict, finding: dict, decision: str, seed: dict) -> list[dict]:
    """CPA1-shaped lanes for other suppliers; claims come only from this invoice's seed rows."""

    contracts = {doc["id"]: doc for doc in seed["contract_documents"]}
    policies = {doc["id"]: doc for doc in seed["policies"]}
    evidence_by_id = {item["id"]: item for item in seed["evidence"]}
    category = finding["metadata"].get("display_category") or finding["category"].replace("_", " ")
    foundry = []
    for doc_id in finding["contract_document_ids"]:
        doc = contracts[doc_id]
        foundry.append(
            {
                "claim": f"{doc['title']} governs the {category.lower()} terms billed on {invoice['invoice_number']}.",
                "classification": "confidential",
                "confidence": ADAPTED_CLAIM_CONFIDENCE,
                "source_ref": doc["uri"],
                "supports": decision,
            }
        )
    for policy_id in finding["policy_ids"]:
        policy = policies[policy_id]
        foundry.append(
            {
                "claim": f"{policy['name']} applies to this {category.lower()} finding.",
                "classification": "standard",
                "confidence": ADAPTED_CLAIM_CONFIDENCE,
                "source_ref": policy["metadata"]["uri"],
                "supports": decision,
            }
        )
    fabric = []
    for evidence_id in finding["evidence_ids"]:
        item = evidence_by_id[evidence_id]
        if item["evidence_type"] == "contract":
            continue
        fabric.append(
            {
                "claim": item["excerpt"],
                "classification": "standard",
                "confidence": ADAPTED_CLAIM_CONFIDENCE,
                "source_ref": item["uri"],
                "supports": decision,
            }
        )
    fabric.append(
        {
            "claim": f"{invoice['invoice_number']} totals {usd(Decimal(invoice['total_amount']))} "
            f"across {len(invoice['lines'])} lines.",
            "classification": "standard",
            "confidence": ADAPTED_CLAIM_CONFIDENCE,
            "source_ref": invoice["html_uri"],
            "supports": decision,
        }
    )
    return [
        {
            "agent": "contract-policy-expert",
            "plane": "foundryiq",
            "summary": finding["metadata"].get("basis_summary") or f"Contract basis for {category.lower()}.",
            "evidence": foundry,
            "unsupported": [],
        },
        {
            "agent": "operations-data-expert",
            "plane": "fabriciq",
            "summary": f"Operational records reviewed for {invoice['invoice_number']}.",
            "evidence": fabric,
            "unsupported": [],
        },
    ]


def draft_for(invoice: dict, supplier: dict, finding: dict, decision: str, wb_row: dict | None) -> dict | None:
    number = invoice["invoice_number"]
    amount = Decimal(finding["overpayment_amount"])
    if supplier["id"] == ANNTERRA_SUPPLIER_ID and decision in ("recover", "review"):
        bottles = wb_row["bottles"]
        action = (
            f"Recommended: request a credit of {usd(amount)} from Annterra Pharma Ltd under MSA cl. 5.4."
            if decision == "recover"
            else f"Recommended: hold {usd(amount)} on {number} until it is rebilled at $3.40."
        )
        body = "\n".join(
            [
                "Hi Accounts Payable,",
                "",
                f"{number} ({invoice['invoice_date']}) bills {bottles:,} bottles of Tralvexa 20 mg (TRX-20-30) "
                "at $3.85. MSA Amendment 2 sets $3.40 per bottle for product delivered on or after "
                f"1 Oct 2026, so the invoice is {usd(amount)} above contract. "
                f"Accounts Payable status: {wb_row['workbook_status']}.",
                "",
                "Under MSA cl. 5.4, overbilled amounts are credited within 30 days of written notice, "
                "and disputed amounts may be withheld pending resolution.",
                "",
                action,
                "",
                "Could you review before we raise it with Annterra Pharma Ltd?",
            ]
        )
        return {
            "draft_type": "finance_review",
            "title": f"{number}: billed above contract rate ({usd(amount)})",
            "body": body,
            "metadata": {"recipient": "Accounts Payable"},
        }
    if decision == "approve":
        return None
    draft_type = {"recover": "supplier_dispute", "review": "finance_review", "escalate": "escalation_packet"}[
        decision
    ]
    title_verb = {"recover": "Recovery request", "review": "Finance review", "escalate": "Escalation"}[decision]
    body = "\n".join(
        [
            f"{title_verb} for {number} ({supplier['name']}).",
            "",
            finding["summary"],
            "",
            f"Amount at issue: {usd(amount)}.",
            f"Basis: {finding['metadata'].get('basis_summary', '')}".rstrip(),
        ]
    )
    return {
        "draft_type": draft_type,
        "title": f"{title_verb}: {number} ({usd(amount)})",
        "body": body,
        "metadata": {},
    }


def recommendation_reasoning(finding: dict) -> str:
    return finding["summary"]


def run_summary(decision: str, number: str, amount: Decimal) -> str:
    return f"{decision.capitalize()} {number}: {usd(amount)} at risk across 1 finding(s)."


def build_execution(invoice: dict, supplier: dict, seed: dict, lanes: list[dict], wb_row: dict | None) -> dict:
    finding = invoice["findings"][0]
    decision = decision_for(finding)
    amount = Decimal(finding["overpayment_amount"])
    draft = draft_for(invoice, supplier, finding, decision, wb_row)
    category = finding["metadata"].get("display_category") or finding["category"].replace("_", " ").capitalize()
    return {
        "invoice_id": invoice["id"],
        "invoice_number": invoice["invoice_number"],
        "supplier_id": supplier["id"],
        "case": {
            "finding_id": finding["id"],
            "title": f"{invoice['invoice_number']}: {category}",
            "summary": finding["summary"],
        },
        "decision": decision,
        "confidence": DECISION_CONFIDENCE[decision],
        "money_at_risk": money(amount),
        "evidence_ids": list(finding["evidence_ids"]),
        "reasoning": recommendation_reasoning(finding),
        "run_summary": run_summary(decision, invoice["invoice_number"], amount),
        "decision_governance": {
            "source": "policy",
            "model_decision": decision,
            "policy_decision": decision,
            "status": finding["status"],
            "grounding_state": "grounded",
            "overridden": False,
        },
        "expert_evidence": lanes,
        "draft": draft,
    }


# ── builder ──────────────────────────────────────────────────────────────────


def build(check: bool) -> int:
    pins = load_sources()
    workbook_rows, export_info = read_workbook(BUNDLE / "sources" / WORKBOOK_NAME)
    seed = json.loads((REPO / SEED_REL).read_text(encoding="utf-8"))
    trace = json.loads((REPO / PACK_REL / f"trace-{TRACE_ID}.json").read_text(encoding="utf-8"))
    trace_output_text: str = trace["output"]
    trace_output = json.loads(trace_output_text)
    checks = cross_check(workbook_rows, seed, trace_output)

    suppliers = {item["id"]: item for item in seed["suppliers"]}
    wb_by_number = {row["invoice_number"]: row for row in workbook_rows}
    outputs: dict[str, bytes] = {}

    def put_text(rel: str, text: str) -> None:
        outputs[rel] = text.encode("utf-8")

    # Documents and the explicit allowlist (ref -> bundled text/bytes).
    documents: dict[str, dict] = {}

    def allow(ref: str, path: str, title: str, provenance: str, media_type: str = "text/markdown") -> None:
        if ref in documents and documents[ref]["path"] != path:
            raise BundleError(f"Ambiguous document ref {ref}")
        documents[ref] = {"path": path, "title": title, "media_type": media_type, "provenance": provenance}

    # Amendment 2: one aligned document for every ref (corpus, evidence and Foundry knowledge).
    amendment_text = (REPO / "modules/corpus" / AMENDMENT_URI).read_text(encoding="utf-8")
    put_text(AMENDMENT_DOC_REL, aligned_amendment(amendment_text))
    amendment_path = f"{BUNDLE_REL}/{AMENDMENT_DOC_REL}"

    def contract_path(uri: str) -> tuple[str, str]:
        return (amendment_path, "adapted") if uri == AMENDMENT_URI else (f"modules/corpus/{uri}", "captured")

    for doc in seed["contract_documents"]:
        path, provenance = contract_path(doc["uri"])
        allow(doc["uri"], path, doc["title"], provenance)
    for policy in seed["policies"]:
        uri = policy["metadata"]["uri"]
        allow(uri, f"modules/corpus/{uri}", policy["name"], "captured")
    for doc in pins["foundry_knowledge"]:
        if doc["path"] == AMENDMENT_KNOWLEDGE_REF:
            allow(doc["path"], amendment_path, doc["title"], "adapted")
        else:
            allow(doc["path"], f"{PACK_REL}/knowledge/{doc['file']}", doc["title"], "authored-upstream")

    evidence_by_invoice: dict[str, list[dict]] = {}
    for item in seed["evidence"]:
        evidence_by_invoice.setdefault(item["invoice_id"], []).append(item)
    contracts_by_id = {doc["id"]: doc for doc in seed["contract_documents"]}

    for invoice in seed["invoices"]:
        supplier = suppliers[invoice["supplier_id"]]
        number = invoice["invoice_number"]
        slug = number.lower()
        md_rel = f"docs/invoices/{slug}.md"
        pdf_rel = f"docs/invoices/{slug}.pdf"
        put_text(md_rel, invoice_markdown(invoice, supplier))
        outputs[pdf_rel] = render_pdf(f"Invoice {number}", invoice_doc_lines(invoice, supplier))
        allow(invoice["html_uri"], f"{BUNDLE_REL}/{md_rel}", f"Invoice {number}", "authored")
        allow(invoice["pdf_uri"], f"{BUNDLE_REL}/{pdf_rel}", f"Invoice {number} (PDF)", "authored", "application/pdf")
        finding = invoice["findings"][0]
        for item in evidence_by_invoice.get(invoice["id"], []):
            if item["uri"].startswith("ledgerfield://"):
                kind = item["uri"].rsplit("/", 1)[-1]
                rec_rel = f"docs/records/{slug}-{kind}.md"
                put_text(rec_rel, record_markdown(item, invoice, finding))
                allow(item["uri"], f"{BUNDLE_REL}/{rec_rel}", item["title"], "authored")
                allow(f"evidence:{item['id']}", f"{BUNDLE_REL}/{rec_rel}", item["title"], "authored")
            else:
                label = item["metadata"].get("source_label", "")
                candidates = [contracts_by_id[c] for c in finding["contract_document_ids"]]
                if len(candidates) > 1:
                    wanted = "amendment" if "amendment" in label.lower() else "master"
                    candidates = [c for c in candidates if wanted in c["id"]]
                if len(candidates) != 1:
                    raise BundleError(f"Cannot resolve evidence {item['id']} ({item['uri']}) to one contract")
                doc = candidates[0]
                path, provenance = contract_path(doc["uri"])
                allow(f"evidence:{item['id']}", path, doc["title"], provenance)

    # Email (authored; attachments are real files pinned by hash).
    zip_pin = pins["prototype_zip"]
    workbook_pin = pins["workbook"]
    email = {
        "id": "efe-annterra-rate-check",
        "provenance": "authored",
        "from": {"name": EFE["name"], "email": EFE["email"]},
        "to": [{"name": "Jess", "email": "jess@caldova.com"}],
        "sent_at": "2027-01-05T13:12:00Z",
        "subject": "Annterra rate check: still billing $3.85 since October",
        "body": "\n".join(
            [
                "Hi Jess,",
                "",
                "Here's the rate check I built for Annterra. Amendment 2 dropped Tralvexa to $3.40 a bottle "
                "from 1 October, but INV-ANN-2610, 2611 and 2612 all came in at $3.85. That's "
                f"{usd(Decimal('54000'))} over contract across the three.",
                "",
                "The app is in the zip; it reads the Finance export (attached). 2610 is already paid and 2611 "
                "is approved for payment; 2612 is still pending, so we can stop that one.",
                "",
                "It only works on my spreadsheet. Could we get this into Waypoint properly?",
                "",
                "Thanks,",
                "Efe",
            ]
        ),
        "attachments": [
            {
                "name": "supplier-rate-check-source.zip",
                "source_path": zip_pin["path"],
                "sha256": zip_pin["sha256"],
                "size_bytes": zip_pin["size_bytes"],
                "media_type": "application/zip",
            },
            {
                "name": WORKBOOK_NAME,
                "bundle_path": f"{BUNDLE_REL}/sources/{WORKBOOK_NAME}",
                "sha256": workbook_pin["sha256"],
                "size_bytes": workbook_pin["size_bytes"],
                "media_type": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            },
        ],
    }
    put_text("email/efe-email.json", dumps(email))
    email_md = [
        f"**From:** {EFE['name']} <{EFE['email']}>",
        "**To:** Jess <jess@caldova.com>",
        f"**Sent:** {email['sent_at']}",
        f"**Subject:** {email['subject']}",
        "",
        email["body"],
        "",
        "**Attachments:**",
    ]
    for attachment in email["attachments"]:
        email_md.append(f"- {attachment['name']} ({attachment['size_bytes']:,} bytes, sha256 {attachment['sha256']})")
    put_text("email/efe-email.md", "\n".join(email_md) + "\n")

    # Expert evidence fixture: the trace output, byte-for-byte.
    outputs["fixtures/expert-evidence-inv-ann-2610.json"] = trace_output_text.encode("utf-8")

    # Agent output: history for every invoice except the live one, plus the live fixture.
    history = []
    live = None
    ordered = sorted(seed["invoices"], key=lambda inv: (inv["invoice_date"], inv["invoice_number"]))
    for invoice in ordered:
        supplier = suppliers[invoice["supplier_id"]]
        finding = invoice["findings"][0]
        decision = decision_for(finding)
        if invoice["invoice_number"] == LIVE_INVOICE:
            fabric = annterra_lanes(invoice, finding, decision, wb_by_number[LIVE_INVOICE])[1]
            lanes = [copy.deepcopy(trace_output), fabric]
            live = build_execution(invoice, supplier, seed, lanes, wb_by_number[LIVE_INVOICE])
            live["provenance"] = {
                "contract-policy-expert": "captured from Foundry pack trace (authored upstream), unchanged",
                "operations-data-expert": "authored from the corpus seed and the workbook",
                "recommendation": "derived: decision/money from the seed finding (policy-governed)",
                "draft": "authored from the workbook and contract text",
            }
            continue
        if supplier["id"] == ANNTERRA_SUPPLIER_ID:
            lanes = annterra_lanes(invoice, finding, decision, wb_by_number[invoice["invoice_number"]])
            provenance = "adapted from the stage script; claims quote the seed, contracts and workbook"
        else:
            lanes = generic_lanes(invoice, finding, decision, seed)
            provenance = "adapted: CPA1 eval shape, claims from this invoice's seed rows only"
        execution = build_execution(invoice, supplier, seed, lanes, wb_by_number.get(invoice["invoice_number"]))
        execution["provenance"] = provenance
        history.append(execution)
    if live is None:
        raise BundleError("Live invoice missing from seed")

    # History timing: most recent first, spaced through the morning and the days before.
    count = len(history)
    for index, execution in enumerate(reversed(history)):
        # index 0 = most recent; 0..5 within the last 3 hours, then ~3.5 h apart.
        minutes_ago = 18 + index * 27 if index < 6 else 180 + (index - 5) * 211
        execution["started_minutes_before_anchor"] = minutes_ago
        execution["duration_seconds"] = 38 + (index * 7) % 41
    history.sort(key=lambda item: -item["started_minutes_before_anchor"])
    if len(history) != count:
        raise BundleError("history count changed")

    # Every cited ref must resolve to non-blank bundled content.
    def require_ref(ref: str) -> None:
        base = ref.split("#", 1)[0]
        entry = documents.get(base)
        if entry is None:
            raise BundleError(f"Cited ref has no bundled document: {ref}")
        path = REPO / entry["path"]
        if not path.exists() or not path.read_bytes().strip():
            if entry["path"].startswith(BUNDLE_REL) and entry["path"][len(BUNDLE_REL) + 1 :] in outputs:
                return
            raise BundleError(f"Bundled document is missing or blank: {entry['path']}")

    for execution in [*history, live]:
        for lane in execution["expert_evidence"]:
            for item in lane["evidence"]:
                require_ref(item["source_ref"])
        for evidence_id in execution["evidence_ids"]:
            require_ref(f"evidence:{evidence_id}")

    # Manifest.
    flagged = [row for row in workbook_rows if contracted_rate(row["invoice_date"]) == AMENDED_RATE]
    seed_by_number = {inv["invoice_number"]: inv for inv in seed["invoices"]}
    manifest_invoices = []
    for row in workbook_rows:
        rate = contracted_rate(row["invoice_date"])
        over = (Decimal(row["unit_price_billed"]) - rate) * row["bottles"]
        finding = seed_by_number[row["invoice_number"]]["findings"][0]
        manifest_invoices.append(
            {
                **row,
                "seed_status": seed_by_number[row["invoice_number"]]["status"],
                "contracted_rate": money(rate),
                "contract_basis": "MSA Amendment 2 §2" if rate == AMENDED_RATE else "MSA §3 Schedule A",
                "overbilled": money(over),
                "disposition": decision_for(finding),
                "finding_id": finding["id"],
                "evidence_ids": finding["evidence_ids"],
            }
        )
    total_over = sum(Decimal(item["overbilled"]) for item in manifest_invoices)
    recover = sum(Decimal(i["overbilled"]) for i in manifest_invoices if i["disposition"] == "recover")
    review = sum(Decimal(i["overbilled"]) for i in manifest_invoices if i["disposition"] == "review")
    if (total_over, recover, review) != (Decimal("54000.00"), Decimal("36900.00"), Decimal("17100.00")):
        raise BundleError(f"Totals drifted: {total_over} / {recover} / {review}")

    manifest = {
        "schema": "caldova.demo.annterra/manifest",
        "version": MANIFEST_VERSION,
        "fictional": export_info.get("Note"),
        "sources": pins,
        "workbook_export_info": export_info,
        "cross_checks": checks,
        "supplier": {
            "id": ANNTERRA_SUPPLIER_ID,
            "display_id": "SUP-0417",
            "name": "Annterra Pharma Ltd",
            "purchase_order": "PO-CAL-24-1183",
            "product": workbook_rows[0]["product"],
            "sku": workbook_rows[0]["sku"],
        },
        "contract": {
            "msa": "contract-sup-016-annterra-pharma-master-supply-agreement",
            "amendment": "contract-sup-016-annterra-pharma-msa-amendment-2",
            "base_rate": money(BASE_RATE),
            "amended_rate": money(AMENDED_RATE),
            "amended_from": AMENDMENT_EFFECTIVE.isoformat(),
            "amendment_signed": "2026-09-18",
            "monthly_volume_cap": VOLUME_CAP,
            "volume_cap_source": "corpus MSA §2 and Efe's contracts.ts (not in the workbook)",
        },
        "invoices": manifest_invoices,
        "totals": {
            "flagged_invoices": [row["invoice_number"] for row in flagged],
            "overbilled": money(total_over),
            "recover": money(recover),
            "review": money(review),
        },
        "identity": EFE,
        "clock": {"anchor": CLOCK_ANCHOR, "timezone": CLOCK_TIMEZONE},
        "email": {"json": f"{BUNDLE_REL}/email/efe-email.json", "markdown": f"{BUNDLE_REL}/email/efe-email.md"},
        "live_invoice": LIVE_INVOICE,
        "expert_evidence_fixture": {
            "path": f"{BUNDLE_REL}/fixtures/expert-evidence-inv-ann-2610.json",
            "trace_id": TRACE_ID,
            "sha256": sha256_bytes(trace_output_text.encode("utf-8")),
        },
        "documents": documents,
    }
    manifest_text = dumps(manifest)
    manifest_hash = sha256_bytes(manifest_text.encode("utf-8"))
    put_text("manifest.json", manifest_text)
    put_text("manifest.sha256", f"{manifest_hash}  manifest.json\n")

    state = {
        "schema": "caldova.demo.annterra/demo-state",
        "manifest_version": MANIFEST_VERSION,
        "manifest_sha256": manifest_hash,
        "seed": {"path": SEED_REL, "sha256": pins["corpus_seed"]["sha256"]},
        "clock": manifest["clock"],
        "identity": EFE,
        "orchestrator_agent": "assurance-orchestrator",
        "live": {LIVE_INVOICE: live},
        "history": history,
        "documents": documents,
    }
    put_text("generated/demo-state.json", dumps(state))

    drift = []
    for rel, data in sorted(outputs.items()):
        path = BUNDLE / rel
        if check:
            if not path.exists() or path.read_bytes() != data:
                drift.append(rel)
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
    if check:
        expected = {rel for rel in outputs if rel.startswith(("docs/", "email/", "fixtures/", "generated/"))}
        existing = {
            p.relative_to(BUNDLE).as_posix()
            for folder in ("docs", "email", "fixtures", "generated")
            for p in (BUNDLE / folder).rglob("*")
            if p.is_file()
        }
        drift.extend(sorted(existing - expected))
        if drift:
            print("Bundle drift:\n  " + "\n  ".join(drift), file=sys.stderr)
            return 1
        print(f"Bundle up to date. manifest sha256 {manifest_hash}")
        return 0
    print(f"Wrote {len(outputs)} files. manifest sha256 {manifest_hash}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--check", action="store_true", help="fail if generated files differ")
    args = parser.parse_args()
    try:
        return build(check=args.check)
    except BundleError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
