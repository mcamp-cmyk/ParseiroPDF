"""The lattice engine: a table read from the grid it is drawn in.

A grid is drawn, not inferred: the page's canonical drawing (drawing.py) holds its rulings, and the engine reads three
facts of the file, with no assumption about what kind of table it is: the drawing's grid, the text layer's order (Word.seq), and what kind of
text a column holds (its type profile: figures, words, marks).

1. The grid. A grid is a connected set of rulings, horizontal and upright, each crossing or touching another within
   JOIN (the drawing's measured tolerance), that rules a cell. Its atomic boxes lie between its consecutive levels of
   each direction (levels within JOIN being one). A side of a box is drawn where one ruling at its level runs along
   it, end to end, give or take JOIN. Its cells are the boxes joined wherever the side between them is not drawn; a
   box joined so to the grid's outside is no cell, nor are boxes so joined that do not fill the rectangle they span
   (a cell is a rectangle, its boxes no other cell's). A ruling drawn in white does not show, a
   shade's edge is an area's, and a ruling in dots or short dashes is none of the grid's: none is a side. The grid's
   box is its cells' hull. Its words are the body's words whose middle lies in a cell. A printed line lies in a row:
   the highest row that each cell it has words in spans (a cell spanning several rows belongs to the first of them;
   a line ruled in other columns beside it keeps its own row).
   The grid draws no columns for its words, and is no table, when a line sets in a cell one band wide a segment
   (document.Segment) after another, each with a letter or a figure (a mark beside a value is the value's): headings,
   or a panel's own table, or a label and its value, set apart where the grid draws one cell.
2. The header: the grid's top rows. Its depth is, in this order: down to the row holding the foot of the header the
   reader read in this grid from a band of cells (its band rules, body_table.py's rules 3 and 2; the foot of the
   words that name each of its columns; that row the grid's last with words, the grid is that header alone, and no
   table); else the grid's leading rows whose words are all bold, unless every row is; else its leading rows that
   differ in type profile from the column under them (no figure where the column under them holds figures alone, and
   one such column at least). A row of headings under labels then joins the header: each of its words under a cell of
   the header spanning several bands (a label, or a title), two of its cells or more under one such cell, none of its
   words of the type the column under it holds, the words of a label and its value not asked: those of a cell drawn
   over several bands one of whose printed lines runs, left to right, from a bold word to one that is not (the
   label names the column; its value is no value of the column under it). The row's other cells decide, and a row
   with no other cell is no row of the columns' values.
   A grid with no header row is furniture, and so is one whose header names fewer than two columns, or
   under which no word is set; a grid whose body is one row of several printed lines is a frame, its lines ruled
   apart by nothing; one in which a row of column headings starts another table (its words all bold in two
   cells or more, and the header's words again, or drawn with a side no row above it draws) holds more than one
   table. None of them is a table.
   A cell of the header names each column it spans, at the tier of its top row (reading.names: a label first); one
   spanning every band is the table's title and names none; one spanning several bands that holds headings set apart
   (two segments on a line) names each band from its words over it. A column is a run of the grid's upright bands
   under the same header cells; a column under no heading joins the column on its left (on its right at the table's
   left edge). A turned word is read along its turn: from its foot up when turned anticlockwise, the text pdfplumber
   reads backwards set right.
3. The rows. Under the header, every line is a row whatever its weight. Two rows of the grid are one record unless a
   side is drawn between them over a column where either holds a word. In a row of several printed lines with
   no side drawn between them, the lines are one record when the grid's sides show records (a side between two
   records drawn over part of the grid's columns only).
   Otherwise its sides all run across it and part groups, not records, and the content stream may show that two
   lines are one record: interleaved, the lower line's first word written before the upper line's last (a record
   written cell by cell). Lines written in succession show nothing (a producer writes a record's rows in turn,
   as it writes a group's records), nor do lines whose place is not known: the reader's reading of that pair
   stays, and with none, they are two. A grid in which two lines parted by a side are interleaved is written by
   columns, not by records: its order shows nothing. The words of one cell on a line go to the column of its first
   word; in a cell drawn over several upright bands, each segment of the line (words set apart, document.Segment)
   goes to the column holding the middle of its first word (a line of labels and names written across the grid's
   columns in one cell), and a line of one segment keeps the column of its first word. A row the reader read as a
   group's heading, of the same words, is one.

What it replaces (`replace`): the reader's tables there, by the grids read as tables. A table of the reader touches a
grid where one of its words, or the midpoint of a cell of its header, lies in the grid's box (the innermost grid with
words holding it). A grid read as a table replaces the reader's tables it touches when each of them has its header
cells that lie in a grid (one at least) in grids read as tables that replace too (the midpoint of the cell in their
boxes: a cell of the reader's header may join words of several of a grid's boxes; a header in no grid, a title set
over two grids, keeps the reader's reading), and each word of such a table lies:
- in a cell of those grids;
- in the box of a grid drawn beside: overlapping in width none of the grids holding the table's header (a panel or a
  box set beside the table);
- in no grid, its middle under the foot of the header's grids or over their top (a note, a title, a line of
  officials: the reader's table ran on past the grid), unless its line is set on a rule drawn outside every grid,
  between the word's middle and its foot (a line to write on: a form's, a signature block's);
- or in a grid that replaces nothing drawn wholly under the foot of the header's grids or over their top (the next
  block, a box of officials, a frame), unless that grid draws again the columns of a grid holding the header (every
  inner side of the one drawn again by the other, within TOUCH: the table going on in it, regions.py's 3), or
  draws headings over cells left blank to write in: its first row with words holds no cell of figures alone and
  each row under it, one at least, words in fewer cells (a box of signatures). Such a grid is a table of its own
  that the grid's reading does not find, and the reader's rows are all that is read of it.
Those words are then in no table. Any other word keeps the reader's reading: in no grid beside the grids, on a line
of their rows (a mark set beside a row); in a frame around the grid; or in a grid that replaces but in no cell of it.
Elsewhere the reader's reading stands, and a grid touching no table of the reader is read as a table of its own.
The tables are given in reading order.
"""
from __future__ import annotations

