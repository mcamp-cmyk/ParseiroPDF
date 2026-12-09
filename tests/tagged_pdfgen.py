"""Tagged PDFs written for tests: tables in the structure tree, as Word exports
them (Document > Table > TR > TD > Span), with each run in its own
marked-content sequence.

A run is text drawn with a standard Type1 font, or (`drawn=True`) a filled
box with the run's text only in the Span's /ActualText, the way some
documents carry theirs. `red=True` puts a pure-red filled
rectangle under the run, a mark for deleted text; `green=True` a
pure-green one. A "\\n" in a run's text starts a new line below.

What a run's drawing can also be, for the reader defects of some producers' output (the same
options in tests/ruled_pdfgen.py):

- `wrap_at=k`: the run drawn over two lines, the first ending after k
  characters, with no space glyph and no hyphen at the break (a space there
  is not drawn), as Word breaks a word, or a line at a space, at a cell's
  edge. Break one character after a space to draw it at the first line's
  end, as Word usually does. `fit()` gives the column width that leaves a
  chosen room after the first line.
- `gap=(i, pt)`, or a list of such pairs: a gap of pt drawn before the
  character at index i, with no space glyph (a TJ adjustment): a tab, or a
  glyph gap inside a word.
- `new_line=True`: drawn at the start of the cell's next line, under the run
  before it (a struck word, then the inserted one under it).
- `invisible=True`: drawn as some producers draw every
  run, a picture of the word at its full width (an image XObject, in a
  marked-content sequence of its own owned by an `/Artifact` element), with
  the characters over it invisible (ExtGState fill alpha 0) and narrower
  (horizontal scaling SQUEEZE per cent). `text_dx` sets the characters that
  far right of their image; `bleed` draws the image that far past the run's
  width (IMAGE_BLEED by default; such producers' reach some 5 pt past their words).
- `blank_before=True`: an invisible text object holding only a space, in a
  Span of its own, drawn between the run and the one before it, the run a
  space's width after it: how those producers write a
  space between two runs (PDFium drops its character and generates one).
  With `new_line`, the space is drawn at the line's end before, where
  Word keeps a space it broke a line at. This generator only
  (tests/ruled_pdfgen.py has no such option).

A page that draws a wrapped run also draws RUNNING_HEADER, a line of
furniture across the page's width marked `/Artifact`: PDFium generates a line
break (not a space) where a one-character line follows another only on a
page whose text it takes for horizontal lines, as on such pages.
`tagged_pdf(..., wrap_header=False)` leaves it out: PDFium then generates a
space there.

No PDF library writes these: a test should not depend on how a third-party
writer lays out or tags text.
"""
from __future__ import annotations

import collections
from dataclasses import dataclass


@dataclass
class Run:
    text: str
    red: bool = False
    green: bool = False
    drawn: bool = False
    # Drawn straight after the run before it, with no gap: Word splits a
    # word into runs where its formatting or language changes.
    joined: bool = False
    # Set in Helvetica-Oblique (tests/ruled_pdfgen.py only).
    italic: bool = False
    # Drawn in white, not black.
    light: bool = False
    # Drawn over two lines, the first ending after this many characters.
    wrap_at: int | None = None
    # (index, pt), or a list of them: a glyph gap with no space glyph.
    gap: tuple | list | None = None
    # Characters invisible over a picture of the word .
    invisible: bool = False
    # Invisible runs only: the characters this far right of their image.
    text_dx: float = 0.0
    # Invisible runs only: the image this far past the run's width (None:
    # IMAGE_BLEED).
    bleed: float | None = None
    # A text object of one space, invisible, drawn before the run.
    blank_before: bool = False
    # Drawn at the start of its cell's next line, under the run before it.
    new_line: bool = False


@dataclass(frozen=True)
class PageBreak:
    """Between blocks, a new page. Among a table's rows, the rows after it
    are drawn atop the following page; `split=True` draws the row before
    it and the row after it as one row Word broke over the page: in a ruled
    table, with no border at the break."""
    split: bool = False


PAGE_BREAK = PageBreak()
ROW_SPLIT = PageBreak(split=True)


