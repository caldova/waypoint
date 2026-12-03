"""The review document's tables have widths Word Online can lay out."""

from __future__ import annotations

import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from xml.etree import ElementTree

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from agent.domain.invoice_review import build_invoice_review_markdown  # noqa: E402
from report_writer import render_report  # noqa: E402

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
TEXT_WIDTH = 12240 - 2 * 1440  # US Letter, 1 inch margins

DETAIL = {
    "invoice_number": "INV-2026-08034",
    "currency": "USD",
    "total_amount": "153000.00",
    "supplier": {"name": "BluePeak Biologics"},
    "invoice_date": "2026-08-07",
    "due_date": "2026-09-21",
    "findings": [
        {
            "id": "f1",
            "severity": "high",
            "status": "escalate",
            "amount_at_risk": "12400.00",
            "title": "Rate above contract",
        }
    ],
    "lines": [
        {"description": "Assay run", "quantity": 2, "unit_price": "100", "amount": "200"},
    ],
}


def _render(markdown: str) -> ElementTree.Element:
    with tempfile.TemporaryDirectory() as out:
        rendered = render_report(report_id="review", markdown=markdown, output_dir=Path(out))
        with zipfile.ZipFile(rendered.docx_path) as docx:
            return ElementTree.fromstring(docx.read("word/document.xml"))


def _text(tbl: ElementTree.Element) -> str:
    return "".join(t.text or "" for t in tbl.iter(f"{W}t"))


def _grid(tbl: ElementTree.Element) -> list[int]:
    return [int(col.get(f"{W}w")) for col in tbl.find(f"{W}tblGrid")]


class ReviewTableWidthTest(unittest.TestCase):
    def test_caution_callout_spans_the_text_width(self) -> None:
        markdown = build_invoice_review_markdown(
            DETAIL,
            None,
            summary="Summary.",
            recommendation="Hold.",
            prepared_on="2026-12-02",
        )
        body = _render(markdown).find(f"{W}body")
        callout = next(
            tbl for tbl in body.iter(f"{W}tbl") if _text(tbl).startswith("CAUTION")
        )

        self.assertIn("Escalate before payment", _text(callout))
        grid = _grid(callout)
        self.assertEqual(len(grid), 1)
        self.assertGreaterEqual(grid[0], 0.8 * TEXT_WIDTH)
        tbl_pr = callout.find(f"{W}tblPr")
        self.assertGreaterEqual(int(tbl_pr.find(f"{W}tblW").get(f"{W}w")), 0.8 * TEXT_WIDTH)
        self.assertEqual(tbl_pr.find(f"{W}tblLayout").get(f"{W}type"), "fixed")
        tc_w = callout.find(f"{W}tr/{W}tc/{W}tcPr/{W}tcW")
        self.assertEqual(int(tc_w.get(f"{W}w")), grid[0])

    def test_every_table_has_non_zero_columns_within_its_container(self) -> None:
        markdown = "\n".join(
            [
                "> [!CAUTION]",
                "> Code inside the callout is a table inside its cell:",
                ">",
                "> ```",
                "> rate = 1.15",
                "> ```",
                "",
                "| Line | Amount |",
                "|---|---|",
                "| Assay run | $200.00 |",
                "",
                "---",
                "",
            ]
        )
        root = _render(markdown)
        tables = list(root.iter(f"{W}tbl"))

        self.assertGreaterEqual(len(tables), 4)
        for tbl in tables:
            grid = _grid(tbl)
            self.assertTrue(grid, _text(tbl))
            self.assertTrue(all(width > 0 for width in grid), _text(tbl))
            self.assertLessEqual(sum(grid), TEXT_WIDTH, _text(tbl))

        tbl_pr_order = ["tblW", "tblBorders", "tblLayout", "tblCellMar", "tblLook"]
        for tbl in tables:
            tags = [el.tag.removeprefix(W) for el in tbl.find(f"{W}tblPr")]
            known = [tag for tag in tags if tag in tbl_pr_order]
            self.assertEqual(known, sorted(known, key=tbl_pr_order.index), _text(tbl))

        nested = root.find(f".//{W}tc/{W}tbl")
        self.assertIsNotNone(nested)
        self.assertLess(sum(_grid(nested)), TEXT_WIDTH)


if __name__ == "__main__":
    unittest.main()