import bisect
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from .document import PT_PER_MM, WORD_GAP_EM, Box, Page, Word
from .drawing import JOIN, Ruling, drawing
from .reading import Engine, Evidence, HeaderCell, RowRead, Source, TableReading, table

# How far apart, in mm, two levels of one direction may lie and be one level of a grid, and how far a ruling may stop
# short of a box's corner and still draw its side: the drawing's own tolerance (drawing.JOIN, measured).
TOUCH = JOIN


@dataclass(frozen=True)
class Cell:
    """A cell of a grid: the atomic boxes it joins, upright bands `first` to `last`, horizontal bands `top` to
    `bottom` (indexes)."""
    first: int
    last: int
    top: int
    bottom: int


@dataclass(frozen=True)
class Grid:
    """A grid (the module's docstring): its upright levels, left to right, and horizontal ones, top to bottom; its
    cells; and where its horizontal sides are drawn: (level index, band index) pairs, the band between upright
    levels `band` and `band + 1`."""
    xs: tuple[float, ...]
    ys: tuple[float, ...]
    cells: tuple[Cell, ...]
    drawn: frozenset[tuple[int, int]]
    sides: frozenset[tuple[int, int]] = frozenset()     # (upright level index, horizontal band): its sides drawn

    @property
    def box(self) -> Box:
        return Box(self.xs[min(c.first for c in self.cells)], self.ys[min(c.top for c in self.cells)],
                   self.xs[max(c.last for c in self.cells) + 1], self.ys[max(c.bottom for c in self.cells) + 1])

    def band(self, values: Sequence[float], v: float) -> int | None:
        """The band of `values` (xs or ys) that holds `v`, None outside them."""
        k = bisect.bisect_right(values, v) - 1
        return k if 0 <= k < len(values) - 1 else None


def _middle(word: Word) -> tuple[float, float]:
    return (word.box.x0 + word.box.x1) / 2, (word.box.top + word.box.bottom) / 2


def _levels(values: Iterable[float]) -> list[float]:
    """Values within TOUCH of the first of a run as one level: the run's mean."""
    out: list[list[float]] = []
    for v in sorted(values):
        if out and v - out[-1][0] <= TOUCH:
            out[-1].append(v)
        else:
            out.append([v])
    return [sum(run) / len(run) for run in out]


def _touch(h: Ruling, v: Ruling) -> bool:
    """Whether a horizontal ruling and an upright one cross or touch, their inks within TOUCH."""
    return (h.lo - TOUCH - v.thickness / 2 <= v.level <= h.hi + TOUCH + v.thickness / 2
            and v.lo - TOUCH - h.thickness / 2 <= h.level <= v.hi + TOUCH + h.thickness / 2)


def _components(hs: list[Ruling], vs: list[Ruling]) -> list[tuple[list[Ruling], list[Ruling]]]:
    """The connected sets of crossing or touching rulings."""
    parent = list(range(len(hs) + len(vs)))

    def find(k: int) -> int:
        while parent[k] != k:
            parent[k] = parent[parent[k]]
            k = parent[k]
        return k

    order = sorted(range(len(vs)), key=lambda k: vs[k].level)
    levels = [vs[k].level for k in order]
    reach = max((v.thickness for v in vs), default=0.0) / 2 + TOUCH
    for i, h in enumerate(hs):
        for k in order[bisect.bisect_left(levels, h.lo - reach):bisect.bisect_right(levels, h.hi + reach)]:
            if _touch(h, vs[k]):
                a, b = find(i), find(len(hs) + k)
                if a != b:
                    parent[a] = b
    groups: dict[int, tuple[list[Ruling], list[Ruling]]] = {}
    for i, h in enumerate(hs):
        groups.setdefault(find(i), ([], []))[0].append(h)
    for k, v in enumerate(vs):
        groups.setdefault(find(len(hs) + k), ([], []))[1].append(v)
    return list(groups.values())


def _covered(rulings: list[Ruling], level: float, a: float, b: float) -> bool:
    """Whether a ruling at `level` runs from `a` to `b`, give or take TOUCH."""
    return any(abs(r.level - level) <= TOUCH and r.lo <= a + TOUCH and r.hi >= b - TOUCH for r in rulings)


