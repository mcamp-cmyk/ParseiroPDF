"""Untagged PDFs read from the borders their tables are drawn with.

Many PDFs are untagged: no structure tree says where a table or a cell is. But Word draws every cell
border as a thin filled rectangle (or a stroked line), so the grid is on the
page exactly: this reader collects those borders, builds each table's cells
from them (a missing interior border is a merged cell), and puts every
character in the cell its centre lies in (but a word that overflows its cell,
or a line outside the tables whose word runs on over a border, stays where it
starts). The cells come from the drawn borders, so a letter-spaced word
cannot be split. Two rules add a border the page does not draw, from where
the text stands: a column border the rows above and below draw, in a row
that leaves it out, where its text lies on both sides and no line crosses it
(_find_interrupted_borders); a column most rows' text shows after a gap, or
that another table draws a border for, where no word crosses it
(_find_invisible_borders). They decide which cell a word falls in, never the
words, and each cell records the edges they added (Cell.added_borders: which
side, which rule), so a drawn border is told from an added one in the model
. Measured with each rule off on 64 documents, the rules add borders in
three of them and moved words between cells only (no row's joined text
changed); on 41 reports they add 163 and 551 borders, and turning either off
changes no table read from them. A cell merged down rows its neighbours draw
keeps the text it sets on each row's line apart (_cell_runs).

Text outside tables becomes paragraphs and headings in reading order (top to
bottom); text recurring in one spot on most pages is page furniture.
A table continuing onto the following page (same column edges, nothing between) is
one table, its repeated header row dropped. Text set in aligned columns with
no ruling is not guessed at: it is kept as paragraphs and reported as an
`unruled` region.

Characters come from PDFium, with the same red (deleted) and green
(inserted) highlight rule as the tag-tree reader.
"""
from __future__ import annotations

import bisect
import collections
import ctypes
import math
import re
from dataclasses import dataclass, field
from pathlib import Path

from ..docmodel.page_breaks import join_page_split_rows
from ..docmodel.hyphens import LINE_HYPHEN, resolve_line_hyphens
from ..pdf.document import PT_PER_MM, Box, Word, _gutter
from ..pdf.pdfium import holding_pdfium_lock
from ..pdf.separators import Separators
from ..pdf.symbols import pdfium_font, symbol_char, utf16_chars
from ..docmodel.model import (ARTEFACT, DELETED, INSERTED, KEPT, Cell, Document, Heading,
                              Paragraph, Run, Table)
from .convert import ConversionError
from .tagged_pdf import _is_artifact

THIN = 2.0          # a border is at most this thick (pt)
# Some producers draw the borders under header rows 2.7 pt thick, in black or grey.
# A light fill that narrow and no longer than a line of text is a highlight
# behind a character (a matrix that shades its 1s light grey, 2.9 by 10 pt,
# row after row): a thick border is dark, or longer than that.
THICK = 3.0
DARK = 128          # each channel at most this
LIGHT = 192         # text of a colour each channel of which is at least this is light
THICK_LENGTH = 15.0
# PDFium keeps a path's bounds in single precision: a 3 pt header border
# reads 3.0000153 where its edges straddle y 256. A thickness is compared
# with this much allowance for that rounding (far below any drawn difference).
ROUNDING = 1e-3
# A cell's shading holds a line of text and its padding: it is at least
# this tall and wide (black header rows are 16 pt).
# A dark bar under that is a thick rule or a mark behind a character (a
# report that sets numbers white on 9 pt black squares), not a shaded
# cell whose edge shows where the row ends.
SHADING = 12.0
# A page's top and bottom margins: furniture lies above TOP_MARGIN or below
# MARGIN (pt from the page's foot), whatever its exact height.
MARGIN = 90.0
TOP_MARGIN = 760.0
MIN_LENGTH = 2.0    # and at least this long
SNAP = 1.5          # coordinates this close are the same edge
TOUCH = 2.0         # segments this close meet
MIN_GAP = 2.5       # grid lines closer than this are one (double borders)
COVER = 0.6         # a border covers at least this share of a cell's side
# An invisible border (Word can leave one undrawn) is found by its column: a
# word starting at the same x in the top line of most rows, after a gap
# wider than a space.
ALIGN = 1.0         # word starts (and two lines) this close are aligned
COLUMN_GAP = 6.0    # the gap before such a word, at least
ALIGNED_SHARE = 0.8 # of the rows with text agree (aligned, or a header with
                    # words flanking the split: headers are centred)
ALIGNED_ROWS = 2     # and at least this many are aligned
# A column narrower than this is a sliver between two borders a few points
# apart, never a column of the table: no text column of the documents this
# was measured on is this narrow.
SLIVER = 10.0
# A letter set this much smaller than the one it touches is a superscript or
# subscript of the same word.
SMALL = 0.8
# The two rules that put a border in from the text, as a cell records them
# (Cell.added_borders).
INTERRUPTED = "interrupted"
INVISIBLE = "invisible"
# A row the page draws no line through that holds records one per line (_find_unruled_rows): the line put between
# two records, as a cell records it (Cell.added_borders: "top", "bottom").
RECORDS = "records"
RECORD_CELLS = 3    # cells holding text, at least, in a row read as records
DELETED_FILL = (255, 0, 0)
INSERTED_FILL = (0, 255, 0)
WHITE = (255, 255, 255)

_NUMBERED = re.compile(r"^\s*(\d+(?:\.\d+)+)\.?\s+\S")
_LEADERS = re.compile(r"\.{4,}|…{2,}")
_LINE_BREAKS = (0x0D, 0x0A)


@holding_pdfium_lock
def has_ruled_tables(path: Path, *, pages: int = 25) -> bool:
    """True if some page among the first `pages` draws a ruled table."""
    try:
        import pypdfium2 as pdfium

        pdf = pdfium.PdfDocument(str(path))
    except Exception:
        return False
    try:
        for index in range(min(pages, len(pdf))):
            page = pdf[index]
            try:
                if _grids(_segments(page)[0]):
                    return True
            finally:
                page.close()
        return False
    except Exception:
        return False
    finally:
        pdf.close()


@holding_pdfium_lock
def read_ruled_pdf(path: Path, *, source: str | None = None, join_split_rows: bool = True,
                   shading: bool = False) -> Document:
    """The page model of an untagged PDF, read from its ruled tables."""
    import pypdfium2 as pdfium

    from .convert import content_hash

    path = Path(path)
    try:
        pdf = pdfium.PdfDocument(str(path))
    except Exception as exc:
        raise ConversionError(f"{path.name}: not a readable PDF ({exc})") from exc
    try:
        borders = _border_positions(pdf)
        pages = [_read_page(pdf, index, borders, shading=shading) for index in range(len(pdf))]
    finally:
        pdf.close()
    if not any(p.tables for p in pages):
        raise ConversionError(f"{path.name}: no ruled tables")
    blocks, artefacts, regions = _assemble(pages)
    doc = Document(source=source or path.name, sha256=content_hash(path),
                   reader="ruled-grid", blocks=blocks, artefacts=artefacts, regions=regions)
    resolve_line_hyphens(doc)
    if join_split_rows:
        join_page_split_rows(doc.blocks)
    return doc


# -- borders and grids ----------------------------------------------------------

@dataclass
class _Seg:
    pos: float      # y of a horizontal, x of a vertical
    lo: float       # x0 / y0
    hi: float       # x1 / y1
    # A vertical border drawn in the same colour as the fill on both its sides,
    # and by nothing that goes on from it beyond a corner: the page shows no
    # border there
    # (_hidden_pieces, _drop_hidden_indents).
    hidden: bool = False


def _colour(obj, fill: bool) -> tuple[int, int, int]:
    import pypdfium2.raw as raw

    r, g, b, a = (ctypes.c_uint() for _ in range(4))
    (raw.FPDFPageObj_GetFillColor if fill else raw.FPDFPageObj_GetStrokeColor)(obj.raw, r, g, b, a)
    return r.value, g.value, b.value


def _rectangle(obj) -> bool:
    """Whether a path is a rectangle (or another four-sided figure of
    straight lines), as Word draws a border or a cell's shading; not a
    glyph's outline or a drawing's curve."""
    import pypdfium2.raw as raw

    count = raw.FPDFPath_CountSegments(obj.raw)
    return 4 <= count <= 5 and all(
        raw.FPDFPathSegment_GetType(raw.FPDFPath_GetPathSegment(obj.raw, i)) != raw.FPDF_SEGMENT_BEZIERTO
        for i in range(count))