# Helvetica's advance widths (AFM, per 1000 units) for ASCII 32..126, so a
# run's drawn width, and the gap to the next run, are what PDFium measures.
_HELVETICA = [278, 278, 355, 556, 556, 889, 667, 191, 333, 333, 389, 584, 278, 333, 278, 278, 556, 556, 556, 556, 556, 556, 556, 556, 556, 556, 278, 278, 584, 584, 584, 556, 1015, 667, 667, 722, 722, 667, 611, 778, 722, 278, 500, 667, 556, 833, 722, 778, 667, 778, 722, 667, 611, 722, 667, 944, 667, 667, 611, 278, 278, 278, 469, 556, 333, 556, 556, 500, 556, 556, 278, 556, 556, 222, 222, 500, 222, 833, 556, 556, 556, 556, 333, 500, 278, 556, 500, 722, 500, 500, 500, 334, 260, 334, 584
              ]

SIZE = 10.0
LINE = 11.0             # a run's next line, this far below
SQUEEZE = 75            # an invisible run's characters, per cent of their width
IMAGE_HEIGHT = 10.0     # an invisible run's image, from 2.5 pt under the baseline
IMAGE_BLEED = 1.0       # past the run's width: such images overlap the next
RUN_GAP = 6.0           # between two runs of a cell that are not joined
LEFT = 50.0
COL = 130.0             # a column, when no widths are given
PAD = 5.0               # ruled tables: text this far inside its cell's borders
THIN = 0.5              # ruled tables: a border's thickness
ROW = 18.0              # ruled tables: a one-line row's height
EXT_GSTATE = b"<< /GSi << /Type /ExtGState /ca 0 >> >>"
IMAGE = (b"<< /Type /XObject /Subtype /Image /Width 1 /Height 1 /ColorSpace /DeviceGray "
         b"/BitsPerComponent 8 /Length 1 >>\nstream\n\x00\nendstream")


def _width(text: str, size: float = 10.0) -> float:
    return sum(_HELVETICA[ord(c) - 32] if 32 <= ord(c) <= 126 else 556 for c in text) * size / 1000


# Across the page from x 50 to about 560, at y 825.
RUNNING_HEADER = "Synthetic running header " * 4 + "Synthetic"


def running_header(digits: int = 1) -> str:
    return f"0 0 0 rg BT /F1 10 Tf {50:.{digits}f} {825:.{digits}f} Td ({RUNNING_HEADER}) Tj ET"


def fit(first_line: str, room: float, pad: float = PAD) -> float:
    """The width of a column whose cell text, set `pad` inside its borders,
    ends its first line `first_line` `room` pt before the cell's inner edge
    (its right border less `pad`)."""
    return pad + _width(first_line) + room + pad


def _esc(text: str) -> str:
    return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def _runs(cell) -> list[Run]:
    if isinstance(cell, dict):
        return _runs(cell["text"])
    if isinstance(cell, Run):
        return [cell]
    if isinstance(cell, str):
        return [Run(cell)]
    return [r if isinstance(r, Run) else Run(r) for r in cell]


def _gaps(run: Run) -> list[tuple[int, float]]:
    if not run.gap:
        return []
    if isinstance(run.gap[0], (int, float)):
        return [tuple(run.gap)]
    return [tuple(g) for g in run.gap]


def lines_of(run: Run) -> list[tuple[int, str]]:
    """(index in the run's text, text) of each line the run is drawn on."""
    if run.wrap_at is None:
        out, start = [], 0
        for line in run.text.split("\n"):
            out.append((start, line))
            start += len(line) + 1
        return out
    head, tail = run.text[:run.wrap_at], run.text[run.wrap_at:]
    skip = 1 if tail.startswith(" ") else 0      # a space at the break is not drawn
    return [(0, head), (run.wrap_at + skip, tail[skip:])]


def _line_width(run: Run, start: int, line: str) -> float:
    return _width(line) + sum(pt for i, pt in _gaps(run) if start < i < start + len(line))