def _grid(hs: list[Ruling], vs: list[Ruling]) -> Grid | None:
    """The grid a connected set of rulings draws (the module's docstring, 1), None when it rules no cell."""
    xs, ys = _levels(v.level for v in vs), _levels(h.level for h in hs)
    nx, ny = len(xs) - 1, len(ys) - 1
    upright = [[_covered(vs, xs[i], ys[j], ys[j + 1]) for j in range(ny)] for i in range(nx + 1)]
    level = [[_covered(hs, ys[j], xs[i], xs[i + 1]) for i in range(nx)] for j in range(ny + 1)]

    def open_sides(i: int, j: int):
        """The boxes beside box (i, j) with no side drawn between, and None for the outside."""
        for di, dj, drawn in ((-1, 0, upright[i][j]), (1, 0, upright[i + 1][j]),
                              (0, -1, level[j][i]), (0, 1, level[j + 1][i])):
            if not drawn:
                ni, nj = i + di, j + dj
                yield (ni, nj) if 0 <= ni < nx and 0 <= nj < ny else None

    region: dict[tuple[int, int], int] = {}
    outside = set()
    regions: list[list[tuple[int, int]]] = []
    for i in range(nx):
        for j in range(ny):
            if (i, j) in region:
                continue
            k = len(regions)
            stack, members, open_ = [(i, j)], [], False
            region[(i, j)] = k
            while stack:
                box = stack.pop()
                members.append(box)
                for other in open_sides(*box):
                    if other is None:
                        open_ = True
                    elif other not in region:
                        region[other] = k
                        stack.append(other)
            regions.append(members)
            if open_:
                outside.add(k)
    cells = []
    for k, m in enumerate(regions):
        first, last = min(i for i, _ in m), max(i for i, _ in m)
        top, bottom = min(j for _, j in m), max(j for _, j in m)
        if k not in outside and len(m) == (last - first + 1) * (bottom - top + 1):
            cells.append(Cell(first, last, top, bottom))       # a region filling its hull: a rectangle
    if not cells:
        return None
    drawn = frozenset((j, i) for j in range(ny + 1) for i in range(nx) if level[j][i])
    sides = frozenset((i, j) for i in range(nx + 1) for j in range(ny) if upright[i][j])
    return Grid(tuple(xs), tuple(ys), tuple(cells), drawn, sides)


def grids(page: Page) -> list[Grid]:
    """The grids the page draws (the module's docstring, 1), top to bottom: found once for the page's drawing and kept
    on the page with it, for every engine that reads them (this one, the columns engine, the region pass)."""
    d = drawing(page)
    try:
        kept = page._grids
    except AttributeError:
        kept = None
    if kept is None or kept[0] is not d:
        hs = [r for r in d.horizontal if not r.dotted]
        vs = [r for r in d.vertical if not r.dotted]
        found = [g for h, v in _components(hs, vs) if (g := _grid(h, v)) is not None]
        kept = (d, tuple(sorted(found, key=lambda g: (g.box.top, g.box.x0))))
        page._grids = kept
    return list(kept[1])


# -- a grid read as a table ---------------------------------------------------------------------------------------

def _kind(word: Word) -> int:
    """What a word is: 0 a figure (digits and no letter), 1 a word (a letter), 2 a mark."""
    if any(ch.isalpha() for ch in word.text):
        return 1
    return 0 if any(ch.isdigit() for ch in word.text) else 2


def _profile(words: Sequence[Word]) -> frozenset[int]:
    return frozenset(_kind(w) for w in words)


FIGURES = frozenset({0})                # a cell of figures alone
MARK = 2                                # a word of neither letters nor figures


def _turned(words: list[Word]) -> str:
    """Turned words read along their turn (the module's docstring, 2): in lines across the turn, each from its start,
    a space where the gap along it is a word space or more (document.WORD_GAP_EM)."""
    turn = words[0].turn
    upright = turn in (90, 270)

    def across(w: Word) -> float:
        return (w.box.x0 + w.box.x1) / 2 if upright else (w.box.top + w.box.bottom) / 2

    def start(w: Word) -> float:
        return {90: -w.box.bottom, 270: w.box.top, 180: -w.box.x1}.get(turn, w.box.x0)

    def end(w: Word) -> float:
        return {90: -w.box.top, 270: w.box.bottom, 180: -w.box.x0}.get(turn, w.box.x1)

    lines: list[list[Word]] = []
    for w in sorted(words, key=across):
        size = w.size / PT_PER_MM
        if lines and abs(across(w) - across(lines[-1][0])) <= size / 2:
            lines[-1].append(w)
        else:
            lines.append([w])
    if turn in (180, 270):
        lines.reverse()                                 # the first line lies lowest, or rightmost
    out = []
    for line in lines:
        line.sort(key=start)
        text = line[0].text[::-1] if turn in (90, 180) else line[0].text
        for before, w in zip(line, line[1:]):
            part = w.text[::-1] if turn in (90, 180) else w.text
            gap = start(w) - end(before)
            text += (" " + part) if gap >= WORD_GAP_EM * w.size / PT_PER_MM else part
        out.append(text)
    return " ".join(out)


def _text(words: list[Word], order: dict[int, int]) -> str:
    """A header cell's text: its upright words by line, top to bottom, left to right; then its turned ones."""
    flat = sorted((w for w in words if not w.turn), key=lambda w: (order.get(id(w), 0), w.box.x0))
    turned = [w for w in words if w.turn]
    parts = [w.text for w in flat]
    for turn in sorted({w.turn for w in turned}):
        parts.append(_turned([w for w in turned if w.turn == turn]))
    return " ".join(parts)


@dataclass
class _Read:
    """What reading a grid gives: its table, or None, and the words it read."""
    reading: TableReading | None
    words: list[Word]


