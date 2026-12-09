"""The region pass: a page cut where two frames of its drawing stand apart, and
the tables read across a cut read again in its regions. It finds no table of its own.

The source of evidence is the drawing's frames, read as three facts of the file, with no assumption about what kind of table it is:

1. The frames. A frame is a grid the page draws (lattice.grids) that holds a word of the body in a cell, each word
   given to the innermost grid holding it. A grid drawn inside one cell of a grid of several cells is that cell's own
   drawing (a box of marks drawn in one row's cell), and a box of one cell holding another frame is their
   container: neither is a frame. Where two frames stand, and whether a word or a ruling runs across the gap between
   them, is drawn.
2. The weight of a frame's words. Its leading lines whose words in it are all bold set its headings: their segments'
   extents, those overlapping joined (a heading set on two lines is one). Two headings or more abreast are a header
   of its own (two: a table names two columns at least). A frame whose every word is bold is a header alone; under it,
   its stack: the frames set under it that reach beyond neither of its sides by more than STACK_REACH, down to the
   first that does (a header frame heads the frames under it). Its stack is computed for a header alone with a header
   of its own.
3. The inner sides. Of two frames set one under the other, one that draws every inner side of the other again (its
   upright levels but the outer two, each within TOUCH of a level the other draws) draws the other's columns again,
   or a part of them joined: the table goes on in it.

In a region (the page, at first), the frames are those that lie in it. The region is cut, and each part cut again, by
the first of these that applies:

A. Two tables abreast. Two frames with a header of their own, neither in a stack, standing abreast: sharing a height
   (the height each takes with its stack, by more than TOUCH), one wholly left of the other, the pair starting
   highest first, then the leftmost. The frames between them on that height are taken with them, left to right;
   where a word or a horizontal ruling runs across a whole gap between neighbours on their height, the pair cuts
   nothing (nor do neighbours that overlap across: their own words run across the gap between them). Else the
   region is cut at the middle of each gap (a mark set in a gap goes with the nearer frame), from the higher top to
   the lower foot: what lies above, each strip, and what lies under. Under two headers alone, the strips run on
   downwards through the lines under them, to the first word under the foot or ruling more than TOUCH under it
   running across a gap, or the top of the next frame set under the row.
S. A frame under a table's frame. A frame of two segments or more set under another frame (the nearest such under
   it, sharing part of its extent across), the two not of one stack (the upper the lower's header, or both of one
   header's stack), and neither drawing every inner side of the other: the region is cut at its top.

A region's words are those whose middle lies in it; its lines are the body's lines of those words, each segment cut
at the region; a line holding words of two regions is `beside` (body_table, rule 8).

Reading (`read`): the page is read whole first, by the engines on (the reader, the lattice, the columns engine). With
one region, or no table read across a cut, those are the tables. A table whose words (its rows', its lines left out,
and the body's words in its header's cells) lie in one region stands as read. The others were read across a cut, and
every region is read again: the reader reads the words those tables held there, and only those (its rules for what is
no table read the whole printed line), on a rendering of the page as body_table's rule 8 makes a side. A table it reads is
a frame's: one none of whose header's cells lies in a frame of the region (its middle in the frame's box, within
TOUCH) is what a table read across the cut left outside the frames, and no table; its words are read again all the
same. The tables standing in the region are put with what it reads; then the engines that replace (the lattice, the
columns engine) read the region's lines, all of them, with the page's own drawing, and replace in the region as on a
page. A table standing in the region stands as read: what an engine read of it again there (a table of the same
engine holding a word of it) gives way to it. A table a region's reading gives that it did not hold standing is read
again in a region (Evidence.REGION). A table read across a cut none of whose words a region's table holds (nor a table
read again there and headed in no frame) stands as read: what no engine reads in the regions is kept. The tables are
given in reading order: of those left, the one starting highest, unless one further left starts above the foot of
its first line.
"""
from __future__ import annotations

import bisect
import dataclasses
import enum
import math
from collections import Counter
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, fields

from . import body_table, lattice
from .document import Box, Page, Segment, Word
from .drawing import drawing
from .reading import Evidence, Source, TableReading

