"""Untagged PDFs whose tables are drawn as Word draws them: every cell border a
thin filled rectangle, text typeset in Helvetica, no structure tree.

A page is a list of blocks: a string is a paragraph line, a tuple of strings
one line drawn in pieces a tab apart (a heading's number and title), a list of
rows is a table. A cell is a string, a Run (tests/tagged_pdfgen.Run: red/green
highlights; "\\n" in its text starts a new line; `joined`, `wrap_at`, `gap`,
`new_line` and `invisible` as that module draws them), a Sup (raised and small,
touching the run before it), a list of them, or a dict
{"text": ..., "cols": n, "rows": n} for a merged cell (the cells it covers
are left out of the following rows' lists; "lines": [...] in place of "text"
sets one text along the line of each row it covers, as a report prints a
record's lines in cells merged over them); "open": ("top", "bottom") leaves
those borders of the cell out. A cell dict can also hold "fill": (r, g, b),
the cell's background (0..1 each, drawn under its borders and text), and
"borders": {side: {"width": pt, "colour": (r, g, b)}} for any of "top",
"bottom", "left", "right": that border drawn so thick, in that colour.

A row can also be {"cells": [...], "edges": [x, ...]}: its cells drawn
between borders at those x, as a sub-table whose columns do not line up with
the rest of the table; "hidden": [i, ...] leaves out the border at edges[i];
"fill" fills every cell of the row.

A row is ROW high, and taller by a line for each further line of a run
wrapped with `wrap_at`, or drawn on its cell's next line with `new_line`, in
a cell of that row only ("\\n" lines do not grow it: give such a cell
"rows").

`header` and `footer` are drawn on every page; `{page}` in them becomes the
page number. `columns` draws two lines of text beside each other with no ruling.
A page that draws a wrapped run also draws tests/tagged_pdfgen.py's running
header across the page (PDFium generates a line break at the wrap only on a
page it takes for horizontal lines).

`borders="quads"` draws every border, and every frame, as a closed path of
four corners filled and not stroked, its ends cut at a slant as wide as the
border is thick, where Word draws a thin filled rectangle: as a producer that
draws each side of each cell so.
"""
from __future__ import annotations

from dataclasses import dataclass

from tests.tagged_pdfgen import (EXT_GSTATE, IMAGE, LINE, Run, _esc, _width, advance, images,
                                 lines_of, running_header, show, write_pdf)

COL = 120.0
ROW = 18.0
LEFT = 50.0
THIN = 0.5
PAD = 3.0           # a cell's text from its left border
# How ruled_pdf draws a border: "rects" (a thin filled rectangle) or "quads" (a thin filled path of four corners).
_BORDERS = ["rects"]


@dataclass
class Sup:
    """Text set small and raised against the run before it: the n of Fn."""
    text: str


def fit(first_line: str, room: float) -> float:
    """The width of a column whose cell text ends its first line
    `first_line` `room` pt before the cell's inner edge (its right border
    less PAD, the padding the text shows on the left)."""
    return PAD + _width(first_line) + room + PAD


def _runs(cell) -> list[Run]:
    if isinstance(cell, dict):
        return _runs(cell.get("text", ""))
    if isinstance(cell, (Run, Sup)):
        return [cell]
    if isinstance(cell, str):
        return [Run(cell)] if cell else []
    return [r if isinstance(r, (Run, Sup)) else Run(r) for r in cell]


def _rgb(colour) -> str:
    return " ".join(f"{c:g}" for c in colour)


def _quad(out, colour, corners):
    """A closed path of four corners, filled and not stroked."""
    path = " ".join(f"{x:.2f} {y:.2f} {'m' if k == 0 else 'l'}" for k, (x, y) in enumerate(corners))
    out.append(f"{_rgb(colour)} rg {path} h f")


def _hline(out, x0, x1, y, width=None, colour=(0, 0, 0)):
    w = THIN if width is None else width
    if _BORDERS[0] == "quads":
        _quad(out, colour, [(x0, y - w / 2), (x1, y - w / 2), (x1 - w, y + w / 2), (x0 + w, y + w / 2)])
        return
    out.append(f"{_rgb(colour)} rg {x0:.2f} {y - w / 2:.2f} {x1 - x0:.2f} {w} re f")


