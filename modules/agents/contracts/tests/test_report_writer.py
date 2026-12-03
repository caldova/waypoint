"""The review document lays out in Word for the web: boxes are paragraphs, tables have widths."""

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


def _paragraph_text(p: ElementTree.Element) -> str:
    return "".join(t.text or "" for t in p.iter(f"{W}t"))


class ReviewTableWidthTest(unittest.TestCase):
    def test_caution_callout_is_a_bordered_shaded_box_not_a_table(self) -> None:
        markdown = build_invoice_review_markdown(
            DETAIL,
            None,
            summary="Summary.",
            recommendation="Hold.",
            prepared_on="2026-12-02",
        )
        body = _render(markdown).find(f"{W}body")

        for tbl in body.iter(f"{W}tbl"):
            self.assertGreater(len(_grid(tbl)), 1, _text(tbl))
        paragraphs = list(body.findall(f"{W}p"))
        title = next(i for i, p in enumerate(paragraphs) if _paragraph_text(p) == "CAUTION")
        box = paragraphs[title : title + 2]
        self.assertTrue(_paragraph_text(box[1]).startswith("Escalate before payment"))
        for p in box:
            p_pr = p.find(f"{W}pPr")
            left = p_pr.find(f"{W}pBdr/{W}left")
            self.assertEqual((left.get(f"{W}val"), left.get(f"{W}color")), ("single", "CF222E"))
            self.assertEqual(p_pr.find(f"{W}shd").get(f"{W}fill"), "FFEBE9")
            ind = p_pr.find(f"{W}ind")
            self.assertGreater(int(ind.get(f"{W}left")), 0)
            tags = [el.tag.removeprefix(W) for el in p_pr]
            self.assertLess(tags.index("pBdr"), tags.index("shd"))
            self.assertLess(tags.index("shd"), tags.index("ind"))

    def test_remaining_tables_have_non_zero_columns_within_their_container(self) -> None:
        markdown = "\n".join(
            [
                "> [!NOTE]",
                "> Code and a list inside a callout flatten with it:",
                ">",
                "> ```",
                "> rate = 1.15",
                "> ```",
                ">",
                "> - list item",
                "",
                "> [!CAUTION]",
                "> A table inside the callout keeps it a table:",
                ">",
                "> | Line | Amount |",
                "> |---|---|",
                "> | Assay run | $200.00 |",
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

        self.assertEqual(len(tables), 3)
        tbl_pr_order = ["tblW", "tblBorders", "tblLayout", "tblCellMar", "tblLook"]
        for tbl in tables:
            grid = _grid(tbl)
            self.assertTrue(grid, _text(tbl))
            self.assertTrue(all(width > 0 for width in grid), _text(tbl))
            self.assertLessEqual(sum(grid), TEXT_WIDTH, _text(tbl))
            tags = [el.tag.removeprefix(W) for el in tbl.find(f"{W}tblPr")]
            known = [tag for tag in tags if tag in tbl_pr_order]
            self.assertEqual(known, sorted(known, key=tbl_pr_order.index), _text(tbl))

        self.assertFalse(any("rate = 1.15" in _text(tbl) for tbl in tables))
        item = next(p for p in root.iter(f"{W}p") if _paragraph_text(p) == "list item")
        ind = item.find(f"{W}pPr/{W}ind")
        self.assertGreater(int(ind.get(f"{W}left")), int(ind.get(f"{W}hanging")))

        nested = root.find(f".//{W}tc/{W}tbl")
        self.assertIsNotNone(nested)
        self.assertLess(sum(_grid(nested)), TEXT_WIDTH)


if __name__ == "__main__":
    unittest.main()
