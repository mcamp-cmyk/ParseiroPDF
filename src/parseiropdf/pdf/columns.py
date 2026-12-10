"""The columns engine: a table read on, or found, from the body's own alignment,
where it rules no rows and no sides.

One fact of the file's text layer, where the words of the printed lines under a header lie along the line, is read
two ways, with no assumption about what kind of table it is:

1. Gutters. Over a table's lines (its header's lines, and its rows' lines of two segments or more: a line of one
   segment may be a heading or a remark set across the columns), the stretches of the table's width that no word
   covers, each wider than GUTTER_EM of the type either side (a word space is no gutter). The stretches between the
   gutters are the body's columns. A line runs across a gutter when a segment of it reaches more than SNAP past the
   gutter on either side and is not set apart there, between two of its words, at an edge of the table (the next word
   starting on a left edge the table's lines have, or the word before ending at a right edge: cells set within a word
   space). A name running a little into the next column runs across nothing. A cell of a line is a segment of it (the
   document model's: words set within a word space).
2. Edges. Each word's left and right edge and each segment's centre. A segment is aligned when its left edge, its
   right edge, its centre or its first word's right edge (a number set flush right before the name its segment goes
   on with) lies within SNAP of a like edge of the header's lines, or of RUN other lines among the table's rows, or
   among the table's lines and those under it: the edges that runs of lines share. A segment's own line counts for
   none.

A line fits a table when it runs across no gutter of the table and each of its segments is aligned. A line of one
segment that starts at the table's left edge (its leftmost word's, within SNAP), in type no larger than the rows' (a
larger one is a title over what follows), is a group's heading when the line under it is another, or fits and is
set in the table's columns: its segments aligned with the header's or the rows' edges, a word right of the first body
column, and no line of one segment at the left edge (a block printed in the table's columns under a heading line).
A group's heading is a row, flagged, bold or plain, running across the gutters or not.

Which tables are read on. Only the reader's whose header is drawn in a band of cells: a header read from its words is
not read on (with no row under it, it is a title's as often; with rows, the lines it leaves out lie on pages of tree diagrams
and outside tables). Of those, a table the reader read rows of ends where the reader ends it: only the lines it left
out are read (a table with rows and none left out is passed over, before any edge is built). A table the reader read
no row of, a header alone, is read on under it when its header holds no figure (a box of totals is read as a
header with figures in it), and not when it names a column twice (tables set side by side under one header, read as
one: the region pass's).

Where a header alone goes on. Past where the reader ends it, through the lines under it that fit or are group
headings, bold or plain: a bold line that fits the columns is a row. It ends at the first line that is neither, and so
at:
- a bold line of one segment that is no group's heading (a legend's, a note's heading: the reader ends there too);
- a bold line of two segments or more that is a row of headings: it repeats the header's words, or, once the
  table has a row, sets its segments as a line of the header of as many segments sets its own (each sharing an edge
  with the header's in its turn; under a header with no row, such a line is its first row, which is tried before a row of headings), or sets a
  word with a letter over a body column whose words in the table's rows are all figures (marks aside: the type
  profile, as the lattice reads a header over values);
- a line in a box drawn under the table: a box (by default every grid's the page draws, lattice.grids; `replace`'s
  `frames`) that holds every word of the line and not one of the table's lines (a total or a legend boxed apart, the
  region pass's to read);
- a bold line set over the header of a table of the reader's that reads rows (its title);
- a table the lattice reads, or one read on a side of tables set side by side or in a panel. A table of the reader's
  is taken in, rows or none, when each of its lines (its header's, its rows' and those it leaves out) goes on with
  the header alone above: a header alone heads the lines set in its columns under it, and a group's line read
  as a header heads no column of its own.
A header alone whose first lines added are bold, of two segments or more, and set a word with a letter over a column
of figures, takes them as its header's last lines, not as rows.
A line the reader left out of its table (a word fitting no heading) is a row where it fits and sets no word right of
the table's last column (a label set left of its first heading is the table's; a word right of it, a table's set
beside, the region pass's).

A table found from its body, where the reader reads none: the reader's header block (rule 2: bold lines each
with its baseline less than its lower neighbour's type size above that neighbour's) directly over a line in no table
that is not bold, of two printed lines or more, none of two segments (headings stacked on their own lines, where the
reader finds no header row), over the lines under it in no table that go on with it as above. Its columns are the
body's columns of the header and the lines read, each named by the header's words over it, top to bottom; one under no
heading joins the column named on its left (those before the first named, the first). It names two columns or more,
each over a run of RUN + 1 lines read or more, or it is no table.

Words to columns. A line added places each word in the body column holding its middle; a word set in a gutter goes
with the nearest word of its cell before it held by one (a name run on past its column's edge), else to the nearest
column. In a table of the reader's, each body column goes to the reader's column that holds most of its words among
the reader's rows. One they put no word in (under a header alone, every one) is no column of its own: the words of
each segment in it go to the reader's column holding the first of them (its middle; under none, the one on its left;
left of the first, the first), and so a cell set across the reader's columns goes under the one where it starts. A
line of one segment that runs across the gutters, or a group's heading set in bold, goes whole to the column of its
first word (as a reader of the page puts it: a line run across the columns goes under the heading where its first word lies). Each line
added is a row of its own; a record the reader read, in the table or in one it takes in, stays as read, its words
placed again in the table's columns: every row fills RowRead.parts. The stream's order (Word.seq) is not read.

Headings over columns of their own. In a table of the reader's whose header is drawn in a band of cells, read on here
or not, the words naming one of its columns that lie each over a body column of its own (between the gutters of the
header's lines and the rows') name each its body column; a body column under none joins the one on its left (those
before the first named, the first). Each body column belongs to the reader's column that holds most of its words
among the rows, and each word of a row goes to the piece of its column holding it. The words naming a column: those
of its heading cells (the words under a cell's box), set on one printed line where they lie over two body columns or
more (words set a word space apart over their own columns are headings of their own; a label over
them on a line of its own is the cell's); and those of the lines set between the header and its first row, each word
with a letter, when every word of them lies over a body column no word of the header lies over (the header's depth: a
line of headings naming the columns it reaches; the header's last lines of the table read on, and a header of a
table it takes in, are such lines). A word over a body column the rows put in another of the reader's columns names
none (a heading run on over the next column's values); one over a body column no row fills names an empty column.

What it replaces (`replace`): a table of the reader's (not the lattice's, nor a side's or a panel's) is replaced by its
reading here only where that reads at least one line more (its lines left out, or under a header alone), or names a
column more: the reader's rows stand as read, the lines added are rows, and the reader's tables it takes in are
replaced with it, none of their words lost. A table found from its body is added where no table holds any of its
lines. Elsewhere the reader's reading stands. The tables are given in reading order.
"""
from __future__ import annotations