def _vline(out, x, y0, y1, width=None, colour=(0, 0, 0)):
    w = THIN if width is None else width
    if _BORDERS[0] == "quads":
        _quad(out, colour, [(x - w / 2, y0), (x - w / 2, y1), (x + w / 2, y1 - w), (x + w / 2, y0 + w)])
        return
    out.append(f"{_rgb(colour)} rg {x - w / 2:.2f} {y0:.2f} {w} {y1 - y0:.2f} re f")


def _side(cell, name: str) -> dict:
    """How a cell's border on one side is drawn: width and colour."""
    spec = cell.get("borders", {}).get(name) if isinstance(cell, dict) else None
    return {"width": None, "colour": (0, 0, 0), **(spec or {})}


def _fill(out, cell, x0, y0, x1, y1, row_fill=None):
    colour = cell.get("fill") if isinstance(cell, dict) else None
    colour = colour or row_fill
    if colour is not None:
        out.append(f"{_rgb(colour)} rg {x0:.2f} {y0:.2f} {x1 - x0:.2f} {y1 - y0:.2f} re f")


def _text(out, runs, x, y):
    start, before = x, None
    for k, run in enumerate(runs):
        if isinstance(run, Run) and run.new_line and isinstance(before, Run):
            y -= LINE * len(lines_of(before))       # the cell's next line
            x = start
        before = run
        if isinstance(run, Sup):
            x -= _width(" ")            # touching the run before it
            out.append(f"0 0 0 rg BT /F1 6 Tf {x:.2f} {y + 4:.2f} Td ({_esc(run.text)}) Tj ET")
            x += _width(run.text, 6) + _width(" ")
            continue
        if run.joined and k:
            x -= _width(" ")            # drawn straight after the run before it
        w = advance(run)
        if run.red or run.green:
            colour = "1 0 0" if run.red else "0 1 0"
            if run.wrap_at is None:
                out.append(f"{colour} rg {x:.2f} {y - 2:.2f} {w:.2f} 10 re f")
            else:
                for n, (_, line) in enumerate(lines_of(run)):
                    out.append(f"{colour} rg {x:.2f} {y - 2 - LINE * n:.2f} {_width(line):.2f} 10 re f")
        if run.invisible:
            out.extend(images(run, x, y))
        out.append(show(run, x, y, font="/F2" if run.italic else "/F1", digits=2))
        x += w + _width(" ")


def _wraps(blocks) -> bool:
    """Whether a page's blocks draw a run wrapped with `wrap_at`."""
    for block in blocks:
        if isinstance(block, list):
            for row in block:
                for cell in (row["cells"] if isinstance(row, dict) else row):
                    if any(isinstance(r, Run) and r.wrap_at is not None for r in _runs(cell)):
                        return True
    return False


def _height(cells) -> float:
    """A row's height: a line more for each further line of a wrapped run,
    and for each run drawn on its cell's next line."""
    lines = 1
    for cell in cells:
        if isinstance(cell, dict) and cell.get("rows", 1) > 1:
            continue
        runs = [r for r in _runs(cell) if isinstance(r, Run)]
        lines = max(lines, 1 + sum(r.new_line for r in runs[1:])
                    + sum(len(lines_of(r)) - 1 for r in runs if r.wrap_at is not None))
    return ROW + LINE * (lines - 1)


