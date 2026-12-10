"""Which of PDFium's generated characters separate words on the page.

PDFium adds characters of its own to the text it reads, "generated" ones: a
space where text leaves a gap on a line, and a line break (`\\r\\n`) where it
goes on lower down (or a space there, on a page whose text PDFium does not
take for horizontal lines). The readers take each one as a word separator.
Two layouts make that wrong, and what the page draws tells them apart.

**Text drawn as images** (some producers draw every run so). Every run is an
image of its words, drawn under the run's start, with its characters laid
over it invisible (fill alpha 0, or render mode 3) in another font's widths.
The characters leave gaps the drawing does not have, and PDFium puts a space
in each: `Pal letRack` for a drawn `PalletRack`. Such a producer writes a
space between two runs as a text object of its own holding only the space
(PDFium drops its character and generates one). So two such runs on a line
are one word unless a text object of white space is drawn between them or
their images stand apart. The images' boxes say nothing finer: each reaches
some 3 to 6 pt past its words, over the next run, a space or none between.

A run's characters are placed where its image draws them (`drawn_box`): each
character's advance, mapped from where its font sets it into the run's drawn
extent, which runs from the image's left edge to where the next text object
on the line starts (where such a producer sets it), or, for the closing run of a
line, to the image's right edge within its cell.

**A word broken at a cell's edge** (`PLANK_BOARD` / `S`). Word breaks a
word, with no hyphen, where it is wider than its cell. The break is no
separator when all of these hold:

* the line before it is that one word;
* the line ends within the next line's first character of the cell's inner
  edge (the drawn cell less the padding its text shows on the left), on
  either side: that character could not fit;
* no space is drawn at the break (a space glyph, or a text object of white
  space), and the line does not finish with a hyphen (hyphens.py's to read);
* both sides have one status (kept, deleted or inserted);
* the next line, in the same cell, starts at the same left edge;
* a word set in capitals goes on in capitals. Geometry alone cannot tell a
  broken word from two words Word broke at a space it did not draw when the
  first fills the line (`CHARACTERISTICS` / `Id`).

Lines are measured by the characters' advances (PDFium's loose boxes), as
Word lays them out; a run drawn as an image, by its drawn extent. Whether
PDFium generated a line break or a space there does not matter. A page that
draws no cells joins no line.

Nothing is rendered: the images and text objects come from the page's
objects, walked only on a page that needs them.
"""
from __future__ import annotations

import ctypes
from dataclasses import dataclass

from ..docmodel.model import DELETED, INSERTED, KEPT

# Origins this close are one position: an image drawn at a run's start, two
# runs on one baseline.
SAME = 0.5
# Two images this close (pt) touch.
TOUCH = 0.5
# Two lines whose first characters start this close start at the same edge.
ALIGNED = 1.0
# The image under a run is among the last few drawn before it.
_RECENT = 8
_LINE_BREAKS = (0x0D, 0x0A)
_SPACES = (0x20, 0x0D, 0x0A)
# A line ending in one of these is a hyphenated break, hyphens.py's to read.
_HYPHENS = {0x2D, 0x02, 0xAD, 0x2010, 0x2011, 0x2012, 0x2013, 0x2014}
_UNSET = object()


def _inside(x: float, y: float, rects) -> bool:
    return any(l - 0.5 <= x <= r + 0.5 and b - 0.5 <= y <= t + 0.5 for l, b, r, t in rects)


def _key(handle) -> int | None:
    return ctypes.cast(handle, ctypes.c_void_p).value if handle else None


@dataclass
class _Run:
    """A text object, as the page draws it."""
    order: int                  # position among the page's objects, in content order
    x: float                    # origin
    y: float
    image: tuple | None = None  # (left, right) of the image drawn under an invisible run
    drawn_right: float | None = None
    last: bool = False          # the final run of its line: it ends at its image's right edge


