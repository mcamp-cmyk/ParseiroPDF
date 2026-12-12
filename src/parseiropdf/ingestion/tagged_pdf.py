"""Tagged PDFs read from their tag tree instead of their page layout.

A tagged Word export puts every table in the document's structure tree:
a `Table` > `TR` > `TD` element, so a row's cells are known without guessing columns from glyph positions, and a table
that runs across a page boundary is still one table. The text of each cell is the
text of its marked-content ids, taken from PDFium's character stream (PDFium
decides where the spaces go, so letter-spaced words such as `R e s ultTy p e`
come out whole).

Revised documents may mark deleted text with a pure-red highlight (fill RGB
255,0,0). A character whose centre lies on one is dropped. Some documents
draw their words as outlines and carry the text only in `/ActualText`; there
an element's ActualText is dropped when most of its drawing lies on red.

The Markdown is one `|cell|cell|` line per table row, a `|---|` line after a table's first row,
short rows padded to the table's width.

pdfminer walks the tree (pdfplumber's tree object drops the page of a
marked-content reference and the sequence of mixed kids, which this needs);
pypdfium2 supplies the text. Both come with pdfplumber.
"""
from __future__ import annotations

import bisect
import collections
import ctypes
import statistics
from pathlib import Path

from ..docmodel.model import (ARTEFACT, DELETED, INSERTED, KEPT, Cell, Document, Heading,
                              Paragraph, Run, Table)
from ..docmodel.drawn_cells import regroup_by_drawn_cells
from ..docmodel.page_breaks import join_page_split_rows, return_runs_to_their_pages
from ..docmodel.hyphens import LINE_HYPHEN, resolve_line_hyphens
from ..pdf.pdfium import holding_pdfium_lock
from ..pdf.separators import Separators
from ..pdf.symbols import pdfium_font, symbol_char, utf16_chars
from ..docmodel.render import render_markdown
from .convert import ConversionError

DELETED_FILL = (255, 0, 0)
INSERTED_FILL = (0, 255, 0)

_HEADINGS = {f"H{n}": n for n in range(1, 7)}
# Elements whose text is one paragraph of output (unless they hold a table).
_LEAVES = {"P", "LI", "LBody", "Lbl", "Span", "Caption", "TOCI", "Reference", "Link"}
_ROW_GROUPS = {"THead", "TBody", "TFoot"}
_CELLS = {"TD", "TH"}

# Marks a piece of text that carries its own spacing, so it is not joined to
# its neighbours with a space: the text of a marked-content sequence (PDFium
# puts a space wherever the page leaves a gap), of an inline element, or of
# /ActualText. Word cuts a word into runs where its formatting changes
# (`KT@` `STOCK_UNI` `T`); joined with spaces, `KT@STOCK_UNIT` was lost.
_ACTUAL = "\x00"
# Elements inside a line of text; anything else is a block and is separated
# from its neighbours by a space.
_INLINE = {"Span", "Link", "Quote", "Code", "Reference", "Em", "Strong", "Sub", "Sup"}


def has_table_tags(path: Path) -> bool:
    """True when `path` is a PDF whose structure tree holds a `Table`.

    False for anything else (not a PDF, untagged, a tagged letter with no
    tables), so the caller falls back to reading the page layout.
    """
    try:
        tree = _Tree(Path(path))
    except Exception:
        return False
    if tree.root is None:
        return False
    try:
        return tree.has_type("Table")
    except Exception:
        return False


def tagged_pdf_to_markdown(path: Path) -> str:
    """The Markdown of a tagged PDF (deleted text left out).

    Raises ConversionError when the PDF has no structure tree or its tree
    yields no table rows: the caller then reads the page layout instead.
    """
    return render_markdown(read_tagged_pdf(path))


@holding_pdfium_lock
def read_tagged_pdf(path: Path, *, source: str | None = None, join_split_rows: bool = True,
                    shading: bool = False) -> Document:
    """The page model of a tagged PDF, read from its structure tree.

    Raises ConversionError when the PDF has no structure tree, its tree
    yields no table rows, or its tables hold no text (a scan with a tag tree).
    """
    from .convert import content_hash

    path = Path(path)
    try:
        tree = _Tree(path)
    except Exception as exc:
        raise ConversionError(f"{path.name}: not a readable PDF ({exc})") from exc
    if tree.root is None:
        tree.close()
        raise ConversionError(f"{path.name}: no structure tree (untagged PDF)")
    pages = _PageText(path)
    try:
        writer = _Writer(tree, pages)
        blocks = writer.run()
        artefacts = [run for index in range(pages.page_count()) for run in pages.artefacts(index)]
    finally:
        tree.close()
        pages.close()
    tables = [b for b in blocks if isinstance(b, Table)]
    if not tables:
        raise ConversionError(f"{path.name}: the structure tree holds no table rows")
    if not any(cell.text() for t in tables for row in t.rows for cell in row):
        raise ConversionError(f"{path.name}: the tagged tables hold no text")
    doc = Document(source=source or path.name, sha256=content_hash(path),
                   reader="tag-tree", blocks=blocks, artefacts=artefacts, regions=writer.regions)
    resolve_line_hyphens(doc)
    # Text of another page the tag tree filed in a cell goes back to its page.
    return_runs_to_their_pages(doc.blocks)
    # Where the page draws its borders, put back the text the tag tree
    # files in the wrong cell.
    from . import ruled_pdf

    if ruled_pdf.has_ruled_tables(path):
        try:
            drawn = ruled_pdf.read_ruled_pdf(path, source=doc.source, join_split_rows=join_split_rows,
                                             shading=shading)
        except Exception as e:      # noqa: BLE001 -- the tagged reading stands, unchecked
            doc.regions.append({"kind": "misfiled", "page": None, "text": "",
                                "reason": f"the drawn cells could not be read to check the "
                                          f"tagged cells against ({e})"})
        else:
            doc.regions.extend(regroup_by_drawn_cells(doc, drawn))
    if join_split_rows:
        join_page_split_rows(doc.blocks)
    return doc