def _segments(page, shading: bool = False) -> tuple[tuple[list[_Seg], list[_Seg]], list, list]:
    """((horizontals, verticals), red highlight boxes, green highlight boxes).
    With `shading` (a report that fills cells in colour), a red or a green fill spanning its cell is its
    shading, no highlight (_highlights)."""
    import pypdfium2.raw as raw

    hs, vs, red, green = [], [], [], []
    colours: dict[int, tuple] = {}  # id(vertical piece) -> its colour
    fills: list[tuple] = []         # (l, b, r, t, colour) of dark filled rectangles a cell's size
    for obj in page.get_objects(max_depth=8):
        if obj.type != raw.FPDF_PAGEOBJ_PATH:
            continue
        mode, stroke = ctypes.c_int(), ctypes.c_int()
        raw.FPDFPath_GetDrawMode(obj.raw, mode, stroke)
        if not mode.value and not stroke.value:
            continue
        l, b, r, t = obj.get_bounds()
        colour = _colour(obj, fill=bool(mode.value))
        if mode.value and colour == DELETED_FILL:
            red.append((l, b, r, t))
            continue
        if mode.value and colour == INSERTED_FILL:
            green.append((l, b, r, t))
            continue
        if colour == WHITE:
            continue
        if (mode.value and r - l >= SHADING and t - b >= SHADING and all(c <= DARK for c in colour)
                and _rectangle(obj)):
            fills.append((l, b, r, t, colour))
        w, h = r - l, t - b
        thin = THICK if all(c <= DARK for c in colour) or max(w, h) >= THICK_LENGTH else THIN
        if h <= thin + ROUNDING and w >= MIN_LENGTH:
            hs.append(_Seg((b + t) / 2, l, r))
        elif w <= thin + ROUNDING and h >= MIN_LENGTH:
            vs.append(_Seg((l + r) / 2, b, t))
            colours[id(vs[-1])] = colour
    hs.extend(_shading_edges(fills, hs, vs))
    hidden = _hidden_pieces(vs, fills, colours)
    vs = _merge(vs)
    for seg in vs:
        pieces = [v for v in hidden[0] if abs(v.pos - seg.pos) <= SNAP
                  and v.lo <= seg.hi + TOUCH and v.hi >= seg.lo - TOUCH]
        # Drawn so by every piece but the corner of another cell's border, no
        # longer than a border is thick, and by pieces a cell tall at least.
        seg.hidden = (_length([v for v in pieces if id(v) in hidden[1]]) >= SHADING
                      and _length([v for v in pieces if id(v) not in hidden[1]]) <= THICK + ROUNDING)
    if shading:
        red, green = _highlights(red, vs), _highlights(green, vs)
    return (_merge(hs), vs), red, green


def _length(pieces: list[_Seg]) -> float:
    """How long the pieces together run along their line: pieces drawn over
    one another (the border of two cells beside each other) count once."""
    total, reach = 0.0, None
    for v in sorted(pieces, key=lambda v: v.lo):
        lo = v.lo if reach is None else max(v.lo, reach)
        total += max(0.0, v.hi - lo)
        reach = v.hi if reach is None else max(reach, v.hi)
    return total


def _hidden_pieces(vs: list[_Seg], fills: list[tuple], colours: dict) -> tuple[list[_Seg], set]:
    """(`vs`, the ids of those drawn in the same colour as the dark fill on both
    their sides): a border Word draws black between two black header cells
    shows nothing on the page. Such a border is only a candidate: whether it
    is dropped is decided where the text is known (_drop_hidden_indents)."""
    hidden = set()
    for v in vs:
        colour = colours.get(id(v))
        if colour is None or not all(c <= DARK for c in colour):
            continue
        # A piece may stand out of the fill by the thickness of the horizontal
        # border at the cell's edge (some producers draw a header's corners so).
        reach = THICK + TOUCH
        same = [f for f in fills if f[4] == colour and f[1] - reach <= v.lo and v.hi <= f[3] + reach]
        inside = any(f[0] + SNAP < v.pos < f[2] - SNAP for f in same)
        between = (any(abs(f[2] - v.pos) <= SNAP for f in same)
                   and any(abs(f[0] - v.pos) <= SNAP for f in same))
        if inside or between:
            hidden.add(id(v))
    return vs, hidden


def _highlights(rects: list[tuple], vs: list[_Seg]) -> list[tuple]:
    """The red (green) fills that mark the text on them deleted (inserted).
    The mark is drawn behind the text it marks, a run or a paragraph, inside
    its cell's margins, whatever its height (one fill may strike three lines
    of deleted text). A fill whose left edge and right edge both lie on drawn
    borders spans its cell from side to side: in a report with coloured cells it is
    the cell's shading, and its text is kept (a red corner, a status
    row).

    A revised text reads every red or green fill as a mark, whatever it
    spans (read_ruled_pdf, and the tag-tree reader's _fill_rects): such a
    document does not shade a cell red or green, and one that marked a
    deleted row so must not read it as kept.

    A limit: a coloured cell's fill drawn behind its text alone, as a mark
    is (a code on red), is still read as a mark when its text is dark:
    the page draws the two alike. Text drawn light on the fill is the cell's
    own and is kept (_light_text)."""
    return [(l, b, r, t) for l, b, r, t in rects if not (_meets(vs, l, b, t) and _meets(vs, r, b, t))]


def _light_text(textpage, index: int) -> bool:
    """Whether character `index` is drawn in a light colour (each channel at
    least LIGHT: white). A deletion mark is a highlight behind the text of the
    document, which stays dark; text set light on a red or a green fill is the
    fill's own design (a label on a coloured cell), and the
    colour of its text tells it from a mark where the fill's size cannot
    (`_highlights` keeps a fill that is no wider than its text as a mark).
    No mark of the documents this was measured on carries light text."""
    import pypdfium2.raw as raw

    r, g, b, a = (ctypes.c_uint() for _ in range(4))
    raw.FPDFText_GetFillColor(textpage.raw, index, r, g, b, a)
    return min(r.value, g.value, b.value) >= LIGHT


def _shading_edges(fills: list[tuple], hs: list[_Seg], vs: list[_Seg]) -> list[_Seg]:
    """The horizontal edges of dark cells' shading where no border is drawn:
    the page shows the rim of a black header cell as plainly as a border
    (a producer may draw its header cells black, the border under some of them only).
    An edge is taken where all of these hold:

    - the shading fills a cell: it meets the border over it (or under it)
      along most of its width, a vertical border at one end, and at the
      other a vertical border or where that border ends (the table's corner:
      a black header's outer border may be left undrawn); a
      paragraph's shading inside a cell stands the cell's padding off them
      (a tree's header);
    - the row it closes is closed across the table: along the border it
      meets, the borders drawn on its edge's line and the edges of the row's
      other shaded cells leave no gap. A dark cell among white ones, or a
      paragraph's shading flush with its cell, is the cell's content, not
      the row's end (a status cell);
    - no border lies beyond the edge closer than SHADING, a line of text:
      a shading stopping short of the next border closes no row of its own;
    - no shading of its colour goes on across it.

    Where a border is drawn within MIN_GAP of the edge, the border is the
    line and the edge adds nothing.

    A limit: a shading as wide as its table closes its row on its own, so a
    dark first line flush with a full-width cell's top and sides, or a dark
    first line in a one-column table without inner borders, still parts
    its cell. None was found: counted on 105 PDFs, no edge this rule adds closes a fill that spans its table from one
    end of the border to the other without a vertical border at either
    end."""
    candidates = []
    for l, b, r, t, colour in fills:
        for y, beyond, other in ((b, -1, t), (t, 1, b)):
            line = _line_at(hs, other, l, r)
            if (line is None
                    or not (_meets(vs, l, b, t) or _meets(vs, r, b, t))
                    or not all(_meets(vs, x, b, t) or abs(x - end) <= TOUCH
                               for x, end in ((l, line[0]), (r, line[1])))
                    or any(MIN_GAP < (h.pos - y) * beyond < SHADING and min(h.hi, r) > max(h.lo, l)
                           for h in hs)):
                continue
            candidates.append((y, beyond, l, r, line, colour))
    out = []
    for y, beyond, l, r, (lo, hi), colour in candidates:
        closing = ([(h.lo, h.hi) for h in hs if abs(h.pos - y) <= MIN_GAP]
                   + [(c[2], c[3]) for c in candidates if abs(c[0] - y) <= MIN_GAP])
        if not _spans(closing, lo, hi):
            continue
        pieces = [(l, r)]
        for h in hs:
            if abs(h.pos - y) <= MIN_GAP:
                pieces = _minus(pieces, h.lo - TOUCH, h.hi + TOUCH)
        for fl, fb, fr, ft, fc in fills:
            if fc == colour and fb <= y + beyond * TOUCH <= ft:
                pieces = _minus(pieces, fl, fr)
        out.extend(_Seg(y, a, z) for a, z in pieces if z - a >= MIN_LENGTH)
    return out


def _line_at(hs: list[_Seg], y: float, lo: float, hi: float) -> tuple[float, float] | None:
    """The extent of the horizontal border drawn at y along most of lo..hi:
    its pieces, and the pieces that go on from them on that line. None when
    no border is drawn there."""
    at = [h for h in hs if abs(h.pos - y) <= TOUCH]
    if not _meets(at, y, lo, hi):
        return None
    a, z = lo, hi
    for h in sorted(at, key=lambda h: h.lo):
        if h.lo <= z + TOUCH and h.hi >= a - TOUCH:
            a, z = min(a, h.lo), max(z, h.hi)
    for h in sorted(at, key=lambda h: -h.hi):
        if h.lo <= z + TOUCH and h.hi >= a - TOUCH:
            a, z = min(a, h.lo), max(z, h.hi)
    return a, z


