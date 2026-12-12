"""A PDF as the readers see it: words, lines, filled boxes and images,
each with its box in millimetres from the page's top-left corner, and the pieces of
the borders drawn on it and the paths that are neither lines nor rectangles,
for the body-table reader.

pdfplumber does the reading (MIT). Nothing here knows what a
header or a stamp is.
"""
from __future__ import annotations
from collections.abc import Iterable
from dataclasses import dataclass, field
import io
import logging
import math
import re

# Symbol-font characters are mapped to the icons they show (symbols.py).
from .symbols import symbol_text

PT_PER_MM = 72 / 25.4
# A report can run to hundreds of pages; read_pdf reads this many by default.
MAX_PAGES = 100

# How far apart, in ems of the font size, two characters may sit and still be
# one word. pdfplumber's default, 3 pt whatever the size, glues words that a
# producer separates by moving the next one right instead of printing a space:
# a report generator moves it by one space width,
# 0.27-0.29 em (2.8 pt in 10 pt type, 1.7 pt in 6 pt), which read "QR Tag" as
# "QRTag". The widest gap between the letters of one word in the same reports
# is 0.11 em. 0.17 em lies between the two, about 1.6
# times from each, and scales with the type as both of them do.
WORD_GAP_EM = 0.17
# Two letters of one word set this far apart, in ems, or further, a lower-case letter then an upper-case one, end
# one word and start the next, set flush: the producer moved the second right instead of printing a space (two
# headings in two cells, the one ending where the other starts: 0.16 em in such a report). The widest gap
# between two letters of one word in the reports is 0.11 em, as above. The word is kept whole, as read
# (`Word.parts` says where it parts).
CASE_GAP_EM = 0.13
# How far apart, in mm, the bottoms of two words may be and still be one line
# of text.
BASELINE_TOLERANCE = 0.35
# How thick, in mm, a piece of a drawn border is at most: a line, or a
# rectangle thin enough to draw one, as for a rule.
EDGE_THICKNESS = 0.5
# How thick, in mm, a filled path of four corners may be and be a piece of a border (_border_path): 2 points, the
# thickness up to which the canonical drawing takes a filled rectangle as a ruling whatever its colour or length
# (drawing.THIN; a test holds the two equal, since this module cannot import drawing.py).
BORDER_PATH_THICKNESS = 2.0 / PT_PER_MM
# A border drawn at this luminance or lighter does not show on the white
# page: white, give or take the rounding of its colour's components.
WHITE = 0.99
# A subset font is named "EZPVRW+Arial-BoldMT"; the six letters say nothing.
_SUBSET = re.compile(r"^[A-Z]{6}\+")
_BOLD = re.compile(r"bold|black|heavy|semibold|demibold", re.IGNORECASE)

# pdfminer reports every malformed object it skips at WARNING; a feed of test
# PDFs would fill the log with them.
logging.getLogger("pdfminer").setLevel(logging.ERROR)


class PdfUnreadable(ValueError):
    """The bytes are not a PDF that opens."""


def mm(points: float) -> float:
    return points / PT_PER_MM


@dataclass(frozen=True)
class Box:
    """Millimetres, top-left origin."""
    x0: float
    top: float
    x1: float
    bottom: float

    @property
    def width(self) -> float:
        return self.x1 - self.x0

    @property
    def height(self) -> float:
        return self.bottom - self.top

    @property
    def centre(self) -> float:
        return (self.x0 + self.x1) / 2

    def union(self, other: "Box") -> "Box":
        return Box(min(self.x0, other.x0), min(self.top, other.top),
                   max(self.x1, other.x1), max(self.bottom, other.bottom))

    def overlaps(self, other: "Box") -> bool:
        return (self.x0 < other.x1 and other.x0 < self.x1
                and self.top < other.bottom and other.top < self.bottom)

    def to_list(self) -> list[float]:
        return [round(v, 1) for v in (self.x0, self.top, self.x1, self.bottom)]