class _Tree:
    """The structure tree of a PDF, read with pdfminer."""

    def __init__(self, path: Path):
        from pdfminer.pdfdocument import PDFDocument
        from pdfminer.pdfpage import PDFPage
        from pdfminer.pdfparser import PDFParser

        self._file = open(path, "rb")
        try:
            doc = PDFDocument(PDFParser(self._file))
            root = _resolve(doc.catalog.get("StructTreeRoot"))
            self.root = root if isinstance(root, dict) else None
            self.page_index = {}
            if self.root is not None:
                self.page_index = {p.pageid: i for i, p in enumerate(PDFPage.create_pages(doc))}
            role_map = _resolve(self.root.get("RoleMap")) if self.root is not None else None
            self._role_map = {}
            if isinstance(role_map, dict):
                for k, v in role_map.items():
                    v = _resolve(v)
                    self._role_map[k] = _name(v)
        except Exception:
            self._file.close()
            raise

    def close(self):
        self._file.close()

    def type_of(self, el) -> str:
        if not isinstance(el, dict) or "S" not in el:
            return ""
        tag = _name(_resolve(el["S"]))
        seen = set()
        while tag in self._role_map and tag not in seen:
            seen.add(tag)
            tag = self._role_map[tag]
        return tag

    def kids(self, el) -> list:
        k = el.get("K") if isinstance(el, dict) else None
        if k is None:
            return []
        resolved = _resolve(k)
        return list(resolved) if isinstance(resolved, list) else [k]

    def page_of(self, el, inherited):
        pg = el.get("Pg") if isinstance(el, dict) else None
        if pg is None:
            return inherited
        objid = getattr(pg, "objid", None)
        return self.page_index.get(objid, inherited)

    def parent_tree_elements(self):
        """Every structure element the ParentTree names as owning content."""
        stack, seen = [self.root.get("ParentTree")], set()
        while stack:
            node = _resolve(stack.pop())
            if not isinstance(node, dict) or id(node) in seen:
                continue      # a malformed tree can name a node twice, or itself
            seen.add(id(node))
            stack.extend(reversed(_resolve(node.get("Kids")) or []))
            nums = _resolve(node.get("Nums")) or []
            for value in nums[1::2]:
                value = _resolve(value)
                for owner in value if isinstance(value, list) else [value]:
                    owner = _resolve(owner)
                    if isinstance(owner, dict) and "S" in owner:
                        yield owner

    def has_type(self, wanted: str) -> bool:
        stack, seen = [self.root], set()
        while stack:
            node = stack.pop()
            if id(node) in seen:
                continue
            seen.add(id(node))
            for kid in self.kids(node):
                kid = _resolve(kid)
                if isinstance(kid, dict) and "S" in kid:
                    if self.type_of(kid) == wanted:
                        return True
                    stack.append(kid)
        return False


def actual_texts(path: Path) -> list[tuple[int | None, str]]:
    """(page, text) of every outermost ActualText span of the structure
    tree, the root's and the ParentTree's alike: the text a drawn word
    carries, for character accounting to count (the page has none)."""
    try:
        tree = _Tree(Path(path))
    except Exception:
        return []
    try:
        if tree.root is None:
            return []
        elements, seen = [], set()
        stack = [(tree.root, None)] + [(el, None) for el in tree.parent_tree_elements()]
        while stack:
            node, page = stack.pop()
            node = _resolve(node)
            if not isinstance(node, dict) or "S" not in node or id(node) in seen:
                continue
            seen.add(id(node))
            page = tree.page_of(node, page)
            elements.append((node, page))
            stack.extend((kid, page) for kid in tree.kids(node))

        def nested(node) -> bool:
            parent, hops = _resolve(node.get("P")), 0
            while isinstance(parent, dict) and hops < 64:
                if "ActualText" in parent:
                    return True
                parent, hops = _resolve(parent.get("P")), hops + 1
            return False

        return [(page, _string(_resolve(node["ActualText"]))) for node, page in elements
                if "ActualText" in node and not nested(node)]
    finally:
        tree.close()


class _PageText:
    """The content of each marked-content id on each page, read with PDFium."""

    def __init__(self, path: Path):
        self._path = path
        self._pdf = None
        self._pages: dict[int, _PageContent] = {}

    def page_count(self) -> int:
        self._open()
        return len(self._pdf)

    def _open(self):
        if self._pdf is None:
            import pypdfium2 as pdfium

            self._pdf = pdfium.PdfDocument(str(self._path))

    def close(self):
        if self._pdf is not None:
            self._pdf.close()
            self._pdf = None

    def _page(self, index: int) -> "_PageContent":
        if index not in self._pages:
            self._open()
            self._pages[index] = _page_content(self._pdf, index)
        return self._pages[index]

    def runs(self, page, mcid: int) -> list[Run]:
        """The runs of `mcid`: its characters by status, with page and box."""
        if page is None:
            return []
        content = self._page(page)
        box = content.bboxes.get(mcid)
        return [Run(text, status, page, box) for text, status in content.segments.get(mcid, [])]

    def status(self, page, mcid: int) -> str:
        """For drawn (not typed) content: deleted or inserted when most of
        its drawing lies on a red or a green highlight."""
        if page is None:
            return KEPT
        content = self._page(page)
        return (DELETED if mcid in content.deleted_ids
                else INSERTED if mcid in content.inserted_ids else KEPT)

    def bbox(self, page, mcid: int):
        return self._page(page).bboxes.get(mcid) if page is not None else None

    def artefacts(self, page: int) -> list[Run]:
        return [Run(text, ARTEFACT, page) for text in self._page(page).artefacts]

    def untagged(self, page: int) -> list[tuple[str, tuple, str]]:
        return [(text, tuple(box), status) for text, box, status in self._page(page).untagged
                if text.strip()]

    def position(self, page, mcid: int):
        """Where the content of `mcid` starts on the page, in reading order:
        (page, distance from the top, distance from the left); None when it
        draws nothing."""
        if page is None:
            return None
        at = self._page(page).starts.get(mcid)
        return (page, at[0], at[1]) if at is not None else None

    def extent(self, page, mcid: int):
        """(page, -top, left, -bottom) of what `mcid` draws: distances in
        reading order; None when it draws nothing."""
        if page is None:
            return None
        at = self._page(page).starts.get(mcid)
        return (page, *at) if at is not None else None


def _inside(x: float, y: float, rects) -> bool:
    """Whether the point lies inside any of the (left, bottom, right, top) rects."""
    return any(l - 0.5 <= x <= r + 0.5 and b - 0.5 <= y <= t + 0.5 for l, b, r, t in rects)