# How far apart, in mm, two sides may lie and be one (an inner side drawn again, a frame set under another's foot, a
# word or a ruling run past a gap's side): the lattice's tolerance (the drawing's JOIN), within which two frames
# drawn apart would be one grid. Measured for the inner sides drawn again (2,074 pairs of frames set one
# under the other; 472 with inner sides both): the worst side of the better-fitting frame within 0.1 mm in 235 pairs,
# at 0.17 in 2, at 0.34 or more in 235; none between.
TOUCH = lattice.TOUCH
# How far, in mm, a frame set under a header alone may reach beyond its sides and be of its stack. Measured on 1,272
# frames under a header alone: 974 reach 0.3 mm or less, 5 from 0.34 to 1.44, 293 by 6.9 or more; none between 1.44
# and 6.9. Set twice and more from either end.
STACK_REACH = 3.0


class Cut(enum.Enum):
    """What made a region: no cut (the page, or what lies above or under a cut), a strip of tables abreast (A), or
    what lies under a frame set under a table's frame (S)."""
    NONE = 0
    ABREAST = 1
    STACKED = 2


@dataclass(frozen=True)
class Frame:
    """A frame (the module's docstring, 1 and 2): its box, its grid (an index into lattice.grids(page)), how many
    headings its leading bold lines set abreast, whether it is a header alone, how many segments start in it; its
    cells, its inner sides (upright levels but the outer two), and its words."""
    box: Box
    grid: int
    headings: int
    alone: bool
    segments: int
    cells: int
    inner: tuple[float, ...]
    words: frozenset[int]                   # id() of its words


@dataclass(frozen=True)
class Region:
    """A part of a page (see the module's docstring): its extent (without end at the page's sides), its lines, its
    frames top to bottom (for a header's stack, the header first), and what made it."""
    x0: float
    x1: float
    y0: float
    y1: float
    lines: tuple
    frames: tuple[Frame, ...]
    cut: Cut


def _middle(word: Word) -> tuple[float, float]:
    return (word.box.x0 + word.box.x1) / 2, (word.box.top + word.box.bottom) / 2


def _within(inner: Box, outer: Box) -> bool:
    """Whether box `inner` lies in box `outer` (two grids closer than TOUCH are one: lattice.grids)."""
    return outer.x0 <= inner.x0 and inner.x1 <= outer.x1 and outer.top <= inner.top and inner.bottom <= outer.bottom


def _in_cell(grid: lattice.Grid, at: set[tuple[int, int]], word: Word) -> bool:
    x, y = _middle(word)
    return (grid.band(grid.xs, x), grid.band(grid.ys, y)) in at


def frames(page: Page, lines: list) -> tuple[Frame, ...]:
    """The page's frames (the module's docstring, 1 and 2), as lattice.grids gives the grids."""
    found = lattice.grids(page)
    boxes = [g.box for g in found]
    ats = [{(i, j) for c in g.cells for i in range(c.first, c.last + 1) for j in range(c.top, c.bottom + 1)}
           for g in found]
    area = [(b.x1 - b.x0) * (b.bottom - b.top) for b in boxes]
    by_y = sorted((_middle(w)[1], k, w) for k, w in enumerate(w for line in lines for w in line.words))
    ys = [y for y, _, _ in by_y]
    owner: dict[int, int] = {}
    for g, grid in enumerate(found):                    # the words down each grid's height, by their middles
        for _, _, w in by_y[bisect.bisect_left(ys, grid.ys[0]):bisect.bisect_right(ys, grid.ys[-1])]:
            if _in_cell(grid, ats[g], w) and (id(w) not in owner or area[g] < area[owner[id(w)]]):
                owner[id(w)] = g
    cell_boxes = [[Box(g.xs[c.first], g.ys[c.top], g.xs[c.last + 1], g.ys[c.bottom + 1]) for c in g.cells]
                  if len(g.cells) >= 2 else [] for g in found]
    held: dict[int, set[int]] = {}
    for i, g in owner.items():
        held.setdefault(g, set()).add(i)
    kept = [k for k in sorted(held) if not any(
        j != k and any(_within(boxes[k], c) for c in cells) for j, cells in enumerate(cell_boxes))]
    starts = Counter(owner.get(id(s.words[0])) for line in lines for s in line.segments)
    own_lines: dict[int, list] = {}                     # a grid: the lines holding its words, in order
    for line in lines:
        for g in dict.fromkeys(owner[id(w)] for w in line.words if id(w) in owner):
            own_lines.setdefault(g, []).append(line)
    out = []
    for k in kept:
        g = found[k]
        if len(g.cells) == 1 and any(j != k and _within(boxes[j], boxes[k]) for j in kept):
            continue                                    # a container
        spans: list[tuple[float, float]] = []
        alone = True                                    # every line so far bold: its leading lines, its headings
        for line in own_lines[k]:
            alone = alone and all(w.bold for w in line.words if owner.get(id(w)) == k)
            if alone:
                for s in line.segments:
                    part = [w for w in s.words if owner.get(id(w)) == k]
                    if part:
                        spans.append((min(w.box.x0 for w in part), max(w.box.x1 for w in part)))
        joined: list[tuple[float, float]] = []
        for a, b in sorted(spans):
            if joined and a <= joined[-1][1]:
                joined[-1] = (joined[-1][0], max(joined[-1][1], b))
            else:
                joined.append((a, b))
        out.append(Frame(boxes[k], k, len(joined), alone, starts[k], len(g.cells), tuple(g.xs[1:-1]),
                         frozenset(held[k])))
    return tuple(out)


