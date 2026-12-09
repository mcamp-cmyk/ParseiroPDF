"""Word files read from their table grid.

A .docx states each table's rows and cells outright, so nothing is guessed
from layout: a cell merged across columns (`w:gridSpan`) is written once and
followed by empty cells, and a cell continuing a vertical merge
(`w:vMerge`) is written empty, so every row keeps the table's column count.
A table nested in a cell stays inside that cell: its text becomes the
cell's text, never rows of the outer table.

Revised documents may mark deleted text with a red highlight
(`w:highlight w:val="red"`, or red shading `w:shd w:fill="FF0000"`); those
runs are dropped, as is tracked deleted text. Green (new) text is kept.

The output is the Markdown shape the tag-tree PDF reader writes (one
`|cell|cell|` line per row, `|---|` after the first) with body order kept
and `# ` headings from the Heading N styles. Read with lxml from the
package itself; python-docx is not needed.
"""
from __future__ import annotations

import re
import zipfile
from pathlib import Path

from lxml import etree

from ..docmodel.model import DELETED, INSERTED, KEPT, Cell, Document, Heading, Paragraph, Run, Table
from ..docmodel.render import render_markdown

_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
_MC = "http://schemas.openxmlformats.org/markup-compatibility/2006"


def _q(tag: str) -> str:
    return f"{{{_NS}}}{tag}"


_T, _P, _R, _TBL, _TR, _TC = (_q(t) for t in ("t", "p", "r", "tbl", "tr", "tc"))
_DEL_TEXT = _q("delText")
_DELETED = {_q("del"), _q("moveFrom")}
_INSERTED = {_q("ins"), _q("moveTo")}
_SPACES = {_q("tab"), _q("br"), _q("cr")}
# The alternative a Word that cannot show the preferred content falls back on
# (a VML copy of a text box): the same text a second time.
_FALLBACK = f"{{{_MC}}}Fallback"
_WRAPPERS = (_q("sdt"), _q("sdtContent"), _q("customXml"))
_HEADING = re.compile(r"heading\s*([1-6])$", re.IGNORECASE)


def docx_to_markdown(path: Path) -> str:
    """The Markdown of a Word file (deleted text left out)."""
    return render_markdown(read_docx(path))


def read_docx(path: Path, *, source: str | None = None) -> Document:
    """The page model of a Word document, read from its table grid."""
    from .convert import content_hash

    path = Path(path)
    with zipfile.ZipFile(path) as z:
        body = etree.fromstring(z.read("word/document.xml")).find(_q("body"))
        try:
            styles = etree.fromstring(z.read("word/styles.xml"))
        except KeyError:
            styles = None
    blocks: list = []
    _emit(body, _heading_levels(styles), blocks)
    return Document(source=source or path.name, sha256=content_hash(path),
                    reader="word-grid", blocks=blocks)


def _emit(container, levels: dict[str, int], blocks: list) -> None:
    for el in container:
        if el.tag == _TBL:
            table = _table(el)
            if table.rows:
                blocks.append(table)
        elif el.tag == _P:
            runs = _runs(el)
            if not "".join(r.text for r in runs).strip():
                continue
            level = levels.get(_style_of(el))
            blocks.append(Heading(level, runs) if level else Paragraph(runs))
        elif el.tag in _WRAPPERS:
            # Content controls wrap ordinary paragraphs and tables.
            _emit(el.find(_q("sdtContent")) if el.tag == _q("sdt") else el, levels, blocks)


def _int_val(el, default: int = 0) -> int:
    try:
        return max(0, int(el.get(_q("val"))))
    except (TypeError, ValueError, AttributeError):
        return default


# A grid column narrower than this (twentieths of a point) is a sliver, not a
# column: the ruled reader's SLIVER, 10 pt.
_SLIVER_TWIPS = 200