def layout(runs, x: float, y: float, gap: float = RUN_GAP) -> list[tuple[Run, float, float]]:
    """(run, x, y) where each of a cell's runs starts: `gap` after the run
    before it (none when joined), or at the cell's next line (`new_line`)."""
    out, cx, line_y, before = [], x, y, None
    for run in runs:
        if before is not None and run.new_line:
            line_y -= LINE * len(lines_of(before))
            cx = x
        elif before is not None and run.joined:
            cx -= gap
        elif before is not None and run.blank_before:
            cx -= gap - _width(" ")
        out.append((run, cx, line_y))
        cx += advance(run) + gap
        before = run
    return out


def cell_lines(runs) -> int:
    """How many lines a cell's runs are drawn on."""
    placed = layout(runs, 0.0, 0.0)
    return max((round(-y / LINE) + len(lines_of(run)) for run, _, y in placed), default=1)


def advance(run: Run) -> float:
    """How far right of its start a run's drawing reaches."""
    if run.wrap_at is None and not run.gap:
        return _width(run.text)     # as always ("\n" counted as a glyph)
    return max(_line_width(run, start, line) for start, line in lines_of(run))


def _shown(run: Run, start: int, line: str) -> str:
    cuts = sorted((i - start, pt) for i, pt in _gaps(run) if start < i < start + len(line))
    if not cuts:
        return f"({_esc(line)}) Tj"
    parts, at = [], 0
    for i, pt in cuts:
        parts.append(f"({_esc(line[at:i])}) {-pt * 1000 / SIZE:g}")
        at = i
    parts.append(f"({_esc(line[at:])})")
    return f"[{' '.join(parts)}] TJ"


def show(run: Run, x: float, y: float, *, font: str = "/F1", digits: int = 1) -> str:
    """The text operators drawing a run's characters from (x, y). A wrapped
    run draws each line as a text object of its own, as Word does (PDFium
    then generates a line break between them, as on such pages)."""
    lines = lines_of(run)
    if run.wrap_at is None:
        groups = [(y, f" 0 -{LINE:g} Td ".join(_shown(run, start, line) for start, line in lines))]
    else:
        groups = [(y - LINE * k, _shown(run, start, line)) for k, (start, line) in enumerate(lines)]
    if run.invisible:
        return " ".join(f"q /GSi gs BT {font} {SIZE:g} Tf {SQUEEZE} Tz {x + run.text_dx:.{digits}f} "
                        f"{base:.{digits}f} Td {shows} ET Q" for base, shows in groups)
    return ("1 1 1 rg " if run.light else "0 0 0 rg ") + " ".join(f"BT {font} {SIZE:g} Tf {x:.{digits}f} {base:.{digits}f} Td {shows} ET"
                                  for base, shows in groups)


def images(run: Run, x: float, y: float) -> list[str]:
    """The operators drawing an invisible run's image: one per line, from
    the line's start to its full width (and IMAGE_BLEED past it)."""
    out = []
    for k, (start, line) in enumerate(lines_of(run)):
        w = _line_width(run, start, line) + (IMAGE_BLEED if run.bleed is None else run.bleed)
        out.append(f"q {w:.2f} 0 0 {IMAGE_HEIGHT:g} {x:.2f} {y - 2.5 - LINE * k:.2f} cm /Im0 Do Q")
    return out