def _redraws(a: Frame, b: Frame) -> bool:
    """Whether one of two frames draws every inner side of the other again (the module's docstring, 3)."""
    if not a.inner or not b.inner:
        return False
    return (all(any(abs(x - y) <= TOUCH for y in b.inner) for x in a.inner)
            or all(any(abs(x - y) <= TOUCH for y in a.inner) for x in b.inner))


def _stack(head: Frame, fs: Sequence[Frame]) -> list[Frame]:
    """The frames a header alone heads: those set under it, sharing part of its extent across, that reach beyond
    neither of its sides by more than STACK_REACH, down to the first that does."""
    out = []
    for f in fs:                                        # the frames come top to bottom, as the grids do
        if f is head or f.box.top < head.box.bottom - TOUCH or f.box.x1 <= head.box.x0 or f.box.x0 >= head.box.x1:
            continue
        if f.box.x0 < head.box.x0 - STACK_REACH or f.box.x1 > head.box.x1 + STACK_REACH:
            break
        out.append(f)
    return out


def _across(x0: float, x1: float, y0: float, y1: float, words: Iterable[Word], rulings) -> bool:
    """Whether a word whose middle lies between y0 and y1, or a horizontal ruling there, runs across the whole gap from
    x0 to x1."""
    for w in words:
        y = (w.box.top + w.box.bottom) / 2
        if y0 <= y <= y1 and w.box.x0 < x0 - TOUCH and w.box.x1 > x1 + TOUCH:
            return True
    return any(y0 <= r.level <= y1 and r.lo < x0 - TOUCH and r.hi > x1 + TOUCH for r in rulings)


def _down(x0: float, x1: float, y: float, words: Iterable[Word], rulings, limit: float) -> float:
    """How far down from y the gap from x0 to x1 runs with nothing across it: to TOUCH above the first word under y,
    or ruling more than TOUCH under it, running across it, `limit` at most."""
    stop = limit
    for w in words:
        if w.box.top > y and w.box.x0 < x0 - TOUCH and w.box.x1 > x1 + TOUCH:
            stop = min(stop, w.box.top - TOUCH)
    for r in rulings:
        if r.level > y + TOUCH and r.lo < x0 - TOUCH and r.hi > x1 + TOUCH:
            stop = min(stop, r.level - TOUCH)
    return stop


@dataclass
class _Part:
    x0: float
    x1: float
    y0: float
    y1: float
    words: list[Word]
    cut: Cut

    def part(self, x0: float, x1: float, y0: float, y1: float, cut: Cut | None = None) -> _Part:
        """What of this part lies from x0 to x1 and y0 to y1: the words whose middle lies there."""
        words = [w for w in self.words if x0 < _middle(w)[0] <= x1 and y0 < _middle(w)[1] <= y1]
        return _Part(max(self.x0, x0), min(self.x1, x1), max(self.y0, y0), min(self.y1, y1), words,
                     self.cut if cut is None else cut)


