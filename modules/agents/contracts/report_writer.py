"""Local report rendering for Contracts artifacts."""

from __future__ import annotations

import copy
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
    _flatten_boxes(doc)
    _fit_tables(doc)
    doc.save(docx_path)

    return RenderedReport(
        markdown_path=markdown_path,
        docx_path=docx_path,
    )


def _flatten_boxes(doc) -> None:
    """Turn one-cell boxes (alert callouts, code blocks, rules) into bordered, shaded paragraphs.

    quilldown draws them as one-cell tables. Word for the web's editor lays those out
    zero wide, even with every width set, so a callout runs down the page a letter per
    line. Paragraph borders and shading look the same and need no table layout.
    """
    # Innermost first, so a box inside a box is flattened before its container is checked.
    for tbl in reversed(list(doc.element.body.iter(qn("w:tbl")))):
        _flatten_box(doc, tbl)


def _flatten_box(doc, tbl) -> None:
    rows = list(_rows(tbl))
    cells = list(_cells(rows[0])) if len(rows) == 1 else []
    if len(cells) != 1 or _span(cells[0]) != 1:
        return
    tc = cells[0]
    paragraphs = [child for child in tc if child.tag != qn("w:tcPr")]
    if any(child.tag != qn("w:p") for child in paragraphs):
        return

    tbl_pr = tbl.find(qn("w:tblPr"))
    borders = None if tbl_pr is None else tbl_pr.find(qn("w:tblBorders"))
    margins = None if tbl_pr is None else tbl_pr.find(qn("w:tblCellMar"))
    shd = tc.find(f"{qn('w:tcPr')}/{qn('w:shd')}")
    if shd is None and tbl_pr is not None:
        shd = tbl_pr.find(qn("w:shd"))

    def margin(side: str, default: int) -> int:
        el = None if margins is None else margins.find(qn(f"w:{side}"))
        value = _twips(el, dxa_only=True)
        return value if el is not None else default

    pad = {
        "top": margin("top", 0),
        "left": margin("left", _DEFAULT_CELL_MARGIN),
        "bottom": margin("bottom", 0),
        "right": margin("right", _DEFAULT_CELL_MARGIN),
    }
    for p in paragraphs:
        p_pr = p.find(qn("w:pPr"))
        if p_pr is None:
            p_pr = OxmlElement("w:pPr")
            p.insert(0, p_pr)
        # A quote, code block or rule inside the box keeps its own border and shading;
        # it only moves in with the box's padding.
        styled = p_pr.find(qn("w:pBdr")) is not None or p_pr.find(qn("w:shd")) is not None
        p_bdr = OxmlElement("w:pBdr")
        for side in ("top", "left", "bottom", "right"):
            src = None if borders is None else borders.find(qn(f"w:{side}"))
            if styled or src is None or src.get(qn("w:val")) in (None, "nil", "none"):
                continue
            el = OxmlElement(f"w:{side}")
            for attr in ("w:val", "w:sz", "w:color"):
                if src.get(qn(attr)) is not None:
                    el.set(qn(attr), src.get(qn(attr)))
            # Border-to-text distance is in points; the cell's padding was in twips.
            el.set(qn("w:space"), str(min(round(pad[side] / 20), 31)))
            p_bdr.append(el)
        if len(p_bdr):
            p_pr.append(p_bdr)
        if shd is not None and not styled:
            p_pr.append(copy.deepcopy(shd))
        ind = p_pr.find(qn("w:ind"))
        if ind is None:
            ind = OxmlElement("w:ind")
            p_pr.append(ind)
        if ind.get(qn("w:left")) is None:
            # A list item takes its indent from its numbering level; a direct left
            # indent would replace it, so carry the level's indent over.
            level = _numbering_ind(doc, p_pr)
            for attr in ("w:left", "w:hanging", "w:firstLine"):
                if level is not None and level.get(qn(attr)) is not None and ind.get(qn(attr)) is None:
                    ind.set(qn(attr), level.get(qn(attr)))
        for side in ("left", "right"):
            ind.set(qn(f"w:{side}"), str(_twips(ind, attr=f"w:{side}") + pad[side]))
        _sort_children(p_pr, _P_PR_ORDER)
        tbl.addprevious(p)
    tbl.getparent().remove(tbl)


def _numbering_ind(doc, p_pr):
    """The w:ind of a list paragraph's numbering level, or None."""
    num_pr = p_pr.find(qn("w:numPr"))
    num_id = None if num_pr is None else num_pr.find(qn("w:numId"))
    if num_id is None:
        return None
    ilvl = num_pr.find(qn("w:ilvl"))
    level = "0" if ilvl is None else ilvl.get(qn("w:val"), "0")
    try:
        numbering = doc.part.numbering_part.element
    except (KeyError, NotImplementedError):
        return None
    val = qn("w:val")
    num = next(
        (n for n in numbering.iterchildren(qn("w:num")) if n.get(qn("w:numId")) == num_id.get(val)),
        None,
    )
    abstract_id = None if num is None else num.find(qn("w:abstractNumId"))
    if abstract_id is None:
        return None
    abstract = next(
        (
            a
            for a in numbering.iterchildren(qn("w:abstractNum"))
            if a.get(qn("w:abstractNumId")) == abstract_id.get(val)
        ),
        None,
    )
    lvl = None if abstract is None else next(
        (lv for lv in abstract.iterchildren(qn("w:lvl")) if lv.get(qn("w:ilvl")) == level),
        None,
    )
    return None if lvl is None else lvl.find(f"{qn('w:pPr')}/{qn('w:ind')}")


def _fit_tables(doc) -> None:
    """Give every table a column grid so Word Online can lay it out.

    quilldown sets ``w:tblW`` but leaves ``w:tblGrid`` empty and drops ``w:tcW``,
    which other readers have to guess at.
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


# CT_PPr child order (ECMA-376 17.3.1.26).
_P_PR_ORDER = {
    qn(tag): index
    for index, tag in enumerate(
        (
            "w:pStyle",
            "w:keepNext",
            "w:keepLines",
            "w:pageBreakBefore",
            "w:framePr",
            "w:widowControl",
            "w:numPr",
            "w:suppressLineNumbers",
            "w:pBdr",
            "w:shd",
            "w:tabs",
            "w:suppressAutoHyphens",
            "w:kinsoku",
            "w:wordWrap",
            "w:overflowPunct",
            "w:topLinePunct",
            "w:autoSpaceDE",
            "w:autoSpaceDN",
            "w:bidi",
            "w:adjustRightInd",
            "w:snapToGrid",
            "w:spacing",
            "w:ind",
            "w:contextualSpacing",
            "w:mirrorIndents",
            "w:suppressOverlap",
            "w:jc",
            "w:textDirection",
            "w:textAlignment",
            "w:textboxTightWrap",
            "w:outlineLvl",
            "w:divId",
            "w:cnfStyle",
            "w:rPr",
            "w:sectPr",
            "w:pPrChange",
        )
    )
}


def _sort_children(parent, order: dict[str, int]) -> None:
    # Anything not in the schema list (an extension element) goes just before rPr.
    unknown = order.get(qn("w:rPr"), len(order)) - 0.5
    children = sorted(parent, key=lambda el: order.get(el.tag, unknown))
    for child in children:
        parent.append(child)