def _table(tbl) -> Table:
    # w:gridBefore/w:gridAfter are not read: they are how Word indents a
    # sub-table under its full-width title row. The same table exported
    # to PDF has no cells for them, and a .docx must read as its own PDF does.
    # They still move a row's cells along the grid: a span counts only the
    # columns it covers that are wider than a sliver (a producer skips a 13-twip
    # column with gridBefore in one row and spans it with gridSpan in the
    # next, and the two rows start at the same edge).
    grid = tbl.find(_q("tblGrid"))
    widths = [_twips(col) for col in (grid.findall(_q("gridCol")) if grid is not None else [])]
    rows = []
    for tr in _own(tbl, _TR):
        cells = []
        trpr = tr.find(_q("trPr"))
        before = trpr.find(_q("gridBefore")) if trpr is not None else None
        at = _int_val(before, 0) if before is not None else 0
        for tc in _own(tr, _TC):
            tcpr = tc.find(_q("tcPr"))
            span, continued = 1, False
            if tcpr is not None:
                grid_span = tcpr.find(_q("gridSpan"))
                if grid_span is not None:
                    span = max(1, _int_val(grid_span, 1))
                merge = tcpr.find(_q("vMerge"))
                continued = merge is not None and merge.get(_q("val")) in (None, "continue")
            covered = widths[at:at + span]
            columns = span if len(covered) < span else \
                max(1, sum(1 for w in covered if w is None or w >= _SLIVER_TWIPS))
            at += span
            cells.append(Cell(_runs(tc), col_span=columns, continued=continued))
        rows.append(cells)
    return Table(rows)


def _twips(col) -> int | None:
    """A grid column's width; None when it states none (not a sliver)."""
    try:
        return int(float(col.get(_q("w"))))
    except (TypeError, ValueError):
        return None


def _own(parent, tag: str):
    """`tag` children of `parent`, looking through content-control and
    custom-XML wrappers but not into nested tables."""
    for el in parent:
        if el.tag == tag:
            yield el
        elif el.tag in _WRAPPERS:
            yield from _own(el, tag)


def _visible(el):
    """`el` and its descendants in document order, without fallback copies."""
    yield el
    for child in el:
        if child.tag == _FALLBACK:
            continue
        yield from _visible(child)


def _runs(el) -> list[Run]:
    """The runs of a paragraph or cell, each with its status; paragraphs, tabs
    and line breaks become spaces. A nested table's text stays in its cell."""
    out: list[Run] = []
    for node in _visible(el):
        if node.tag in (_T, _DEL_TEXT):
            text = node.text or ""
            if text:
                out.append(Run(text, _status(node, el, deleted=node.tag == _DEL_TEXT)))
        elif node.tag in _SPACES:
            out.append(Run(" "))
        elif node.tag == _q("noBreakHyphen"):
            out.append(Run("-"))
        elif node.tag == _P and node is not el and out:
            out.append(Run(" "))
    return out


def _status(node, top, *, deleted: bool = False) -> str:
    inserted = False
    parent = node.getparent()
    while parent is not None:
        if parent.tag in _DELETED:
            deleted = True
        elif parent.tag in _INSERTED:
            inserted = True
        elif parent.tag == _R:
            colour = _highlight(parent)
            if colour == "red":
                deleted = True
            elif colour == "green":
                inserted = True
        if parent is top:
            break
        parent = parent.getparent()
    return DELETED if deleted else INSERTED if inserted else KEPT


def _highlight(run) -> str | None:
    """'red' or 'green' for a run on a deletion or insertion mark."""
    rpr = run.find(_q("rPr"))
    if rpr is None:
        return None
    highlight = rpr.find(_q("highlight"))
    if highlight is not None and highlight.get(_q("val")) in ("red", "green"):
        return highlight.get(_q("val"))
    shading = rpr.find(_q("shd"))
    fill = (shading.get(_q("fill")) or "").upper() if shading is not None else ""
    return {"FF0000": "red", "00FF00": "green"}.get(fill)


def _style_of(p) -> str:
    style = p.find(f"{_q('pPr')}/{_q('pStyle')}")
    return style.get(_q("val"), "") if style is not None else ""


def _heading_levels(styles) -> dict[str, int]:
    """Paragraph style id -> heading level, from the style's id or name
    (a French Word names the id `Titre2` but the style `heading 2`)."""
    levels: dict[str, int] = {f"Heading{n}": n for n in range(1, 7)}
    if styles is None:
        return levels
    for style in styles.iter(_q("style")):
        sid = style.get(_q("styleId"), "")
        name = style.find(_q("name"))
        for candidate in (sid, name.get(_q("val"), "") if name is not None else ""):
            m = _HEADING.search(candidate)
            if m:
                levels[sid] = int(m.group(1))
                break
    return levels