def tagged_pdf(blocks, *, tagged: bool = True, detached=(), one_row=(), merged=(),
               tagging=None, artifact=None, untagged=None, ruled: bool = False,
               widths=None, repeat_header: int = 0, filed_in=None, untagged_rows=(),
               wrap_header: bool = True) -> bytes:
    """A tagged PDF, one page unless `blocks` holds page breaks.

    `blocks` is a list of items in reading order: a string is a paragraph
    (`P`), a list of rows is a table (`Table`/`TR`/`TD`), PAGE_BREAK starts
    a new page. A row is a list of cells, or PAGE_BREAK / ROW_SPLIT (the
    table goes on atop the following page). A cell is a string, a Run, a
    list of them, None (no TD: the column left empty, as Word tags the part
    of a row it broke over a page in the cells that have text), or a dict
    {"text": ..., "cols": n} drawn over n columns (its TD carries /ColSpan n
    unless "colspan" is False, as some trees are tagged); in a ruled table
    its "open": ("top", "bottom") leaves those borders out. `tagged=False`
    writes the same pages with no structure tree. Each element's /Pg is the
    page its content starts on; each page has its own marked-content ids.

    `detached` names paragraphs (block index) and rows ((block, row) pairs)
    written the way some Word exports write them: in the ParentTree, but with
    no /P and missing from their parent's /K, so the tree from the root never
    reaches them. `one_row` names tables (block index) whose cells are all
    tagged in a single TR, as some tagging tools do, while the page still
    draws them row by row.

    `merged` names rows ((block, row) pairs) under a cell of the first column
    merged down from the row above, as Word tags them: no TD for that column,
    the row's cells drawn from the second column on. In a ruled table the
    merged cell is drawn open above the row, and open below it before a row
    that is merged too, or whose first cell is open at its top (the merged
    cell continuing at the next page's top, where Word tags it again as an
    empty cell).

    `tagging` maps a table (block index) to the TRs its tree holds instead
    of one per drawn row: each TR a list of TDs, each TD a list holding the
    (row, cell) pairs whose runs it tags. Some documents tag a row
    and the next one in one TR, with the second's Description in the
    first's Description TD. An empty drawn cell has no run to tag. Rows are
    counted without the page breaks among them. Joined runs and `merged`
    rows are drawn as without `tagging`.

    `filed_in` maps a row ((block, row)) to another table (block index): the
    row is drawn where it stands but tagged as that table's last TR, as a
    producer may tag a row drawn among the next table's rows.
    `untagged_rows` names rows ((block, row)) drawn with no marked content
    and no TR: a row the tag tree lacks.

    `ruled=True` draws every table's borders, thin filled rectangles marked
    `/Artifact` as Word draws them, with PAD around each cell's text and each
    row as tall as its lines; `widths` gives the columns' widths (one list
    for every table, or a dict by block index), COL each by default.
    `repeat_header=n` draws a table's first n rows again atop each
    later page it runs onto, tagged as rows, as a Word export tags them.

    `artifact` draws a line of page furniture marked `/Artifact`, as Word
    marks headers and footers: one text for every page ("{page}" becomes the
    page number), or a list with each page's (None for none). `untagged`
    draws a line on page one (a string, or a Run, `red=True` on the
    deletion highlight) with no marked content at all: real text a tagged
    PDF failed to tag.
    """
    detached, one_row, merged = set(detached), set(one_row), set(merged)
    untagged_rows = set(untagged_rows)
    filed_in = dict(filed_in or {})
    struct: dict[int, dict] = {}            # obj number -> S, P, Pg, K, extra
    next_obj = [10]

    def new_obj() -> int:
        n = next_obj[0]
        next_obj[0] += 1
        return n

    page_objs, content_objs = [3], [4]
    contents: list[list[str]] = [[]]
    mcid_owner: list[list[int]] = [[]]      # per page: mcid -> struct elem
    used = {"invisible": False}
    wrapped: set[int] = set()               # pages that draw a wrapped run
    at = {"y": 800.0}                       # the next line's baseline

    def page() -> int:
        return len(page_objs) - 1

    def new_page():
        page_objs.append(new_obj())
        content_objs.append(new_obj())
        contents.append([])
        mcid_owner.append([])
        at["y"] = 800.0

    def elem(n: int, tag: str, parent, kids, pg=None, extra: str = ""):
        struct[n] = {"S": tag, "P": parent, "K": kids, "extra": extra,
                     "Pg": page_objs[page()] if pg is None else pg}

    def mcid_for(owner: int) -> int:
        mcid_owner[page()].append(owner)
        return len(mcid_owner[page()]) - 1

    def emit_run(run: Run, x: float, y: float, parent: int) -> int:
        span = new_obj()
        content = contents[page()]
        width = _width(run.text)
        if run.wrap_at is not None:
            wrapped.add(page())
        if run.red or run.green:
            colour = "1 0 0" if run.red else "0 1 0"
            if run.wrap_at is None:
                content.append(f"{colour} rg {x:.1f} {y - 2:.1f} {width:.1f} 10 re f")
            else:                   # a highlight under each line
                for k, (_, line) in enumerate(lines_of(run)):
                    content.append(f"{colour} rg {x:.1f} {y - 2 - LINE * k:.1f} {_width(line):.1f} 10 re f")
        if run.invisible:
            used["invisible"] = True
            art = new_obj()
            image_mcid = mcid_for(art)
            content.append(f"/Span <</MCID {image_mcid}>> BDC")
            content.extend(images(run, x, y))
            content.append("EMC")
            elem(art, "Artifact", span, image_mcid)
        mcid = mcid_for(span)
        content.append(f"/Span <</MCID {mcid}>> BDC")
        if run.drawn:
            content.append(f"0 0 0 rg {x:.1f} {y:.1f} {width:.1f} 6 re f")
        else:
            content.append(show(run, x, y))
        content.append("EMC")
        actual = f" /ActualText ({_esc(run.text)})" if run.drawn else ""
        elem(span, "Span", parent, mcid, extra=actual)
        return span

    def emit_blank(x: float, y: float, parent: int) -> int:
        """A Span holding one invisible space, drawn at (x, y)."""
        used["invisible"] = True
        span = new_obj()
        mcid = mcid_for(span)
        contents[page()].append(f"/Span <</MCID {mcid}>> BDC q /GSi gs BT /F1 {SIZE:g} Tf {SQUEEZE} Tz "
                                f"{x:.1f} {y:.1f} Td ( ) Tj ET Q EMC")
        elem(span, "Span", parent, mcid)
        return span

    def border(x0: float, y0: float, x1: float, y1: float):
        contents[page()].append(f"/Artifact BMC 0 0 0 rg {x0:.2f} {y0:.2f} {x1 - x0:.2f} "
                                f"{y1 - y0:.2f} re f EMC")

    doc_obj = new_obj()
    doc_kids: list[int] = []
    tables: dict[int, tuple[int, list[int], int]] = {}      # block -> (obj, TRs, Pg)
    filed: list[tuple[int, int]] = []                       # (TR, table block)

    def draw_table(block_index: int, block: list, table: int):
        rows = [r for r in block if not isinstance(r, PageBreak)]
        before: dict[int, PageBreak] = {}
        k = 0
        for item in block:
            if isinstance(item, PageBreak):
                before[k] = item
            else:
                k += 1
        override = (tagging or {}).get(block_index)
        if override is not None and repeat_header:
            raise ValueError("repeat_header needs one TR per row")

        def span_of(cell) -> int:
            return cell.get("cols", 1) if isinstance(cell, dict) else 1

        ncols = max((sum(span_of(c) for c in row) + ((block_index, r) in merged)
                     for r, row in enumerate(rows)), default=1)
        given = widths.get(block_index) if isinstance(widths, dict) else widths
        edges = [LEFT]
        for w in (given or [COL] * ncols):
            edges.append(edges[-1] + w)

        td_of: dict[tuple, int] = {}
        order: list[tuple[int, list[int], object]] = []     # (TR, TDs, row) in tag order
        if override is not None:
            for tr_cells in override:
                tds = []
                for refs in tr_cells:
                    td = new_obj()
                    tds.append(td)
                    td_of.update((tuple(ref), td) for ref in refs)
                order.append((new_obj(), tds, None))
        spans: dict[int, list[int]] = collections.defaultdict(list)
        td_pg: dict[int, int] = {}
        td_extra: dict[int, str] = {}

        def opened(cell) -> tuple:
            return tuple(cell.get("open", ())) if isinstance(cell, dict) else ()

        def draw_row(r: int, row: list, *, copy: bool = False, open_top=False, open_bottom=False,
                     after=None):
            shifted = (block_index, r) in merged and not copy
            bare = (block_index, r) in untagged_rows and not copy
            lines = max((cell_lines(_runs(cell)) for cell in row if cell is not None), default=1)
            base = at["y"]
            top = base + 13
            bottom = top - (ROW + LINE * (lines - 1))
            col = 1 if shifted else 0
            x = LEFT + COL if shifted else LEFT
            tds, drawn = [], []
            if shifted:
                drawn.append((0, 1, True, ()))
            for c, cell in enumerate(row):
                cols = span_of(cell)
                if cell is not None and bare:
                    for run, cx, cy in layout(_runs(cell), edges[col] + PAD if ruled else x, base):
                        contents[page()].append(show(run, cx, cy))
                elif cell is not None:
                    td = new_obj() if override is None or copy else td_of.get((r, c))
                    if td is not None:
                        if override is None or copy:
                            tds.append(td)
                        if isinstance(cell, dict) and cols > 1 and cell.get("colspan", True):
                            td_extra[td] = f" /A << /O /Table /ColSpan {cols} >>"
                        runs = [run for run in _runs(cell)
                                if override is None or copy or run.text]
                        placed = None
                        for run, cx, cy in layout(runs, edges[col] + PAD if ruled else x, base):
                            if run.blank_before and run.new_line and placed is not None:
                                # At the line's end before: a space
                                # Word keeps at a line's end.
                                p_run, p_x, p_y = placed
                                last = len(lines_of(p_run)) - 1
                                spans[td].append(emit_blank(p_x + advance(p_run), p_y - LINE * last, td))
                            elif run.blank_before:
                                spans[td].append(emit_blank(cx - _width(" "), cy, td))
                            spans[td].append(emit_run(run, cx, cy, td))
                            placed = (run, cx, cy)
                            td_pg.setdefault(td, page_objs[page()])
                drawn.append((col, col + cols, False, opened(cell)))
                col += cols
                x += COL * cols
            if ruled:
                drawn.extend((g, g + 1, False, ()) for g in range(col, len(edges) - 1))
                below_merged = not copy and ((block_index, r + 1) in merged or (
                    bool(after) and "top" in opened(after[0])))
                for g0, g1, continued, open_sides in drawn:
                    x0, x1 = edges[g0], edges[g1]
                    if not open_top and not continued and "top" not in open_sides:
                        border(x0, top - THIN / 2, x1, top + THIN / 2)
                    if (not open_bottom and not (g0 == 0 and below_merged)
                            and "bottom" not in open_sides):
                        border(x0, bottom - THIN / 2, x1, bottom + THIN / 2)
                    border(x0 - THIN / 2, bottom, x0 + THIN / 2, top)
                    border(x1 - THIN / 2, bottom, x1 + THIN / 2, top)
                at["y"] = bottom - 13
            else:
                at["y"] -= 16
            if (override is None or copy) and not bare:
                order.append((new_obj(), tds, None if copy else r))

        for r, row in enumerate(rows):
            brk = before.get(r)
            if brk is not None:
                new_page()
                for h in range(min(repeat_header, r)):
                    draw_row(h, rows[h], copy=True)
            after = before.get(r + 1)
            draw_row(r, row, open_top=brk is not None and brk.split and r > 0,
                     open_bottom=after is not None and after.split and r + 1 < len(rows),
                     after=rows[r + 1] if r + 1 < len(rows) else None)
        if before.get(len(rows)) is not None:
            new_page()

        trs = tables[block_index][1]
        first_tr = None
        for tr, tds, r in order:
            for td in tds:
                elem(td, "TD", tr, spans.get(td, []), pg=td_pg.get(td), extra=td_extra.get(td, ""))
            if block_index in one_row and first_tr is not None:
                for td in tds:          # re-parented to the table's first TR
                    struct[td]["P"] = first_tr
                struct[first_tr]["K"].extend(tds)
                continue
            pg = td_pg.get(tds[0]) if tds else None
            if (block_index, r) in detached:
                elem(tr, "TR", None, list(tds), pg=pg)
            elif (block_index, r) in filed_in:
                elem(tr, "TR", None, list(tds), pg=pg)
                filed.append((tr, filed_in[(block_index, r)]))
            else:
                elem(tr, "TR", table, list(tds), pg=pg)
                trs.append(tr)
            if first_tr is None:
                first_tr = tr

    for block_index, block in enumerate(blocks):
        if isinstance(block, PageBreak):
            new_page()
            continue
        if isinstance(block, str):
            p = new_obj()
            span = emit_run(Run(block), 50, at["y"], p)
            if block_index in detached:
                elem(p, "P", None, [span])
            else:
                elem(p, "P", doc_obj, [span])
                doc_kids.append(p)
            at["y"] -= 16
            continue
        table = new_obj()
        tables[block_index] = (table, [], page_objs[page()])
        doc_kids.append(table)
        draw_table(block_index, block, table)
        at["y"] -= 10
    for tr, block_index in filed:
        table, trs, _ = tables[block_index]
        struct[tr]["P"] = table
        trs.append(tr)
    for table, trs, pg in tables.values():
        elem(table, "Table", doc_obj, trs, pg=struct[trs[0]]["Pg"] if trs else pg)
    elem(doc_obj, "Document", 5, doc_kids, pg=False)       # no /Pg, as before

    for number in sorted(wrapped) if wrap_header else ():
        contents[number].append(f"/Artifact BMC {running_header()} EMC")
    for number in range(len(page_objs)):
        text = artifact if artifact is None or isinstance(artifact, str) else (
            artifact[number] if number < len(artifact) else None)
        if text is not None:
            text = text.replace("{page}", str(number + 1))
            contents[number].append(f"/Artifact BMC 0 0 0 rg BT /F1 10 Tf 50 30 Td ({_esc(text)}) Tj ET EMC")
    if untagged is not None:
        loose = untagged if isinstance(untagged, Run) else Run(untagged)
        if loose.red:
            contents[0].append(f"1 0 0 rg 50 48 {_width(loose.text):.1f} 10 re f")
        contents[0].append(f"0 0 0 rg BT /F1 10 Tf 50 50 Td ({_esc(loose.text)}) Tj ET")

    objs: dict[int, bytes] = {}
    catalog = "/Type /Catalog /Pages 2 0 R"
    if tagged:
        catalog += " /StructTreeRoot 5 0 R /MarkInfo << /Marked true >>"
    objs[1] = f"<< {catalog} >>".encode()
    objs[2] = (f"<< /Type /Pages /Kids [{' '.join(f'{p} 0 R' for p in page_objs)}] "
               f"/Count {len(page_objs)} >>").encode()
    resources = b"/Font << /F1 6 0 R >>"
    if used["invisible"]:
        resources += b" /ExtGState 8 0 R /XObject << /Im0 9 0 R >>"
        objs[8] = EXT_GSTATE
        objs[9] = IMAGE
    for number, (p, c) in enumerate(zip(page_objs, content_objs)):
        stream = "\n".join(contents[number]).encode("latin-1")
        objs[p] = (b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] "
                   b"/Resources << " + resources + b" >> /Contents %d 0 R" % c
                   + (b" /StructParents %d" % number if tagged else b"") + b" >>")
        objs[c] = b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream"
    objs[6] = b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"
    if tagged:
        objs[5] = (f"<< /Type /StructTreeRoot /K [{doc_obj} 0 R] /ParentTree 7 0 R "
                   f"/ParentTreeNextKey {len(page_objs)} >>").encode()
        nums = " ".join(f"{k} [{' '.join(f'{o} 0 R' for o in owners)}]"
                        for k, owners in enumerate(mcid_owner))
        objs[7] = f"<< /Nums [{nums}] >>".encode()
        for n, e in struct.items():
            objs[n] = _struct_body(e).encode()
    return write_pdf(objs)


def _struct_body(e: dict) -> str:
    parent = f"/P {e['P']} 0 R " if e["P"] is not None else ""
    pg = f"/Pg {e['Pg']} 0 R " if e["Pg"] else ""
    kids = e["K"]
    k = str(kids) if isinstance(kids, int) else f"[{' '.join(f'{n} 0 R' for n in kids)}]"
    return f"<< /Type /StructElem /S /{e['S']} {parent}{pg}/K {k}{e['extra']} >>"


def write_pdf(objs: dict[int, bytes], header: bytes = b"%PDF-1.7\n%\xe2\xe3\xcf\xd3\n") -> bytes:
    """The file of `objs` (number -> body), with its cross-reference table."""
    out = bytearray(header)
    offsets: dict[int, int] = {}
    for n in sorted(objs):
        offsets[n] = len(out)
        out += b"%d 0 obj\n" % n + objs[n] + b"\nendobj\n"
    size = max(objs) + 1
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % size
    for n in range(1, size):
        out += (b"%010d 00000 n \n" % offsets[n]) if n in offsets else b"0000000000 65535 f \n"
    out += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (size, xref)
    return bytes(out)