def _spans(pieces: list[tuple], lo: float, hi: float) -> bool:
    """Whether `pieces` cover lo..hi with no gap wider than TOUCH."""
    reach = lo
    for a, z in sorted(pieces):
        if a > reach + TOUCH:
            break
        reach = max(reach, z)
    return reach >= hi - TOUCH


def _meets(segs: list[_Seg], pos: float, lo: float, hi: float) -> bool:
    """Whether a border at `pos` (an x for verticals, a y for horizontals)
    runs along most of lo..hi."""
    return any(abs(s.pos - pos) <= TOUCH and min(s.hi, hi) - max(s.lo, lo) >= (hi - lo) / 2 for s in segs)


def _minus(pieces: list[tuple], lo: float, hi: float) -> list[tuple]:
    out = []
    for a, z in pieces:
        if hi <= a or lo >= z:
            out.append((a, z))
            continue
        if a < lo:
            out.append((a, lo))
        if hi < z:
            out.append((hi, z))
    return out


def _merge(segs: list[_Seg]) -> list[_Seg]:
    """Collinear segments that touch or overlap, as one. Segments are
    collinear when their positions chain within SNAP (one border may be drawn
    at 532.98 and 533.34): grouped first, then merged in order along it."""
    groups: list[list[_Seg]] = []
    for seg in sorted(segs, key=lambda s: s.pos):
        if groups and seg.pos - groups[-1][-1].pos <= SNAP:
            groups[-1].append(seg)
        else:
            groups.append([seg])
    out: list[_Seg] = []
    for group in groups:
        pos = sum(s.pos for s in group) / len(group)
        start = len(out)
        for seg in sorted(group, key=lambda s: s.lo):
            if len(out) > start and seg.lo <= out[-1].hi + TOUCH:
                out[-1].hi = max(out[-1].hi, seg.hi)
            else:
                out.append(_Seg(pos, seg.lo, seg.hi))
    return out


def _clusters(values: list[float], gap: float) -> list[list[float]]:
    """`values` in runs that chain within `gap`, in order."""
    out: list[list[float]] = []
    for v in sorted(values):
        if out and v - out[-1][-1] <= gap:
            out[-1].append(v)
        else:
            out.append([v])
    return out


def _cluster(values: list[float], gap: float) -> list[float]:
    return [sum(c) / len(c) for c in _clusters(values, gap)]


def _on_lines(segs: list[_Seg], gap: float) -> tuple[list[float], list[_Seg]]:
    """The grid lines `segs` form (their positions clustered within `gap`),
    and each segment within `gap` of its cluster's line moved onto it: a
    border is the border of the line it is drawn for (a producer may draw one column's
    border 171.4 in some rows and 173.6 in others: one line at their mean,
    which both rows' borders draw). A segment further off, at the end of a
    chain of positions, is left in the place it is drawn: the line is not its."""
    lines, at = [], {}
    for cluster in _clusters([s.pos for s in segs], gap):
        line = sum(cluster) / len(cluster)
        lines.append(line)
        at.update((pos, line) for pos in cluster if abs(pos - line) <= gap)
    return lines, [_Seg(at.get(s.pos, s.pos), s.lo, s.hi, s.hidden) for s in segs]


@dataclass
class _Grid:
    xs: list[float]             # left to right
    ys: list[float]             # top to bottom (descending PDF y)
    # (row, col) -> (rows, cols) for each cell's top-left grid square
    origins: dict = field(default_factory=dict)
    # (row, col) -> origin (row, col) for every grid square
    owner: dict = field(default_factory=dict)
    # The table runs on past the page's bottom (top): its vertical borders do,
    # with no horizontal border to close it. A row Word split over the break.
    open_bottom: bool = False
    open_top: bool = False
    # Column lines the page draws no border for (_drop_hidden_indents): the
    # table's columns are still those of the table it continues.
    dropped: list = field(default_factory=list)
    # The borders the text rules put in (_find_interrupted_borders,
    # _find_invisible_borders): (rule, segment). A cell at one of them
    # records it (Cell.added_borders, _table_of).
    added: list = field(default_factory=list)
    # The horizontal borders put in between records (_find_unruled_rows): (rule, segment).
    added_rows: list = field(default_factory=list)

    @property
    def bbox(self):
        return self.xs[0], self.ys[-1], self.xs[-1], self.ys[0]

    def contains(self, x: float, y: float) -> bool:
        return self.xs[0] - 0.5 <= x <= self.xs[-1] + 0.5 and self.ys[-1] - 0.5 <= y <= self.ys[0] + 0.5

    def square(self, x: float, y: float) -> tuple[int, int]:
        c = min(max(bisect.bisect_right(self.xs, x) - 1, 0), len(self.xs) - 2)
        neg = [-v for v in self.ys]
        r = min(max(bisect.bisect_right(neg, -y) - 1, 0), len(self.ys) - 2)
        return r, c

    def cell_box(self, origin):
        r, c = origin
        rows, cols = self.origins[origin]
        return self.xs[c], self.ys[r + rows], self.xs[c + cols], self.ys[r]