import bisect
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field

from .document import PT_PER_MM, Box, Page, Word
from .lattice import grids
from .reading import Engine, Evidence, HeaderCell, RowRead, Source, TableReading, table

# How far apart, in mm, two edges of text may lie and be set flush: the reader's own tolerance for text edges
# (body_table.SNAP, rule 4's; a test holds them equal). Measured as an alignment: of 83,084 cells of the reader's
# tables of one printed line, measured on many documents, 98.3% lie within 0.02 mm of a like edge of another cell of their
# column, 99.65% within 0.6 mm.
SNAP = 0.6
# How wide, in ems of the larger type of the two words either side, a white stretch is at least to be a gutter: wider
# than a word space. The reader's HEADING_GAP_EM (body_table.py; a test holds them equal), measured there: a word
# space is 0.2 to 0.4 em in the headers of every document measured, the narrowest gap between two headings set close
# 0.55 em.
GUTTER_EM = 0.48
# Two type sizes, in points, this close are one (the reader's SIZE_SLACK; a test holds them equal).
SIZE_SLACK = 0.1
# What kind of text a word is (as the lattice reads a column's type profile): a figure (digits and no letter), a word
# (a letter), a mark (neither).
FIGURE, WORD, MARK = 0, 1, 2


def _left(words: Sequence[Word]) -> float:
    return min(w.box.x0 for w in words)


def _right(words: Sequence[Word]) -> float:
    return max(w.box.x1 for w in words)


def _top(words: Sequence[Word]) -> float:
    return min(w.box.top for w in words)


def _gutters(lines: Sequence[Sequence[Word]]) -> list[tuple[float, float]]:
    """The stretches between the leftmost and the rightmost word of `lines` that no word covers, each wider than
    GUTTER_EM of the larger type of the words either side of it, left to right."""
    words = sorted((w for line in lines for w in line), key=lambda w: w.box.x0)
    out: list[tuple[float, float]] = []
    if not words:
        return out
    last = words[0]
    for w in words[1:]:
        if w.box.x0 > last.box.x1 and \
                w.box.x0 - last.box.x1 >= GUTTER_EM * max(w.size, last.size) / PT_PER_MM:
            out.append((last.box.x1, w.box.x0))
        if w.box.x1 > last.box.x1:
            last = w
    return out


def _kind(word: Word) -> int:
    if any(ch.isalpha() for ch in word.text):
        return WORD
    return FIGURE if any(ch.isdigit() for ch in word.text) else MARK


def _columns(gutters: Sequence[tuple[float, float]], lo: float, hi: float) -> list[tuple[float, float]]:
    """The body's columns: the stretches from `lo` to `hi` between the gutters."""
    out, start = [], lo
    for a, b in gutters:
        out.append((start, a))
        start = b
    out.append((start, hi))
    return out


def _holding(columns: Sequence[tuple[float, float]], word: Word) -> int:
    """The body column holding a word's middle; for a word set in a gutter, the nearest."""
    x = (word.box.x0 + word.box.x1) / 2
    return min(range(len(columns)), key=lambda k: 0.0 if columns[k][0] <= x <= columns[k][1]
               else min(abs(x - columns[k][0]), abs(x - columns[k][1])))


def _inside(columns: Sequence[tuple[float, float]], word: Word) -> int | None:
    """The body column holding a word's middle; None for a word set in a gutter."""
    x = (word.box.x0 + word.box.x1) / 2
    return next((k for k, (a, b) in enumerate(columns) if a <= x <= b), None)