def _table(out, rows, top, hidden=(), open_top=False, open_bottom=False, widths=None) -> float:
    """Draw a table whose top border is at `top`; return its bottom."""
    covered: set[tuple[int, int]] = set()
    placed = []      # (row, col, cols, rows, cell)
    for r, row in enumerate(rows):
        if isinstance(row, dict):       # a row with borders of its own
            continue
        c = 0
        for cell in row:
            while (r, c) in covered:
                c += 1
            cols = cell.get("cols", 1) if isinstance(cell, dict) else 1
            span = cell.get("rows", 1) if isinstance(cell, dict) else 1
            for dr in range(span):
                for dc in range(cols):
                    covered.add((r + dr, c + dc))
            placed.append((r, c, cols, span, cell))
            c += cols
    tops = [top]
    for row in rows:
        tops.append(tops[-1] - _height(row["cells"] if isinstance(row, dict) else row))

    def edge(c):
        return LEFT + c * COL if widths is None else LEFT + sum(widths[:c])

    for r, c, cols, span, cell in placed:
        x0, x1 = edge(c), edge(c + cols)
        y1, y0 = tops[r], tops[r + span]
        opened = cell.get("open", ()) if isinstance(cell, dict) else ()
        _fill(out, cell, x0, y0, x1, y1)
        if not (open_top and r == 0) and "top" not in opened:
            _hline(out, x0, x1, y1, **_side(cell, "top"))
        if not (open_bottom and r + span == len(rows)) and "bottom" not in opened:
            _hline(out, x0, x1, y0, **_side(cell, "bottom"))
        if c not in hidden:
            _vline(out, x0, y0, y1, **_side(cell, "left"))
        if c + cols not in hidden:
            _vline(out, x1, y0, y1, **_side(cell, "right"))
        if isinstance(cell, dict) and "lines" in cell:
            for k, text in enumerate(cell["lines"]):
                _text(out, _runs(text), x0 + PAD, tops[r + k] - 13)
        else:
            _text(out, _runs(cell), x0 + PAD, y1 - 13)
    for r, row in enumerate(rows):
        if not isinstance(row, dict):
            continue
        y1, y0 = tops[r], tops[r + 1]
        edges = row["edges"]
        hidden_edges = set(row.get("hidden", ()))
        for i, (cell, x0, x1) in enumerate(zip(row["cells"], edges, edges[1:])):
            _fill(out, cell, x0, y0, x1, y1, row.get("fill"))
            _hline(out, x0, x1, y1, **_side(cell, "top"))
            _hline(out, x0, x1, y0, **_side(cell, "bottom"))
            if i not in hidden_edges:
                _vline(out, x0, y0, y1, **_side(cell, "left"))
            if i + 1 not in hidden_edges:
                _vline(out, x1, y0, y1, **_side(cell, "right"))
            _text(out, _runs(cell), x0 + PAD, y1 - 13)
    return tops[-1]


def ruled_pdf(pages: list[list], *, header: str | None = None, footer=None,
              columns: tuple[str, str] | list | None = None, hidden: tuple = (),
              split_row: bool = False, hidden_in: tuple | None = None,
              footer_right: list[str] | None = None, footer_raised: tuple = (),
              footer_artifact: bool = False, widths=None, frames=None, borders: str = "rects") -> bytes:
    """`columns` draws three lines in two columns with no ruling (a pair of
    texts, numbered on), or the (left, right) lines given as a list.

    `hidden` names grid column boundaries (1 = between the 1st and the
    second column) drawn with no border, as Word draws an invisible one.

    `split_row` draws the last table of each page but the last with no bottom
    border, and the first table of each page but the first with no top
    border: a row Word split over the page break. `hidden_in=(table, column)`
    hides one column boundary in one table (0-based, across the document).
    `footer` is one text for every page, or a list with each page's (None
    for none); `footer_artifact` marks it `/Artifact`, as a tagged Word
    export marks its footers. `footer_right` draws each page's own text on
    the footer's line, as a document names the section a page belongs to.
    `footer_raised` names the pages (1-based) whose footer sits a line
    higher, as when that name wraps.

    `widths` gives the tables' column widths (one list for every table, or a
    dict by table, 0-based across the document), COL each by default.
    `frames` maps a page (1-based) to rectangles (x0, y0, x1, y1) drawn over
    it as thin frames, as a report draws a frame over the
    text around it. `borders` draws them all as thin filled rectangles
    ("rects") or as thin filled paths of four corners ("quads")."""
    if borders not in ("rects", "quads"):
        raise ValueError(f"no such borders: {borders!r}")
    _BORDERS[0] = borders
    try:
        return _ruled_pdf(pages, header=header, footer=footer, columns=columns, hidden=hidden, split_row=split_row,
                          hidden_in=hidden_in, footer_right=footer_right, footer_raised=footer_raised,
                          footer_artifact=footer_artifact, widths=widths, frames=frames)
    finally:
        _BORDERS[0] = "rects"