def _place(grid: Grid, lines: list) -> dict[int, tuple[int, int, int]]:
    """id(word) -> (cell index, upright band, horizontal band), for each word whose middle lies in a cell: its own
    upright band, and its printed line's row: the highest row that each cell the line has words in spans (a cell
    spanning several rows belongs to the first of them; a line beside it, ruled in other columns, keeps its own
    row), or, where those cells share no row, the word's own."""
    at: dict[tuple[int, int], int] = {}
    for k, c in enumerate(grid.cells):
        for i in range(c.first, c.last + 1):
            for j in range(c.top, c.bottom + 1):
                at.setdefault((i, j), k)
    out = {}
    for line in lines:
        mine = {}
        for w in line.words:
            x, y = _middle(w)
            i, j = grid.band(grid.xs, x), grid.band(grid.ys, y)
            if i is not None and j is not None and (i, j) in at:
                mine[id(w)] = (at[(i, j)], i, j)
        if not mine:
            continue
        cells = [grid.cells[k] for k, _, _ in mine.values()]
        top, bottom = max(c.top for c in cells), min(c.bottom for c in cells)
        for key, (k, i, j) in mine.items():
            out[key] = (k, i, top if top <= bottom else j)
    return out


def _parted(grid: Grid, a: int, b: int, bands: set[int]) -> bool:
    """Whether a side is drawn between horizontal bands a and b (a above) over one of the upright `bands`."""
    return any((level, i) in grid.drawn for level in range(a + 1, b + 1) for i in bands)


def _across(grid: Grid, level: int) -> bool:
    """Whether the horizontal side at `level` is drawn over every band that has a cell above and under it."""
    inside = {(i, j) for c in grid.cells for i in range(c.first, c.last + 1) for j in range(c.top, c.bottom + 1)}
    bands = [i for i in range(len(grid.xs) - 1) if (i, level - 1) in inside and (i, level) in inside]
    return all((level, i) in grid.drawn for i in bands)


def _interleaved(upper: Sequence[Word], lower: Sequence[Word]) -> bool | None:
    """Whether the stream interleaves two lines: True when the lower line's first word is written before the upper
    line's last, False when after it, None when a place is not known."""
    if not upper or not lower or any(w.seq < 0 for w in (*upper, *lower)):
        return None
    return min(w.seq for w in lower) < max(w.seq for w in upper)


def read_grid(grid: Grid, page: Page, lines: list, reader: Sequence[TableReading] = ()) -> _Read:
    """The table a grid draws (the module's docstring, 2 and 3), with the words it read; its reading None when the
    grid is no table."""
    words = [w for line in lines for w in line.words]
    order = {id(w): k for k, line in enumerate(lines) for w in line.words}
    segment_of = {id(w): (k, m) for k, line in enumerate(lines) for m, seg in enumerate(line.segments)
                  for w in seg.words}
    placed = _place(grid, lines)
    inside = [w for w in words if id(w) in placed]
    if not inside:
        return _Read(None, [])
    if _undrawn(grid, lines, placed):
        return _Read(None, inside)
    band_words: dict[int, list[Word]] = {}
    for w in inside:
        band_words.setdefault(placed[id(w)][2], []).append(w)
    bands = sorted(band_words)
    depth = _depth(grid, bands, band_words, placed, reader)
    if not depth or depth >= len(bands):
        return _Read(None, inside)
    while (depth < len(bands) - 1
           and _subheadings(grid, bands[:depth], band_words[bands[depth]], placed, {placed[id(w)][0] for w in inside})
           and not _alike(bands[depth], bands[depth + 1:], band_words, placed,
                          _labelled(grid, band_words[bands[depth]], placed, order))):
        depth += 1
    head = set(bands[:depth])
    top_band, low_band = bands[0], bands[depth - 1]
    nx = len(grid.xs) - 1
    # the header's cells, each with its bands and its words; one spanning the grid is its title, and names none; one
    # over several bands holding headings set apart (two segments on a line) names each band from the words over it
    lo, hi = min(c.first for c in grid.cells), max(c.last for c in grid.cells)
    cell_words: dict[int, list[Word]] = {}
    for w in inside:
        if placed[id(w)][2] in head:
            cell_words.setdefault(placed[id(w)][0], []).append(w)
    pieces: dict[tuple[int, int], tuple[int, int, int, list[Word]]] = {}    # key -> first band, last, top, words
    for k, c in enumerate(grid.cells):
        if c.top > low_band or c.bottom < top_band or (c.first == lo and c.last == hi):
            continue
        ws = cell_words.get(k, [])
        if c.first < c.last and _set_apart(ws, segment_of):
            for i in range(c.first, c.last + 1):
                pieces[(k, i)] = (i, i, c.top, [w for w in ws if placed[id(w)][1] == i])
        else:
            pieces[(k, -1)] = (c.first, c.last, c.top, ws)
    over: list[tuple[tuple[int, int], ...]] = []
    for i in range(nx):
        keys = [key for key, (a, b, _, _) in pieces.items() if a <= i <= b]
        over.append(tuple(sorted(keys, key=lambda key: pieces[key][2])))
    texts = {key: _text(ws, order) for key, (_, _, _, ws) in pieces.items() if ws}
    # the columns: runs of bands under the same header cells; a run under no heading joins the column on its left
    runs: list[list[int]] = []
    for i in range(nx):
        if runs and over[i] == over[runs[-1][-1]]:
            runs[-1].append(i)
        else:
            runs.append([i])
    named = [any(texts.get(key) for key in over[run[0]]) for run in runs]
    columns: list[list[int]] = []
    for run, name in zip(runs, named):
        if name or not columns:
            columns.append(list(run))
        else:
            columns[-1] += run
    if not named[0] and len(columns) > 1:
        columns[1] = columns[0] + columns[1]
        del columns[0]
    column_of = {i: k for k, run in enumerate(columns) for i in run}
    n = len(columns)
    if n < 2:
        return _Read(None, inside)
    header: list[HeaderCell] = []
    for key, text in texts.items():
        a, b, top, ws = pieces[key]
        box = None
        for w in ws:
            box = w.box if box is None else box.union(w.box)
        header.append(HeaderCell(text, box, column_of[a], column_of[b], top))
    tops = sorted({h.tier for h in header})                 # tiers counted from the top cell kept, 0
    header = sorted((HeaderCell(h.text, h.box, h.first, h.last, tops.index(h.tier)) for h in header),
                    key=lambda h: (h.tier, h.first))
    body = bands[depth:]
    if not header or (len(body) == 1 and len({order.get(id(w)) for w in band_words[body[0]]}) > 1):
        return _Read(None, inside)                      # lines with no ruling between them: a frame, no lattice
    if _another_table(grid, body, band_words, placed, [band_words[b] for b in bands[:depth]]):
        return _Read(None, inside)
    rows = _rows(grid, body, band_words, placed, column_of, n, order, reader, segment_of)
    extents = [(grid.xs[run[0]], grid.xs[run[-1] + 1]) for run in columns]
    reading = table(page.number, extents, header, rows, (), Source(Engine.LATTICE, Evidence.GRID))
    return _Read(reading, inside)