def _split(part: _Part, all_frames: Sequence[Frame], rulings) -> list[tuple[_Part, tuple[Frame, ...]]]:
    """The regions of `part` (the module's docstring, A and S), in reading order, each with its frames."""
    if not part.words:
        return []
    fs = [f for f in all_frames if _within(f.box, Box(part.x0, part.y0, part.x1, part.y1))]
    stacks = {id(f): _stack(f, fs) for f in fs if f.alone and f.headings >= 2}
    member = {id(m): h for h, ms in stacks.items() for m in ms}

    def foot(f: Frame) -> float:
        return max([f.box.bottom] + [m.box.bottom for m in stacks.get(id(f), [])])

    # A: two tables abreast
    heads = [f for f in fs if f.headings >= 2 and id(f) not in member]
    pairs = []
    for a in heads:
        for b in heads:
            if a is not b and a.box.x1 <= b.box.x0 and \
                    min(foot(a), foot(b)) - max(a.box.top, b.box.top) > TOUCH:
                pairs.append((min(a.box.top, b.box.top), a.box.x1, a, b))
    for _, _, a, b in sorted(pairs, key=lambda p: (p[0], p[1])):
        top, bottom = min(a.box.top, b.box.top), max(foot(a), foot(b))
        row = [a] + sorted((c for c in fs if c is not a and c is not b
                            and c.box.x0 >= a.box.x1 - TOUCH and c.box.x1 <= b.box.x0 + TOUCH
                            and c.box.top < bottom and c.box.bottom > top), key=lambda c: c.box.x0) + [b]
        gaps = list(zip(row, row[1:]))
        if any(_across(left.box.x1, right.box.x0, top, bottom, part.words, rulings) for left, right in gaps):
            continue
        if a.alone and b.alone:
            under = [f.box.top for f in fs if f.box.top >= bottom
                     and f.box.x0 < b.box.x1 and f.box.x1 > a.box.x0]
            bottom = min([_down(left.box.x1, right.box.x0, bottom, part.words, rulings, part.y1)
                          for left, right in gaps] + under)
        cuts = [part.x0] + [(left.box.x1 + right.box.x0) / 2 for left, right in gaps] + [part.x1]
        out = _split(part.part(part.x0, part.x1, part.y0, top), all_frames, rulings)
        for lo, hi in zip(cuts, cuts[1:]):
            out += _split(part.part(lo, hi, top, bottom, Cut.ABREAST), all_frames, rulings)
        return out + _split(part.part(part.x0, part.x1, bottom, part.y1), all_frames, rulings)
    # S: a frame under a table's frame
    for upper in fs:                                    # top to bottom
        under = [f for f in fs if f is not upper and f.segments >= 2 and f.box.top >= upper.box.bottom - TOUCH
                 and f.box.x0 < upper.box.x1 and f.box.x1 > upper.box.x0]
        if not under:
            continue
        lower = min(under, key=lambda f: f.box.top)
        head = member.get(id(lower))
        if _redraws(upper, lower) or head is not None and (head == id(upper) or member.get(id(upper)) == head):
            continue
        y = lower.box.top
        return (_split(part.part(part.x0, part.x1, part.y0, y), all_frames, rulings)
                + _split(part.part(part.x0, part.x1, y, part.y1, Cut.STACKED), all_frames, rulings))
    return [(part, tuple(fs))]


def _view(page: Page, words: Sequence[Word], lo: float, hi: float) -> body_table._Side:
    """The page as a region shows it (as body_table's rule 8 makes a side): `words`, the segments cut at them, and
    the drawing whose middle lies from lo to hi."""
    ids = {id(w) for w in words}
    view = body_table._Side(**{f.name: getattr(page, f.name) for f in fields(Page)}, lo=lo, hi=hi)
    view.words = [w for w in page.words if id(w) in ids]
    view.segments = [Segment(cut) for s in page.segments if (cut := tuple(w for w in s.words if id(w) in ids))]
    view.edges = [e for e in page.edges if lo < e.box.centre <= hi]
    return view


def _parts(page: Page, lines: list) -> tuple[list[tuple[_Part, tuple[Frame, ...]]], dict[int, int], frozenset[int]]:
    """The page's regions as parts (their words, frames and cut, not yet their lines), the region of each word (id),
    and the words of the lines holding words of two regions or more."""
    words = [w for line in lines for w in line.words]
    rulings = [r for r in drawing(page).horizontal if not r.dotted]
    parts = _split(_Part(-math.inf, math.inf, -math.inf, math.inf, words, Cut.NONE), frames(page, lines), rulings)
    region_of = {id(w): k for k, (part, _) in enumerate(parts) for w in part.words}
    beside = frozenset(id(w) for line in lines if len({region_of[id(v)] for v in line.words}) > 1
                       for w in line.words)
    return parts, region_of, beside


def _region(page: Page, part: _Part, fs: tuple[Frame, ...], beside: frozenset[int]) -> Region:
    view = _view(page, part.words, part.x0, part.x1)
    return Region(part.x0, part.x1, part.y0, part.y1, tuple(body_table._lines(view, part.words, beside)), fs, part.cut)