def _segment_of(lines: Sequence) -> Callable[[Word], int]:
    """The segment of the page a word is in (the document model's: words set within a word space), as a key."""
    of = {id(w): id(s) for line in lines for s in line.segments for w in s.words}
    return lambda w: of.get(id(w), id(w))


def _cells_of(columns: Sequence[tuple[float, float]], words: Sequence[Word], cell: Callable[[Word], int]) -> list[int]:
    """The body column of each of a line's words, left to right: the one holding its middle; for a word set in a
    gutter, that of the nearest word of its cell before it held by one (a name run on past its column's edge), else
    the nearest column. A cell: one of the line's segments (`cell`, _segment_of)."""
    ordered = sorted(words, key=lambda w: w.box.x0)
    held = [_inside(columns, w) for w in ordered]
    out = []
    for k, w in enumerate(ordered):
        if held[k] is None:
            before = [j for j in range(k) if cell(ordered[j]) == cell(w) and held[j] is not None]
            out.append(held[max(before)] if before else _holding(columns, w))
        else:
            out.append(held[k])
    return out


@dataclass
class _Edges:
    """Like edges, each kind sorted, with the line each comes from."""
    left: list[tuple[float, int]] = field(default_factory=list)
    right: list[tuple[float, int]] = field(default_factory=list)
    centre: list[tuple[float, int]] = field(default_factory=list)

    def add(self, line, k: int) -> None:
        for w in line.words:
            bisect.insort(self.left, (w.box.x0, k))
            bisect.insort(self.right, (w.box.x1, k))
        for s in line.segments:
            bisect.insort(self.centre, ((s.box.x0 + s.box.x1) / 2, k))

    @staticmethod
    def near(values: list[tuple[float, int]], x: float, other_than: int | None, run: int = 1) -> bool:
        """Whether like edges lie within SNAP of `x` on `run` lines or more other than `other_than`."""
        k = bisect.bisect_left(values, (x - SNAP, -1))
        found = set()
        while k < len(values) and values[k][0] <= x + SNAP:
            if values[k][1] != other_than:
                found.add(values[k][1])
                if len(found) >= run:
                    return True
            k += 1
        return False


# How many other lines share an edge with a line for the edge to be the body's, among the table's rows or the lines
# under it: a run of three lines. A heading's edges are the table's on their own.
RUN = 2


def _aligned(segment, line: int, *edges: tuple[_Edges, int]) -> bool:
    """Whether a segment's left edge, right edge, centre or first word's right edge (a number set flush right before
    the name its segment goes on with) is an edge of one of `edges`, each
    with the lines that must share it: one of the header's, or one RUN lines share, of the table's rows or of the
    lines under it (a line's own edges apart)."""
    x0, x1 = segment.box.x0, segment.box.x1
    return any(e.near(e.left, x0, line, run) or e.near(e.right, x1, line, run)
               or e.near(e.centre, (x0 + x1) / 2, line, run) or e.near(e.right, segment.words[0].box.x1, line, run)
               for e, run in edges)


BODY_ROW, GROUP = 1, 2