def _undrawn(grid: Grid, lines: list, placed: dict) -> bool:
    """Whether a printed line holds two segments (words set apart, document.Segment) that start in one cell one
    upright band wide, each with a letter or a figure: values set apart in a cell the grid draws as one, columns it
    does not draw (a header's headings in one band, a panel's own table, a label and its value in a box). A mark set
    beside a value (a sign, an arrow's indicator) is no value of its own."""
    for line in lines:
        starts = set()
        for segment in line.segments:
            first = segment.words[0]
            if id(first) not in placed or all(_kind(w) == MARK for w in segment.words):
                continue
            k = placed[id(first)][0]
            if k in starts and grid.cells[k].first == grid.cells[k].last:
                return True
            starts.add(k)
    return False


def _another_table(grid: Grid, body: list[int], band_words: dict[int, list[Word]], placed: dict,
                   heading: list[list[Word]]) -> bool:
    """Whether a row of the body under its first is a new row of column headings, which starts another table set in
    the grid under this one: its words all bold, in two cells or more, and either the header's words again, or
    drawn with a side at a place where no row above it draws one (a column the header does not head). `heading`: the
    header's rows, each its words."""
    first = body[0]
    seen = {i for i, j in grid.sides if j <= first}
    again = [sorted(w.text for w in row) for row in heading]
    for j in range(first + 1, len(grid.ys) - 1):
        mine = {i for i, b in grid.sides if b == j}
        words = band_words.get(j, [])
        if (words and all(w.bold for w in words) and len({placed[id(w)][0] for w in words}) >= 2
                and (mine - seen or sorted(w.text for w in words) in again)):
            return True
        seen |= mine
    return False


def _set_apart(words: list[Word], segment_of: dict) -> bool:
    """Whether words of one cell set on one printed line lie in two segments or more: headings set apart."""
    seen: dict[int, set[int]] = {}
    for w in words:
        if id(w) in segment_of:
            line, segment = segment_of[id(w)]
            seen.setdefault(line, set()).add(segment)
    return any(len(segments) > 1 for segments in seen.values())


def _reader_header(grid: Grid, reader: Sequence[TableReading]) -> int | None:
    """The lowest of the grid's horizontal bands holding the header the reader read from a band of cells in it (the
    foot of each header cell's words in the grid), the highest such header taken; None for none."""
    found = []
    for reading in reader:
        if not reading.source.evidence & Evidence.HEADER_BAND:
            continue
        mine = []
        for h in reading.header:
            if h.box is None:
                continue
            x = (h.box.x0 + h.box.x1) / 2
            i, j = grid.band(grid.xs, x), grid.band(grid.ys, h.box.bottom - TOUCH)
            if i is not None and j is not None and grid.band(grid.ys, h.box.top + TOUCH) is not None:
                mine.append((h.box.top, j))
        if mine:
            found.append((min(t for t, _ in mine), max(j for _, j in mine)))
    return min(found)[1] if found else None


def _weight(words: Sequence[Word]) -> frozenset[bool]:
    """How a row's words are set: the bold flags they hold (none, bold, plain or mixed; Word.bold, the font's weight,
    and nothing else)."""
    return frozenset(bool(w.bold) for w in words)


def _values(band: int, under: list[int], band_words: dict[int, list[Word]], placed: dict, head: int) -> bool:
    """Whether a row holds, in an upright band, figures alone where the cells under it there all hold figures alone:
    a row of the column's values (a row of the same values drawn as a ruled row under the header is a table
    line). The row must also hold words in every upright band in which any row under it does (a record is as
    full as the records under it; a line of numbered sub-headings under labels holds some of the bands only). And its
    words are set as the rows under it and not as the header's first row, band `head` (the records' own weight
    marks a record; a numbered line of headings, full as it is, is set as the header)."""
    def by_band(b: int) -> dict[int, list[Word]]:
        out: dict[int, list[Word]] = {}
        for w in band_words[b]:
            out.setdefault(placed[id(w)][1], []).append(w)
        return out

    below = [by_band(b) for b in under]
    mine = by_band(band)
    if not set().union(*below) <= set(mine):
        return False
    mine_weight = _weight(band_words[band])
    if mine_weight != _weight([w for b in under for w in band_words[b]]):
        return False
    if mine_weight == _weight(band_words[head]):
        return False
    for i, ws in mine.items():
        profiles = {_profile(row[i]) for row in below if i in row}
        if profiles == {FIGURES} and _profile(ws) == FIGURES:
            return True
    return False