def cut(page: Page, lines: list) -> tuple[Region, ...]:
    """The page's regions (the module's docstring), in reading order; one region when nothing is cut. Reads no table
    and calls no engine."""
    parts, _, beside = _parts(page, lines)
    return tuple(_region(page, part, fs, beside) for part, fs in parts)


def _held(reading: TableReading, body: Sequence[tuple[float, float, int]]) -> set[int]:
    """id() of a table's words: its rows', its lines left out, and the body's words in its header's cells (`body`: each
    body word's middle, (y, x, id), by y)."""
    out = {id(w) for w in lattice._words(reading)}
    for h in reading.header:
        if h.box is not None:
            out |= {i for _, x, i in body[bisect.bisect_left(body, (h.box.top, -math.inf, 0)):
                                          bisect.bisect_right(body, (h.box.bottom, math.inf, 0))]
                    if h.box.x0 <= x <= h.box.x1}
    return out


def _framed(reading: TableReading, fs: Sequence[Frame]) -> bool:
    """Whether a cell of a table's header lies in a frame of `fs`: its middle in the frame's box, within TOUCH."""
    for h in reading.header:
        if h.box is not None:
            x, y = (h.box.x0 + h.box.x1) / 2, (h.box.top + h.box.bottom) / 2
            if any(f.box.x0 - TOUCH <= x <= f.box.x1 + TOUCH and f.box.top - TOUCH <= y <= f.box.bottom + TOUCH
                   for f in fs):
                return True
    return False


def _order(readings: Sequence[TableReading]) -> list[TableReading]:
    """Tables in reading order (the module's docstring, last sentence)."""
    items = []
    for reading in readings:
        boxes = [h.box for h in reading.header if h.box is not None] + [w.box for w in lattice._words(reading)]
        first = min(boxes, key=lambda b: b.top) if boxes else Box(0, 0, 0, 0)
        items.append((first.top, first.bottom, min((b.x0 for b in boxes), default=0.0), reading))
    out = []
    while items:
        high = min(items, key=lambda e: e[0])
        pick = min((e for e in items if e is high or e[0] < high[1]), key=lambda e: e[2])
        out.append(pick[3])
        items.remove(pick)
    return out


Replacer = Callable[[Page, list, list[TableReading]], list[TableReading]]


def read(page: Page, lines: list, readings: list[TableReading],
         engines: Sequence[Replacer] = ()) -> list[TableReading]:
    """The page's tables, `readings` (read whole, by the engines on), with those read across a cut read again in its
    regions (the module's docstring, Reading); `engines`, those that replace on a page (lattice.replace,
    columns.replace), in the sequence they read the page."""
    parts, region_of, beside = _parts(page, lines)
    if len(parts) <= 1:
        return readings
    body = sorted((*reversed(_middle(w)), id(w)) for line in lines for w in line.words)
    held = [_held(reading, body) for reading in readings]
    where = [{region_of[i] for i in ids if i in region_of} for ids in held]
    if all(len(w) <= 1 for w in where):
        return readings
    regions = [_region(page, part, fs, beside) for part, fs in parts]
    again = set().union(*(ids for ids, w in zip(held, where) if len(w) > 1))
    out: list[TableReading] = []
    unframed: set[int] = set()                      # the words of the tables read again headed in no frame
    for k, region in enumerate(regions):
        standing = [reading for reading, w in zip(readings, where) if w == {k}]
        offered = [w for line in region.lines for w in line.words if id(w) in again]
        view = _view(page, offered, region.x0, region.x1)
        framed = []
        for r in body_table.reader_engine(view, body_table._lines(view, offered, beside)):
            if _framed(r, region.frames):
                framed.append(r)
            else:
                unframed |= _held(r, body)
        found = _order(standing + framed)
        for engine in engines:
            found = engine(page, list(region.lines), found)
        for s in standing:                          # what an engine read of it again: the standing table
            ids = _held(s, body)
            again_read = [r for r in found if r.source.engine is s.source.engine and ids & _held(r, body)]
            if again_read:
                found = [r for r in found if not any(r is a for a in again_read)] + [s]
        out += [r if any(r is s for s in standing) else
                dataclasses.replace(r, source=Source(r.source.engine, r.source.evidence | Evidence.REGION))
                for r in found]
    taken = set().union(unframed, *(_held(reading, body) for reading in out))
    return _order(out + [reading for reading, ids, w in zip(readings, held, where) if len(w) != 1 and not ids & taken])