def _fill_rects(page, colour: tuple[int, int, int]) -> list:
    """The bounds of every filled path in exactly `colour`."""
    import pypdfium2.raw as raw

    out = []
    for obj in page.get_objects(max_depth=8):
        if obj.type != raw.FPDF_PAGEOBJ_PATH:
            continue
        mode, stroke = ctypes.c_int(), ctypes.c_int()
        raw.FPDFPath_GetDrawMode(obj.raw, mode, stroke)
        if not mode.value:
            continue
        r, g, b, a = (ctypes.c_uint() for _ in range(4))
        raw.FPDFPageObj_GetFillColor(obj.raw, r, g, b, a)
        if (r.value, g.value, b.value) == colour:
            out.append(obj.get_bounds())
    return out


def _is_artifact(obj, cache: dict) -> bool:
    """Whether a text object is marked `/Artifact` (page furniture)."""
    import pypdfium2.raw as raw

    key = ctypes.cast(obj, ctypes.c_void_p).value
    if key in cache:
        return cache[key]
    found = False
    for j in range(raw.FPDFPageObj_CountMarks(obj)):
        mark = raw.FPDFPageObj_GetMark(obj, j)
        needed = ctypes.c_ulong()
        raw.FPDFPageObjMark_GetName(mark, None, 0, ctypes.byref(needed))
        if needed.value <= 2:
            continue
        buf = (ctypes.c_ushort * (needed.value // 2))()
        raw.FPDFPageObjMark_GetName(mark, buf, needed.value, ctypes.byref(needed))
        name = bytes(buf)[:needed.value - 2].decode("utf-16-le", errors="replace")
        if name == "Artifact":
            found = True
            break
    cache[key] = found
    return found


class _PageContent:
    def __init__(self):
        # mcid -> [(text, status)], consecutive characters of one status
        self.segments: dict[int, list[list]] = collections.defaultdict(list)
        self.deleted_ids: set[int] = set()
        self.inserted_ids: set[int] = set()
        # mcid -> (-top, left, -bottom): reading-order extent
        self.starts: dict[int, tuple] = {}
        # mcid -> (left, bottom, right, top) in PDF coordinates
        self.bboxes: dict[int, tuple] = {}
        self.artefacts: list[str] = []
        # Text in no marked content at all: [text, [left, bottom, right, top], status]
        self.untagged: list[list] = []


_SPACES = (0x20, 0x0D, 0x0A)


def _drawn_cells(page):
    """The drawn cell (left, bottom, right, top) a point of `page` lies in,
    from the borders the page draws (read when first asked), or None."""
    cell_at = None

    def at(x: float, y: float):
        nonlocal cell_at
        if cell_at is None:
            from . import ruled_pdf

            cell_at = ruled_pdf._cell_at(ruled_pdf._grids(ruled_pdf._segments(page)[0]))
        return cell_at(x, y)
    return at


def _page_content(pdf, index: int) -> _PageContent:
    """Every character of a page by marked-content id and status.

    Each character goes to the marked-content id of its text object, with the
    status of the highlight its centre lies on: red is deleted text, green
    inserted. Characters in `/Artifact` content are page furniture. Characters
    in no marked content at all are left out: character accounting reports
    them. For drawn content (ActualText), an id most of whose drawn objects
    lie on red (green) is deleted (inserted).

    A space or line break PDFium generated where the page draws none (text
    drawn as images under invisible characters, a word broken at its cell's
    edge: pdf/separators.py) is left out.
    """
    import pypdfium2.raw as raw

    page = pdf[index]
    red = _fill_rects(page, DELETED_FILL)
    green = _fill_rects(page, INSERTED_FILL)
    textpage = page.get_textpage()
    content = _PageContent()
    marks: dict = {}
    last = None
    art: list[str] | None = None
    loose: list | None = None       # the untagged line being read
    l, r, b, t = (ctypes.c_double() for _ in range(4))

    def add(mcid, ch, status):
        segs = content.segments[mcid]
        if segs and segs[-1][1] == status:
            segs[-1][0] += ch
        else:
            segs.append([ch, status])

    try:
        count = raw.FPDFText_CountChars(textpage.raw)
        codes = [raw.FPDFText_GetUnicode(textpage.raw, i) for i in range(count)]
        text = utf16_chars(codes)
        generated = [raw.FPDFText_IsGenerated(textpage.raw, i) == 1 for i in range(count)]
        silent = Separators(page, textpage, codes, generated, red=red, green=green,
                            cell_at=_drawn_cells(page)).silent
        for i, cp in enumerate(codes):
            if i in silent or not text[i]:        # not text[i]: a character's second half (utf16_chars)
                continue
            obj = raw.FPDFText_GetTextObject(textpage.raw, i)
            mcid = raw.FPDFPageObj_GetMarkedContentID(obj) if obj else -1
            ch = " " if cp in (0x0D, 0x0A, 0xFFFE) else LINE_HYPHEN if cp == 0x02 else text[i]
            if 0xF000 <= cp <= 0xF0FF:              # an icon in a symbol font
                ch = symbol_char(cp, pdfium_font(textpage, i))
            if mcid < 0:
                if obj and _is_artifact(obj, marks):
                    loose = None
                    if art is None:
                        art = []
                        content.artefacts.append("")
                    content.artefacts[-1] += ch
                    continue
                art = None
                if obj:
                    # Real text the PDF did not tag: read, with the status of
                    # its highlight like tagged text, and reported.
                    if generated[i] and ch != " ":
                        continue
                    raw.FPDFText_GetCharBox(textpage.raw, i, l, r, b, t)
                    box = (l.value, b.value, r.value, t.value)
                    status = loose[2] if loose is not None else KEPT
                    if ch.strip():
                        x, y = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
                        status = DELETED if _inside(x, y, red) else INSERTED if _inside(x, y, green) else KEPT
                    if loose is None or loose[2] != status:
                        loose = [ch, list(box), status]
                        content.untagged.append(loose)
                    else:
                        loose[0] += ch
                        if ch.strip():
                            loose[1] = [min(loose[1][0], box[0]), min(loose[1][1], box[1]),
                                        max(loose[1][2], box[2]), max(loose[1][3], box[3])]
                    continue
                # A space or line break PDFium generated between two text
                # objects belongs to the run before it.
                if loose is not None and cp in _SPACES:
                    loose[0] += " "
                elif last is not None and cp in _SPACES:
                    add(last, " ", content.segments[last][-1][1] if content.segments[last] else KEPT)
                continue
            art = None
            loose = None
            if generated[i] and ch != " ":
                continue
            status = KEPT
            if (red or green) and ch.strip():
                raw.FPDFText_GetCharBox(textpage.raw, i, l, r, b, t)
                x, y = (l.value + r.value) / 2, (b.value + t.value) / 2
                status = DELETED if _inside(x, y, red) else INSERTED if _inside(x, y, green) else KEPT
            add(mcid, ch, status)
            last = mcid
        boxes = collections.defaultdict(list)
        kinds = (raw.FPDF_PAGEOBJ_IMAGE, raw.FPDF_PAGEOBJ_PATH, raw.FPDF_PAGEOBJ_TEXT)
        for obj in page.get_objects(max_depth=8):
            if obj.type in kinds:
                m = raw.FPDFPageObj_GetMarkedContentID(obj.raw)
                if m >= 0:
                    boxes[m].append(obj.get_bounds())
        # Reading order is top to bottom, then left to right: the content
        # stream's order is not (Word draws a page's table cells before the
        # paragraphs around them).
        for m, bounds in boxes.items():
            left = min(x for x, _, _, _ in bounds)
            bottom = min(y for _, y, _, _ in bounds)
            right = max(x for _, _, x, _ in bounds)
            top = max(y for _, _, _, y in bounds)
            content.starts[m] = (-round(top, 1), round(left, 1), -round(bottom, 1))
            content.bboxes[m] = (left, bottom, right, top)
            centres = [((bl + br) / 2, (bb + bt) / 2) for bl, bb, br, bt in bounds]
            if red and sum(_inside(x, y, red) for x, y in centres) * 2 > len(centres):
                content.deleted_ids.add(m)
            elif green and sum(_inside(x, y, green) for x, y in centres) * 2 > len(centres):
                content.inserted_ids.add(m)
    finally:
        textpage.close()
        page.close()
    return content


class _Block:
    """A heading, paragraph or table of output, and where its content starts
    on the page: (page, -top, left), None for no content."""

    def __init__(self, kind, runs=None, level=0, rows=None, start=None, page=None):
        self.kind = kind            # "heading", "paragraph", "table"
        self.runs = runs or []
        self.level = level
        # table: [(cells, start, span), ...]; span is from where the row's
        # cells start drawing to where they end, on whatever pages,
        # ((page, -top), (page, -bottom)), None when they draw nothing.
        self.rows = rows
        self.start = start
        self.page = page

    def model(self):
        if self.kind == "table":
            return Table(_restore_merged(_split_overfull([row[0] for row in self.rows])),
                         self.page)
        if self.kind == "heading":
            return Heading(self.level, self.runs)
        return Paragraph(self.runs)


# Text starting this close to a cell's of the row above is in its column.
_SAME_COLUMN = 2.0


def _restore_merged(rows: list[list[Cell]]) -> list[list[Cell]]:
    """Put back the cells Word does not tag: a cell merged down the rows is
    tagged once, in its first row, and the rows under it have no cell there
    (no tagged document carries a RowSpan). Such a row's text starts where
    a later cell of the row above starts, past cells of that row that have
    no characters at all (struck text is still drawn): the row continues
    those, as a Word grid's vMerge reads. And a row whose text starts in a
    later column of the table's first row than the cells before it reach has
    the cells of the columns between (_in_header_column)."""
    out: list[list[Cell]] = []
    for row in rows:
        if out:
            row = _in_header_column(_realign(row, out[-1]), out[0])
        out.append(row)
    return out


# A run whose top is this close above a row's first run is on that row's line.
_SAME_LINE = 2.0


def _split_overfull(rows: list[list[Cell]]) -> list[list[Cell]]:
    """Rows Word tagged inside the row above, read where the page draws them.

    Some documents tag a row whose Description runs over a page break, the
    rest of that Description, and the whole next row in one TR, with the
    next row's Description in the uppermost row's Description TD: a TD holds
    text of two rows. A row with more cells than its table's usual width,
    one of whose later cells starts in column one, is rebuilt run by
    run: each run goes to the row of the last first-column run at or above
    it (page, then height) and to the column whose start it lies at.
    """
    widths = collections.Counter(len(row) for row in rows)
    if not widths:
        return rows
    width = widths.most_common(1)[0][0]
    starts = []
    for i in range(width):
        lefts = sorted(x for row in rows if len(row) == width and (x := _left(row[i])) is not None)
        starts.append(lefts[len(lefts) // 2] if lefts else None)
    if width < 2 or None in starts:
        return rows
    out: list[list[Cell]] = []
    for row in rows:
        out.extend(_rebuild(row, starts) if len(row) > width else [row])
    return out


def _first_box(cell: Cell):
    return next((r for r in cell.runs if r.bbox is not None and r.text.strip()), None)


def _rebuild(row: list[Cell], starts: list[float]) -> list[list[Cell]]:
    def column(x: float) -> int:
        return max(i for i, s in enumerate(starts) if s <= x + _SAME_COLUMN or i == 0)

    firsts = [_first_box(cell) for cell in row]
    anchors = [r for i, r in enumerate(firsts) if r is not None
               and abs(r.bbox[0] - starts[0]) <= _SAME_COLUMN]
    if len(anchors) < 2 or firsts[0] is not anchors[0]:
        return [row]
    anchors.sort(key=lambda r: (r.page, -r.bbox[3]))
    rebuilt = [[[] for _ in starts] for _ in anchors]

    def owner(run: Run) -> int:
        at = (run.page, -run.bbox[3] + _SAME_LINE)
        return max((k for k, a in enumerate(anchors) if (a.page, -a.bbox[3]) <= at), default=0)

    for cell in row:
        target = None
        for run in cell.runs:
            if run.bbox is not None and run.text.strip():
                place = (owner(run), column(run.bbox[0]))
                runs = rebuilt[place[0]][place[1]]
                if place != target and runs and not _text_of(runs).endswith(" "):
                    runs.append(Run(" "))
                target = place
            if target is not None:
                rebuilt[target[0]][target[1]].append(run)
    return [[Cell(_strip(runs)) for runs in cells] for cells in rebuilt]


def _left(cell: Cell) -> float | None:
    xs = [r.bbox[0] for r in cell.runs if r.bbox is not None and r.text.strip()]
    return min(xs) if xs else None


def _realign(row: list[Cell], above: list[Cell]) -> list[Cell]:
    """`row` with continuation cells in front when its first cell starts in
    a later column of `above`. Only the row's start: a cell inside a row is
    left where it is tagged, because a misplaced cell above (a producer tags a
    cell's wrapped word as a row of its own, in the wrong cell) would
    otherwise shift it."""
    x = _left(row[0]) if row else None
    if x is None:
        return row
    j = next((j for j, cell in enumerate(above)
              if (start := _left(cell)) is not None and abs(start - x) <= _SAME_COLUMN), None)
    if not j or any(r.text.strip() for cell in above[:j] for r in cell.runs):
        return row
    return [Cell(continued=True) for _ in range(j)] + list(row)


def _in_header_column(row: list[Cell], header: list[Cell]) -> list[Cell]:
    """`row` with continuation cells before its first text when that text
    starts at a later column of the table's first row (its header) than the
    cells before it reach. A tree's node is drawn in the column of its level,
    after an indent Word draws as one cell over several columns and tags as
    one cell (a tree of nodes: a level 3 node after one empty cell). Only
    where a header cell of text starts where the row's text does: a header
    that sets its labels elsewhere than the body's text (centred) says nothing
    of the columns, and the row stays as it is tagged."""
    first = next((i for i, cell in enumerate(row) if _left(cell) is not None), None)
    if not first:
        return row
    x = _left(row[first])
    column = next((j for j, cell in enumerate(header)
                   if (start := _left(cell)) is not None and abs(start - x) <= _SAME_COLUMN), None)
    if column is None or column <= first:
        return row
    return row[:first] + [Cell(continued=True) for _ in range(column - first)] + row[first:]


def _strip(runs: list[Run]) -> list[Run]:
    """Runs without the whitespace at either end."""
    runs = [Run(r.text, r.status, r.page, r.bbox, r.actual) for r in runs]
    while runs and not runs[0].text.strip():
        runs.pop(0)
    while runs and not runs[-1].text.strip():
        runs.pop()
    if runs:
        runs[0].text = runs[0].text.lstrip()
        runs[-1].text = runs[-1].text.rstrip()
    return runs


def _text_of(runs) -> str:
    return "".join(r.text for r in runs)


def _join_pieces(pieces) -> list[Run]:
    """Join kids' runs: blocks are separated by a space, verbatim pieces
    (marked content, inline elements, ActualText) keep their own spacing."""
    out: list[Run] = []
    after_block = False
    for runs, verbatim in pieces:
        if not _text_of(runs):
            continue
        if verbatim:
            text, first = _text_of(out), _text_of(runs)
            if after_block and text and not text.endswith(" ") and not first[0].isspace():
                out.append(Run(" "))
            out.extend(runs)
            after_block = False
            continue
        runs = _strip(runs)
        if runs:
            if out and not _text_of(out).endswith(" "):
                out.append(Run(" "))
            out.extend(runs)
            after_block = True
    return out


def _join(parts) -> str:
    """`_join_pieces` over plain text: an `_ACTUAL`-prefixed part is verbatim."""
    pieces = [([Run(p[1:])], True) if p.startswith(_ACTUAL) else ([Run(p)], False)
              for p in parts if p]
    return _text_of(_join_pieces(pieces))


# -- rows in the order the page draws them -------------------------------------
#
# Word's tag tree lists some rows out of the order the page draws them: a
# table's second page first, rows of a page's top after its bottom, a row
# tagged as the last row of the table before though drawn among the next
# table's rows. Each row's
# span says where its text is drawn, from the top down, left to
# right. A row moves only past rows drawn wholly below it, and only when they
# share some width with it:
# - rows on one line (a row Word split) keep their tag order;
# - so do a table's second column of rows beside its first, and a table
#   beside another;
# - so does the row under a cell merged down the rows, whatever height the
#   merged text is centred at: its text lies in other columns. A row
#   passing several rows at once leaves before it a merged cell's row at the
#   head of them, whose text lies beside the mover's (_insert).

# Rows whose text overlaps by less than this lie one under the other: cell
# padding and borders part a row's text from the next row's by more.
_STACKED = 1.0
# A row tagged in the table before is read as the next table's last row only
# when it is drawn this many of the tables' usual row gaps, or less, under
# that table's last row: rows of one table follow one another that closely.
_NEXT_ROW = 2.0


def _below(a, b) -> bool:
    """Whether span `a` is drawn wholly below span `b`: on a later page, or
    under it within that page. A span is ((page, -top), (page, -bottom),
    left, right): distances in reading order, and the leftmost and rightmost edges
    of what it draws."""
    page, top = a[0]
    b_page, b_bottom = b[1]
    return page > b_page or (page == b_page and top >= b_bottom - _STACKED)


def _union(a, b):
    """The span covering spans `a` and `b`."""
    return min(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), max(a[3], b[3])


def _units(rows: list) -> list[tuple]:
    """`rows` as (span, rows) units that move whole: a row the page draws and
    the rows after it that draw nothing (they keep their place beside it);
    rows drawing nothing before the first that draws go with that one."""
    groups: list[list] = []
    for row in rows:
        if row[2] is None and groups:
            groups[-1].append(row)
        else:
            groups.append([row])
    if len(groups) > 1 and groups[0][0][2] is None:
        first = groups.pop(0)
        groups[0][:0] = first
    return [(next((r[2] for r in group if r[2] is not None), None), group) for group in groups]


def _over(span, units: list) -> bool:
    """Whether `span` shares some width with what `units` draw: it lies over
    or under them, not beside them."""
    spans = [u[0] for u in units if u[0] is not None]
    return bool(spans) and min(span[3], max(s[3] for s in spans)) > max(span[2], min(s[2] for s in spans))


def _place(units: list, unit) -> int:
    """Where `unit` goes among `units` (in page order) by height alone: after
    the last of them not drawn wholly below it."""
    k = len(units)
    if unit[0] is not None:
        while k and units[k - 1][0] is not None and _below(units[k - 1][0], unit[0]):
            k -= 1
    return k


def _drawn_below(a, b) -> bool:
    """Whether unit `a` is drawn wholly below unit `b`: a row tagged before
    the row it is drawn under, as a merged cell's row is, text centred low."""
    return a[0] is not None and b[0] is not None and _below(a[0], b[0])


def _insert(units: list, unit) -> None:
    """Put `unit` at its place among `units`, or after them all when the
    units it would pass share no width with it: a table's second column of
    rows, or a row under a cell merged down and centred beside it, is not
    read into the rows beside it. The rows heading those it would
    pass that share no width with it, when the rest do, stay before it only
    where each is drawn below the next: a merged cell's row drawn lower than
    the row beside it that is tagged after both. A row drawn above the next
    is no merged cell's, and the mover goes before it."""
    k = _place(units, unit)
    if k < len(units) and not _over(unit[0], units[k:]):
        k = len(units)
    else:
        while (k < len(units) - 1 and not _over(unit[0], units[k:k + 1])
               and _over(unit[0], units[k + 1:]) and _drawn_below(units[k], units[k + 1])):
            k += 1
    units.insert(k, unit)


def _next_to(units: list, unit, near: float | None) -> bool:
    """Whether `unit` is drawn right under the last row `units` draw: on its
    page, no further below it than `near`."""
    last = next((u[0] for u in reversed(units) if u[0] is not None), None)
    return (near is not None and last is not None and unit[0][0][0] == last[1][0]
            and unit[0][0][1] - last[1][1] <= near)


def _gaps(units: list) -> list[float]:
    """The heights between rows `units` draw one under the next, on one page."""
    spans = [u[0] for u in units if u[0] is not None]
    return [b[0][1] - a[1][1] for a, b in zip(spans, spans[1:]) if a[1][0] == b[0][0]]


def _in_page_order(units: list) -> list:
    """`units` in the order the page draws them; units the page draws in tag
    order keep it."""
    out: list = []
    for unit in units:
        _insert(out, unit)
    return out


def _kept(order: list[int]) -> set[int]:
    """The tag positions of a longest increasing run of `order` (the units'
    tag positions in their new order): the units that kept their place, so
    the others are the ones that moved."""
    tails: list[int] = []
    at: list[int] = []
    back: list[int | None] = [None] * len(order)
    for i, value in enumerate(order):
        j = bisect.bisect_left(tails, value)
        if j == len(tails):
            tails.append(value)
            at.append(i)
        else:
            tails[j], at[j] = value, i
        back[i] = at[j - 1] if j else None
    kept, i = set(), (at[-1] if at else None)
    while i is not None:
        kept.add(order[i])
        i = back[i]
    return kept


def _with_text(cells: list[Cell], span):
    """A row's span, or None when its cells hold no text (struck text is
    text): what such a row draws, if anything, is no place to read it at."""
    return span if any(_text_of(cell.runs).strip() for cell in cells) else None


def _row_text(row) -> str:
    return " | ".join(cell.text(include_deleted=True) for cell in row[0])


def _rows_of(units: list) -> list:
    return [row for _, rows in units for row in rows]


class _Writer:
    def __init__(self, tree: _Tree, text: _PageText):
        self.tree = tree
        self.pages = text
        self.blocks: list[_Block] = []
        self.reached: set[int] = set()
        self.regions: list[dict] = []

    def run(self) -> list:
        for kid in self.tree.kids(self.tree.root):
            self._emit(kid, None, self.blocks)
        untagged = []
        for index in range(self.pages.page_count()):
            for text, box, status in self.pages.untagged(index):
                text = text.strip()
                untagged.append(_Block("paragraph", [Run(text, status, index, box)],
                                       start=(index, -round(box[3], 1), round(box[0], 1))))
                self.regions.append({"kind": "untagged", "page": index,
                                     "bbox": [round(v, 2) for v in box], "text": text})
        self._place_detached(untagged)
        self._order_rows()
        return [b.model() for b in self.blocks if b.kind != "table" or b.rows]

    # -- text of an element -------------------------------------------------

    def _mcids(self, node, page):
        node = _resolve(node)
        if isinstance(node, int):
            yield page, node
        elif isinstance(node, dict):
            if _is_mcr(node):
                yield self.tree.page_of(node, page), int(_resolve(node["MCID"]))
            elif "S" in node:
                page = self.tree.page_of(node, page)
                for kid in self.tree.kids(node):
                    yield from self._mcids(kid, page)

    def _start(self, node, page):
        at = _main_page([b for b in (self.pages.position(p, m) for p, m in self._mcids(node, page))
                         if b is not None])
        return min(at, default=None)

    def _runs(self, node, page) -> tuple[list[Run], bool]:
        """(runs, verbatim) of a node: verbatim runs keep their own spacing."""
        node = _resolve(node)
        if isinstance(node, int):
            return self.pages.runs(page, node), True
        if not isinstance(node, dict):
            return [], True
        if _is_mcr(node):
            return self.pages.runs(self.tree.page_of(node, page), int(_resolve(node["MCID"]))), True
        if "S" not in node:
            return [], True     # an object reference (link annotation, form field)
        page = self.tree.page_of(node, page)
        if "ActualText" in node:
            ids = list(self._mcids(node, page))
            statuses = {self.pages.status(p, m) for p, m in ids}
            status = (DELETED if ids and statuses == {DELETED}
                      else INSERTED if ids and statuses == {INSERTED} else KEPT)
            boxes = [b for b in (self.pages.bbox(p, m) for p, m in ids) if b is not None]
            pages = [p for p, _ in ids if p is not None]
            box = ((min(b[0] for b in boxes), min(b[1] for b in boxes),
                    max(b[2] for b in boxes), max(b[3] for b in boxes)) if boxes else None)
            return [Run(_string(_resolve(node["ActualText"])), status,
                        pages[0] if pages else page, box, actual=True)], True
        pieces, last_page = [], None
        for kid in self.tree.kids(node):
            runs, verbatim = self._runs(kid, page)
            pages = [p for p, _ in self._mcids(kid, page) if p is not None]
            if verbatim and runs and pages and last_page not in (None, pages[0]):
                # Text running onto the next page: PDFium spaces only within
                # a page.
                runs = [Run(" ")] + runs
            last_page = pages[-1] if pages else last_page
            pieces.append((runs, verbatim))
        return _join_pieces(pieces), self.tree.type_of(node) in _INLINE

    def _block_runs(self, node, page) -> list[Run]:
        return _strip(self._runs(node, page)[0])

    # -- output ---------------------------------------------------------------

    def _emit(self, node, page, out: list[_Block]):
        node = _resolve(node)
        if not isinstance(node, dict) or "S" not in node or id(node) in self.reached:
            return
        self.reached.add(id(node))
        page = self.tree.page_of(node, page)
        tag = self.tree.type_of(node)
        kids = [_resolve(k) for k in self.tree.kids(node)]
        if tag == "Table" or tag in ("TR", "TD", "TH") or tag in _HEADINGS or (
                tag in _LEAVES and not any(self.tree.type_of(k) == "Table" for k in kids)):
            self._reach(node)     # read whole: its text, rows and cells
        if tag == "Table":
            block = _Block("table", rows=[], page=page)
            for tr, tr_page in self._rows(node, page):
                self._add_row(block, tr, tr_page)
            block.start = block.rows[0][1] if block.rows else self._start(node, page)
            block.page = block.start[0] if block.start else page
            out.append(block)
        elif tag in ("TR", "TD", "TH"):
            # A row or cell outside any Table (reached only through the
            # ParentTree, see _place_detached): a table of its own.
            block = _Block("table", rows=[])
            self._add_row(block, node, page)
            block.start = block.rows[0][1] if block.rows else None
            block.page = block.start[0] if block.start else page
            out.append(block)
        elif tag in _HEADINGS or (tag in _LEAVES
                                  and not any(self.tree.type_of(k) == "Table" for k in kids)):
            runs = self._block_runs(node, page)
            if _text_of(runs).strip():
                out.append(_Block("heading" if tag in _HEADINGS else "paragraph", runs,
                                  _HEADINGS.get(tag, 0), start=self._start(node, page)))
        else:
            # A container. Marked content directly inside it (text a Word
            # export did not wrap in a paragraph) is a paragraph of its own.
            loose: list = []
            for kid in self.tree.kids(node):
                resolved = _resolve(kid)
                if isinstance(resolved, int) or (isinstance(resolved, dict) and _is_mcr(resolved)):
                    loose.append(kid)
                    continue
                self._flush_loose(loose, page, out)
                self._emit(resolved, page, out)
            self._flush_loose(loose, page, out)

    def _flush_loose(self, loose: list, page, out: list[_Block]):
        if not loose:
            return
        runs = _strip(_join_pieces([self._runs(k, page) for k in loose]))
        starts = [self._start(k, page) if not isinstance(_resolve(k), int)
                  else self.pages.position(page, _resolve(k)) for k in loose]
        starts = [s for s in starts if s is not None]
        if _text_of(runs).strip():
            out.append(_Block("paragraph", runs, start=min(starts) if starts else None))
        loose.clear()

    def _add_row(self, block: _Block, tr, page):
        if self.tree.type_of(tr) in _CELLS:
            cells_of = [tr]
        else:
            cells_of = [td for td in (_resolve(k) for k in self.tree.kids(tr))
                        if self.tree.type_of(td) in _CELLS]
        rows: list[tuple[list[Cell], object, object]] = []
        cells: list[Cell] = []
        start = None
        bottom = previous = span = None
        for td in cells_of:
            box, reach = self._extent(td, page)
            # Some tagging tools put a whole table's cells
            # in one TR. A cell below every cell so far that goes back to the
            # left starts the next row the page draws.
            if (box is not None and previous is not None and cells
                    and (box[0] > bottom[0] or box[1] >= bottom[1] - 1)
                    and box[3] <= previous[3] + 1):
                rows.append((cells, start, _with_text(cells, span)))
                cells, start, bottom, span = [], None, None, None
            if box is not None:
                start = start if start is not None else (box[0], box[1], box[3])
                bottom = (box[0], box[2]) if bottom is None else max(bottom, (box[0], box[2]))
                previous = box
                span = reach if span is None else _union(span, reach)
            cells.append(Cell(self._block_runs(td, page), col_span=_col_span(td)))
        rows.append((cells, start if start is not None else self._start(tr, page),
                     _with_text(cells, span)))
        block.rows.extend(rows)

    def _extent(self, node, page):
        """(page, top, bottom, left) of a cell, on the page it mostly draws
        on, and its span: ((page, top), (page, bottom), left, right) of
        everything it draws, on every page (text of other pages the tag tree
        filed in it widens it, so its row is not moved by it); (None, None)
        when it draws nothing."""
        every, rights = [], []
        for p, m in self._mcids(node, page):
            at = self.pages.extent(p, m)
            if at is not None:
                every.append(at)
                rights.append(self.pages.bbox(p, m)[2])
        if not every:
            return None, None
        boxes = _main_page(every)
        return ((boxes[0][0], min(b[1] for b in boxes), max(b[3] for b in boxes),
                 min(b[2] for b in boxes)),
                (min((b[0], b[1]) for b in every), max((b[0], b[3]) for b in every),
                 min(b[2] for b in every), max(rights)))

    def _rows(self, el, page):
        for kid in self.tree.kids(el):
            kid = _resolve(kid)
            tag = self.tree.type_of(kid)
            if tag == "TR":
                yield kid, self.tree.page_of(kid, page)
            elif tag in _ROW_GROUPS:
                yield from self._rows(kid, self.tree.page_of(kid, page))

    def _reach(self, node):
        """Mark `node` and everything under it as read from the tree."""
        stack, done = [node], set()
        while stack:
            n = _resolve(stack.pop())
            if not isinstance(n, dict) or "S" not in n or id(n) in done:
                continue
            done.add(id(n))
            self.reached.add(id(n))
            stack.extend(self.tree.kids(n))

    # -- elements the tree does not reach -------------------------------------

    def _place_detached(self, extra: list | None = None):
        """Read the elements only the ParentTree reaches, in content order.

        Some Word exports write rows and paragraphs
        whose text is tagged but which have no /P and appear in no
        parent's /K: read from the root, whole tables vanish. Each
        such element's topmost unreached ancestor is read as a block and
        placed by where its content starts in the page content; a row whose
        content falls inside a table read from the tree goes into that table.
        """
        tops, seen = [], set()
        for owner in self.tree.parent_tree_elements():
            if id(owner) in self.reached:
                continue
            top, chain = owner, {id(owner)}
            while True:
                parent = _resolve(top.get("P"))
                if (not isinstance(parent, dict) or "S" not in parent
                        or id(parent) in self.reached or id(parent) in chain):
                    break
                chain.add(id(parent))
                top = parent
            if id(top) not in seen:
                seen.add(id(top))
                tops.append(top)
        found: list[_Block] = list(extra or [])
        for top in tops:
            self._emit(top, None, found)
        found = sorted((b for b in found if b.start is not None), key=lambda b: b.start)
        if not found:
            return
        # Where each block of the tree's reading starts, made non-decreasing
        # so a block can be placed by bisection.
        starts, last = [], (-1, 0.0, 0.0)
        for block in self.blocks:
            last = max(last, block.start) if block.start is not None else last
            starts.append(last)
        slots: dict[int, list[_Block]] = {}
        for block in found:
            i = bisect.bisect_right(starts, block.start)
            slot = slots.setdefault(i, [])
            if block.rows is not None:
                host = self.blocks[i - 1] if i and not slot else None
                if host is not None and host.rows and any(
                        s is not None and s > block.start for _, s, _ in host.rows):
                    host.rows.extend(block.rows)
                    host.rows.sort(key=lambda r: (r[1] is None, r[1] or (0, 0.0, 0.0)))
                    continue
                if slot and slot[-1].rows is not None:
                    slot[-1].rows.extend(block.rows)
                    continue
            slot.append(block)
        merged: list[_Block] = []
        for i, block in enumerate(self.blocks):
            merged += slots.get(i, [])
            merged.append(block)
        merged += slots.get(len(self.blocks), [])
        self.blocks = merged

    # -- rows in page order ----------------------------------------------------

    def _order_rows(self):
        """Every table's rows in the order the page draws them (page, then
        height), then the rows of tables read one right after another that
        the page draws among a later one's rows moved into it (see
        _forward). A row moves only past rows drawn wholly below it that
        share some width with it, and never past a heading or paragraph;
        each move is recorded as a "reordered" region."""
        for block in self.blocks:
            if block.kind == "table" and block.rows:
                units = _units(block.rows)
                ordered = _in_page_order(units)
                if [id(u) for u in ordered] != [id(u) for u in units]:
                    position = {id(u): i for i, u in enumerate(units)}
                    kept = _kept([position[id(u)] for u in ordered])
                    block.rows = _rows_of(ordered)
                    self._record_moves(ordered, {id(u) for u in units if position[id(u)] not in kept})
                    _restart(block)
        tables: list[_Block] = []
        for block in self.blocks + [None]:
            if block is not None and block.kind == "table":
                if block.rows:          # an empty table draws nothing between two
                    tables.append(block)
                continue
            if len(tables) > 1:
                self._forward(tables, block)
            tables = []

    def _forward(self, tables: list[_Block], after: _Block | None):
        """Rows of `tables` (read one right after another, nothing between
        them; each in page order) that the page draws below a later table's
        first row, moved into the last such table, at their place. Each
        table keeps its first row, so no table's place among the document's
        tables changes. A row is left where it is tagged:
        - when it shares no width with that table (a table beside it), or
          with the rows it would come before;
        - when it would come after that table's last row but is not drawn
          right under it: on its page, at most _NEXT_ROW times the tables'
          usual gap between rows below it (a footnote by the page foot is not
          pulled into the table above it);
        - when it is drawn at or past where the block `after` the tables
          starts, or would come after that table's last row while that
          block's start is not known.
        Tables whose first rows are tagged in another order than the page
        draws them are left alone."""
        units = [_units(t.rows) for t in tables]
        heads = [next((u for u in us if u[0] is not None), None) for us in units]
        drawn = [h[0] for h in heads if h is not None]
        if any(_below(a, b) for a, b in zip(drawn, drawn[1:])):
            return
        end = tuple(after.start[:2]) if after is not None and after.start is not None else None
        gaps = [g for us in units for g in _gaps(us)]
        near = _NEXT_ROW * statistics.median(gaps) if gaps else None
        moved: list[set[int]] = [set() for _ in tables]
        changed: set[int] = set()
        for i, us in enumerate(units):
            for unit in list(us):
                if unit is heads[i] or unit[0] is None:
                    continue
                if end is not None and unit[0][0] >= end:
                    continue
                j = max((j for j in range(i + 1, len(tables))
                         if heads[j] is not None and _below(unit[0], heads[j][0])), default=None)
                if j is None or not _over(unit[0], units[j]):
                    continue        # drawn beside that table, not in it
                target = units[j]
                k = _place(target, unit)
                if k < len(target):
                    if not _over(unit[0], target[k:]):
                        continue
                elif (after is not None and end is None) or not _next_to(target, unit, near):
                    continue        # past the table's last row, and not right under it
                us.remove(unit)
                target.insert(k, unit)
                moved[j].add(id(unit))
                changed |= {i, j}
        for k in sorted(changed):
            tables[k].rows = _rows_of(units[k])
            _restart(tables[k])
            if moved[k]:
                self._record_moves(units[k], moved[k], tagged="in an earlier table")

    def _record_moves(self, ordered: list, moved: set[int], tagged: str | None = None):
        """A "reordered" region for each run of the `moved` units (by id) in
        `ordered`, their new order: its page, rows and first row's text, the
        row it now follows and, from another table, where it was tagged."""
        run: list = []
        for i, unit in enumerate(ordered + [None]):
            if unit is not None and id(unit) in moved:
                run.append(unit)
                continue
            if run:
                at = i - len(run)
                rows = _rows_of(run)
                span = run[0][0]
                region = {"kind": "reordered", "page": span[0][0] if span else None,
                          "rows": len(rows), "text": _row_text(rows[0])[:200],
                          "after": _row_text(ordered[at - 1][1][-1])[:200] if at else ""}
                if tagged:
                    region["tagged"] = tagged
                self.regions.append(region)
                run = []


def _restart(block: _Block):
    """A table's start and page: its first row's, once its rows moved."""
    block.start = block.rows[0][1]
    block.page = block.start[0] if block.start else block.page


def _main_page(boxes: list) -> list:
    """The boxes on the page that most of them lie on (the earliest, on a tie).

    An element's content can name a page it is not on (a marked-content
    reference with a stray /Pg): taken as the earliest page, a cell of page
    18 was placed on page 9."""
    if not boxes:
        return boxes
    counts = collections.Counter(b[0] for b in boxes)
    page = min(counts, key=lambda p: (-counts[p], p))
    return [b for b in boxes if b[0] == page]


def _col_span(cell) -> int:
    attrs = _resolve(cell.get("A")) if isinstance(cell, dict) else None
    for d in attrs if isinstance(attrs, list) else [attrs]:
        d = _resolve(d)
        if isinstance(d, dict) and "ColSpan" in d:
            try:
                return max(1, int(_resolve(d["ColSpan"])))
            except (TypeError, ValueError):
                return 1
    return 1


def _is_mcr(node: dict) -> bool:
    return "MCID" in node and "S" not in node


def _resolve(obj):
    from pdfminer.pdftypes import resolve1

    return resolve1(obj)


def _name(obj) -> str:
    name = getattr(obj, "name", obj)
    return name.decode("latin-1") if isinstance(name, bytes) else str(name)


def _string(obj) -> str:
    from pdfminer.utils import decode_text

    return decode_text(obj) if isinstance(obj, bytes) else str(obj)