def _depth(grid: Grid, bands: list[int], band_words: dict[int, list[Word]], placed: dict,
           reader: Sequence[TableReading]) -> int:
    """How many of the grid's rows with words are its header (the module's docstring, 2)."""
    low = _reader_header(grid, reader)
    if low is not None and (depth := sum(1 for b in bands if b <= low)):
        while depth > 1 and _values(bands[depth - 1], bands[depth:], band_words, placed, bands[0]):
            depth -= 1                                  # (a ruled row of values the reader's header took: a record)
        return depth                                    # down to the grid's last row: the header alone (read_grid)
    depth = 0
    while depth < len(bands) and all(w.bold for w in band_words[bands[depth]]):
        depth += 1
    if 0 < depth < len(bands):
        return depth                                    # (every row bold, the weight tells no header)
    depth = 0
    while depth < len(bands) - 1 and _differs(bands[depth], bands[depth + 1:], band_words, placed):
        depth += 1
    return depth


def _subheadings(grid: Grid, header: list[int], words: list[Word], placed: dict, cell_has_words: set[int]) -> bool:
    """Whether a row under the header is a row of headings under its labels: each of its words lies under a cell of
    the header that spans several bands and reaches the header's last row with words, and under one such cell the row
    has words in two cells or more (a label over its columns' headings, a title over a header; body_table.py rule 2's
    last case)."""
    low = header[-1]
    labels = [c for k, c in enumerate(grid.cells) if k in cell_has_words and c.first < c.last
              and c.top <= low <= c.bottom and c.top >= header[0]]
    under: dict[int, set[int]] = {}
    for w in words:
        i = placed[id(w)][1]
        owner = next((k for k, c in enumerate(labels) if c.first <= i <= c.last), None)
        if owner is None:
            return False
        under.setdefault(owner, set()).add(placed[id(w)][0])
    return any(len(cells) >= 2 for cells in under.values())


def _labelled(grid: Grid, words: list[Word], placed: dict, order: dict[int, int]) -> set[int]:
    """The cells of a row that hold a label and its value: each drawn over several upright bands, the words of one
    of its printed lines (`order`), left to right, starting with a bold word and ending with one that is not
    (Word.bold, the font's weight, and nothing else)."""
    lines: dict[tuple[int, int], list[Word]] = {}
    for w in words:
        lines.setdefault((placed[id(w)][0], order.get(id(w), 0)), []).append(w)
    out = set()
    for (k, _), ws in lines.items():
        ws = sorted(ws, key=lambda w: w.box.x0)
        if grid.cells[k].first < grid.cells[k].last and ws[0].bold and not ws[-1].bold:
            out.add(k)
    return out


def _alike(band: int, under: list[int], band_words: dict[int, list[Word]], placed: dict,
           aside: set[int] = frozenset()) -> bool:
    """Whether a row has, in an upright band, words of the type profile that the cells under it there all have: a
    row of the column's values, not of its headings. The words of the row's cells `aside` (a label and its value,
    `_labelled`) are not asked, in whichever band they lie: the row's other cells decide, and a row with no other
    word is not alike."""
    def by_band(b: int) -> dict[int, list[Word]]:
        out: dict[int, list[Word]] = {}
        for w in band_words[b]:
            if b != band or placed[id(w)][0] not in aside:
                out.setdefault(placed[id(w)][1], []).append(w)
        return out

    below = [by_band(b) for b in under]
    for i, ws in by_band(band).items():
        profiles = {_profile(row[i]) for row in below if i in row}
        if len(profiles) == 1 and _profile(ws) in profiles:
            return True
    return False


def _differs(band: int, under: list[int], band_words: dict[int, list[Word]], placed: dict) -> bool:
    """Whether a row's cells differ in type profile from the column under them: in each upright band whose cells under
    it hold figures alone, the row's words there are no figure, and there is such a band where it has words."""
    def by_band(b: int) -> dict[int, list[Word]]:
        out: dict[int, list[Word]] = {}
        for w in band_words[b]:
            out.setdefault(placed[id(w)][1], []).append(w)
        return out

    mine = by_band(band)
    below = [by_band(b) for b in under]
    seen = False
    for i, ws in mine.items():
        profiles = {_profile(row[i]) for row in below if i in row}
        if profiles != {FIGURES}:
            continue
        if _profile(ws) == FIGURES:
            return False
        seen = True
    return seen