@dataclass(frozen=True)
class Word:
    text: str
    box: Box
    font: str           # subset prefix removed: "Arial-BoldMT"
    size: float         # points
    bold: bool
    spaced: bool = False    # a space character is printed between it and the word before it on its line
    # Two words or more set flush (CASE_GAP_EM): each one's text and its left and right ends, in mm.
    parts: tuple[tuple[str, float, float], ...] = ()
    # How far its glyphs are turned, in degrees anticlockwise, read from its first letter's glyph matrix: 0, 90, 180
    # or 270. The text is kept as read: pdfplumber reads text turned 90 against its direction backwards.
    turn: int = 0
    # The place of its first letter among the page's characters in the order the content stream writes them (0 for
    # the first); -1 when not known. A producer that writes a table cell by cell writes a cell's second line before
    # the row's next cell.
    seq: int = -1
    upright: bool = True   # False for rotated text: its box and size are not a body line's


@dataclass(frozen=True)
class Segment:
    """Words on one baseline with no wide gap between them: a header line, a
    footer field, one table cell."""
    words: tuple[Word, ...]

    @property
    def text(self) -> str:
        return " ".join(w.text for w in self.words)

    @property
    def box(self) -> Box:
        b = self.words[0].box
        for w in self.words[1:]:
            b = b.union(w.box)
        return b

    @property
    def size(self) -> float:
        return max(w.size for w in self.words)

    @property
    def bold(self) -> bool:
        return all(w.bold for w in self.words)

    @property
    def fonts(self) -> set[str]:
        return {w.font for w in self.words}


@dataclass(frozen=True)
class Rule:
    """A horizontal line, or a rectangle thin enough to draw one."""
    box: Box
    width_pt: float


@dataclass(frozen=True)
class Fill:
    """A filled rectangle; `dark` when its fill is near black (a stamp); `lum`
    its fill's luminance, 0 black to 1 white, None when the PDF gives no
    colour or one not read as a grey level."""
    box: Box
    dark: bool
    lum: float | None = None


@dataclass(frozen=True)
class Image:
    box: Box


@dataclass(frozen=True)
class Edge:
    """A piece of a border drawn on the page, horizontal or `vertical`: a
    line, a rectangle thin enough to draw one, or a side of a rectangle drawn
    as an outline. `white` when it is drawn in white, so that it does not
    show: a report generator may draw every cell's borders, and hide those it
    does not want seen. `width`: in mm, how wide the stroke drawing it is,
    0 when a fill alone draws it (a thin filled rectangle)."""
    box: Box
    vertical: bool
    white: bool
    width: float = 0.0


@dataclass(frozen=True)
class Curve:
    """A path drawn on the page that is neither a line nor a rectangle (an
    outline with a folded corner, a polyline, an arc), or a line drawn
    slanted, too far from level and from upright to be a piece of a border.
    `points`: where it passes, in order, in mm from the page's upper-left corner (a
    closed path ends where it starts); `box`: their extent with the control
    points of its curved segments; `white` when what paints it is white (its
    stroke, its fill, or both when both are painted) or nothing does; `width`:
    its stroke's width in mm; `curved` when a segment is a Bézier curve."""
    box: Box
    points: tuple[tuple[float, float], ...]
    stroked: bool
    filled: bool
    white: bool
    width: float
    curved: bool


@dataclass
class Page:
    number: int                 # 1-based
    width: float                # mm
    height: float
    words: list[Word] = field(default_factory=list)
    segments: list[Segment] = field(default_factory=list)
    rules: list[Rule] = field(default_factory=list)
    fills: list[Fill] = field(default_factory=list)
    images: list[Image] = field(default_factory=list)
    edges: list[Edge] = field(default_factory=list)
    # Areas filled along a path that is not a rectangle (a sticky note with a folded corner, a glyph drawn as a
    # shape), each by its bounding box; not in `fills`, which holds filled rectangles, nor a border drawn as a thin
    # filled path of four corners (_border_path), which is a piece of a border and no area.
    shapes: list[Fill] = field(default_factory=list)
    # Every path that is neither a line nor a rectangle, filled or not, and every line too slanted to be a piece of a
    # border (Curve); `edges` holds none of them but the borders drawn as thin filled paths of four corners
    # (_border_path), each kept here too.
    curves: list[Curve] = field(default_factory=list)

    def text(self) -> str:
        """The page's text, a line per baseline, segments joined by wide
        spacing so columns stay apart."""
        rows: list[list[Segment]] = []
        for seg in sorted(self.segments, key=lambda s: (s.box.bottom, s.box.x0)):
            if rows and abs(rows[-1][0].box.bottom - seg.box.bottom) <= 0.6:
                rows[-1].append(seg)
            else:
                rows.append([seg])
        return "\n".join("    ".join(s.text for s in sorted(r, key=lambda s: s.box.x0))
                         for r in rows)

    def band_text(self, top: float | None = None,
                  bottom: float | None = None) -> str:
        """The text of the segments lying wholly above `top` mm or below
        `bottom` mm: the header and footer bands."""
        keep = [s for s in self.segments
                if (top is not None and s.box.bottom <= top)
                or (bottom is not None and s.box.top >= bottom)]
        return Page(self.number, self.width, self.height, segments=keep).text()