class _Reading:
    """A table being read: its header's lines and its rows' lines (indexes into the page's lines), its gutters and
    its edges."""

    def __init__(self, lines: list, head: Sequence[int], rows: Sequence[int], below: _Edges,
                 frames: Sequence[Box] = ()):
        self.lines = lines
        self.frames = frames
        self.head = list(head)
        self.rows = sorted(rows)
        self.below = below
        self.edges = _Edges()                         # the header's and the rows', for cells set apart
        self.heading = _Edges()
        self.ruled = _Edges()
        for k in (*self.head, *self.rows):
            self.edges.add(lines[k], k)
            (self.heading if k in self.head else self.ruled).add(lines[k], k)
        words = [w for k in (*self.head, *self.rows) for w in lines[k].words]
        self.left = _left(words) if words else 0.0
        self.headings = sorted(w.text for k in self.head for w in lines[k].words)
        self._gutters: list[tuple[float, float]] | None = None

    def ink(self) -> list[list[Word]]:
        """The lines whose words make the gutters: the header's, and the rows' of two segments or more."""
        return [list(self.lines[k].words) for k in self.head] + \
            [list(self.lines[k].words) for k in self.rows if len(self.lines[k].segments) >= 2]

    def gutters(self) -> list[tuple[float, float]]:
        if self._gutters is None:
            self._gutters = _gutters(self.ink())
        return self._gutters

    def crosses(self, k: int) -> bool:
        """Whether line k runs across a gutter of the table: a segment of it reaches more than SNAP past the gutter on
        either side and is not set apart there, between two of its words, at an edge of the table (the next word
        starting on a left edge the table's have, or the word before ending at a right edge: cells set within a word
        space). A name running a little into the white past its column runs across nothing."""
        gutters = self.gutters()
        e = self.edges
        for segment in self.lines[k].segments:
            words = segment.words
            for lo, hi in gutters:
                if not (segment.box.x0 < lo - SNAP and segment.box.x1 > hi + SNAP):
                    continue
                if not any(a.box.x1 <= hi and b.box.x0 >= lo and (e.near(e.left, b.box.x0, k) or
                                                                   e.near(e.right, a.box.x1, k))
                           for a, b in zip(words, words[1:])):
                    return True
        return False

    def fits(self, k: int) -> bool:
        if self.crosses(k):
            return False
        return all(_aligned(s, k, (self.heading, 1), (self.ruled, RUN), (self.below, RUN))
                   for s in self.lines[k].segments)

    def boxed(self, k: int) -> bool:
        """Whether line k lies in a box drawn under the table: a grid the page draws (lattice.grids) whose box holds
        every word of the line and not one of the table's lines (a total or a legend boxed apart: a box under a table is
        the region pass's to read)."""
        words = self.lines[k].words
        mine = [w for j in (*self.head, *self.rows) for w in self.lines[j].words]
        return any(all(_within(w, box) for w in words) and not any(_within(w, box) for w in mine)
                   for box in self.frames)

    def set_in(self, k: int) -> bool:
        """Whether each segment of line k is aligned with an edge of the table's own lines: a row set in its columns."""
        return all(_aligned(s, k, (self.heading, 1), (self.ruled, RUN)) for s in self.lines[k].segments)

    def no_larger(self, k: int) -> bool:
        """Whether line k is set in type no larger than the table's rows (its header's, with none): a heading set
        larger is a title over what follows, not a group's (as in the reader)."""
        lines = self.rows or self.head
        size = max(w.size for j in lines for w in self.lines[j].words)
        return max(w.size for w in self.lines[k].words) <= size + SIZE_SLACK

    def body(self) -> list[tuple[float, float]]:
        """The body's columns: the stretches between the table's gutters, from its leftmost word to its rightmost."""
        words = [w for j in (*self.head, *self.rows) for w in self.lines[j].words]
        return _columns(self.gutters(), _left(words), _right(words))

    def beyond_first(self, k: int) -> bool:
        """Whether line k has a word in a body column right of the first."""
        body = self.body()
        return any(_holding(body, w) > 0 for w in self.lines[k].words)

    def at_left(self, k: int) -> bool:
        line = self.lines[k]
        return len(line.segments) == 1 and abs(_left(line.words) - self.left) <= SNAP

    def judge(self, k: int) -> int | None:
        """What line k is to the table: BODY_ROW (a row of its body), GROUP (a group's heading), or None (it ends the
        table). A group heading heads a row set in the table's columns (two segments or more, or one away from its left
        edge), or another heading that does."""
        line = self.lines[k]
        if self.boxed(k):
            return None
        if line.bold and len(line.segments) >= 2 and (sorted(w.text for w in line.words) == self.headings
                                                      or self.rows and self.repeats(k) or self.heads(k)):
            return None                                 # a row of headings: a new table
        if self.at_left(k) and k + 1 < len(self.lines) and self.no_larger(k):
            under = self.judge(k + 1)
            if under == GROUP or under == BODY_ROW and not self.at_left(k + 1) and self.set_in(k + 1) \
                    and self.beyond_first(k + 1):
                return GROUP
        if line.bold and len(line.segments) == 1:
            return None
        return BODY_ROW if self.fits(k) else None

    def repeats(self, k: int) -> bool:
        """Whether line k sets its segments as a line of the header of two segments or more sets its own: as many,
        each sharing an edge (left, right or centre, within SNAP) with the header's in its turn (a header repeated)."""
        mine = self.lines[k].segments
        for j in self.head:
            theirs = self.lines[j].segments
            if len(theirs) == len(mine) >= 2 and all(
                    abs(a.box.x0 - b.box.x0) <= SNAP or abs(a.box.x1 - b.box.x1) <= SNAP
                    or abs((a.box.x0 + a.box.x1) / 2 - (b.box.x0 + b.box.x1) / 2) <= SNAP
                    for a, b in zip(mine, theirs)):
                return True
        return False

    def heads(self, k: int) -> bool:
        """Whether line k sets a word with a letter over a body column whose words in the table's rows are all
        figures: a row of headings over a column of values (the type profile, as the lattice reads a header)."""
        body = self.body()
        kinds: dict[int, set[int]] = {}
        for j in self.rows:
            for w in self.lines[j].words if j != k else ():
                kinds.setdefault(_holding(body, w), set()).add(_kind(w))
        return any(FIGURE in kinds.get(b, ()) and kinds[b] <= {FIGURE, MARK}
                   for w in self.lines[k].words if _kind(w) == WORD for b in [_holding(body, w)])

    def take(self, k: int) -> None:
        bisect.insort(self.rows, k)
        self.edges.add(self.lines[k], k)
        self.ruled.add(self.lines[k], k)
        if len(self.lines[k].segments) >= 2:
            self._gutters = None


