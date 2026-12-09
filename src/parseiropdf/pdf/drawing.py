"""The canonical drawing of a page: the rulings, shades and figures a
page draws, joined from the pieces the document model holds (document.py), whatever drew them: a line, a thin
rectangle, a rectangle's outline, a path of level and upright segments, a row of dots.

Built only when asked (`drawing`) and kept on the page. Page.edges, which the reader reads, stays as it is.

One rule, for every producer:

1. Ink. A piece's ink is its box grown across by half its stroke's width (document.Edge.width), to HAIR across at
   least: a stroke of no width shows one device pixel. A filled rectangle is a piece up to THIN thick, up to THICK
   when it is dark (its luminance under DARK) or THICK_LENGTH long: the thresholds the ruled-grid reader reads
   borders with (ingestion/ruled_pdf.py). A filled area thicker, that shows, is
   a shade. A stroked path gives a piece of each of its segments only when every segment is
   level or upright; otherwise it is a figure. A piece whose ink lies within THICK both ways is a dot: ink in both
   directions, a piece of either, and no ruling alone.
2. Level. The pieces of one direction whose inks lie, across, within JOIN of the ink of the first piece taken (the
   one whose ink starts first) are on one level.
3. Run. Along a level, the pieces' union is a ruling where the gaps between them are bridged by any ink crossing the
   level there (an upright, a dot, a dark fill): a gap of more than JOIN left unbridged ends the ruling.
4. Dotted. PERIOD or more rulings of one piece, of one size, set on one level at one pitch, each no further than
   THICK from the next, are one ruling, `dotted`: a rule drawn in dots or short dashes.

The drawing also keeps the rulings drawn in white, which do not show (`hidden`), the filled areas that show
(`shades`: their sides are an area's, never rulings), and the figures (`figures`: the images, the shapes a note is
filled along, the stroked paths that are not level and upright), none of which is a table's drawing.
"""
from __future__ import annotations

import bisect
import enum
from dataclasses import dataclass

from .document import EDGE_THICKNESS, PT_PER_MM, WHITE, Box, Page

# The least width of a stroke's ink, in mm: a stroke of no width shows one device pixel.
HAIR = 0.1
# How far apart, in mm, two pieces' inks may lie, across their direction (a level) or along it after bridging (a
# run), and still draw one ruling. Measured, not tuned: of the gaps rule 3 meets in the tables of the measured pages,
# what bridging leaves is 0.15 mm or less, or more than 0.75 mm; none lies between (the drawing's census, --joins).
JOIN = 0.3
# A filled rectangle is a piece of a border up to THIN points thick, up to THICK when it is dark or THICK_LENGTH
# points long, as the ruled-grid reader reads borders (ingestion/ruled_pdf.py; a test holds them equal); dark: a
# luminance under DARK.
THIN = 2.0
THICK = 3.0
THICK_LENGTH = 15.0
DARK = 0.5
# A ruling of dots or short dashes: at least this many, of one size, at one pitch.
PERIOD = 5


class Kind(enum.Enum):
    """What a figure is."""
    IMAGE = 1                   # an image placed on the page
    NOTE = 2                    # an area filled along a path that is no rectangle (Page.shapes)
    CURVE = 3                   # a stroked path not wholly level and upright, a slanted line


@dataclass(frozen=True)
class Ruling:
    """A rule the page draws: at `level` across its direction (mm from the top, or from the left when `vertical`),
    from `lo` to `hi` along it, `thickness` across its ink, joined of `pieces` pieces; `dotted` when drawn in dots or
    short dashes (rule 4)."""
    level: float
    lo: float
    hi: float
    thickness: float
    vertical: bool
    pieces: int
    dotted: bool = False


@dataclass(frozen=True)
class Shade:
    """A filled area that shows, and its luminance (0 black, 1 white)."""
    box: Box
    lum: float


@dataclass(frozen=True)
class Figure:
    box: Box
    kind: Kind


@dataclass(frozen=True)
class Drawing:
    """A page's drawing: its rulings, horizontal and vertical, each by level then along; those drawn in white
    (`hidden`); its shades; its figures."""
    horizontal: tuple[Ruling, ...]
    vertical: tuple[Ruling, ...]
    hidden: tuple[Ruling, ...]
    shades: tuple[Shade, ...]
    figures: tuple[Figure, ...]


# An ink, in the coordinates of a direction: (start along, end along, start across, end across).
_Ink = tuple[float, float, float, float]


def _ink(box: Box, vertical: bool, width: float) -> _Ink:
    """A piece's ink: its box grown across by half its stroke's width, HAIR across at least."""
    a0, a1, c0, c1 = (box.top, box.bottom, box.x0, box.x1) if vertical else (box.x0, box.x1, box.top, box.bottom)
    middle, half = (c0 + c1) / 2, max(c1 - c0 + width, HAIR) / 2
    return a0, a1, middle - half, middle + half


def _along(ink: _Ink, vertical: bool, to_vertical: bool) -> _Ink:
    """An ink given in one direction's coordinates, in another's."""
    return ink if vertical == to_vertical else (ink[2], ink[3], ink[0], ink[1])