@dataclass
class PdfDocument:
    pages: list[Page]
    page_count: int             # every page, including any not read

    @property
    def truncated(self) -> bool:
        return self.page_count > len(self.pages)

    def text(self) -> str:
        return "\n\n".join(f"--- Page {p.number} of {self.page_count} ---\n{p.text()}"
                           for p in self.pages)


def _luminance(colour) -> float | None:
    if colour is None:
        return None
    if isinstance(colour, (int, float)):
        return float(colour)
    values = [float(v) for v in colour if isinstance(v, (int, float))]
    if len(values) == 1:
        return values[0]
    if len(values) == 3:
        r, g, b = values
        return 0.299 * r + 0.587 * g + 0.114 * b
    if len(values) == 4:
        c, m, y, k = values
        return (1 - k) * (1 - max(c, m, y))
    return None


def _box(obj) -> Box:
    return Box(mm(obj["x0"]), mm(obj["top"]), mm(obj["x1"]), mm(obj["bottom"]))


def baseline_rows(words: list[Word]) -> list[list[Word]]:
    """The words grouped by baseline, top to bottom, each row left to right:
    a word joins the row whose last word's bottom lies within
    BASELINE_TOLERANCE of its own."""
    rows: list[list[Word]] = []
    for w in sorted(words, key=lambda w: (w.box.bottom, w.box.x0)):
        if rows and abs(rows[-1][-1].box.bottom - w.box.bottom) <= BASELINE_TOLERANCE:
            rows[-1].append(w)
        else:
            rows.append([w])
    for row in rows:
        row.sort(key=lambda w: w.box.x0)
    return rows


def reading_rows(words: list[Word]) -> list[list[Word]]:
    """The words' lines in reading order: baseline_rows, but on a page set in two columns (_gutter) the lines of the
    left column come before those of the right. A line over the gutter (a title, a caption across the page) ends the
    columns above it, which are read first.
    shortcut: two columns at most, a third stays mixed with its neighbour; upgrade when three-column pages matter."""
    rows = baseline_rows(words)
    gutter = _gutter(rows)
    if gutter is None:
        return rows
    out: list[list[Word]] = []
    left: list[list[Word]] = []
    right: list[list[Word]] = []
    for row in rows:
        lhs = [w for w in row if w.box.x1 <= gutter]
        rhs = [w for w in row if w.box.x0 >= gutter]
        if any(a < gutter < b for a, b in _spans(row)):
            out += left + right + [row]
            left, right = [], []
        else:
            left += [lhs] if lhs else []
            right += [rhs] if rhs else []
    return out + left + right


GUTTER_STEP = 0.5       # mm: the resolution a gutter is looked for at
GUTTER_FILL = 0.5       # a column's lines span half its width at least (labels with their values far apart do not)
GUTTER_LINE_EMS = 4     # stretches of text shorter than this many ems (a figure's tick labels, a number) are not measured