def _ruled_pdf(pages, *, header, footer, columns, hidden, split_row, hidden_in, footer_right, footer_raised,
               footer_artifact, widths, frames) -> bytes:
    table_no = [0]
    objs: dict[int, bytes] = {}
    page_ids = []
    next_obj = 10
    invisible = False
    for number, blocks in enumerate(pages, 1):
        out: list[str] = []
        y = 780.0
        if header:
            _text(out, [Run(header.format(page=number))], LEFT, 815)
        if _wraps(blocks):
            out.append(running_header(digits=2))
        tables = [i for i, b in enumerate(blocks) if not isinstance(b, str)]
        for i, block in enumerate(blocks):
            if isinstance(block, tuple):        # pieces of one line, a tab apart
                x = LEFT
                for piece in block:
                    _text(out, [Run(piece)], x, y)
                    x += _width(piece) + 30
                y -= 16
            elif isinstance(block, str):
                _text(out, [Run(block)], LEFT, y)
                y -= 16
            else:
                which = hidden
                if hidden_in is not None:
                    which = (hidden_in[1],) if table_no[0] == hidden_in[0] else ()
                given = widths.get(table_no[0]) if isinstance(widths, dict) else widths
                table_no[0] += 1
                y = _table(out, block, y + 10, which,
                           open_top=split_row and number > 1 and i == tables[0],
                           open_bottom=split_row and number < len(pages) and i == tables[-1],
                           widths=given) - 16
        if columns and number == 1:
            pairs = (columns if isinstance(columns, list) else
                     [(columns[0], columns[1]), (columns[0] + " 2", columns[1] + " 2"),
                      (columns[0] + " 3", columns[1] + " 3")])
            for k, (left, right) in enumerate(pairs):
                _text(out, [Run(left)], LEFT, y - 12 * k)
                _text(out, [Run(right)], LEFT + 250, y - 12 * k)
        text = footer if footer is None or isinstance(footer, str) else (
            footer[number - 1] if number <= len(footer) else None)
        if text:
            if footer_artifact:
                out.append("/Artifact BMC")
            for k, line in enumerate(text.format(page=number).split("\n")):     # one line each
                # A tab sets a word apart: its own text object, as Word draws a
                # field, so PDFium generates the space between.
                _text(out, [Run(w) for w in line.split("\t")], LEFT, (40 if number in footer_raised else 30) - 10 * k)
            if footer_artifact:
                out.append("EMC")
        if footer_right:
            # Drawn after a second footer line, as Word writes the footer's
            # right column after its left one.
            _text(out, [Run(f"Page {number}")], LEFT, 20)
            _text(out, [Run(footer_right[number - 1])], LEFT + 330, 30)
        for x0, y0, x1, y1 in (frames or {}).get(number, ()):
            _hline(out, x0, x1, y0)
            _hline(out, x0, x1, y1)
            _vline(out, x0, y0, y1)
            _vline(out, x1, y0, y1)
        stream = "\n".join(out).encode("latin-1")
        invisible = invisible or b"/GSi gs" in stream
        content, page = next_obj, next_obj + 1
        next_obj += 2
        objs[content] = b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream"
        objs[page] = (b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] "
                      b"/Resources << /Font << /F1 6 0 R /F2 7 0 R >>%s >> /Contents %d 0 R >>"
                      % (b" /ExtGState 8 0 R /XObject << /Im0 9 0 R >>" if b"/GSi gs" in stream else b"",
                         content))
        page_ids.append(page)
    objs[1] = b"<< /Type /Catalog /Pages 2 0 R >>"
    objs[2] = (f"<< /Type /Pages /Kids [{' '.join(f'{p} 0 R' for p in page_ids)}] "
               f"/Count {len(page_ids)} >>").encode()
    objs[6] = b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"
    objs[7] = b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Oblique >>"
    if invisible:
        objs[8] = EXT_GSTATE
        objs[9] = IMAGE
    return write_pdf(objs, header=b"%PDF-1.7\n")