class Separators:
    """The generated characters of one page that separate nothing the page
    draws (`silent`), and where characters drawn as images are (`drawn_box`).

    `codes` and `generated` are the page's characters as the reader read
    them (PDFium's code and generated flag, by index). `red` and `green` are
    the page's deleted and inserted highlights. `cell_at(x, y)` gives the
    drawn cell (left, bottom, right, top) a point lies in, or None; a reader
    that knows no cells passes None, and no word is joined over a line
    break.
    """

    def __init__(self, page, textpage, codes, generated, *, red=(), green=(), cell_at=None):
        self._page = page
        self._tp = textpage
        self._codes = codes
        self._generated = generated
        self._red, self._green = red, green
        self._cell_at = cell_at
        self._objects: dict[int, int | None] = {}
        self._handles: dict[int, object] = {}
        self._visibility: dict[int, bool] = {}
        self._loose: dict[int, tuple] = {}
        self._mapping: dict = {}
        self._runs: dict[int, _Run] | None = None
        self._order: list = []          # handles of the page's text objects, in content order
        self._any_invisible: bool | None = None
        self.silent: set[int] = set()
        self._find()

    # -- characters --------------------------------------------------------------

    def _real(self, i: int) -> bool:
        return 0 <= i < len(self._codes) and not self._generated[i]

    def _object(self, i: int) -> int | None:
        """The text object character `i` is drawn by (a key)."""
        if i not in self._objects:
            import pypdfium2.raw as raw

            handle = raw.FPDFText_GetTextObject(self._tp.raw, i)
            key = _key(handle)
            self._objects[i] = key
            if key is not None and key not in self._handles:
                self._handles[key] = handle
        return self._objects[i]

    def _loose_box(self, i: int) -> tuple:
        """(left, bottom, right, top) of the character's advance."""
        if i not in self._loose:
            import pypdfium2.raw as raw

            rect = raw.FS_RECTF()
            raw.FPDFText_GetLooseCharBox(self._tp.raw, i, rect)
            self._loose[i] = (rect.left, rect.bottom, rect.right, rect.top)
        return self._loose[i]

    def _status(self, i: int) -> str:
        """The status the readers give character `i` (its box's centre on a
        red or green highlight)."""
        if not (self._red or self._green):
            return KEPT
        import pypdfium2.raw as raw

        l, r, b, t = (ctypes.c_double() for _ in range(4))
        raw.FPDFText_GetCharBox(self._tp.raw, i, l, r, b, t)
        x, y = (l.value + r.value) / 2, (b.value + t.value) / 2
        return DELETED if _inside(x, y, self._red) else INSERTED if _inside(x, y, self._green) else KEPT

    def _invisible(self, key: int | None) -> bool:
        """Whether text object `key` draws nothing (fill alpha 0, or render
        mode 3)."""
        if key is None:
            return False
        if key not in self._visibility:
            import pypdfium2.raw as raw

            handle = self._handles[key]
            r, g, b, a = (ctypes.c_uint() for _ in range(4))
            raw.FPDFPageObj_GetFillColor(handle, r, g, b, a)
            self._visibility[key] = a.value == 0 or raw.FPDFTextObj_GetTextRenderMode(handle) == 3
        return self._visibility[key]

    # -- the page's objects ------------------------------------------------------

    def _walk(self):
        """(type, handle) of every object of the page, in content order,
        those of form XObjects included."""
        import pypdfium2.raw as raw

        def objects(count, get, parent, depth):
            for k in range(count(parent)):
                obj = get(parent, k)
                kind = raw.FPDFPageObj_GetType(obj)
                yield kind, obj
                if kind == raw.FPDF_PAGEOBJ_FORM and depth < 8:
                    yield from objects(raw.FPDFFormObj_CountObjects, raw.FPDFFormObj_GetObject,
                                       obj, depth + 1)
        yield from objects(raw.FPDFPage_CountObjects, raw.FPDFPage_GetObject, self._page.raw, 0)

    def _draws_invisible_text(self) -> bool:
        """Whether any text object of the page is invisible."""
        if self._any_invisible is None:
            import pypdfium2.raw as raw

            r, g, b, a = (ctypes.c_uint() for _ in range(4))
            self._any_invisible = False
            for kind, obj in self._walk():
                if kind == raw.FPDF_PAGEOBJ_TEXT:
                    raw.FPDFPageObj_GetFillColor(obj, r, g, b, a)
                    if a.value == 0 or raw.FPDFTextObj_GetTextRenderMode(obj) == 3:
                        self._any_invisible = True
                        break
        return self._any_invisible

    def _drawing(self) -> dict[int, _Run]:
        """The page's text objects (by key): content order, origin, and for
        an invisible one the image drawn under its start and its drawn right
        edge."""
        if self._runs is not None:
            return self._runs
        import pypdfium2.raw as raw

        runs: dict[int, _Run] = {}
        images = []             # images not yet under a run, (left, bottom, right, top)
        ordered = []
        l, b, r, t = (ctypes.c_float() for _ in range(4))
        matrix = raw.FS_MATRIX()
        for kind, obj in self._walk():
            if kind == raw.FPDF_PAGEOBJ_IMAGE:
                raw.FPDFPageObj_GetBounds(obj, l, b, r, t)
                images.append((l.value, b.value, r.value, t.value))
                continue
            if kind != raw.FPDF_PAGEOBJ_TEXT:
                continue
            key = _key(obj)
            self._handles.setdefault(key, obj)
            raw.FPDFPageObj_GetMatrix(obj, matrix)
            run = _Run(len(self._order), matrix.e, matrix.f)
            self._order.append(obj)
            if self._invisible(key):
                # The image drawn under its start: the latest one (of the
                # last few) whose box holds the run's origin.
                for k in range(len(images) - 1, max(len(images) - _RECENT, 0) - 1, -1):
                    il, ib, ir, it = images[k]
                    if il - SAME <= run.x <= ir and ib - SAME <= run.y <= it + SAME:
                        run.image = (il, ir)
                        del images[k]
                        break
            runs[key] = run
            ordered.append(run)
        # A drawn run ends where the next text object on its line starts, when
        # that lies within its image (such a producer sets each run, and each
        # space, where the one before has finished drawing); otherwise at its
        # image's right edge, within its cell.
        for run, after in zip(ordered, ordered[1:] + [None]):
            if run.image is None:
                continue
            if (after is not None and abs(after.y - run.y) <= SAME
                    and run.x < after.x <= run.image[1] + TOUCH):
                run.drawn_right = after.x
                continue
            run.drawn_right = run.image[1]
            run.last = True
        self._runs = runs
        return runs

    def _drawn(self, key: int | None) -> _Run | None:
        """The run of text object `key` when the page draws it as an image."""
        if not self._invisible(key):
            return None
        run = self._drawing().get(key)
        return run if run is not None and run.image is not None else None

    def _blank_between(self, a: int, b: int) -> bool:
        """Whether a text object of white space is drawn between text objects
        `a` and `b`, in content order."""
        import pypdfium2.raw as raw

        runs = self._drawing()
        if a not in runs or b not in runs:
            return False
        lo, hi = sorted((runs[a].order, runs[b].order))
        for obj in self._order[lo + 1:hi]:
            n = raw.FPDFTextObj_GetText(obj, self._tp.raw, None, 0)
            buf = (ctypes.c_ushort * (n // 2 + 1))()
            raw.FPDFTextObj_GetText(obj, self._tp.raw, buf, n)
            if not bytes(buf)[:max(n - 2, 0)].decode("utf-16-le", errors="replace").strip():
                return True
        return False

    def _map_of(self, key: int, i: int):
        """(origin, drawn left, scale) mapping text object `key`'s characters
        into its drawn extent; None when it is not drawn as an image."""
        run = self._drawn(key)
        if run is None:
            return None
        j = i
        while self._real(j + 1) and self._object(j + 1) == key:
            j += 1
        end = self._loose_box(j)[2]
        if end - run.x <= 0:
            return None
        right = run.drawn_right
        if run.last and self._cell_at is not None:
            # Within its cell: Word clips each cell's drawing to the cell.
            cell = self._cell_at(run.x + SAME, run.y + SAME)
            if cell is not None and run.image[0] < cell[2] < right:
                right = cell[2]
        return run.x, run.image[0], (right - run.image[0]) / (end - run.x)

    def _mapped(self, i: int):
        """(origin, drawn left, scale) of character `i`'s run when the page
        draws it as an image; None otherwise."""
        if not self._real(i) or not self._draws_invisible_text():
            return None
        key = self._object(i)
        if key is None:
            return None
        mapping = self._mapping.get(key, _UNSET)
        if mapping is _UNSET:
            mapping = self._mapping[key] = self._map_of(key, i)
        return mapping

    def drawn_box(self, i: int, box: tuple) -> tuple:
        """`box` of character `i`, where the page draws it: a character of a
        run drawn as an image spans its advance, mapped from where its font
        sets it into the run's drawn extent (so a run's characters, and two
        runs drawn in succession, touch as the drawing's do); any
        other is `box`, where it is set."""
        mapping = self._mapped(i)
        if mapping is None:
            return box
        origin, left, scale = mapping
        l, _, r, _ = self._loose_box(i)
        return left + (l - origin) * scale, box[1], left + (r - origin) * scale, box[3]

    def _advance(self, i: int) -> tuple[float, float]:
        """(left, right) of character `i`'s advance, where the page draws it."""
        l, _, r, _ = self._loose_box(i)
        mapping = self._mapped(i)
        if mapping is None:
            return l, r
        origin, left, scale = mapping
        return left + (l - origin) * scale, left + (r - origin) * scale

    # -- the decisions -----------------------------------------------------------

    def _find(self) -> None:
        n = len(self._codes)
        i = 0
        while i < n:
            if not self._generated[i]:
                i += 1
                continue
            j = i
            while j < n and self._generated[j]:
                j += 1
            # Generated characters i..j-1, between real characters i-1 and j.
            if (self._real(i - 1) and self._real(j)
                    and all(self._codes[k] in _SPACES for k in range(i, j))
                    and (self._joins_drawn_runs(i - 1, j) or self._joins_a_broken_word(i - 1, j))):
                self.silent.update(range(i, j))
            i = j

    def _joins_drawn_runs(self, a: int, b: int) -> bool:
        """Two runs drawn as images, on one line, whose images touch, with no
        space drawn between them: one word."""
        ka, kb = self._object(a), self._object(b)
        if ka is None or kb is None or ka == kb:
            return False
        if not (self._invisible(ka) and self._invisible(kb)):
            return False
        if chr(self._codes[a]).isspace() or chr(self._codes[b]).isspace():
            return False
        ra, rb = self._drawn(ka), self._drawn(kb)
        if ra is None or rb is None or abs(ra.y - rb.y) > SAME or rb.x <= ra.x:
            return False
        return rb.image[0] <= ra.image[1] + TOUCH and not self._blank_between(ka, kb)

    def _joins_a_broken_word(self, a: int, b: int) -> bool:
        """A word broken at its cell's edge (see the module's docstring)."""
        if self._cell_at is None:
            return False
        ca, cb = self._codes[a], self._codes[b]
        if chr(ca).isspace() or chr(cb).isspace() or ca in _HYPHENS or ca == 0xFFFE:
            return False
        # The line is one word: no space glyph before `a` back to a break.
        k = a - 1
        while k >= 0 and not self._generated[k]:
            if chr(self._codes[k]).isspace():
                return False
            k -= 1
        la, lb = self._loose_box(a), self._loose_box(b)
        height = la[3] - la[1]
        if height <= 0:
            return False
        # The next line: lower, by about one line.
        drop = (la[1] + la[3]) / 2 - (lb[1] + lb[3]) / 2
        if not 0.5 * height < drop < 1.6 * height:
            return False
        cell = self._cell_at((la[0] + la[2]) / 2, (la[1] + la[3]) / 2)
        if cell is None or cell != self._cell_at((lb[0] + lb[2]) / 2, (lb[1] + lb[3]) / 2):
            return False
        cell_left, _, cell_right, _ = cell
        b_left, b_right = self._advance(b)
        a_right = self._advance(a)[1]
        # The next line starts at the line's left edge, so its room is
        # about this (measured from the line's own start below).
        if cell_right - (b_left - cell_left) - a_right >= b_right - b_left + ALIGNED:
            return False
        start = self._line_start(a)
        if start is None or not self._same_case(start, a, b):
            return False
        left = self._advance(start)[0]
        if abs(b_left - left) > ALIGNED or not cell_left <= left < cell_right:
            return False
        # Room left on the line: less than the next character, which could
        # not fit; and not less than none by as much (a line wider than its
        # cell's padding allows is set otherwise: right-aligned, or in a
        # cell inside the cell).
        if abs(cell_right - (left - cell_left) - a_right) >= b_right - b_left:
            return False
        if self._status(a) != self._status(b):
            return False
        ka, kb = self._object(a), self._object(b)
        return ka is None or kb is None or ka == kb or not self._blank_between(ka, kb)

    def _same_case(self, start: int, a: int, b: int) -> bool:
        """Whether the word at `b` can go on with the word `start`..`a`: a
        word set in capitals (a code) goes on in capitals."""
        word = [chr(self._codes[k]) for k in range(start, a + 1) if self._real(k)]
        if not any(c.isalpha() for c in word) or any(c.islower() for c in word):
            return True
        k = b
        while self._real(k) and not chr(self._codes[k]).isspace():
            if chr(self._codes[k]).islower():
                return False
            k += 1
        return True

    def _line_start(self, a: int) -> int | None:
        """The first character of the line character `a` ends, when that line
        is one word (no space in it, in its cell): None otherwise."""
        la = self._loose_box(a)
        base = (la[1] + la[3]) / 2
        height = la[3] - la[1]
        k = a
        while True:
            p = k - 1
            if p < 0:
                return k
            if self._generated[p]:
                if p in self.silent:
                    k = p
                    continue
                if self._codes[p] in _LINE_BREAKS:
                    return k
                # A space PDFium generated: the line goes on unless what is
                # before it lies on another line, or in another cell.
                q = p - 1
                while q >= 0 and self._generated[q]:
                    q -= 1
                if q < 0:
                    return k
                lq = self._loose_box(q)
                if abs((lq[1] + lq[3]) / 2 - base) > height / 2:
                    return k
                cell = self._cell_at((la[0] + la[2]) / 2, base)
                if cell is not None and lq[2] <= cell[0] + SAME:
                    return k
                return None
            if chr(self._codes[p]).isspace():
                return None
            lp = self._loose_box(p)
            if abs((lp[1] + lp[3]) / 2 - base) > height / 2:
                return k
            k = p