def _owners(lines: list, readings: Sequence[TableReading]) -> tuple[dict[int, int], dict[int, set[int]],
                                                                   dict[int, set[int]]]:
    """line -> the reading holding it (a word of its rows, of its lines left out, or under a cell of its header,
    the first reading taken), and per reading, its lines of rows and its header's lines."""
    line_of = {id(w): k for k, line in enumerate(lines) for w in line.words}
    owner: dict[int, int] = {}
    row_lines: dict[int, set[int]] = {}
    for t, reading in enumerate(readings):
        mine = row_lines.setdefault(t, set())
        for record in reading.rows:
            for part in record.parts:
                for cell in part:
                    for w in cell:
                        if id(w) in line_of:
                            owner.setdefault(line_of[id(w)], t)
                            mine.add(line_of[id(w)])
        for left in reading.left_out:
            for w in left:
                if id(w) in line_of:
                    owner.setdefault(line_of[id(w)], t)
    head_lines: dict[int, set[int]] = {}
    for t, reading in enumerate(readings):
        boxes = [h.box for h in reading.header if h.box is not None]
        for k, line in enumerate(lines):
            if k not in owner and any(_under(w, box) for w in line.words for box in boxes):
                owner[k] = t
                head_lines.setdefault(t, set()).add(k)
    return owner, row_lines, head_lines


def _within(word: Word, box: Box) -> bool:
    x, y = (word.box.x0 + word.box.x1) / 2, (word.box.top + word.box.bottom) / 2
    return box.x0 <= x <= box.x1 and box.top <= y <= box.bottom


def _under(word: Word, box: Box) -> bool:
    x, y = (word.box.x0 + word.box.x1) / 2, (word.box.top + word.box.bottom) / 2
    return box.x0 - SNAP <= x <= box.x1 + SNAP and box.top - SNAP <= y <= box.bottom + SNAP


def _own(reading: TableReading) -> bool:
    """Whether a reading is the reader's own, read on the whole page: one this engine may take further."""
    return (reading.source.engine is Engine.READER
            and not reading.source.evidence & (Evidence.SIDE | Evidence.PANEL))


def _headed(reading: TableReading, lines: list, head: Sequence[int]) -> bool:
    """Whether the reader read a table under a header drawn in a band of cells (a header read from its words is not
    read on), reading a row or with headings and no figure (a box of totals is read as a header with figures in it);
    and not one naming a column twice (tables set side by side under one header, which the reader reads as one: the
    region pass's)."""
    if not reading.source.evidence & Evidence.HEADER_BAND:
        return False
    names = [c.name for c in reading.columns if c.name]
    if len(set(names)) < len(names):
        return False
    if reading.rows:
        return True
    return all(_kind(w) != FIGURE for k in head for w in lines[k].words)


def _below(lines: list, start: int) -> _Edges:
    edges = _Edges()
    for k in range(start, len(lines)):
        edges.add(lines[k], k)
    return edges


def _go_on(lines: list, owner: dict[int, int], readings: Sequence[TableReading], t: int, mine: list[int],
           rows: set[int], head: Sequence[int], frames: Sequence[Box] = ()) -> tuple[_Reading, list[int], list[int]]:
    """The table of reading t read again: its lines left out, and under a header alone (`rows`, the lines belonging to the
    reader's rows, none) the lines under it. The reading, the lines it adds (each a row of its own), and the readings
    it takes in whole."""
    last = max(mine)
    head = sorted(head)
    reading = _Reading(lines, head, sorted(rows), _below(lines, min(mine)), frames)     # the table's lines and under
    added: list[int] = []
    # its lines left out, where they fit and set no word right of its last column (a label set left of its first
    # heading is the table's; words right of it are a table's set beside, the region pass's)
    right = max(c.x1 for c in readings[t].columns)
    for k in mine:
        if k not in rows and k not in head and all(w.box.x0 <= right for w in lines[k].words) \
                and reading.judge(k) is not None:
            added.append(k)
    for k in added:
        reading.take(k)
    absorbed: list[int] = []
    k = last + 1
    n = len(lines)
    first = len(added)
    while k < n and not rows:                            # a table with rows ends where the reader ends it
        u = owner.get(k)
        if u is None:
            if reading.judge(k) is None:
                break
            v = owner.get(k + 1)
            if lines[k].bold and v is not None and v != t and readings[v].rows:
                break                                   # the title over a table of its own
            reading.take(k)
            added.append(k)
            k += 1
            continue
        if not _own(readings[u]):
            break                                       # the lattice's, a side's or a panel's
        block = [j for j, o in owner.items() if o == u]
        end = max(block) + 1
        trial = _Reading(lines, reading.head, reading.rows, reading.below, frames)
        if any(trial.judge(j) is None or trial.take(j) for j in range(k, end)):
            break
        for j in range(k, end):
            reading.take(j)
            added.append(j)
        absorbed.append(u)
        k = end
    # a table the reader read no row of: its first lines added, bold, of two segments or more, that set a word with a
    # letter over a column of figures, are its header's last lines (no rows)
    while first < len(added) and lines[added[first]].bold \
            and len(lines[added[first]].segments) >= 2 and reading.heads(added[first]):
        j = added.pop(first)
        reading.rows.remove(j)
        reading.head.append(j)
        reading._gutters = None
    return reading, added, absorbed