def _dot(ink: _Ink) -> bool:
    limit = THICK / PT_PER_MM
    return ink[1] - ink[0] <= limit and ink[3] - ink[2] <= limit


def _fill_piece(box: Box, lum: float | None) -> bool:
    """Whether a filled rectangle is a piece of a border (rule 1)."""
    thick, length = min(box.width, box.height), max(box.width, box.height)
    dark = lum is None or lum < DARK
    return thick <= (THICK if dark or length >= THICK_LENGTH / PT_PER_MM else THIN) / PT_PER_MM


def _segments(points) -> list[tuple[Box, bool]] | None:
    """A path's segments, each its box and whether it is upright; None when one is neither level nor upright."""
    out = []
    for (x0, y0), (x1, y1) in zip(points, points[1:]):
        box = Box(min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1))
        if box.height > EDGE_THICKNESS and box.width > EDGE_THICKNESS:
            return None
        if box.width or box.height:
            out.append((box, box.height > box.width))
    return out


def _uncovered(g0: float, g1: float, c0: float, c1: float, bridges: list[_Ink]) -> float:
    """How much of the gap from g0 to g1 along a level, between c0 and c1 across, no ink in `bridges` covers."""
    spans = sorted((max(b[0], g0), min(b[1], g1)) for b in bridges
                   if b[0] < g1 and b[1] > g0 and b[2] <= c1 and b[3] >= c0)
    left, reach = 0.0, g0
    for a, b in spans:
        if a > reach:
            left += a - reach
        reach = max(reach, b)
    return left + max(0.0, g1 - reach)


def _runs(pieces: list[_Ink], bridges: list[_Ink], vertical: bool) -> list[tuple[Ruling, list[_Ink]]]:
    """The rulings of pieces of one direction (rules 2 and 3), each with its pieces; `bridges`, sorted by where
    they start across, the inks that may bridge a gap."""
    pieces = sorted(pieces, key=lambda p: (p[2], p[0]))
    starts = [b[2] for b in bridges]
    out: list[tuple[Ruling, list[_Ink]]] = []
    active: list[_Ink] = []
    taken = i = 0
    while i < len(pieces):
        first = pieces[i]
        j = i + 1
        while j < len(pieces) and pieces[j][2] <= first[3] + JOIN:
            j += 1
        level = sorted(pieces[i:j])
        high = max(p[3] for p in level)
        reach = bisect.bisect_right(starts, high)
        active = [b for b in active if b[3] >= first[2]] + [b for b in bridges[taken:reach] if b[3] >= first[2]]
        taken = max(taken, reach)
        run = [level[0]]
        lo, hi, c0, c1 = level[0]
        for p in level[1:]:
            if p[0] > hi and _uncovered(hi, p[0], min(c0, p[2]), max(c1, p[3]), active) > JOIN:
                out.append((Ruling((c0 + c1) / 2, lo, hi, c1 - c0, vertical, len(run)), run))
                run, (lo, hi, c0, c1) = [p], p
                continue
            run.append(p)
            hi, c0, c1 = max(hi, p[1]), min(c0, p[2]), max(c1, p[3])
        out.append((Ruling((c0 + c1) / 2, lo, hi, c1 - c0, vertical, len(run)), run))
        i = j
    return out


def _dotted(alone: list[tuple[Ruling, _Ink]], vertical: bool) -> tuple[list[Ruling], set[int]]:
    """Rule 4: the dotted rulings that rulings of one piece each make, and the indexes in `alone` of those they take."""
    order = sorted(range(len(alone)), key=lambda k: (alone[k][1][2], alone[k][1][0]))
    out: list[Ruling] = []
    taken: set[int] = set()
    gap = THICK / PT_PER_MM
    i = 0
    while i < len(order):
        first = alone[order[i]][1]
        j = i + 1
        while j < len(order) and alone[order[j]][1][2] <= first[3] + JOIN:
            j += 1
        level = sorted(order[i:j], key=lambda k: alone[k][1][0])
        inks = [alone[m][1] for m in level]
        k = 0
        while k < len(level):
            size = inks[k][1] - inks[k][0]
            end = k + 1
            if end < len(level):
                pitch = inks[end][0] - inks[k][0]
                while (end < len(level) and abs(inks[end][1] - inks[end][0] - size) <= HAIR
                       and abs(inks[end][0] - inks[end - 1][0] - pitch) <= HAIR
                       and 0 < inks[end][0] - inks[end - 1][1] <= gap):
                    end += 1
            if end - k >= PERIOD:
                run = inks[k:end]
                c0, c1 = min(p[2] for p in run), max(p[3] for p in run)
                out.append(Ruling((c0 + c1) / 2, run[0][0], run[-1][1], c1 - c0, vertical, len(run), True))
                taken.update(level[k:end])
                k = end
            else:
                k += 1
        i = j
    return out, taken


