"""Local report rendering for Contracts artifacts."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import quilldown
from docx.oxml import OxmlElement
from docx.oxml.ns import qn

_EMU_PER_TWIP = 635
_DEFAULT_CELL_MARGIN = 108
_MIN_COLUMN_CHARS = 4
_MAX_COLUMN_CHARS = 40


@dataclass(frozen=True)
class RenderedReport:
    markdown_path: Path
    docx_path: Path


def render_report(
    *,
    report_id: str,
    markdown: str,
    output_dir: Path,
) -> RenderedReport:
    output_dir.mkdir(parents=True, exist_ok=True)
    markdown_path = output_dir / f"{report_id}.md"
    docx_path = output_dir / f"{report_id}.docx"

    markdown_path.write_text(markdown, encoding="utf-8")
    doc = quilldown.render_docx(
        quilldown.markdown_to_ir(markdown),
        {"theme": "github", "page_size": "letter", "page_numbers": True},
    )
    _fit_tables(doc)
    doc.save(docx_path)

    return RenderedReport(
        markdown_path=markdown_path,
        docx_path=docx_path,
    )


def _fit_tables(doc) -> None:
    """Give every table a column grid so Word Online can lay it out.

    quilldown sets ``w:tblW`` but leaves ``w:tblGrid`` empty and drops ``w:tcW``.
    Word Online sizes columns from the grid, so alert callouts, code blocks and
    rules (one-cell tables) collapse to one character wide.
    """
    section = doc.sections[-1]
    text_width = int(
        (section.page_width - section.left_margin - section.right_margin)
        / _EMU_PER_TWIP
    )
    # Document order: an outer table is fitted before the tables inside its cells.
    for tbl in doc.element.body.iter(qn("w:tbl")):
        _fit_table(tbl, _available_width(tbl, text_width))


def _fit_table(tbl, available: int) -> None:
    tbl_pr = tbl.find(qn("w:tblPr"))
    if tbl_pr is None:
        tbl_pr = OxmlElement("w:tblPr")
        tbl.insert(0, tbl_pr)
    grid = tbl.find(qn("w:tblGrid"))
    if grid is None:
        grid = OxmlElement("w:tblGrid")
        tbl_pr.addnext(grid)
    if [col for col in grid.iterchildren(qn("w:gridCol")) if _twips(col) > 0]:
        return

    width = _twips(tbl_pr.find(qn("w:tblW")), dxa_only=True) or available
    width = min(width, available)
    weights = _column_weights(tbl)
    columns = len(weights)
    widths = [width * weight // sum(weights) for weight in weights]
    widths[-1] += width - sum(widths)

    _set_width(tbl_pr, "w:tblW", width)
    _sort_tbl_pr(tbl_pr)
    for col in list(grid):
        grid.remove(col)
    for value in widths:
        col = OxmlElement("w:gridCol")
        col.set(qn("w:w"), str(value))
        grid.append(col)

    if columns != 1:
        # Data tables keep autofit so desktop Word still sizes columns to content.
        return
    layout = tbl_pr.find(qn("w:tblLayout"))
    if layout is None:
        layout = OxmlElement("w:tblLayout")
        tbl_pr.append(layout)
        _sort_tbl_pr(tbl_pr)
    layout.set(qn("w:type"), "fixed")
    for tr in _rows(tbl):
        for tc in _cells(tr):
            tc_pr = tc.find(qn("w:tcPr"))
            if tc_pr is None:
                tc_pr = OxmlElement("w:tcPr")
                tc.insert(0, tc_pr)
            _set_width(tc_pr, "w:tcW", width, first=True)


def _column_weights(tbl) -> list[int]:
    """Share of the width per column, by its longest one-column cell text."""
    columns = max((sum(_span(tc) for tc in _cells(tr)) for tr in _rows(tbl)), default=1)
    weights = [_MIN_COLUMN_CHARS] * max(columns, 1)
    for tr in _rows(tbl):
        index = 0
        for tc in _cells(tr):
            span = _span(tc)
            if span == 1 and index < len(weights):
                chars = len("".join(t.text or "" for t in tc.iter(qn("w:t"))))
                weights[index] = max(weights[index], min(chars, _MAX_COLUMN_CHARS))
            index += span
    return weights


def _available_width(tbl, text_width: int) -> int:
    """Text width for a body table; the containing cell's inner width for a nested one."""
    tc = tbl.getparent()
    if tc is None or tc.tag != qn("w:tc"):
        return text_width
    parent_tbl = tc.getparent().getparent()
    parent_grid = parent_tbl.find(qn("w:tblGrid"))
    cols = [] if parent_grid is None else [_twips(col) for col in parent_grid]
    start = 0
    for sibling in _cells(tc.getparent()):
        if sibling is tc:
            break
        start += _span(sibling)
    cell_width = sum(cols[start : start + _span(tc)]) or text_width
    margins = parent_tbl.find(f"{qn('w:tblPr')}/{qn('w:tblCellMar')}")
    left = right = _DEFAULT_CELL_MARGIN
    if margins is not None:
        left = _twips(margins.find(qn("w:left")), dxa_only=True) or left
        right = _twips(margins.find(qn("w:right")), dxa_only=True) or right
    return max(cell_width - left - right, 1)


def _rows(tbl):
    return tbl.iterchildren(qn("w:tr"))


def _cells(tr):
    return tr.iterchildren(qn("w:tc"))


def _span(tc) -> int:
    span = tc.find(f"{qn('w:tcPr')}/{qn('w:gridSpan')}")
    return max(_twips(span, attr="w:val"), 1)


def _twips(el, *, attr: str = "w:w", dxa_only: bool = False) -> int:
    if el is None:
        return 0
    if dxa_only and el.get(qn("w:type"), "dxa") != "dxa":
        return 0
    try:
        return int(el.get(qn(attr), "0"))
    except ValueError:
        return 0


def _set_width(parent, tag: str, width: int, *, first: bool = False) -> None:
    el = parent.find(qn(tag))
    if el is None:
        el = OxmlElement(tag)
        if first:
            parent.insert(0, el)
        else:
            parent.append(el)
    el.set(qn("w:w"), str(width))
    el.set(qn("w:type"), "dxa")


# CT_TblPr child order (ECMA-376 17.4.60). quilldown writes tblLook before tblBorders.
_TBL_PR_ORDER = {
    qn(tag): index
    for index, tag in enumerate(
        (
            "w:tblStyle",
            "w:tblpPr",
            "w:tblOverlap",
            "w:bidiVisual",
            "w:tblStyleRowBandSize",
            "w:tblStyleColBandSize",
            "w:tblW",
            "w:jc",
            "w:tblCellSpacing",
            "w:tblInd",
            "w:tblBorders",
            "w:shd",
            "w:tblLayout",
            "w:tblCellMar",
            "w:tblLook",
            "w:tblCaption",
            "w:tblDescription",
            "w:tblPrChange",
        )
    )
}


def _sort_tbl_pr(tbl_pr) -> None:
    children = sorted(tbl_pr, key=lambda el: _TBL_PR_ORDER.get(el.tag, len(_TBL_PR_ORDER)))
    for child in children:
        tbl_pr.append(child)