def _headings(reading: TableReading, lines: list, head: Sequence[int], line_of: dict[int, int],
              extra: Sequence[int] = ()) -> TableReading | None:
    """A table whose header is drawn in a band of cells (Evidence.HEADER_BAND), read again where the words naming one
    of its columns lie each over a body column of its own: each names its body column, a body column under none
    joining the one on its left (the first, those before it). The words naming a column: those of its heading cells
    (under a cell's box), set on one printed line where they lie over two body columns or more (words
    set a word space apart over their own columns are headings of their own, not one label; a label over them on a
    line of its own is the cell's, no column's), and those of the lines `extra` over its body columns, when each word
    of those lines lies over a body column no word of the header lies over (the header's depth: a line of headings set
    under the band, naming the columns it reaches). The body's columns are the gutters' of the header's lines and the
    rows' (the module's docstring, 1); each goes to the reader's column that holds most of its words among the rows,
    and a word over one the rows put in another column names none (one no row fills, an empty column). None where no
    column's words so lie, or with no row."""
    if not reading.source.evidence & Evidence.HEADER_BAND or not reading.rows:
        return None
    n = len(reading.columns)
    own: dict[int, list[int]] = {}                       # a column: the header cells naming it
    cell_words: dict[int, list[Word]] = {}               # a header cell (index): its words, those under its box
    for c, h in enumerate(reading.header):
        if h.box is not None:
            cell_words[c] = [w for k in head for w in lines[k].words if _under(w, h.box)]
            own.setdefault(h.first, []).append(c)
    row_lines = sorted({line_of[id(w)] for record in reading.rows for part in record.parts for cell in part
                        for w in cell if id(w) in line_of})
    trial = _Reading(lines, [*head, *extra], row_lines, _Edges())
    words = [w for k in (*head, *extra, *row_lines) for w in lines[k].words]
    body = _columns(trial.gutters(), _left(words), _right(words))
    votes = [[0] * n for _ in body]
    for record in reading.rows:
        for part in record.parts:
            for k, cell in enumerate(part):
                for w in cell:
                    votes[_holding(body, w)][k] += 1
    owner = [max(range(n), key=lambda k: votes[b][k]) if max(votes[b]) else None for b in range(len(body))]
    headed = {_inside(body, w) for ws in cell_words.values() for w in ws}
    under = [w for k in extra for w in lines[k].words]
    if any(_inside(body, w) is None or _inside(body, w) in headed for w in under):
        under = []                                      # a line repeating the header, or over no column of its own
    split: dict[int, list[tuple[int, list[Word]]]] = {}   # a column split: its named body columns, each its words
    replaced: set[int] = set()
    for j, cells in own.items():
        mine = [w for c in cells for w in cell_words[c]]
        if len({_inside(body, w) for w in mine}) >= 2 and len({line_of.get(id(w)) for w in mine}) >= 2:
            continue                                    # a cell's words over two columns, set on two lines: a label
        over: dict[int, list[Word]] = {}
        for w in mine + [w for w in under if owner[_inside(body, w)] == j]:
            b = _inside(body, w)
            if b is None or owner[b] not in (None, j):
                break                                   # over a column of the reader's rows of another column
            over.setdefault(b, []).append(w)
        else:
            if len(over) >= 2:
                split[j] = sorted(over.items())
                replaced.update(cells)
    if not split:
        return None
    # the new columns, left to right: each of the reader's, or the pieces of one split
    pieces: list[tuple[int, int]] = []                  # (the reader's column, its piece)
    first_piece: dict[int, int] = {}
    for j in range(n):
        first_piece[j] = len(pieces)
        pieces += [(j, p) for p in range(len(split.get(j, [None])))]
    extents = []
    for j, p in pieces:
        col = reading.columns[j]
        if j not in split:
            extents.append((col.x0, col.x1))
            continue
        named = split[j]
        x0 = col.x0 if p == 0 else body[named[p][0]][0]
        x1 = col.x1 if p == len(named) - 1 else body[named[p + 1][0]][0]
        extents.append((x0, x1))

    def new(j: int, w: Word) -> int:
        """The new column of a word placed in the reader's column j."""
        if j not in split:
            return first_piece[j]
        b = _holding(body, w)
        starts = [nb for nb, _ in split[j]]
        return first_piece[j] + max(0, bisect.bisect_right(starts, b) - 1)

    header: list[HeaderCell] = []
    for j, named in split.items():
        tier = min(reading.header[c].tier for c in own[j])
        for p, (b, ws) in enumerate(named):
            ws = sorted(ws, key=lambda w: (w.box.top, w.box.x0))
            box = ws[0].box
            for w in ws[1:]:
                box = box.union(w.box)
            header.append(HeaderCell(" ".join(w.text for w in ws), box, first_piece[j] + p, first_piece[j] + p, tier))
    for c, h in enumerate(reading.header):
        if c not in replaced:
            last = first_piece[h.last] + len(split.get(h.last, [None])) - 1
            header.append(HeaderCell(h.text, h.box, first_piece[h.first], last, h.tier))
    rows = []
    for record in reading.rows:
        parts = []
        for part in record.parts:
            cells: list[list[Word]] = [[] for _ in pieces]
            for k, cell in enumerate(part):
                for w in cell:
                    cells[new(k, w)].append(w)
            parts.append(tuple(tuple(c) for c in cells))
        rows.append(RowRead(tuple(parts), record.group))
    source = Source(Engine.COLUMNS, reading.source.evidence | Evidence.COLUMNS)
    return table(reading.page, extents, header, rows, reading.left_out, source)