def _gutter(rows: list[list[Word]]) -> float | None:
    """Where a page set in two columns has its gutter, or None: the middle of the widest band, in the middle 40% of
    the text's width, that the fewest lines cross; an em wide at least, with three lines at least on each side that
    do not cross it, and those lines filling their column (GUTTER_FILL). A line is measured by its longest stretch
    (_spans): a column's line of text runs on across it, where a table printed as text breaks into cells. Lines with
    no stretch of GUTTER_LINE_EMS are left out: a figure's labels say nothing of how full its column is."""
    words = [w for row in rows for w in row]
    if len(rows) < 6:
        return None
    x0, x1 = min(w.box.x0 for w in words), max(w.box.x1 for w in words)
    lo = x0 + 0.3 * (x1 - x0)
    bins = int(0.4 * (x1 - x0) / GUTTER_STEP)
    if bins < 2:
        return None
    crossing = [0] * bins
    for row in rows:
        covered = set()
        for a, b in _spans(row):
            first = max(0, math.ceil((a - lo) / GUTTER_STEP))
            last = min(bins - 1, math.floor((b - lo) / GUTTER_STEP))
            covered.update(range(first, last + 1))
        for b in covered:
            crossing[b] += 1
    fewest = min(crossing)
    start, width, run = 0, 0, 0      # the widest run of bins the fewest lines cross
    for b, count in enumerate(crossing):
        run = run + 1 if count == fewest else 0
        if run > width:
            start, width = b - run + 1, run
    em = sorted(w.size for w in words)[len(words) // 2] / PT_PER_MM
    if width * GUTTER_STEP < em:
        return None
    gutter = lo + (start + width / 2) * GUTTER_STEP
    sides: tuple[list[float], list[float]] = ([], [])
    for row in rows:
        if any(a < gutter < b for a, b in _spans(row)):
            continue
        for side, part in zip(sides, ([w for w in row if w.box.x1 <= gutter], [w for w in row if w.box.x0 >= gutter])):
            stretch = max((b - a for a, b in _spans(part)), default=0.0)
            if stretch >= GUTTER_LINE_EMS * em:
                side.append(stretch)
    for side, room in zip(sides, (gutter - x0, x1 - gutter)):
        if len(side) < 3 or sorted(side)[len(side) // 2] < GUTTER_FILL * room:
            return None
    return gutter


def _spans(row: list[Word]) -> list[tuple[float, float]]:
    """The stretches of a line's text, left to right: its words joined across every gap narrower than an em, so a
    title's word spaces are no gutter."""
    spans: list[list[float]] = []
    for w in row:
        if spans and w.box.x0 - spans[-1][1] < w.size / PT_PER_MM:
            spans[-1][1] = max(spans[-1][1], w.box.x1)
        else:
            spans.append([w.box.x0, w.box.x1])
    return [(a, b) for a, b in spans]


def _segments(words: list[Word]) -> list[Segment]:
    """Group words by baseline, then split each row at gaps wider than a
    word space could be."""
    out: list[Segment] = []
    for row in baseline_rows(words):
        current = [row[0]]
        for w in row[1:]:
            gap = w.box.x0 - current[-1].box.x1
            if gap > max(1.2 * max(w.size, current[-1].size), 4.0) / PT_PER_MM:
                out.append(Segment(tuple(current)))
                current = [w]
            else:
                current.append(w)
        out.append(Segment(tuple(current)))
    return out


def _white(colour) -> bool:
    """Whether a border drawn in `colour` is white. A colour not given is the
    PDF's default, black. A known limit: pdfplumber gives a path's colour
    without its colour space, so a spot colour's tint (Separation, DeviceN)
    or a palette's index (Indexed) is read as a grey level: a full tint of
    1 reads as white and its edge is dropped. The reader then reads that
    table by its words, as it does a table drawn in no cells."""
    lum = _luminance(colour)
    return lum is not None and lum >= WHITE


def _edge(box: Box, white: bool, width: float = 0.0, thickness: float = EDGE_THICKNESS) -> Edge | None:
    """The piece of a border `box` draws, if it is thin enough to be one (no thicker than `thickness`, in mm):
    horizontal when it measures that thin vertically, else vertical when it
    is that thin from side to side; `width`, its stroke's, in mm."""
    if box.height <= thickness:
        return Edge(box, vertical=False, white=white, width=width)
    if box.width <= thickness:
        return Edge(box, vertical=True, white=white, width=width)
    return None


# How far apart, in points, a path's last point and its first may lie and the path end where it starts.
CLOSE_PT = 0.01


def _border_path(obj) -> Edge | None:
    """A piece of a border drawn as a path that is no line and no rectangle: one subpath of four
    corners joined by straight segments, closed (by its own last segment, by a closing operator, or by the fill,
    which closes a subpath it paints), filled and not stroked, its extent no thicker than BORDER_PATH_THICKNESS one way:
    an Edge of width 0, white by its fill's colour, as a thin filled rectangle is (_edges). A producer draws each
    side of each cell so, its ends cut at a slant where two sides meet. None for any other path: a stroked one, one
    of more corners or fewer, a curved one, one thicker both ways (an area: Page.shapes)."""
    if not obj.get("fill") or obj.get("stroke"):
        return None
    path = obj.get("path") or ()
    ops = [segment[0] for segment in path]
    if not ops or ops.count("m") != 1 or any(op not in ("m", "l", "h") for op in ops):
        return None                                         # curved, or not one subpath (pdfplumber splits them)
    corners = [segment[1] for segment in path if segment[0] in ("m", "l")]
    if (len(corners) > 1 and abs(corners[0][0] - corners[-1][0]) <= CLOSE_PT
            and abs(corners[0][1] - corners[-1][1]) <= CLOSE_PT):
        corners = corners[:-1]                              # its last segment ends where it starts
    if len(corners) != 4:
        return None
    return _edge(_box(obj), _white(obj.get("non_stroking_color")), thickness=BORDER_PATH_THICKNESS)


def _stroke(obj) -> float:
    """How wide a path's stroke is, in mm."""
    return mm(float(obj.get("linewidth") or 0))


def _edges(p) -> list[Edge]:
    """The pieces of the borders drawn on a pdfplumber page: its lines, its
    rectangles thin enough to draw one, and the four sides of each other
    rectangle drawn as an outline: not filled, or filled and stroked in a
    colour that shows. Each is judged white by the colour that draws it: a
    stroke by the stroke's colour, a fill by the fill's, and a thin rectangle
    both filled and stroked is white only when both are. A filled rectangle
    is an area: Page.fills holds it; its sides are pieces of a border only
    when its stroke shows. And each border drawn as a thin filled path of
    four corners (_border_path), white by its fill's colour."""
    out: list[Edge] = []
    for line in p.lines:
        edge = _edge(_box(line), _white(line.get("stroking_color")), _stroke(line))
        if edge is not None:
            out.append(edge)
    for rect in p.rects:
        b = _box(rect)
        filled, stroked = bool(rect.get("fill")), bool(rect.get("stroke"))
        stroke_white = _white(rect.get("stroking_color"))
        width = _stroke(rect) if stroked else 0.0
        if filled:
            fill_white = _white(rect.get("non_stroking_color"))
            edge = _edge(b, fill_white and (stroke_white or not stroked), width)
        else:
            edge = _edge(b, stroke_white, width)
        if edge is not None:
            out.append(edge)
        elif not filled or (stroked and not stroke_white):
            out += [Edge(Box(b.x0, b.top, b.x1, b.top), False, stroke_white, width),
                    Edge(Box(b.x0, b.bottom, b.x1, b.bottom), False, stroke_white, width),
                    Edge(Box(b.x0, b.top, b.x0, b.bottom), True, stroke_white, width),
                    Edge(Box(b.x1, b.top, b.x1, b.bottom), True, stroke_white, width)]
    for curve in p.curves:
        edge = _border_path(curve)
        if edge is not None:
            out.append(edge)
    return out


def _curve(obj) -> Curve:
    """A pdfplumber curve, or a line too slanted to be a piece of a border, as the page keeps it (Curve)."""
    points = tuple((mm(x), mm(y)) for x, y in obj.get("pts") or ())
    path = obj.get("path") or ()
    corners = [(mm(x), mm(y)) for segment in path for x, y in segment[1:]] + list(points)
    box = _box(obj)
    if corners:
        box = box.union(Box(min(x for x, _ in corners), min(y for _, y in corners),
                            max(x for x, _ in corners), max(y for _, y in corners)))
    stroked, filled = bool(obj.get("stroke")), bool(obj.get("fill"))
    white = ((not stroked or _white(obj.get("stroking_color")))
             and (not filled or _white(obj.get("non_stroking_color"))))
    return Curve(box, points, stroked, filled, white, _stroke(obj),
                 any(segment[0] in ("c", "v", "y") for segment in path))


def _turn(w: dict) -> int:
    """How far a word's glyphs are turned, in degrees anticlockwise, from its first letter's glyph matrix: 0, 90, 180
    or 270."""
    chars = w.get("chars") or []
    matrix = chars[0].get("matrix") if chars else None
    if not matrix:
        return 0
    return round(math.degrees(math.atan2(matrix[1], matrix[0])) / 90) % 4 * 90


def _parts(w: dict) -> tuple[tuple[str, float, float], ...]:
    """The words set flush in a word pdfplumber read, cut where a lower-case letter is followed by an
    upper-case one set CASE_GAP_EM or more apart from it: each one's text and ends, in mm; () for one word."""
    chars = w.get("chars") or []
    if len(chars) != len(w["text"]):
        return ()
    parts, start = [], 0
    for i in range(1, len(chars)):
        a, b = chars[i - 1], chars[i]
        size = max(float(a.get("size") or 0), float(b.get("size") or 0))
        if a["text"].islower() and b["text"].isupper() and b["x0"] - a["x1"] >= CASE_GAP_EM * size > 0:
            parts.append((w["text"][start:i], mm(chars[start]["x0"]), mm(a["x1"])))
            start = i
    if not parts:
        return ()
    return tuple(parts) + ((w["text"][start:], mm(chars[start]["x0"]), mm(chars[-1]["x1"])),)


def _spaced(w: dict, before: dict | None, spaces: dict[int, list[dict]]) -> bool:
    """Whether a space character is printed between the word `before` (sharing its line) and `w`: one on their
    baseline lying between them. `spaces`: the page's space characters by their bottom, in whole points."""
    if before is None:
        return False
    level = round(w["bottom"])
    return any(abs(c["bottom"] - w["bottom"]) <= BASELINE_TOLERANCE * PT_PER_MM
               and before["x1"] - 0.5 <= c["x0"] and c["x1"] <= w["x0"] + 0.5
               for k in (level - 1, level, level + 1) for c in spaces.get(k, ()))


def _upright(word) -> bool:
    """Level text, by the first character's matrix. pdfminer's own flag
    (a*d > 0, b*c <= 0) calls a label turned by 90 degrees upright when the
    matrix holds 8e-08 where a zero belongs, as some generators write it."""
    a, b, c, d = word["chars"][0]["matrix"][:4]
    return abs(a * d) >= abs(b * c)


def _declared_fonts(p, known: dict | None = None) -> dict[str, str]:
    """pdfminer reports a non-embedded Arial under Helvetica's name (it
    substitutes the metrics); the font's own /BaseFont says what the file
    declares. Maps each reported name to its BaseFont, subset prefix removed,
    only where one BaseFont gives that name: a page with a real Helvetica and
    an Arial would otherwise rename the Helvetica. `known` holds, for the
    document, each font object already read ({objid: (reported, declared)}),
    so a font the pages share is read once."""
    from pdfminer.pdfinterp import PDFResourceManager
    from pdfminer.pdftypes import PDFObjRef, resolve1
    from pdfminer.psparser import literal_name
    known = {} if known is None else known
    seen: dict[str, set[str]] = {}
    rm = PDFResourceManager()
    try:
        specs = resolve1(p.page_obj.resources.get("Font") or {}).values()
    except Exception:                                   # noqa: BLE001
        return {}
    for spec in specs:
        key = spec.objid if isinstance(spec, PDFObjRef) else None
        if key is None or key not in known:
            try:                # a Type3 font has no /BaseFont: skip it, keep the rest
                obj = resolve1(spec)
                names = (_SUBSET.sub("", rm.get_font(None, obj).fontname),
                         _SUBSET.sub("", literal_name(obj["BaseFont"])))
            except Exception:                           # noqa: BLE001
                names = None
            if key is not None:
                known[key] = names
        else:
            names = known[key]
        if names is not None:
            seen.setdefault(names[0], set()).add(names[1])
    return {k: next(iter(v)) for k, v in seen.items() if len(v) == 1}


def _read_page(number: int, p, fonts: dict | None = None) -> Page:
    page = Page(number=number, width=mm(p.width), height=mm(p.height))
    declared = _declared_fonts(p, fonts)
    spaces: dict[int, list[dict]] = {}
    for c in p.chars:
        if c.get("text") == " ":
            spaces.setdefault(round(c["bottom"]), []).append(c)
    order = {id(c): i for i, c in enumerate(p.chars)}       # the characters, as the content stream writes them
    before: dict | None = None
    for w in p.extract_words(extra_attrs=["fontname", "size"],
                             x_tolerance_ratio=WORD_GAP_EM,
                             keep_blank_chars=False, use_text_flow=False, return_chars=True):
        font = _SUBSET.sub("", w.get("fontname") or "")
        font = declared.get(font, font)
        text = symbol_text(w["text"], font)                # Wingdings icons
        if text != w["text"]:
            text = text.strip()
            if not text:
                continue
        same = (before is not None and abs(before["bottom"] - w["bottom"]) <= BASELINE_TOLERANCE * PT_PER_MM
                and before["x1"] <= w["x0"] + 0.5)
        page.words.append(Word(text=text, box=_box(w), font=font,
                               size=float(w.get("size") or 0),
                               bold=bool(_BOLD.search(font)),
                               spaced=_spaced(w, before if same else None, spaces),
                               parts=_parts(w) if text == w["text"] else (), turn=_turn(w),
                               seq=order.get(id((w.get("chars") or [None])[0]), -1),
                               upright=_upright(w)))
        before = w
    page.segments = _segments(page.words)
    for line in p.lines:
        b = _box(line)
        if b.height <= 0.5:
            page.rules.append(Rule(b, float(line.get("linewidth") or 0)))
    for rect in p.rects:
        b = _box(rect)
        if b.height <= 0.5 and rect.get("fill"):
            page.rules.append(Rule(b, rect["height"]))
            continue
        if rect.get("fill"):
            lum = _luminance(rect.get("non_stroking_color"))
            page.fills.append(Fill(b, dark=lum is not None and lum < 0.25, lum=lum))
    for curve in p.curves:
        if curve.get("fill") and _border_path(curve) is None:
            lum = _luminance(curve.get("non_stroking_color"))
            page.shapes.append(Fill(_box(curve), dark=lum is not None and lum < 0.25, lum=lum))
        page.curves.append(_curve(curve))
    for line in p.lines:
        if _edge(_box(line), False) is None:
            page.curves.append(_curve(line))
    for image in p.images:
        page.images.append(Image(_box(image)))
    page.edges = _edges(p)
    return page


def read_pdf(data: bytes, max_pages: int = MAX_PAGES, pages: Iterable[int] | None = None) -> PdfDocument:
    """Read up to `max_pages` pages, or the pages numbered in `pages` (1-based) when given.
    Raises PdfUnreadable for anything that is not a PDF pdfplumber can open."""
    if not data.lstrip()[:5] == b"%PDF-":
        raise PdfUnreadable("it does not start with %PDF-")
    import pdfplumber
    try:
        with pdfplumber.open(io.BytesIO(data)) as pdf:
            total = len(pdf.pages)
            fonts: dict = {}                            # the document's fonts, read once
            wanted = range(1, min(total, max_pages) + 1) if pages is None else sorted(
                {int(k) for k in pages if 1 <= int(k) <= total})[:max_pages]
            pages = [_read_page(k, pdf.pages[k - 1], fonts) for k in wanted]
    except Exception as e:                              # noqa: BLE001
        # pdfminer raises a zoo of its own types for a damaged file; every one
        # of them means the same thing to a caller.
        raise PdfUnreadable(f"it could not be read as a PDF ({e})") from e
    return PdfDocument(pages=pages, page_count=total)
