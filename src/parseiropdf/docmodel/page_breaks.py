"""A table row Word breaks across a page, joined back into one row.

Word draws a border at the page break, and its tag tree often tags the part
on the following page as a row of its own (so does the ruled grid, which sees the
border): the rest of a value, of a description, or of a list. Read
as a row, that part loses the text to its row, or reads as a row of its
own (a stray `|||TOT|`, the end of a long word, read as a value).

The part on the following page has no text where its row starts, and text only
in cells where the row above has some. A row that starts in its own column,
an indented sub-item (in a column the row above leaves empty), a row
of another shape (a sub-table's header under a data row) and a row under a
cell merged down the rows are rows. For tables of entries only: a
matrix may stack the rows of one record on purpose, and is read with
`join_split_rows` off.

The tag tree may tag the part with only the cells that have text (a
list going on under the Value and Description columns, a note under
Description): fewer cells than its row. Such a part is set under the columns
of the row above where the page draws its text, each cell under the cell of
that row whose text starts where its own does, and is then held to the same
rule. Every cell must be so placed, in order, or the part is read as tagged:
a row tagged with an empty cell is a row of its own (a row at a page's top
tagged with its empty first cell, whose entries align with the columns of
the rows above it). Word closes both parts at the
page break with a border, as it closes every row, so the drawn grid tells
nothing more: a bar the page breaks (one cell, starting where the row above
starts) is two rows.
"""
from __future__ import annotations

from .model import Cell, Paragraph, Run, Table

# Text starting this close to where a cell's text of the row above starts is
# in that cell's column (tagged_pdf._SAME_COLUMN).
_SAME_COLUMN = 2.0


def join_page_split_rows(blocks: list) -> int:
    """Join, in place, each table row that continues the row above it over a
    page break, in its table or in the table before it when the two tables
    meet at that break (the ruled grid starts a table on each page); a table
    the join leaves empty is dropped. Returns how many rows were joined."""
    joined = 0
    previous = None             # the table just before, with nothing between
    for block in list(blocks):
        if not isinstance(block, Table):
            previous = None
            continue
        rows = []
        for row in block.rows:
            above = rows[-1] if rows else (previous.rows[-1] if previous and previous.rows else None)
            part = _placed(above, row) if above is not None else None
            if part is not None and _continues(above, part):
                for top, below in zip(above, part):
                    if below.text().strip():
                        top.runs = top.runs + [Run(" ")] + below.runs
                    elif below.runs:
                        top.runs = top.runs + below.runs     # struck text, kept
                joined += 1
                continue
            rows.append(row)
        block.rows = rows
        if not rows:
            blocks.remove(block)
            continue
        previous = block
    return joined


def _continues(above, row) -> bool:
    top, bottom = _pages(above), _pages(row)
    if not top or not bottom or min(bottom) <= max(top) or len(above) != len(row):
        return False
    has_above = [bool(c.text().strip()) for c in above]
    has_row = [bool(c.text().strip()) for c in row]
    if not any(has_above) or not any(has_row):
        return False
    start = has_row.index(True)
    # A row under a cell merged down the rows starts with that cell's
    # continuation: it is a row (Type ER over BOUT and RANK).
    return (has_above.index(True) < start and not any(c.continued for c in row[:start])
            and all(has_above[i] for i, has in enumerate(has_row) if has))


def _placed(above, row):
    """`row` cell for cell under `above`: itself when as wide; when it has
    fewer cells, a row as wide as `above` with each of its cells under the
    cell of `above` whose text starts where its own does, in order, and
    empty cells elsewhere. None when a cell has no such place: when it has
    no text or no position (a row tagged with its empty cells is a row of
    its own, as a row at a page's top whose entries align with the columns
    of the rows above it), or when the row continues a
    cell merged down the rows or spans columns. It is then read as tagged.

    A limit: a genuine new row at a page's top that Word tags without its
    empty cells, each of its cells' text drawn under a later column of the
    row above, in order, reads as the row above's continuation: nothing on
    the page or in the tag tree tells it from a part of a row. Counted on
    a large set of tagged documents: 8,096 rows are tagged short and placed
    under the row above, and 2 of them join it over a page break; both are
    the continuation of a cell's text, none a row of its own."""
    if len(row) == len(above):
        return row
    if len(row) > len(above) or any(c.continued or c.col_span != 1 for c in row):
        return None
    starts = [_left(c) for c in above]
    out = [Cell() for _ in above]
    after = -1
    for cell in row:
        x = _left(cell)
        column = next((j for j, start in enumerate(starts) if j > after and start is not None
                       and abs(start - x) <= _SAME_COLUMN), None) if x is not None else None
        if column is None:
            return None
        out[column], after = cell, column
    return out


def _left(cell) -> float | None:
    """Where a cell's text starts on its page: its leftmost run with text."""
    xs = [r.bbox[0] for r in cell.runs if r.bbox is not None and r.text.strip()]
    return min(xs) if xs else None


def _pages(row) -> set[int]:
    return {r.page for c in row for r in c.runs if r.page is not None and r.text.strip()}


def return_runs_to_their_pages(blocks: list) -> int:
    """Move, in place, each run a table cell holds from an earlier page than
    the run before it back to its page, as a paragraph before the first
    block of a later page. A cell reads in page order: such a run is text
    of another page the tag tree filed there (a line of page 9's body
    text in a cell on page 18). Returns how many runs moved."""
    strays: list[Run] = []
    for block in blocks:
        if not isinstance(block, Table):
            continue
        for row in block.rows:
            for cell in row:
                kept, last = [], None
                for run in cell.runs:
                    if run.page is not None and run.text.strip():
                        if last is not None and run.page < last:
                            strays.append(run)
                            continue
                        last = run.page
                    kept.append(run)
                if len(kept) != len(cell.runs):
                    cell.runs = _trim_spaces(kept)
    for run in strays:
        at = next((k for k, b in enumerate(blocks) if (_first_page(b) or -1) > run.page), len(blocks))
        blocks.insert(at, Paragraph([run]))
    return len(strays)


def _first_page(block):
    runs = ([r for row in block.rows for c in row for r in c.runs] if isinstance(block, Table)
            else getattr(block, "runs", []))
    pages = [r.page for r in runs if r.page is not None and r.text.strip()]
    return min(pages) if pages else None


def _trim_spaces(runs: list[Run]) -> list[Run]:
    """`runs` without the spaces doubled or left at an end by a run taken out."""
    out: list[Run] = []
    for run in runs:
        if not run.text.strip() and (len(out) == 0 or not out[-1].text.strip()):
            continue
        out.append(run)
    while out and not out[-1].text.strip():
        out.pop()
    return out