def _placer(gutters: Sequence[tuple[float, float]], lo: float, hi: float, reader: TableReading,
            cell: Callable[[Word], int]):
    """A function placing a line's words in the reader's columns (the module's docstring, words to columns): the
    body's columns from `lo` to `hi` between `gutters`, each in the column of `reader` its rows put most of its words
    in, or in none."""
    n = len(reader.columns)
    body = _columns(gutters, lo, hi)
    votes: list[list[int]] = [[0] * n for _ in body]
    for record in reader.rows:
        for part in record.parts:
            for k, words in enumerate(part):
                for w in words:
                    votes[_holding(body, w)][k] += 1
    column = [max(range(n), key=lambda k: votes[b][k]) if max(votes[b]) else None for b in range(len(body))]
    starts = [c.x0 for c in reader.columns]

    def place(words: Sequence[Word], whole: bool) -> tuple[tuple[Word, ...], ...]:
        cells: list[list[Word]] = [[] for _ in range(n)]
        ordered = sorted(words, key=lambda w: w.box.x0)
        at = _cells_of(body, ordered, cell)
        first: dict = {}                                # in a body column of none: a segment's first word there
        for k, w in enumerate(ordered):
            b = at[0] if whole else at[k]
            c = column[b]
            if c is None:                               # the reader's column holding that word; under none, the
                lead = first.setdefault(None if whole else (cell(w), b), w)     # one on its left (the first)
                c = max(0, bisect.bisect_right(starts, (lead.box.x0 + lead.box.x1) / 2) - 1)
            cells[c].append(w)
        return tuple(tuple(c) for c in cells)
    return place


def _record_words(record: RowRead) -> list[list[Word]]:
    return [[w for cell in part for w in cell] for part in record.parts]


def _again(reader: TableReading, reading: _Reading, added: list[int], absorbed: Sequence[TableReading],
           groups: set[int], page: Page) -> TableReading:
    """The reader's table read on (the module's docstring): its rows as read, each line added a row, the records of
    the tables taken in placed again in its columns."""
    lines = reading.lines
    words = [w for k in (*reading.head, *reading.rows) for w in lines[k].words]
    gutters = reading.gutters()
    place = _placer(gutters, _left(words), _right(words), reader, _segment_of(lines))
    held = {id(w) for t in absorbed for record in t.rows for part in record.parts for cell in part for w in cell}
    rows: list[tuple[float, RowRead]] = []
    for record in reader.rows:
        tops = [w.box.top for part in record.parts for cell in part for w in cell]
        rows.append((min(tops) if tops else 0.0, record))
    for t in absorbed:
        for record in t.rows:
            parts = _record_words(record)
            if not any(parts):
                continue
            rows.append((min(_top(p) for p in parts if p),
                         RowRead(tuple(place(p, False) for p in parts if p), record.group)))
    for k in added:
        line = lines[k]
        free = [w for w in line.words if id(w) not in held]
        if not free:
            continue
        whole = len(line.segments) == 1 and (reading.crosses(k) or k in groups and line.bold)
        part = place(free, whole)
        rows.append((_top(free), RowRead((part,), k in groups and sum(1 for c in part if c) == 1)))
    rows.sort(key=lambda r: r[0])
    taken = {id(w) for k in added for w in lines[k].words}
    left_out = [line for line in reader.left_out if not any(id(w) in taken for w in line)]
    source = Source(Engine.COLUMNS, reader.source.evidence | Evidence.COLUMNS)
    return TableReading(reader.page, reader.columns, reader.header, tuple(r for _, r in rows), tuple(left_out), source)


def _header_block(lines: list, last: int, free) -> list[int]:
    """The bold lines up from line `last`, in no table, each with its baseline less than one type size (its lower
    neighbour's) above its lower neighbour's: the reader's header block (rule 2), upwards."""
    block = [last]
    k = last
    while k > 0 and free(k - 1) and lines[k - 1].bold and \
            lines[k].bottom - lines[k - 1].bottom < max(w.size for w in lines[k].words) / PT_PER_MM:
        k -= 1
        block.insert(0, k)
    return block