def _rows(grid: Grid, body: list[int], band_words: dict[int, list[Word]], placed: dict, column_of: dict[int, int],
          n: int, order: dict[int, int], reader: Sequence[TableReading], segment_of: dict) -> list[RowRead]:
    """The grid's body read as records (the module's docstring, 3); `segment_of`: id(word) -> (line, segment)."""
    def upright_bands(b: int) -> set[int]:
        return {placed[id(w)][1] for w in band_words[b]}

    def lines_of(b: int) -> list[list[Word]]:
        by: dict[int, list[Word]] = {}
        for w in band_words[b]:
            by.setdefault(order.get(id(w), 0), []).append(w)
        return [sorted(by[k], key=lambda w: w.box.x0) for k in sorted(by)]

    # records: the body's bands joined unless a side is drawn between them over a column where either has words
    groups: list[list[int]] = [[body[0]]]
    partial = False                     # a side parting two records is drawn over part of the grid only
    for a, b in zip(body, body[1:]):
        if _parted(grid, a, b, upright_bands(a) | upright_bands(b)):
            partial = partial or any(not _across(grid, level) for level in range(a + 1, b + 1)
                                     if any((level, i) in grid.drawn for i in range(len(grid.xs) - 1)))
            groups.append([b])
        else:
            groups[-1].append(b)
    # whether the stream is written by records: no two lines parted by a side interleaved
    by_records = True
    for left, right in zip(groups, groups[1:]):
        if _interleaved(lines_of(left[-1])[-1], lines_of(right[0])[0]):
            by_records = False
            break
    rows_of = {}
    grouped = set()
    for r, reading in enumerate(reader):
        for q, record in enumerate(reading.rows):
            if record.group:
                grouped.add((r, q))
            for part in record.parts:
                for cell in part:
                    for w in cell:
                        rows_of[id(w)] = (r, q)
    rows: list[RowRead] = []
    for group in groups:
        lines = [line for b in group for line in lines_of(b)]
        records = [[lines[0]]]
        for upper, lower in zip(lines, lines[1:]):
            same = partial or _one_record(upper, lower, placed, by_records, rows_of)
            if same:
                records[-1].append(lower)
            else:
                records.append([lower])
        for record in records:
            parts = []
            for line in record:
                cells: list[list[Word]] = [[] for _ in range(n)]
                # a drawn cell's words go to the column of its first; in a cell drawn across several bands, each
                # segment's words to the column of the segment's first
                drawn_cells: dict[tuple[int, int], list[Word]] = {}
                for w in line:
                    k = placed[id(w)][0]
                    across = grid.cells[k].first < grid.cells[k].last
                    drawn_cells.setdefault((k, segment_of.get(id(w), (0, 0))[1] if across else -1), []).append(w)
                for ws in drawn_cells.values():
                    cells[column_of[placed[id(min(ws, key=lambda w: w.box.x0))][1]]] += ws
                parts.append(tuple(tuple(c) for c in cells))
            read_as = {rows_of.get(id(w)) for line in record for w in line}
            rows.append(RowRead(tuple(parts), len(read_as) == 1 and read_as <= grouped))
    return rows


def _one_record(upper: Sequence[Word], lower: Sequence[Word], placed: dict, by_records: bool,
                rows_of: dict) -> bool:
    """Whether two printed lines of one row band, with no side drawn between them and no record shown by the sides,
    are one record (the module's docstring, 3)."""
    if by_records and _interleaved(upper, lower):
        return True
    a = {rows_of.get(id(w)) for w in upper} - {None}
    b = {rows_of.get(id(w)) for w in lower} - {None}
    return bool(a and a == b)


# -- the grids replace the reader's tables -------------------------------------------------------------------------

def _words(reading: TableReading) -> list[Word]:
    return [w for record in reading.rows for part in record.parts for cell in part for w in cell] + \
        [w for line in reading.left_out for w in line]


def _inside(box: Box, x: float, y: float) -> bool:
    return box.x0 - TOUCH <= x <= box.x1 + TOUCH and box.top - TOUCH <= y <= box.bottom + TOUCH


def _top(reading: TableReading) -> float:
    tops = [h.box.top for h in reading.header if h.box is not None] + [w.box.top for w in _words(reading)]
    return min(tops) if tops else 0.0


def _headings(grid: Grid, words: list[Word], lines: list) -> bool:
    """Whether the grid draws headings over cells left blank to write in: its first row with words holds no cell of
    figures alone, and each row under it, one at least, holds words in fewer cells (so the first in two or more: a
    label at most under them, the cells under the headings blank). A label and its value, rows of labels and values,
    a frame or a lone row is none."""
    placed = _place(grid, lines)
    cells: dict[int, dict[int, list[Word]]] = {}            # row -> cell -> its words
    for w in words:
        if id(w) in placed:
            k, _, j = placed[id(w)]
            cells.setdefault(j, {}).setdefault(k, []).append(w)
    if len(cells) < 2:
        return False
    first, *under = (cells[j] for j in sorted(cells))
    return all(_profile(ws) != FIGURES for ws in first.values()) and all(len(row) < len(first) for row in under)


def _redraws(a: Grid, b: Grid) -> bool:
    """Whether one of two grids draws every inner side of the other again (its upright levels but the outer two, each
    within TOUCH of one the other draws): the other's columns, or a part of them joined (regions.py, 3)."""
    ia, ib = a.xs[1:-1], b.xs[1:-1]
    if not ia or not ib:
        return False
    return (all(any(abs(x - y) <= TOUCH for y in ib) for x in ia)
            or all(any(abs(x - y) <= TOUCH for y in ia) for x in ib))


def lattice_engine(page: Page, lines: list, reader: Sequence[TableReading] = ()) -> list[TableReading]:
    """The grids of a page read as tables (reading.TableEngine; `reader`, the reader's tables of this page, for the
    header's depth and the lines the stream does not tell apart)."""
    return [r.reading for g in grids(page) if (r := read_grid(g, page, lines, reader)).reading is not None]