def _rulings(pieces: list[_Ink], dots: list[_Ink], bridges: list[_Ink], vertical: bool,
             dotted: bool = True) -> list[Ruling]:
    """The rulings of one direction: its pieces and the dots (in its coordinates), joined (rules 2 to 4)."""
    out: list[Ruling] = []
    alone: list[tuple[Ruling, _Ink]] = []
    for ruling, run in _runs(pieces + dots, bridges, vertical):
        if len(run) > 1:
            out.append(ruling)
        elif not _dot(run[0]):
            (alone if dotted else out).append((ruling, run[0]) if dotted else ruling)
        elif dotted:
            alone.append((ruling, run[0]))
    if dotted:
        made, taken = _dotted(alone, vertical)
        out += made + [ruling for k, (ruling, ink) in enumerate(alone) if k not in taken and not _dot(ink)]
    return sorted(out, key=lambda r: (r.level, r.lo))


@dataclass(frozen=True)
class _Parts:
    """What a page's drawing is joined from (rule 1): its pieces that show and those drawn in white, by direction
    (False horizontal, True vertical: inks in that direction's coordinates); its dots (inks in horizontal
    coordinates); its shades and figures; and the inks that may bridge a gap, by direction, sorted by where they
    start across."""
    seen: dict
    white: dict
    dots: list
    white_dots: list
    shades: list
    figures: list
    bridges: dict


def _parts(page: Page) -> _Parts:
    seen: dict[bool, list[_Ink]] = {False: [], True: []}
    white: dict[bool, list[_Ink]] = {False: [], True: []}
    dots: list[_Ink] = []
    white_dots: list[_Ink] = []
    shades: list[Shade] = []
    figures: list[Figure] = [Figure(image.box, Kind.IMAGE) for image in page.images]
    figures += [Figure(shape.box, Kind.NOTE) for shape in page.shapes]

    def piece(box: Box, vertical: bool, width: float, hidden: bool) -> None:
        ink = _ink(box, vertical, width)
        if _dot(ink):
            (white_dots if hidden else dots).append(_along(ink, vertical, False))
        else:
            (white if hidden else seen)[vertical].append(ink)

    for edge in page.edges:
        piece(edge.box, edge.vertical, edge.width, edge.white)
    for fill in page.fills:
        if min(fill.box.width, fill.box.height) <= EDGE_THICKNESS:
            continue                                            # an edge already (document._edge)
        if _fill_piece(fill.box, fill.lum):
            piece(fill.box, fill.box.height > fill.box.width, 0.0, fill.lum is not None and fill.lum >= WHITE)
        elif fill.lum is None or fill.lum < WHITE:
            shades.append(Shade(fill.box, 0.0 if fill.lum is None else fill.lum))
    for curve in page.curves:
        if not curve.stroked:
            continue                                            # a filled one is a shape: a note's figure
        segments = None if curve.curved else _segments(curve.points)
        if segments is None:
            if not curve.white:
                figures.append(Figure(curve.box, Kind.CURVE))
            continue
        for box, vertical in segments:
            piece(box, vertical, curve.width, curve.white)
    # Every ink that shows may bridge a gap: the pieces, the dots, the dark shades.
    boxes = [(p[0], p[2], p[1], p[3]) for p in seen[False]] + [(p[2], p[0], p[3], p[1]) for p in seen[True]]
    boxes += [(d[0], d[2], d[1], d[3]) for d in dots]
    boxes += [(s.box.x0, s.box.top, s.box.x1, s.box.bottom) for s in shades if s.lum < DARK]
    bridges = {False: sorted(((x0, x1, top, bottom) for x0, top, x1, bottom in boxes), key=lambda b: b[2]),
               True: sorted(((top, bottom, x0, x1) for x0, top, x1, bottom in boxes), key=lambda b: b[2])}
    return _Parts(seen, white, dots, white_dots, shades, figures, bridges)


def _build(page: Page) -> Drawing:
    parts = _parts(page)
    upright_dots = [_along(d, False, True) for d in parts.dots]
    hidden = (_rulings(parts.white[False], parts.white_dots, [], False, dotted=False)
              + _rulings(parts.white[True], [_along(d, False, True) for d in parts.white_dots], [], True,
                         dotted=False))
    return Drawing(tuple(_rulings(parts.seen[False], parts.dots, parts.bridges[False], False)),
                   tuple(_rulings(parts.seen[True], upright_dots, parts.bridges[True], True)),
                   tuple(hidden), tuple(parts.shades), tuple(parts.figures))


def drawing(page: Page) -> Drawing:
    """The page's drawing (the module's docstring), built once and kept on the page while what it is built from is
    the same lists, as long (as body_table._known keeps what it works out)."""
    held = (page.edges, page.fills, page.curves, page.shapes, page.images)
    try:
        cache = page._drawing
    except AttributeError:
        cache = None
    if (cache is None or any(a is not b for a, b in zip(cache[0], held))
            or cache[1] != tuple(len(h) for h in held)):
        cache = (held, tuple(len(h) for h in held), _build(page))
        page._drawing = cache
    return cache[2]