def _found(page: Page, lines: list, free, start: int,
           frames: Sequence[Box] = ()) -> tuple[TableReading, list[int]] | None:
    """A table found from its body whose first row is line `start` (the module's docstring), with its lines; None
    when there is none."""
    if start == 0 or not free(start - 1) or not lines[start - 1].bold or lines[start].bold:
        return None
    head = _header_block(lines, start - 1, free)
    if len(head) < 2 or any(len(lines[j].segments) >= 2 for j in head):
        return None                                     # a header row the reader read, or no headings stacked
    reading = _Reading(lines, head, [], _below(lines, start), frames)
    taken: list[int] = []
    k = start
    while k < len(lines) and free(k):
        if reading.judge(k) is None:
            break
        reading.take(k)
        taken.append(k)
        k += 1
    words = [w for j in (*head, *taken) for w in lines[j].words]
    body = _columns(reading.gutters(), _left(words), _right(words))
    named: dict[int, list[Word]] = {}
    for j in head:
        for w in lines[j].words:
            named.setdefault(_holding(body, w), []).append(w)
    held: dict[int, int] = {}
    for j in taken:
        for b in {_holding(body, w) for w in lines[j].words}:
            held[b] = held.get(b, 0) + 1
    if len(named) < 2 or any(held.get(b, 0) < RUN + 1 for b in named):
        return None                                     # a heading over no run of lines: no column
    heads = sorted(named)
    # each body column joins the named one at or left of it; those before the first named, the first
    column = [max(0, bisect.bisect_right(heads, b) - 1) for b in range(len(body))]
    n = len(heads)
    extents = [(min(body[b][0] for b in range(len(body)) if column[b] == c),
                max(body[b][1] for b in range(len(body)) if column[b] == c)) for c in range(n)]
    header = []
    for b, ws in sorted(named.items()):
        ws = sorted(ws, key=lambda w: (head.index(_line_of(lines, head, w)), w.box.x0))
        box = ws[0].box
        for w in ws[1:]:
            box = box.union(w.box)
        header.append(HeaderCell(" ".join(w.text for w in ws), box, heads.index(b), heads.index(b), 0))
    rows = []
    cell = _segment_of(lines)
    for j in taken:
        line = lines[j]
        whole = len(line.segments) == 1 and reading.crosses(j)
        cells: list[list[Word]] = [[] for _ in range(n)]
        ordered = sorted(line.words, key=lambda w: w.box.x0)
        at = _cells_of(body, ordered, cell)
        for k, w in enumerate(ordered):
            cells[column[at[0] if whole else at[k]]].append(w)
        rows.append(RowRead((tuple(tuple(c) for c in cells),), False))
    return (table(page.number, extents, header, rows, (), Source(Engine.COLUMNS, Evidence.COLUMNS)),
            [*head, *taken])


def _line_of(lines: list, head: Sequence[int], word: Word) -> int:
    return next(k for k in head if any(w is word for w in lines[k].words))


def replace(page: Page, lines: list, readings: list[TableReading],
            frames: Sequence[Box] | None = None) -> list[TableReading]:
    """The tables of a page, `readings` (the reader's, the lattice's in their place), with this engine's readings
    where they replace them, and the tables it finds where none is read (the module's docstring), in reading order.
    `frames`: the boxes drawn under a table that end it (`_Reading.boxed`), by default every grid's the page draws
    (lattice.grids); a caller reading a part of the page passes its own."""
    if not lines:
        return readings
    owner, row_lines, head_lines = _owners(lines, readings)
    frames = [g.box for g in grids(page)] if frames is None else list(frames)
    line_of = {id(w): k for k, line in enumerate(lines) for w in line.words}
    taken: set[int] = set()                     # readings taken in by another
    again: dict[int, TableReading] = {}
    used: set[int] = set()                      # lines a table of this engine's holds
    for t, reader in enumerate(readings):
        if t in taken or not _own(reader) or reader.rows and not reader.left_out:
            continue                            # a table with rows and no line left out: nothing to read
        mine = sorted(k for k, o in owner.items() if o == t)
        head = head_lines.get(t, set())
        if not mine or not _headed(reader, lines, head):
            continue
        reading, added, absorbed = _go_on(lines, owner, readings, t, mine, row_lines[t], head, frames)
        if not added and not absorbed:
            continue
        groups = {k for k in added if len(lines[k].segments) == 1
                  and abs(_left(lines[k].words) - reading.left) <= SNAP}
        again[t] = _again(reader, reading, added, [readings[u] for u in absorbed], groups, page)
        taken.update(absorbed)
        used.update(mine)
        used.update(added)
        for u in absorbed:
            used.update(k for k, o in owner.items() if o == u)
    for t, reader in enumerate(readings):
        if t in taken or not _own(reader) or t not in head_lines:
            continue
        mine = again.get(t, reader)
        head = sorted(head_lines[t])
        first = min((line_of[id(w)] for record in mine.rows for part in record.parts for cell in part for w in cell
                     if id(w) in line_of), default=head[-1])
        extra = [k for k in range(head[-1] + 1, first) if all(_kind(w) == WORD for w in lines[k].words)]
        named = _headings(mine, lines, head, line_of, extra)
        if named is not None:
            again[t] = named
    found: list[tuple[float, TableReading]] = []

    def free(k: int) -> bool:
        return k not in owner and k not in used

    k = 0
    while k < len(lines):
        hit = _found(page, lines, free, k, frames) if free(k) else None
        if hit is None:
            k += 1
            continue
        reading, held = hit
        used.update(held)
        found.append((min(_top(lines[j].words) for j in held), reading))
        k = max(held) + 1
    out: list[TableReading] = []
    for t, reader in enumerate(readings):
        if t in taken:
            continue
        mine = again.get(t, reader)
        tops = [w.box.top for record in mine.rows for part in record.parts for cell in part for w in cell]
        tops += [h.box.top for h in mine.header if h.box is not None]
        top = min(tops) if tops else 0.0
        while found and found[0][0] < top:
            out.append(found.pop(0)[1])
        out.append(mine)
    out += [reading for _, reading in found]
    return out


def columns_engine(page: Page, lines: list, reader: Sequence[TableReading] = ()) -> list[TableReading]:
    """The tables this engine reads on a page (reading.TableEngine; `reader`, the tables read before it, which it
    goes on with and replaces): `replace`'s."""
    return replace(page, lines, list(reader))