def _grids(segments) -> list[_Grid]:
    hs, vs = segments
    if not hs or len(vs) < 2:
        return []
    parent = list(range(len(hs) + len(vs)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for i, h in enumerate(hs):
        for j, v in enumerate(vs):
            if (h.lo - TOUCH <= v.pos <= h.hi + TOUCH and v.lo - TOUCH <= h.pos <= v.hi + TOUCH):
                a, b = find(i), find(len(hs) + j)
                if a != b:
                    parent[a] = b
    groups: dict[int, tuple[list, list]] = collections.defaultdict(lambda: ([], []))
    for i, h in enumerate(hs):
        groups[find(i)][0].append(h)
    for j, v in enumerate(vs):
        groups[find(len(hs) + j)][1].append(v)
    grids = []
    for gh, gv in groups.values():
        if not gh or len(gv) < 2:
            continue
        xs, gv = _on_lines(gv, MIN_GAP)
        ys, gh = _on_lines(gh, MIN_GAP)
        ys = sorted(ys, reverse=True)
        if len(xs) < 2 or len(ys) < 1:
            continue
        open_bottom = open_top = False
        lowest, highest = min(v.lo for v in gv), max(v.hi for v in gv)
        if lowest < ys[-1] - MIN_GAP:
            ys.append(lowest)
            gh = gh + [_Seg(lowest, xs[0], xs[-1])]
            open_bottom = True
        if highest > ys[0] + MIN_GAP:
            ys.insert(0, highest)
            gh = gh + [_Seg(highest, xs[0], xs[-1])]
            open_top = True
        if len(ys) < 2:
            continue
        grid = _Grid(xs, ys, open_bottom=open_bottom, open_top=open_top)
        grid.hs, grid.vs = gh, gv
        _cells(grid, gh, gv)
        grids.append(grid)
    return sorted(grids, key=lambda g: -g.ys[0])


def _covered(segs: list[_Seg], pos: float, lo: float, hi: float) -> bool:
    need = (hi - lo) * COVER
    got = 0.0
    for s in segs:
        if abs(s.pos - pos) <= SNAP:
            got += max(0.0, min(s.hi, hi) - max(s.lo, lo))
    return got >= need


def _cells(grid: _Grid, hs: list[_Seg], vs: list[_Seg]) -> None:
    rows, cols = len(grid.ys) - 1, len(grid.xs) - 1

    def right(r, c):          # the border right of square (r, c)
        return c == cols - 1 or _covered(vs, grid.xs[c + 1], grid.ys[r + 1], grid.ys[r])

    def below(r, c):          # the border below square (r, c)
        return r == rows - 1 or _covered(hs, grid.ys[r + 1], grid.xs[c], grid.xs[c + 1])

    for r in range(rows):
        for c in range(cols):
            if (r, c) in grid.owner:
                continue
            span_c = 1
            while c + span_c < cols and not right(r, c + span_c - 1) and (r, c + span_c) not in grid.owner:
                span_c += 1
            # A cell merged down keeps its right edge drawn all the way: a row
            # where that edge stops belongs to its own row (a grey indent
            # cell that runs into a row whose first cell spans the indent: an L).
            edge = right(r, c + span_c - 1)
            span_r = 1
            while (r + span_r < rows
                   and all(not below(r + span_r - 1, c + k) for k in range(span_c))
                   and all((r + span_r, c + k) not in grid.owner for k in range(span_c))
                   and right(r + span_r, c + span_c - 1) == edge):
                span_r += 1
            grid.origins[(r, c)] = (span_r, span_c)
            for dr in range(span_r):
                for dc in range(span_c):
                    grid.owner[(r + dr, c + dc)] = (r, c)


# -- characters -------------------------------------------------------------------

@dataclass
class _Char:
    index: int
    ch: str
    box: tuple[float, float, float, float]      # left, bottom, right, top
    status: str
    size: float
    italic: bool = False

    @property
    def centre(self):
        l, b, r, t = self.box
        return (l + r) / 2, (b + t) / 2


def _inside(x, y, rects) -> bool:
    return any(l - 0.5 <= x <= r + 0.5 and b - 0.5 <= y <= t + 0.5 for l, b, r, t in rects)


@dataclass
class _PageRead:
    index: int
    tables: list = field(default_factory=list)      # [(grid, {origin: [runs]})]
    lines: list = field(default_factory=list)       # [_Line]
    furniture: list = field(default_factory=list)   # [_Line] the page marks /Artifact


@dataclass
class _Line:
    page: int
    runs: list
    box: list           # left, bottom, right, top
    size: float
    chunks: list = field(default_factory=list)      # [(x0, x1)] of text pieces

    @property
    def text(self) -> str:
        return " ".join("".join(r.text for r in self.runs).split())


class _Owner:
    """The text being built for one cell or one line outside tables."""

    def __init__(self):
        self.segments: list[list] = []      # [text, status, italic, band]
        self.last: _Char | None = None
        self.box: list | None = None
        self.line: list | None = None       # the box of the line being written
        self.size = 0.0
        self.chunks: list[list[float]] = []
        # The grid row a cell's text is being written in (None for a line),
        # and the (middle, bottom, height) of each character it draws in each:
        # a cell merged down the rows keeps the text it sets on each row's
        # line apart (_cell_runs).
        self.band: int | None = None
        self.placed: dict[int, list[tuple[float, float, float]]] = {}
        # A line outside the tables a word of which has run on over a
        # table's border: the rest of the line runs on with it (_place).
        self.crossed = False

    def continues_line(self, char: _Char) -> bool:
        """Whether `char` goes on with the line being written, though PDFium
        broke the line before it: it starts at or right of the line's end
        and shares the line's height (the small raised n of Fn, and the text
        after it)."""
        if self.line is None:
            return False
        l, b, r, t = char.box
        overlap = min(t, self.line[3]) - max(b, self.line[1])
        return l >= self.line[2] - 1.0 and overlap > 0.3 * min(t - b, self.line[3] - self.line[1])

    def text(self) -> str:
        return "".join(segment[0] for segment in self.segments)

    def baseline(self, band: int) -> float | None:
        """Where the first line of what the owner draws in grid row `band`
        stands: the bottom most of its characters share (a descender or a
        dash stands off it). None when it draws nothing there."""
        placed = self.placed.get(band)
        if not placed:
            return None
        top = max(middle for middle, _, _ in placed)
        line = sorted(bottom for middle, bottom, height in placed if top - middle <= max(height, 1.0) / 2)
        return line[len(line) // 2]

    def add(self, text: str, status: str, italic: bool | None = None):
        if "\n" in text:
            self.line = None
        if italic is None:                  # spacing: the face of the text before it
            italic = self.segments[-1][2] if self.segments else False
        if self.segments and self.segments[-1][1:] == [status, italic, self.band]:
            self.segments[-1][0] += text
        else:
            self.segments.append([text, status, italic, self.band])

    def add_char(self, char: _Char, previous_index: int | None, band: int | None = None):
        """Add `char`, drawn in grid row `band` of the cell (None: where the
        text before it is)."""
        last = self.last
        if (last is not None and previous_index != last.index
                and not self.text()[-1:].isspace() and _apart(last, char)):
            self.add(" ", self.segments[-1][1])
        if band is not None:
            self.band = band
        self.add(char.ch, char.status, char.italic)
        l, b, r, t = char.box
        if self.band is not None:
            self.placed.setdefault(self.band, []).append(((b + t) / 2, b, t - b))
        self.box = [l, b, r, t] if self.box is None else [
            min(self.box[0], l), min(self.box[1], b), max(self.box[2], r), max(self.box[3], t)]
        self.line = [l, b, r, t] if self.line is None else [
            min(self.line[0], l), min(self.line[1], b), max(self.line[2], r), max(self.line[3], t)]
        if self.chunks and last is not None and l - last.box[2] <= 20:
            self.chunks[-1][1] = r
        else:
            self.chunks.append([l, r])
        self.size = max(self.size, char.size)
        self.last = char


def _same_word(last: "_Char | None", char: _Char) -> bool:
    """Whether `char` goes straight on with the word `last` ends: the next
    character drawn, on its line, with no space between them. Word keeps two
    cells' text a cell margin apart, so two cells never meet like this.
    (No space between them: PDFium generates one at a word gap.)"""
    return last is not None and char.index == last.index + 1 and _runs_on(last, char)


def _runs_on(last: "_Char | None", char: _Char) -> bool:
    """Whether `char` goes on with the line `last` ends, the next character
    drawn after it, PDFium generating no more than a space between them: on
    its height, no further to the right of it than a word space. (Within a word,
    glyph boxes stand apart by their side bearings only.)"""
    if last is None:
        return False
    l, b, r, t = char.box
    overlap = min(t, last.box[3]) - max(b, last.box[1])
    # A font scaled by its text matrix reports size 1: the glyphs' height is
    # the measure then.
    scale = max(char.size, last.size, t - b, last.box[3] - last.box[1], 1.0)
    return -0.5 <= l - last.box[2] <= 0.6 * scale and overlap > 0


def _apart(a: _Char, b: _Char) -> bool:
    """Whether two characters of one owner, not adjacent in the
    content stream, are separate words: on different lines, or a gap."""
    height = max(a.box[3] - a.box[1], b.box[3] - b.box[1], 1.0)
    small, large = sorted((a.size, b.size))
    if small < SMALL * large and b.box[0] - a.box[2] < 1.0 and a.box[0] < b.box[0]:
        return False                    # a raised or lowered small letter touching
    if abs(a.centre[1] - b.centre[1]) > height / 2:
        return True
    return b.box[0] - a.box[2] > height * 0.2


def _border_positions(pdf) -> list[float]:
    """The x of every column border the document draws, in any table: the
    evidence an invisible border is checked against."""
    xs = []
    for index in range(len(pdf)):
        page = pdf[index]
        try:
            for grid in _grids(_segments(page)[0]):
                xs.extend(grid.xs)
        finally:
            page.close()
    return _cluster(xs, ALIGN)


def _cell_at(grids: list[_Grid]):
    """The drawn cell (left, bottom, right, top) a point lies in, or None."""
    def cell_at(x: float, y: float):
        for grid in grids:
            if grid.contains(x, y):
                return grid.cell_box(grid.owner[grid.square(x, y)])
        return None
    return cell_at


def _read_page(pdf, index: int, borders: list[float] = (), shading: bool = False) -> _PageRead:
    import pypdfium2.raw as raw

    page = pdf[index]
    try:
        segments, red, green = _segments(page, shading)
        grids = _grids(segments)
        textpage = page.get_textpage()
        try:
            chars, furniture = [], []
            l, r, b, t = (ctypes.c_double() for _ in range(4))
            count = raw.FPDFText_CountChars(textpage.raw)
            codes = [raw.FPDFText_GetUnicode(textpage.raw, i) for i in range(count)]
            text = utf16_chars(codes)
            generated = [raw.FPDFText_IsGenerated(textpage.raw, i) == 1 for i in range(count)]
            # PDFium's generated characters that separate nothing the page
            # draws, and where text drawn as images is (pdf/separators.py).
            drawn = Separators(page, textpage, codes, generated, red=red, green=green,
                               cell_at=_cell_at(grids))
            artifacts: dict = {}
            for i, cp in enumerate(codes):
                # Text the page marks /Artifact, outside any marked content, is
                # page furniture (a footer, a running header), as the tag-tree
                # reading takes it: the grid does not read it as a paragraph
                # between tables.
                obj = raw.FPDFText_GetTextObject(textpage.raw, i)
                is_furniture = bool(obj and raw.FPDFPageObj_GetMarkedContentID(obj) < 0
                                    and _is_artifact(obj, artifacts))
                target = furniture if is_furniture else chars
                if generated[i]:
                    if i not in drawn.silent:
                        # A generated space or break has no text object: it
                        # separates the text lying to each side of it, in the
                        # body and in the furniture.
                        gen = _Char(i, "\n" if cp in _LINE_BREAKS else " ", (0, 0, 0, 0), KEPT, 0)
                        target.append(gen)
                        if target is chars:
                            furniture.append(gen)
                    continue
                if not text[i]:                     # a UTF-16 pair's trailing unit (utf16_chars)
                    continue
                ch = ("\n" if cp in _LINE_BREAKS else " " if cp == 0xFFFE
                      else LINE_HYPHEN if cp == 0x02 else text[i])
                if 0xF000 <= cp <= 0xF0FF:          # an icon in a symbol font
                    ch = symbol_char(cp, pdfium_font(textpage, i))
                raw.FPDFText_GetCharBox(textpage.raw, i, l, r, b, t)
                status = KEPT
                if ch.strip() and (red or green):
                    x, y = (l.value + r.value) / 2, (b.value + t.value) / 2
                    status = DELETED if _inside(x, y, red) else INSERTED if _inside(x, y, green) else KEPT
                    if status != KEPT and shading and _light_text(textpage, i):
                        status = KEPT       # a cell's own colour: see _light_text
                # Placed where the page draws it: text drawn as an image is
                # not where its invisible characters are set.
                box = drawn.drawn_box(i, (l.value, b.value, r.value, t.value))
                target.append(_Char(i, ch, box, status, _drawn_size(textpage, i), _italic(textpage, i)))
        finally:
            textpage.close()
    finally:
        page.close()
    for grid in grids:
        _drop_hidden_indents(grid, chars)
        _find_interrupted_borders(grid, chars)
        _find_invisible_borders(grid, chars, borders)
        _find_unruled_rows(grid, chars)
    read = _place(index, grids, chars, late=shading)
    read.furniture = _furniture_lines(index, furniture)
    return read


def _furniture_lines(index: int, chars: list[_Char]) -> list:
    """The lines of text the page marks /Artifact, read outside any table."""
    return _place(index, [], chars).lines if chars else []


_ITALIC_FACE = re.compile(r"Italic|Oblique", re.IGNORECASE)
_FONT_ITALIC = 1 << 6           # the PDF font descriptor's Italic flag


def _drawn_size(textpage, index: int) -> float:
    """The size a character is drawn at, in points: its font size scaled by its text matrix. A typesetter may set
    every font at size 1 and scale its glyphs by the matrix instead; PDFium's font size alone is 1 then."""
    import pypdfium2.raw as raw

    m = raw.FS_MATRIX()
    scale = math.hypot(m.c, m.d) if raw.FPDFText_GetMatrix(textpage.raw, index, ctypes.byref(m)) else 1.0
    return raw.FPDFText_GetFontSize(textpage.raw, index) * (scale or 1.0)


def _italic(textpage, index: int) -> bool:
    import pypdfium2.raw as raw

    name = ctypes.create_string_buffer(128)
    flags = ctypes.c_int()
    raw.FPDFText_GetFontInfo(textpage.raw, index, name, len(name), flags)
    return bool(flags.value & _FONT_ITALIC) or bool(_ITALIC_FACE.search(name.value.decode("latin-1")))


def _words(chars: list["_Char"]) -> list[tuple[float, float, float, float, float]]:
    """(x0, x1, centre y, bottom, top) of each word, in content order: the
    centre of its first character, and the extent of its glyph boxes."""
    words, cur = [], None
    for ch in chars:
        if not ch.ch.strip():
            if cur:
                words.append(cur)
            cur = None
            continue
        l, b, r, t = ch.box
        height = max(t - b, 1.0)
        if cur and (abs((b + t) / 2 - cur[2]) > height / 2 or l - cur[1] > height * 0.2):
            words.append(cur)
            cur = None
        cur = ([l, r, (b + t) / 2, b, t] if cur is None
               else [cur[0], r, cur[2], min(cur[3], b), max(cur[4], t)])
    if cur:
        words.append(cur)
    return [tuple(w) for w in words]


def _one_line(a: tuple, b: tuple) -> bool:
    """Whether two words are on one line: their first characters' centres
    are close, or their glyph boxes overlap by a good part of the smaller
    one's height. A period's or a comma's box lies at the foot of its line,
    its middle 2-3 pt below the letters' middle, and a word can start with
    one: the `.0` of a version number when the glyphs' side bearings part
    it from the `v2` before it."""
    overlap = min(a[4], b[4]) - max(a[3], b[3])
    return abs(a[2] - b[2]) <= 2 or overlap > 0.3 * min(a[4] - a[3], b[4] - b[3])


def _crossed(cells: list[list], at: float) -> bool:
    """Whether text runs across x `at`: a word lies over it, a line goes on
    past it after an ordinary word space, or a line that reaches past it
    wraps back to a word before it (a justified paragraph, whose gap can be
    as wide as a column's at any x: Word draws two cells' text one after
    the other, never wrapping from one into the other)."""
    for words in cells:
        for prev, word in zip(words, words[1:]):
            if prev[0] < at < prev[1]:
                return True
            if (_one_line(prev, word) and prev[1] < at < word[0]
                    and word[0] - prev[1] < COLUMN_GAP):
                return True
            if prev[0] > at and word[1] < at and word[2] < prev[2] - 2:
                return True
        if words and words[-1][0] < at < words[-1][1]:
            return True
    return False


def _drop_hidden_indents(grid: _Grid, chars: list["_Char"]) -> None:
    """Take out the first inner border of a grid where the page shows none:
    drawn in the same colour as the fill on both its sides, by no row but the ones
    it stands in (it goes on in no other), and with only empty cells at its
    left in those rows while the cell at its right holds text in one of them
    (a black header over a table: an empty cell, a black border,
    then a label over the table's first column, the rows below one cell across
    both). The cells it parted are one cell, as the page draws them.

    A black border between two cells of a header that both hold text, or
    inside the grid (a tree's header: Level 4, Level 5), is a column's edge
    and stays; so does a visible border, or one a row below draws too. A
    limit: the rule is for the grid's first column, the indent a table keeps
    at its left; a hidden border elsewhere is read as drawn."""
    first = grid.xs[1] if len(grid.xs) > 2 else None
    if first is None:
        return
    candidates = [v for v in grid.vs if abs(v.pos - first) <= SNAP]
    if not candidates or not all(v.hidden for v in candidates):
        return
    by_cell = _by_cell(grid, chars)
    rows = [r for r in range(len(grid.ys) - 1)
            if any(min(v.hi, grid.ys[r]) - max(v.lo, grid.ys[r + 1]) > (grid.ys[r] - grid.ys[r + 1]) / 2
                   for v in candidates)]
    if not rows or any(grid.owner[(r, 0)] != (r, 0) or grid.origins[(r, 0)][1] != 1
                       or by_cell.get((r, 0)) for r in rows):
        return
    if not any(by_cell.get(grid.owner[(r, 1)]) for r in rows):
        return
    grid.vs = [v for v in grid.vs if v not in candidates]
    grid.xs = [x for x in grid.xs if x != first]
    grid.dropped.append(first)
    grid.origins, grid.owner = {}, {}
    _cells(grid, grid.hs, grid.vs)


def _find_interrupted_borders(grid: _Grid, chars: list["_Char"]) -> None:
    """Split a cell one row draws across a column border the rows above and
    below it draw, where its text lies on both sides of that border and no
    line runs across it (a `Status M` row whose border between the two is left
    out in that row only).

    Word sets every cell's text its padding in from the cell's borders: the
    table's padding is the smallest gap between any of its cells' text and
    either side of its cell (left-aligned text shows it on the left,
    right-aligned text on the right, centred text stands further in on
    both; in a table of right-aligned numbers the smallest left offset is
    only a number's width short of its cell). Where the rows above and
    below set the column's text at that padding (left-aligned), text after
    the border standing off it less than the padding is not in a cell
    starting there (a tree of nodes: a node's count after a
    wide space, 1.26 pt past a border the rows around it draw; the table's
    padding is 2.45, a sub-table's `Value` measured from its column's
    line, and the row below sets its text 3.35 pt in, within ALIGN of it.
    The block holds there by 0.19 pt on the padding and 0.10 on ALIGN;
    where it fails, the row splits as it did before the rule).
    A column whose text is centred, or that holds none above or below,
    says nothing of where a cell's text starts, and the border is drawn
    through (a centred header label filling its cell, 1.9 pt
    past its border, over centred data; a code 2.3-2.8
    pt past a box's edge, nothing above or below it).

    A limit: in a table whose text is all centred, the data under a label
    can be the table's tightest text; it then looks left-aligned at the
    padding, and a genuine cell whose label starts closer than the padding
    to the left-out border is not split. None was found: on 105
    PDFs this clause keeps 686 splits from being made,
    20 of them beside centred text, and not one of the 20 is a genuine cell (a
    centred table's title cell, a tree's one drawn cell)."""
    by_cell = _by_cell(grid, chars)
    padding = _padding(grid, by_cell)
    added = []
    for (r, c), (rows, cols) in grid.origins.items():
        if rows != 1 or cols < 2 or not by_cell.get((r, c)):
            continue
        words = _words(sorted(by_cell[(r, c)], key=lambda ch: ch.index))
        for k, x in enumerate(grid.xs[c + 1:c + cols], c + 1):
            neighbours = [n for n in (r - 1, r + 1) if 0 <= n < len(grid.ys) - 1]
            after = [w[0] for w in words if w[0] > x]
            left_aligned = any(abs(s - x - padding) <= ALIGN
                               for s in _text_starts(grid, by_cell, neighbours, k))
            if (neighbours and all(_covered(grid.vs, x, grid.ys[n + 1], grid.ys[n]) for n in neighbours)
                    and any(w[1] < x for w in words) and after
                    and not (left_aligned and min(after) - x < padding - ALIGN)
                    and not _crossed([words], x)):
                added.append(_Seg(x, grid.ys[r + 1], grid.ys[r]))
    if added:
        grid.vs = grid.vs + added
        grid.added.extend((INTERRUPTED, seg) for seg in added)
        grid.origins, grid.owner = {}, {}
        _cells(grid, grid.hs, grid.vs)


def _by_cell(grid: _Grid, chars: list["_Char"]) -> dict[tuple, list]:
    """The characters (not spaces) in each cell of `grid`, by its origin."""
    out: dict[tuple, list] = collections.defaultdict(list)
    for ch in chars:
        x, y = ch.centre
        if ch.ch.strip() and grid.contains(x, y):
            out[grid.owner[grid.square(x, y)]].append(ch)
    return out


def _text_starts(grid: _Grid, by_cell: dict, rows: list[int], c: int) -> list[float]:
    """Where the text of the cell starting at column `c` starts, in each of
    `rows` that has such a cell holding text."""
    starts = []
    for r in rows:
        origin = grid.owner[(r, c)]
        if origin[1] == c and by_cell.get(origin):
            starts.append(min(w[0] for w in _words(sorted(by_cell[origin], key=lambda ch: ch.index))))
    return starts


def _column_runs(grid: _Grid, by_square: dict):
    """(column, [(origin, chars)]) for each run of one-column cells stacked
    one under the other in rows cut into the same cells: one sub-table's
    part of the column. A full-width title row, or a data row whose
    first cell spans the indent, ends a run, so an invisible border one sub-table
    shows is not drawn through another."""
    def cut(r):
        return tuple(sorted({(grid.owner[(r, c)][1], grid.origins[grid.owner[(r, c)]][1])
                             for c in range(len(grid.xs) - 1)}))
    for c in range(len(grid.xs) - 1):
        run, bottom = [], None
        for o, (rows, cols) in sorted(grid.origins.items()):
            if o[1] != c or cols != 1:
                continue
            if run and (o[0] != bottom or cut(o[0]) != cut(run[-1][0][0])):
                yield c, run
                run = []
            run.append((o, by_square.get(o, [])))
            bottom = o[0] + rows
        if run:
            yield c, run


def _find_invisible_borders(grid: _Grid, chars: list["_Char"], borders=()) -> None:
    """Split a grid column where its rows' text shows a column the page draws
    no border for (two labels set side by side in one cell).

    Two kinds of evidence: most rows' first lines align a word after a gap
    wider than a space; or another table of the document draws a border at
    an x that no word of the column crosses and that some row has text on
    both sides of.

    A limit: the second kind is the weaker. Measured with the rule off on 64
    documents, the one split it made in a single one is wrong: a sentence in
    one line of a table, where another table of that document draws a
    border. The page prints an ordinary space there, but the underscore that
    starts the next word is drawn as a word of its own about 3 pt below the
    line, so the first-line filter leaves it out and the line shows a gap
    past COLUMN_GAP with nothing over it. Counting a word drawn just under
    the line as on it would end this; it is not done. The eight splits it
    made in another document are columns the tag tree has as cells too."""
    hs, vs = grid.hs, grid.vs
    added: list[_Seg] = []
    for _ in range(4):      # a few splits at most
        by_square: dict[tuple, list] = collections.defaultdict(list)
        for ch in chars:
            x, y = ch.centre
            if ch.ch.strip() and grid.contains(x, y):
                by_square[grid.owner[grid.square(x, y)]].append(ch)
        split = None
        for c, cells in _column_runs(grid, by_square):
            filled = [(o, cs) for o, cs in cells if cs]
            if len(filled) < ALIGNED_ROWS:
                continue
            starts = []
            straddling = []
            for _, cs in filled:
                words = _words(sorted(cs, key=lambda ch: ch.index))
                first_line = [w for w in words if abs(w[2] - words[0][2]) <= 2]
                for prev, word in zip(first_line, first_line[1:]):
                    if word[0] - prev[1] >= COLUMN_GAP:
                        starts.append(word[0])
                straddling.append(words)
            for x in _cluster(starts, ALIGN):
                at = x - 1.0
                aligned = agreeing = 0
                for words in straddling:
                    first_line = [w for w in words if abs(w[2] - words[0][2]) <= 2]
                    if any(abs(w[0] - x) <= ALIGN for w in first_line):
                        aligned += 1
                        agreeing += 1
                    elif (any(w[1] < at for w in first_line)
                          and any(w[0] > at for w in first_line)):
                        agreeing += 1
                if (aligned >= ALIGNED_ROWS
                        and agreeing >= math.ceil(len(filled) * ALIGNED_SHARE)
                        and grid.xs[c] + 2 < at < grid.xs[c + 1] - 2
                        and not _crossed(straddling, at)):
                    split = (c, at, [o for o, _ in cells])
                    break
            if split:
                break
            for at in borders:
                if not grid.xs[c] + 2 < at < grid.xs[c + 1] - 2:
                    continue
                if _crossed(straddling, at):
                    continue
                both = False
                for words in straddling:
                    first_line = [w for w in words if abs(w[2] - words[0][2]) <= 2]
                    left = [w for w in first_line if w[1] < at]
                    right = [w for w in first_line if w[0] > at]
                    if left and right and right[0][0] - left[-1][1] >= COLUMN_GAP:
                        both = True
                if both:
                    split = (c, at, [o for o, _ in cells])
                    break
            if split:
                break
        if split is None:
            break
        c, at, origins = split
        for r, _ in origins:
            rows = grid.origins[(r, c)][0]
            added.append(_Seg(at, grid.ys[r + rows], grid.ys[r]))
            grid.added.append((INVISIBLE, added[-1]))
        grid.xs = sorted(grid.xs + [at])
        grid.origins, grid.owner = {}, {}
        _cells(grid, hs, vs + added)


def _padding(grid: _Grid, by_cell: dict) -> float:
    """The table's padding: the smallest gap between any of its cells' text and either side of its cell."""
    offsets = []
    for o, cs in by_cell.items():
        if cs:
            words = _words(sorted(cs, key=lambda ch: ch.index))
            offsets.append(min(w[0] for w in words) - grid.xs[o[1]])
            offsets.append(grid.xs[o[1] + grid.origins[o][1]] - max(w[1] for w in words))
    return min([o for o in offsets if o > 0] or [0.0])


def _find_unruled_rows(grid: _Grid, chars: list["_Char"]) -> None:
    """Split a row where its cells set records one per line: a table that draws its column lines and no line between
    its records holds them all in one row of the grid.

    A row is read as records when RECORD_CELLS cells at least hold text and each of them holds two lines or more: a
    row of records fills every column line by line, where wrapped text leaves its neighbours on one line. A line goes
    in above each line that most of those cells share (a record's first line), not above a line only a few
    hold (a value wrapped onto a second line). Two lists set side by side in two cells look the same as two columns
    of records, so a row of two cells is left whole; so is a row with a cell merged across rows, and the first row of
    a table that draws more than one (a header, whose labels can break onto a second line in several cells)."""
    by_cell = _by_cell(grid, chars)
    cuts = []
    for r in range(1 if len(grid.ys) > 2 else 0, len(grid.ys) - 1):
        origins = {grid.owner[(r, c)] for c in range(len(grid.xs) - 1)}
        if any(o[0] != r or grid.origins[o][0] != 1 for o in origins):
            continue
        cells = []          # each cell's lines of words, top to bottom
        for o in origins:
            lines: list[list] = []
            for w in _words(sorted(by_cell.get(o, []), key=lambda ch: ch.index)):
                if lines and _one_line(lines[-1][0], w):
                    lines[-1].append(w)
                else:
                    lines.append([w])
            if lines:
                cells.append(lines)
        if len(cells) < RECORD_CELLS or any(len(lines) < 2 for lines in cells):
            continue
        heights = sorted(_cluster([line[0][2] for lines in cells for line in lines], 2.0), reverse=True)
        words = [w for lines in cells for line in lines for w in line]
        for upper, lower in zip(heights, heights[1:]):
            sharing = sum(any(abs(line[0][2] - lower) <= 2.0 for line in lines) for lines in cells)
            if 2 * sharing > len(cells):
                bottom = min(w[3] for w in words if abs(w[2] - upper) <= 2.0)
                top = max(w[4] for w in words if abs(w[2] - lower) <= 2.0)
                cuts.append(_Seg((bottom + top) / 2, grid.xs[0], grid.xs[-1]))
    if cuts:
        grid.hs = grid.hs + cuts
        grid.added_rows.extend((RECORDS, seg) for seg in cuts)
        grid.ys = sorted(grid.ys + [seg.pos for seg in cuts], reverse=True)
        grid.origins, grid.owner = {}, {}
        _cells(grid, grid.hs, grid.vs)


def _place(index: int, grids: list[_Grid], chars: list[_Char], late: bool = False) -> _PageRead:
    """Every character into its cell, or into a line outside the tables."""
    cells: dict[tuple[int, tuple], _Owner] = {}
    lines: list[_Owner] = []
    line: _Owner | None = None
    previous: int | None = None        # index of the last real character
    pending: list[_Char] = []          # generated whitespace since then
    owner_of_previous = None

    def owner_for(char: _Char):
        """The cell `char` lies in, and the grid row it is drawn in; (None,
        None) outside the tables."""
        x, y = char.centre
        for g, grid in enumerate(grids):
            if grid.contains(x, y):
                square = grid.square(x, y)
                key = (g, grid.owner[square])
                if key not in cells:
                    cells[key] = _Owner()
                return cells[key], square[0]
        return None, None

    for char in chars:
        if not char.ch.strip() and char.size == 0:      # generated
            pending.append(char)
            continue
        if not char.ch.strip():                         # a typed space
            if owner_of_previous is not None:
                owner_of_previous.add(char.ch if char.ch != "\n" else "\n", owner_of_previous.segments[-1][1])
            previous = char.index
            continue
        owner, band = owner_for(char)
        if (owner is not owner_of_previous and not pending
                and owner_of_previous is not None and owner_of_previous is not line
                and _same_word(owner_of_previous.last, char)):
            # A word that overflows its cell past a drawn border, into the
            # next cell (a name in a narrow cell of a
            # table) or out of its table (a long text across its
            # cell's lower border), stays where it starts.
            owner, band = owner_of_previous, None
        elif (owner is not None and line is not None and owner_of_previous is line
                and (_same_word(line.last, char) or line.crossed and not any(p.ch == "\n" for p in pending)
                     and _runs_on(line.last, char))):
            # A line outside the tables whose word runs on over a table's
            # border, and the words after it on the line, stay the line's: a
            # note drawn over a table's frame. A table's own text
            # stands its cell margin inside the border: no word of a line
            # outside runs into it.
            owner, band = line, None
            line.crossed = True
        if owner is None:
            broken = any(p.ch == "\n" for p in pending) and not (
                line is not None and line.continues_line(char))
            if line is None or broken or owner_of_previous is not line:
                line = _Owner()
                lines.append(line)
            elif pending and not any(p.ch == "\n" for p in pending):
                # A space PDFium generated on the line (a tab between a
                # section number and its title).
                line.add(" ", line.segments[-1][1])
            elif pending and line.last is not None and _apart(line.last, char) \
                    and not line.text()[-1:].isspace():
                line.add(" ", line.segments[-1][1])         # a broken line that goes on
            owner = line
        elif pending and owner is owner_of_previous:
            # A break PDFium generated inside a cell: a new line of the cell,
            # unless the text goes on with the line it broke.
            if not any(p.ch == "\n" for p in pending):
                owner.add(" ", owner.segments[-1][1])
            elif not owner.continues_line(char):
                owner.add("\n", owner.segments[-1][1])
            elif owner.last is not None and _apart(owner.last, char) and not owner.text()[-1:].isspace():
                owner.add(" ", owner.segments[-1][1])
        elif owner is not owner_of_previous:
            line = None if owner is not line else line
        owner.add_char(char, previous, band)
        previous = char.index
        owner_of_previous = owner
        pending = []
    read = _PageRead(index)
    for g, grid in enumerate(grids):
        # The line each grid row's own text (its cells not merged down) starts on.
        row_lines: dict[int, float] = {}
        for (r, c), (rows, _) in grid.origins.items():
            base = cells[(g, (r, c))].baseline(r) if rows == 1 and (g, (r, c)) in cells else None
            if base is not None:
                row_lines[r] = max(row_lines.get(r, base), base)
        runs = {}
        for origin in grid.origins:
            owner = cells.get((g, origin))
            runs[origin] = _cell_runs(owner, grid, origin, index, row_lines, late) if owner else []
        read.tables.append((grid, runs))
    for owner in lines:
        if not owner.text().strip():
            continue
        read.lines.append(_Line(index, [Run(t, s, index, tuple(owner.box), italic=i)
                                        for t, s, i, _ in owner.segments],
                                owner.box, owner.size, owner.chunks))
    return read


def _cell_runs(owner: _Owner, grid: _Grid, origin: tuple, index: int, lines: dict[int, float],
               late: bool = False) -> list[Run]:
    """A cell's runs, each with the cell's box.

    A cell merged down rows its neighbours draw may set a text on each row's
    line: two distribution lines, a name and a producer printed for each in
    cells merged over both. Its text drawn in a later row
    starts a part of its own where its first line there stands on the line
    that row's own text starts on (`lines`); each part's runs then carry the
    box of the rows it is drawn in, down to the next part (the cell's columns,
    those rows' height). Text that only runs on into a later row, wrapped at
    the line pitch (a name or a producer too long for one line), stays the
    part above's: it stands off that row's line. A cell with one part keeps
    its box, unless that part starts in a later row, on that row's line: with
    no text above it for a wrap to run on from, it is that row's, and its box
    starts there (`late`: with `shading`; otherwise a cell keeps its box as it
    did).

    A limit: the page alone cannot tell a wrapped line that happens to fall
    within ALIGN of a later row's line from a text set on that line. In the
    reports that read these parts, per-line texts stand 0.00-0.24 pt off and
    wraps 2.05-2.4 pt. Elsewhere the offsets run on from 0 to 3 pt, and such
    a wrap gets a part's box (0.54, 0.68 and 0.73 pt were seen); its text is
    unchanged. Asking a part also to stand off the cell's line above by more
    than a whole number of line pitches (the row's padding) keeps one such
    wrap whole, but not the other: its wrap pitch is 10.74 pt, its table's
    other text of that size steps 8.66 pt, and its cell's only other step is
    a blank line, so no pitch of its own can be measured: that rule was not
    adopted."""
    box = grid.cell_box(origin)
    rows = grid.origins[origin][0]
    bands = sorted({band for *_, band in owner.segments if band is not None})
    starts = bands[:1] + [band for band in bands[1:] if band in lines
                          and abs(owner.baseline(band) - lines[band]) <= ALIGN]
    ends = [start - 1 for start in starts[1:]] + [origin[0] + rows - 1]
    # A cell whose text starts in a later row, on that row's line, has none
    # above it for a wrap to run on from: its first part is drawn in that row.
    late = late and bool(bands) and bands[0] > origin[0] and bands[0] in lines \
        and abs(owner.baseline(bands[0]) - lines[bands[0]]) <= ALIGN

    def where(band):
        if len(starts) < 2 and not late:
            return box
        k = max((k for k, start in enumerate(starts) if start <= band), default=0) if band is not None else 0
        return box[0], grid.ys[ends[k] + 1], box[2], grid.ys[starts[k] if k or late else origin[0]]
    out: list[Run] = []
    for text, status, italic, band in owner.segments:
        at = where(band)
        if out and (out[-1].status, out[-1].italic, out[-1].bbox) == (status, italic, at):
            out[-1].text += text
        else:
            out.append(Run(text, status, index, at, italic=italic))
    return out


# -- assembly ----------------------------------------------------------------------

def _furniture(pages: list[_PageRead]) -> set[tuple[int, int]]:
    """(page, line number) of lines recurring in one spot on most pages,
    and of the lines beside them."""
    if len(pages) < 2:
        return set()
    seen: dict[tuple, set[int]] = collections.defaultdict(set)
    keys, margin, lines = {}, {}, {}
    for p in pages:
        for n, line in enumerate(p.lines):
            lines[(p.index, n)] = line
            text = re.sub(r"\d+", "#", line.text)
            key = (round(line.box[3] / 2), text)
            keys[(p.index, n)] = key
            seen[key].add(p.index)
            # In the page's top or bottom margin the same text is the same
            # furniture wherever it sits: a footer rises a line on the pages
            # where the section name it carries wraps.
            if line.box[3] < MARGIN or line.box[1] > TOP_MARGIN:
                margin[(p.index, n)] = text
                seen[("margin", text)].add(p.index)
    need = max(2, math.ceil(len(pages) / 2))
    furniture = {at for at, key in keys.items() if len(seen[key]) >= need}
    furniture |= {at for at, text in margin.items() if len(seen[("margin", text)]) >= need}
    # A line level with a page's furniture is furniture too: a
    # footer that names the section a page belongs to beside the text every page
    # repeats, so that name repeats only over its section's pages.
    tops = collections.defaultdict(list)
    for page, n in furniture:
        tops[page].append(lines[(page, n)].box[3])
    return furniture | {at for at, line in lines.items()
                        if any(abs(line.box[3] - top) <= SNAP for top in tops.get(at[0], ()))}


def _heading_level(line: _Line, median: float, ranks: list[float] = ()) -> int:
    """A numbered heading's level is its number's depth; a heading found by its size is ranked by that size among the
    document's (`ranks`, largest first: level 1). 0 for a line that is no heading."""
    text = line.text
    if _LEADERS.search(text):
        return 0                       # a table-of-contents line
    m = _NUMBERED.match(text)
    if m:
        return min(6, m.group(1).count(".") + 1)
    if median and line.size >= median * 1.15 and len(text) < 120:
        size = round(line.size * 2) / 2
        return min(6, ranks.index(size) + 1) if size in ranks else 2
    return 0


def _row_text(cells) -> list[str]:
    return [c.text() for c in cells]


def _table_of(grid: _Grid, runs: dict) -> tuple[Table, list[float]]:
    """The model table of a grid, and its column edges (the lines the page
    draws no border for included: they tell a table from the one it continues).

    One cell per drawn cell, in order, as Word's own tagged export writes the
    same table: no cell spans columns (it would count the slivers between a
    sub-table's borders and the rows' around it, a few points apart, as
    columns). A cell merged down the rows is followed by continuation cells.
    An empty cell no wider than a sliver is not a cell at all."""
    rows = []
    for r in range(len(grid.ys) - 1):
        cells = []
        c = 0
        while c < len(grid.xs) - 1:
            origin = grid.owner[(r, c)]
            span_r, span_c = grid.origins[origin]
            if origin[1] == c:
                text = runs.get(origin, []) if origin == (r, c) else []
                wide = grid.xs[c + span_c] - grid.xs[c] >= SLIVER
                if origin == (r, c) and (wide or any(run.text.strip() for run in text)):
                    cells.append(Cell(text, row_span=span_r, added_borders=_added_edges(grid, origin)))
                elif origin != (r, c) and wide:
                    cells.append(Cell(continued=True))
            c += span_c if origin[1] == c else 1
        rows.append(cells)
    return Table(rows), sorted(grid.xs + grid.dropped)


def _added_edges(grid: _Grid, origin: tuple) -> dict:
    """The edges of the cell at `origin` that the text rules put a border at:
    {"left" | "right" | "top" | "bottom": rule}. A border counts for the cell
    when it lies on the edge and runs along most of its side."""
    top, bottom = grid.ys[origin[0]], grid.ys[origin[0] + grid.origins[origin][0]]
    left, right = grid.xs[origin[1]], grid.xs[origin[1] + grid.origins[origin][1]]
    out = {}
    for side, x in (("left", left), ("right", right)):
        for rule, seg in grid.added:
            if abs(seg.pos - x) <= SNAP and min(seg.hi, top) - max(seg.lo, bottom) > (top - bottom) / 2:
                out.setdefault(side, rule)
    for side, y in (("top", top), ("bottom", bottom)):
        for rule, seg in grid.added_rows:
            if abs(seg.pos - y) <= SNAP and min(seg.hi, right) - max(seg.lo, left) > (right - left) / 2:
                out.setdefault(side, rule)
    return out


def _same_columns(a: list[float], b: list[float]) -> bool:
    return len(a) == len(b) and all(abs(x - y) <= 1.0 for x, y in zip(a, b))


# Lines in columns that are no table: a table of contents' dot leaders and a
# list's label set apart from its text.
_LEADER = re.compile(r"\.{4,}")
# A label is "1." or "2.3." (a bare number is a table's first column: a
# rank), "a)" or a bullet.
_LIST_LABEL = re.compile(r"^(?:\d+(?:\.\d+)*\.|[a-z]\)|[\u2022\u25aa\u25cf\u2013\-*])$")


def _columned(line: _Line) -> bool:
    if len(line.chunks) < 2 or _LEADER.search(line.text):
        return False
    words = line.text.split()
    return not (len(line.chunks) == 2 and words and _LIST_LABEL.match(words[0]))


def _unruled(page: _PageRead, lines: list[tuple[int, _Line]]) -> list[dict]:
    """Runs of three or more lines set in two or more aligned columns (not
    a table of contents, not a list)."""
    regions, run = [], []

    def close():
        if len(run) >= 3:
            box = [min(l.box[0] for l in run), min(l.box[1] for l in run),
                   max(l.box[2] for l in run), max(l.box[3] for l in run)]
            regions.append({"kind": "unruled", "page": page.index,
                            "bbox": [round(v, 2) for v in box],
                            "text": " / ".join(l.text for l in run)[:500]})
        run.clear()

    for _, line in lines:
        starts = [c[0] for c in line.chunks]
        columned = _columned(line)
        if columned and (not run or any(abs(s - t) <= 3 for s in starts[1:]
                                        for t in [c[0] for c in run[-1].chunks][1:])):
            run.append(line)
        else:
            close()
            if columned:
                run.append(line)
    close()
    return regions


def _assemble(pages: list[_PageRead]):
    furniture = _furniture(pages)
    # The body's size: the size most of the text outside tables is set in, each line counted by its characters, so a
    # figure's many short labels do not outweigh the paragraphs.
    sizes = sorted(size for p in pages for l in p.lines if l.size for size in [l.size] * len(l.text))
    median = sizes[len(sizes) // 2] if sizes else 0.0
    ranks = sorted({round(l.size * 2) / 2 for p in pages for l in p.lines
                    if l.size and _heading_level(l, median) and not _NUMBERED.match(l.text)}, reverse=True)
    blocks: list = []
    artefacts: list[Run] = []
    regions: list[dict] = []
    last_table: tuple[Table, list[float]] | None = None
    heading: tuple[Heading, _Line] | None = None      # the last heading, and its last line
    for page in pages:
        for line in page.furniture:
            artefacts.extend(Run(r.text, ARTEFACT, page.index, r.bbox) for r in line.runs)
        items = []
        body = []
        for n, line in enumerate(page.lines):
            if (page.index, n) in furniture:
                artefacts.extend(Run(r.text, ARTEFACT, page.index, r.bbox) for r in line.runs)
                continue
            body.append((n, line))
            items.append((-line.box[3], "line", line))
        for grid, runs in page.tables:
            items.append((-grid.ys[0], "table", (grid, runs)))
        regions.extend(_unruled(page, body))
        items.sort(key=lambda it: it[0])
        items = _reading_order(items)
        first = True
        paragraph: list[_Line] = []

        def flush():
            if paragraph:
                runs: list[Run] = []
                for k, l in enumerate(paragraph):
                    if k:
                        runs.append(Run(" "))
                    runs.extend(l.runs)
                blocks.append(Paragraph(runs))
                paragraph.clear()

        for _, kind, item in items:
            if kind == "line":
                level = _heading_level(item, median, ranks)
                if level:
                    flush()
                    if (heading and blocks and blocks[-1] is heading[0] and heading[0].level == level
                            and _heading_goes_on(heading[1], item)):
                        heading[0].runs.extend([Run(" "), *item.runs])
                    else:
                        blocks.append(Heading(level, item.runs))
                    heading = (blocks[-1], item)
                    last_table = None
                    first = False
                    continue
                if paragraph and not _continues(paragraph[-1], item):
                    flush()
                paragraph.append(item)
                last_table = None
                first = False
                continue
            flush()
            grid = item[0]
            table, xs = _table_of(*item)
            table.page = page.index
            if (first and last_table is not None and blocks and blocks[-1] is last_table[0]
                    and _same_columns(last_table[1], xs)):
                previous = last_table[0]
                rows = table.rows
                if last_table[2].open_bottom and grid.open_top and rows and previous.rows:
                    # The first row finishes the row the previous page broke.
                    _join_row(previous.rows[-1], rows[0])
                    rows = rows[1:]
                elif (len(previous.rows) > 1 and rows
                        and _row_text(rows[0]) == _row_text(previous.rows[0])):
                    # The header row repeated along the page's head: page
                    # furniture, kept as such.
                    artefacts.extend(Run(r.text, ARTEFACT, r.page, r.bbox)
                                     for cell in rows[0] for r in cell.runs)
                    rows = rows[1:]
                previous.rows.extend(rows)
                last_table = (previous, xs, grid)
            else:
                blocks.append(table)
                last_table = (table, xs, grid)
            first = False
        flush()
    return blocks, artefacts, regions


def _reading_order(items: list) -> list:
    """A page's lines and tables, sorted by height, put in reading order: on a page set in two columns (the page
    reader's _gutter, over the lines' text) the left column's before the right's. A line or a table across the gutter
    (a title, a table as wide as the page) ends the columns above it, which are read first.
    shortcut: two columns at most, as the page reader's reading_rows; upgrade with it."""
    rows = [sorted((Word("", Box(a / PT_PER_MM, 0, b / PT_PER_MM, 0), "", line.size, False) for a, b in line.chunks),
                   key=lambda w: w.box.x0) for _, kind, line in items if kind == "line" and line.chunks]
    gutter = _gutter(rows)
    if gutter is None:
        return items
    gutter *= PT_PER_MM
    out: list = []
    left: list = []
    right: list = []
    for item in items:
        _, kind, thing = item
        spans = thing.chunks if kind == "line" else [(thing[0].xs[0], thing[0].xs[-1])]
        if any(a < gutter < b for a, b in spans) or (any(b <= gutter for a, b in spans)
                                                      and any(a >= gutter for a, b in spans)):
            out += left + right + [item]
            left, right = [], []
        elif spans and spans[0][0] >= gutter:
            right.append(item)
        else:
            left.append(item)
    return out + left + right


def _join_row(row: list[Cell], rest: list[Cell]) -> None:
    """Append the cells of a row's second half (after a page break) to its
    first half, column by column."""
    def columns(cells):
        out, c = {}, 0
        for cell in cells:
            out[c] = cell
            c += cell.col_span
        return out
    top, bottom = columns(row), columns(rest)
    for c, cell in bottom.items():
        if not cell.runs:
            continue
        host = top.get(c)
        if host is None:
            row.append(cell)
            continue
        if host.runs:
            host.runs.append(Run(" "))
        host.runs.extend(cell.runs)


def _heading_goes_on(previous: _Line, line: _Line) -> bool:
    """Whether heading `line` goes on with the heading line `previous`: a heading too long for one line, set on the
    next line down (no more than a line's height below it), its size unchanged."""
    return (line.page == previous.page and abs(line.size - previous.size) <= 0.05 * previous.size
            and 0 <= previous.box[1] - line.box[3] <= previous.size)


def _continues(previous: _Line, line: _Line) -> bool:
    """Whether `line` continues the paragraph `previous` ends."""
    height = max(previous.box[3] - previous.box[1], 1.0)
    gap = previous.box[1] - line.box[3]
    return 0 <= gap <= height * 0.6 and abs(previous.box[0] - line.box[0]) <= 3 \
        and len(line.chunks) <= 1 and len(previous.chunks) <= 1