def replace(page: Page, lines: list, readings: list[TableReading]) -> list[TableReading]:
    """The reader's tables of a page, `readings`, with the grids read as tables where they replace them (the module's
    docstring, last paragraph), in reading order."""
    found = grids(page)
    if not found:
        return readings
    reads = [read_grid(g, page, lines, readings) for g in found]
    boxes = [g.box for g in found]
    held = [{id(w) for w in r.words} for r in reads]

    def innermost(x: float, y: float) -> int | None:
        """The grid with words, drawn innermost, whose box holds the point."""
        holding = [g for g, box in enumerate(boxes) if reads[g].words and _inside(box, x, y)]
        return min(holding, key=lambda g: (boxes[g].x1 - boxes[g].x0) * (boxes[g].bottom - boxes[g].top),
                   default=None)

    # where each of the reader's tables lies: the grid of each of its header cells and of each of its words
    heads: list[list[int | None]] = []
    words: list[list[tuple[Word, int | None]]] = []
    touching: dict[int, set[int]] = {}                  # a grid: the tables touching it
    for t, reading in enumerate(readings):
        heads.append([innermost((h.box.x0 + h.box.x1) / 2, (h.box.top + h.box.bottom) / 2)
                      for h in reading.header if h.box is not None])
        words.append([(w, innermost(*_middle(w))) for w in _words(reading)])
        for g in heads[t] + [g for _, g in words[t]]:
            if g is not None:
                touching.setdefault(g, set()).add(t)

    def beside(g: int, head: set[int]) -> bool:
        """Whether grid g's box overlaps in width none of the grids of `head` (within TOUCH)."""
        return all(boxes[g].x0 >= boxes[k].x1 - TOUCH or boxes[g].x1 <= boxes[k].x0 + TOUCH for k in head)

    headings: dict[int, bool] = {}

    def headed(g: int) -> bool:
        """Whether grid g draws headings over blanks (_headings), asked once."""
        if g not in headings:
            headings[g] = _headings(found[g], reads[g].words, lines)
        return headings[g]

    # the rules drawn outside every grid (a line to write on): a word set on one is a form's, not a note's
    free = [r.level for r in drawing(page).horizontal if not r.dotted and not any(
        box.top - TOUCH <= r.level <= box.bottom + TOUCH and r.lo < box.x1 - TOUCH and r.hi > box.x0 + TOUCH
        for box in boxes)]

    def on_rule(w: Word) -> bool:
        """Whether a rule drawn outside every grid runs at the word's line, between its middle and its foot."""
        return any(_middle(w)[1] <= level <= w.box.bottom + TOUCH for level in free)

    def replaced(t: int, gs: set[int]) -> bool:
        """Whether the grids `gs` replace table t: its header cells that lie in a grid all in them (one at least), each
        word in a cell of theirs, in the box of a grid drawn beside the header's, or under the foot or over the top of
        the header's grids, in no grid off a rule or in a grid of no headings over blanks (the module's docstring,
        last paragraph)."""
        head = {g for g in heads[t] if g is not None}
        if not head or not head <= gs:
            return False
        top, foot = min(boxes[g].top for g in head), max(boxes[g].bottom for g in head)

        def off(w: Word, g: int | None) -> bool:
            """Whether a word outside the cells of `gs` leaves the table."""
            if g is not None and beside(g, head):
                return True
            if g is None:
                y = _middle(w)[1]
                return (y >= foot - TOUCH or y <= top + TOUCH) and not on_rule(w)
            return ((boxes[g].top >= foot - TOUCH or boxes[g].bottom <= top + TOUCH) and not headed(g)
                    and not any(_redraws(found[g], found[k]) for k in head))

        return all(id(w) in held[g] if g in gs else off(w, g) for w, g in words[t])

    # the grids that replace and the tables they replace, settled together: a grid read as a table when each table
    # touching it is replaced, a table with a header placed when its grids replace it
    gs = {g for g in range(len(found)) if reads[g].reading is not None}
    ts = {t for t in range(len(readings)) if heads[t]}
    while True:
        settled = {g for g in gs if touching.get(g, set()) <= ts}
        kept = {t for t in ts if replaced(t, settled)}
        if (settled, kept) == (gs, ts):
            break
        gs, ts = settled, kept
    # each grid joined with the tables touching it
    parent = list(range(len(found) + len(readings)))

    def find(k: int) -> int:
        while parent[k] != k:
            parent[k] = parent[parent[k]]
            k = parent[k]
        return k

    for g in gs:
        for t in touching.get(g, ()):
            parent[find(len(found) + t)] = find(g)
    sets: dict[int, tuple[list[int], list[int]]] = {}
    for g in sorted(gs):
        sets.setdefault(find(g), ([], []))[0].append(g)
    for t in sorted(ts):
        sets[find(len(found) + t)][1].append(t)
    replaced_at: dict[int, list[TableReading]] = {}    # the earliest of the reader's tables replaced: the grids' tables
    gone: set[int] = set()
    extra: list[tuple[float, list[TableReading]]] = []  # grids touching no table of the reader: where they start
    for members, tables in sets.values():
        order = sorted(members, key=lambda g: (boxes[g].top, boxes[g].x0))
        mine = _reading_order([reads[g].reading for g in order], [boxes[g] for g in order])
        if tables:
            replaced_at[min(tables)] = mine
            gone.update(tables)
        else:
            extra.append((min(boxes[g].top for g in members), mine))
    out: list[TableReading] = []
    extra.sort(key=lambda e: e[0])
    for t, reading in enumerate(readings):
        while extra and extra[0][0] < _top(reading):
            out += extra.pop(0)[1]
        if t in replaced_at:
            out += replaced_at[t]
        elif t not in gone:
            out.append(reading)
    for _, mine in extra:
        out += mine
    return out


def _reading_order(tables: list[TableReading], boxes: list[Box]) -> list[TableReading]:
    """Grids' tables in reading order: top to bottom, those whose boxes lie side by side left to right."""
    out: list[tuple[Box, TableReading]] = []
    for box, reading in zip(boxes, tables):
        out.append((box, reading))
    rows: list[list[tuple[Box, TableReading]]] = []
    for box, reading in out:
        if rows and box.top < min(b.bottom for b, _ in rows[-1]):
            rows[-1].append((box, reading))
        else:
            rows.append([(box, reading)])
    return [reading for row in rows for _, reading in sorted(row, key=lambda e: e[0].x0)]
