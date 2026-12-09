"""Report PDFs written for tests: text at a position in millimetres, in a
named font and size, plus lines, dark boxes and images -- enough to place a
report header and footer exactly, and to break it on purpose.

No PDF library writes these: the format needed is small, and a test should not
depend on how a third-party writer happens to lay text out. Every font is a
non-embedded Type1 with explicit metrics (every glyph 556/1000 em wide,
descent 212/1000), so where pdfplumber will read each word is known here.
"""
from __future__ import annotations
from dataclasses import dataclass, field
import base64
import zlib

PT_PER_MM = 72 / 25.4
GLYPH = 0.556          # advance width, in ems
DESCENT = 0.212        # in ems, below the baseline


def text_width_mm(text: str, size: float) -> float:
    return len(text) * GLYPH * size / PT_PER_MM


def _escape(text: str) -> str:
    out = []
    for byte in text.encode("cp1252"):
        ch = chr(byte)
        if ch in "()\\":
            out.append("\\" + ch)
        elif 32 <= byte < 127:
            out.append(ch)
        else:
            out.append(f"\\{byte:03o}")
    return "".join(out)


@dataclass
class PageSpec:
    width: float
    height: float
    ops: list[str] = field(default_factory=list)
    fonts: set[str] = field(default_factory=set)
    images: int = 0

    def _y(self, top_mm: float) -> float:
        return (self.height - top_mm) * PT_PER_MM

    def text(self, x: float, top: float, text: str, size: float = 10,
             bold: bool = False, font: str = "Arial", align: str = "left",
             rotate: bool | str = False) -> "PageSpec":
        """`rotate` turns the text a quarter turn anticlockwise (a Tm matrix;
        "near" writes 0.00000008 where a zero belongs), its start at the
        position it would have had. `x` is the left edge, the right edge
        (align="right") or the centre (align="centre"); `top` is the top of the text's box, as pdfplumber
        reports it."""
        name = font + ("-BoldMT" if bold else "MT") if font == "Arial" else font
        self.fonts.add(name)
        width = text_width_mm(text, size)
        left = {"left": x, "right": x - width, "centre": x - width / 2}[align]
        baseline = (self.height - top) * PT_PER_MM - size + DESCENT * size
        zero = "0.00000008" if rotate == "near" else "0"    # a generator's rounding noise
        place = (f"{zero} 1 -1 {zero} {left * PT_PER_MM:.3f} {baseline:.3f} Tm" if rotate
                 else f"{left * PT_PER_MM:.3f} {baseline:.3f} Td")
        self.ops.append(f"BT /{name} {size} Tf {place} ({_escape(text)}) Tj ET")
        return self

    def tight_text(self, x: float, top: float, runs: list[str], size: float = 10,
                   gap_pt: float = 2.8, bold: bool = False, font: str = "Arial",
                   align: str = "left") -> "PageSpec":
        """`runs` side by side, `gap_pt` points apart, with no space character
        between them: how a report generator sets some word spaces, moving
        the next word right instead of printing one. `x` and `align` place
        the whole line, as text() places one run."""
        gap = gap_pt / PT_PER_MM
        width = sum(text_width_mm(r, size) for r in runs) + gap * (len(runs) - 1)
        left = {"left": x, "right": x - width, "centre": x - width / 2}[align]
        for run in runs:
            self.text(left, top, run, size, bold=bold, font=font)
            left += text_width_mm(run, size) + gap
        return self

    def line(self, x0: float, top: float, x1: float, width_pt: float = 0.5,
             grey: float = 0.0) -> "PageSpec":
        """A horizontal rule, stroked in `grey` (0 black, 1 white)."""
        y = self._y(top)
        self.ops.append(f"{width_pt} w {grey:g} G {x0 * PT_PER_MM:.3f} {y:.3f} m "
                        f"{x1 * PT_PER_MM:.3f} {y:.3f} l S")
        return self

    def vline(self, x: float, top: float, bottom: float, width_pt: float = 0.5,
              grey: float = 0.0) -> "PageSpec":
        """A vertical rule: with line(), the borders of a ruled table."""
        self.ops.append(f"{width_pt} w {grey:g} G {x * PT_PER_MM:.3f} {self._y(top):.3f} m "
                        f"{x * PT_PER_MM:.3f} {self._y(bottom):.3f} l S")
        return self

    def pieces(self, top: float, ends: list[float], width_pt: float = 0.3,
               grey: float = 0.0) -> "PageSpec":
        """A horizontal border drawn in pieces, one line between each two
        neighbouring `ends`: how a report generator draws a header as a band
        of cells, a piece of border per cell."""
        for x0, x1 in zip(ends, ends[1:]):
            self.line(x0, top, x1, width_pt, grey)
        return self

    def rect(self, x0: float, top: float, x1: float, bottom: float, width_pt: float = 0.5,
             grey: float = 0.0) -> "PageSpec":
        """A rectangle drawn as an outline, stroked in `grey` and not filled: how a
        report generator may draw a table's last header cell."""
        self.ops.append(f"{width_pt} w {grey:g} G {x0 * PT_PER_MM:.3f} {self._y(bottom):.3f} "
                        f"{(x1 - x0) * PT_PER_MM:.3f} {(bottom - top) * PT_PER_MM:.3f} re S")
        return self

    def framed(self, x0: float, top: float, x1: float, bottom: float, fill_grey: float = 0.0,
               grey: float = 0.0, width_pt: float = 0.5) -> "PageSpec":
        """A rectangle filled in `fill_grey` and stroked in `grey`, in one
        operation (re B): a box drawn with its outline."""
        self.ops.append(f"{width_pt} w {grey:g} G {fill_grey:g} g {x0 * PT_PER_MM:.3f} {self._y(bottom):.3f} "
                        f"{(x1 - x0) * PT_PER_MM:.3f} {(bottom - top) * PT_PER_MM:.3f} re B 0 g")
        return self

    def fill(self, x0: float, top: float, x1: float, bottom: float,
             grey: float = 0.0) -> "PageSpec":
        self.ops.append(f"{grey} g {x0 * PT_PER_MM:.3f} {self._y(bottom):.3f} "
                        f"{(x1 - x0) * PT_PER_MM:.3f} {(bottom - top) * PT_PER_MM:.3f} "
                        f"re f 0 g")
        return self

    def sticky(self, x0: float, top: float, x1: float, bottom: float, fold: float = 2.5,
               rgb: tuple[float, float, float] = (1.0, 1.0, 0.6)) -> "PageSpec":
        """A sticky note drawn over the page: a shape filled in `rgb` (pale yellow), its lower right corner folded (a
        path of five corners, not a rectangle), then outlined in a darker yellow, as a report generator draws a
        callout."""
        pts = [(x0, top), (x1, top), (x1, bottom - fold), (x1 - fold, bottom), (x0, bottom)]
        path = " ".join(f"{x * PT_PER_MM:.3f} {self._y(y):.3f} {'m' if k == 0 else 'l'}" for k, (x, y) in enumerate(pts))
        self.ops.append(f"{rgb[0]:g} {rgb[1]:g} {rgb[2]:g} rg {path} h f 0 g")
        self.ops.append(f"0.5 w 0.8 0.8 0.48 RG {path} h S 0 G")
        return self

    def turned_text(self, x: float, top: float, text: str, turn: int = 90, size: float = 10,
                    bold: bool = False, font: str = "Arial") -> "PageSpec":
        """`text` set with its glyphs turned `turn` degrees anticlockwise (90, 180 or 270), its baseline starting at
        `x` mm in from the page's left edge and `top` mm down from the top."""
        name = font + ("-BoldMT" if bold else "MT") if font == "Arial" else font
        self.fonts.add(name)
        cos, sin = {0: (1, 0), 90: (0, 1), 180: (-1, 0), 270: (0, -1)}[turn % 360]
        self.ops.append(f"BT /{name} {size} Tf {cos} {sin} {-sin} {cos} {x * PT_PER_MM:.3f} {self._y(top):.3f} Tm "
                        f"({_escape(text)}) Tj ET")
        return self

    def path(self, points: list[tuple[float, float]], width_pt: float = 0.5, grey: float = 0.0,
             closed: bool = False, fill_grey: float | None = None, stroke: bool = True,
             curved: bool = False) -> "PageSpec":
        """A path through `points`, (x, top) in mm each, in one operation: straight segments, or with `curved` the
        points after the first taken in threes, two control points and a Bézier segment's end each. `closed`
        closes it; `fill_grey` fills it in that grey; it is stroked in `grey` unless `stroke` is False."""
        def at(x: float, top: float) -> str:
            return f"{x * PT_PER_MM:.3f} {self._y(top):.3f}"
        ops = [f"{at(*points[0])} m"]
        if curved:
            rest = points[1:]
            ops += [f"{at(*rest[k])} {at(*rest[k + 1])} {at(*rest[k + 2])} c" for k in range(0, len(rest) - 2, 3)]
        else:
            ops += [f"{at(*pt)} l" for pt in points[1:]]
        if closed:
            ops.append("h")
        paint = {(True, True): "B", (True, False): "S", (False, True): "f"}[stroke, fill_grey is not None]
        colours = f"{width_pt} w {grey:g} G " + (f"{fill_grey:g} g " if fill_grey is not None else "")
        self.ops.append(colours + " ".join(ops) + f" {paint} 0 g 0 G")
        return self

    def dots(self, x: float, top: float, offsets: list[float], size: float = 0.2, grey: float = 0.0,
             vertical: bool = False) -> "PageSpec":
        """A rule dotted in small filled squares, `size` mm a side: one at each of `offsets`, in mm along the rule
        from (`x`, `top`), rightwards, or downwards when `vertical`, as a report generator may draw a dotted rule
        in pieces."""
        for offset in offsets:
            x0, y0 = (x, top + offset) if vertical else (x + offset, top)
            self.fill(x0, y0, x0 + size, y0 + size, grey)
        return self

    def image(self, x0: float, top: float, x1: float, bottom: float) -> "PageSpec":
        self.images += 1
        self.ops.append(f"q {(x1 - x0) * PT_PER_MM:.3f} 0 0 "
                        f"{(bottom - top) * PT_PER_MM:.3f} {x0 * PT_PER_MM:.3f} "
                        f"{self._y(bottom):.3f} cm /Im{self.images} Do Q")
        return self


class PdfSpec:
    def __init__(self, width: float = 210.0, height: float = 297.0):
        self.width, self.height = width, height
        self.pages: list[PageSpec] = []

    def page(self, width: float | None = None, height: float | None = None) -> PageSpec:
        p = PageSpec(width or self.width, height or self.height)
        self.pages.append(p)
        return p

    def build(self) -> bytes:
        objects: list[bytes] = []

        def add(body: bytes) -> int:
            objects.append(body)
            return len(objects)

        catalog = add(b"")          # filled in at the end
        pages_id = add(b"")
        fonts: dict[str, int] = {}
        for name in sorted({f for p in self.pages for f in p.fonts}):
            if name == "T3":        # a Type3 font: no /BaseFont, by design
                fonts[name] = add(b"<< /Type /Font /Subtype /Type3 /FontBBox [0 0 1 1] "
                                  b"/FontMatrix [0.001 0 0 0.001 0 0] /CharProcs << >> "
                                  b"/Encoding << /Type /Encoding /Differences [] >> "
                                  b"/FirstChar 0 /LastChar 0 /Widths [0] >>")
                continue
            descriptor = add(
                f"<< /Type /FontDescriptor /FontName /{name} /Flags 32 "
                f"/FontBBox [-665 -325 2000 1006] /ItalicAngle 0 /Ascent 905 "
                f"/Descent -{int(DESCENT * 1000)} /CapHeight 716 /StemV 80 >>".encode())
            widths = " ".join([str(int(GLYPH * 1000))] * 224)
            fonts[name] = add(
                f"<< /Type /Font /Subtype /Type1 /BaseFont /{name} "
                f"/Encoding /WinAnsiEncoding /FirstChar 32 /LastChar 255 "
                f"/Widths [{widths}] /FontDescriptor {descriptor} 0 R >>".encode())
        image = add(b"<< /Type /XObject /Subtype /Image /Width 1 /Height 1 "
                    b"/ColorSpace /DeviceGray /BitsPerComponent 8 /Length 1 >>\n"
                    b"stream\n\x80\nendstream")
        kids = []
        for p in self.pages:
            content = zlib.compress("\n".join(p.ops).encode("latin-1"))
            stream = add(b"<< /Length %d /Filter /FlateDecode >>\nstream\n" % len(content)
                         + content + b"\nendstream")
            font_res = " ".join(f"/{n} {fonts[n]} 0 R" for n in sorted(p.fonts))
            image_res = " ".join(f"/Im{i} {image} 0 R" for i in range(1, p.images + 1))
            kids.append(add(
                f"<< /Type /Page /Parent {pages_id} 0 R /MediaBox [0 0 "
                f"{p.width * PT_PER_MM:.3f} {p.height * PT_PER_MM:.3f}] "
                f"/Resources << /Font << {font_res} >> /XObject << {image_res} >> >> "
                f"/Contents {stream} 0 R >>".encode()))
        objects[catalog - 1] = f"<< /Type /Catalog /Pages {pages_id} 0 R >>".encode()
        objects[pages_id - 1] = (f"<< /Type /Pages /Count {len(kids)} /Kids ["
                                 + " ".join(f"{k} 0 R" for k in kids) + "] >>").encode()
        out = bytearray(b"%PDF-1.5\n%\xe2\xe3\xcf\xd3\n")
        offsets = []
        for i, body in enumerate(objects, start=1):
            offsets.append(len(out))
            out += f"{i} 0 obj\n".encode() + body + b"\nendobj\n"
        xref = len(out)
        out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
        for off in offsets:
            out += f"{off:010d} 00000 n \n".encode()
        out += (f"trailer\n<< /Size {len(objects) + 1} /Root {catalog} 0 R >>\n"
                f"startxref\n{xref}\n%%EOF\n").encode()
        return bytes(out)


# -- a report page: a header and a footer set off by separator lines ----------

def report_page(pdf: PdfSpec, *, number: int = 1, of: int = 1,
                title: str = "Stock list", subtitle: str | None = "Autumn range",
                area: str | None = "Warehouse", heading: str | None = "Stock count, autumn",
                reference: str = "Ref 2026-0417",
                printed: str = "Printed 5 Jun 2026 13:35",
                date: str = "Wed 4 Nov 2026", start: str | None = "Time 15:04",
                updated: str | None = "Updated 5 Jun 2026 at 13:35",
                stamp: bool = True, body: bool = True,
                font: str = "Arial", logos: bool = True,
                header_rule: list[tuple[float, float]] | None = None) -> PageSpec:
    """One generic report page: a header with text at 8/16/24 mm, separators at 35 mm
    and 20 mm from the bottom, a title band at 37 mm (a title, a subtitle and an
    update line), a footer 1 mm under its line (a reference, a print date and the page number).
    `header_rule`: the header separator drawn as these pieces, (x0, x1) in
    mm each, instead of one rule from margin to margin."""
    p = pdf.page()
    w, h = p.width, p.height
    if logos:
        p.image(8, 8, 33, 33).image(w - 33, 8, w - 8, 33)
        p.image(8, h - 15, 38, h - 7).image(w - 38, h - 15, w - 8, h - 7)
    if area:
        p.text(w - 35, 8, area, 10, bold=True, font=font, align="right")
    if heading:
        p.text(w - 35, 16, heading, 10, bold=True, font=font, align="right")
    p.text(35, 24, date, 10, bold=True, font=font)
    if start:
        p.text(35, 28, start, 7, font=font)
    for x0, x1 in header_rule if header_rule is not None else [(8, w - 8)]:
        p.line(x0, 35, x1)
    if stamp:
        p.fill(8, 35, 33, 47)
        p.text(20.5, 37.5, "DRAFT", 9, font=font, align="centre")
        p.text(20.5, 41.5, "NOT FINAL", 6, font=font, align="centre")
    p.text(w / 2, 37, title, 12, bold=True, font=font, align="centre")
    last = 37 + 12 / PT_PER_MM
    if subtitle:
        p.text(w / 2, last + 0.3, subtitle, 10, font=font, align="centre")
        last += 0.3 + 10 / PT_PER_MM
    if updated:
        p.text(w / 2, last + 3, updated, 10, font=font, align="centre")
    if body:
        p.text(20, 60, "Rank", 9, bold=True, font=font).text(47, 60, "Name", 9, bold=True, font=font)
        p.text(20, 67, "1", 9, font=font).text(47, 67, "Alpha One", 9, font=font)
    p.line(8, h - 20, w - 8)
    p.text(8, h - 19, reference, 6, font=font)
    p.text(w / 2, h - 19, printed, 6, font=font, align="centre")
    p.text(w - 8, h - 19, f"Page {number}/{of}", 6, font=font, align="right")
    return p


@dataclass(frozen=True)
class Cell:
    """A cell of a body_table row set otherwise than the row: its baseline `dy`
    mm under the row's (above it when negative), in `size` points (the
    table's when None), in bold when `bold`."""
    text: str
    dy: float = 0.0
    size: float | None = None
    bold: bool = False


def body_table(p: PageSpec, columns: list[tuple[float, str]],
               rows: list[list[str | Cell | None]], *, top: float = 60, size: float = 9,
               pitch: float = 5.6, font: str = "Arial", header: str = "stacked",
               label: tuple[float, str] | None = None) -> float:
    """A table in a report's body, as report_page(body=False) leaves room
    for: `columns` are (left edge in mm, name), the names set in bold at
    `top` (a name with a "\\n" on two lines, the second directly under the
    first); `rows` follow `pitch` mm apart, each cell at its column's left
    edge (None or "" draws nothing; a Cell is set lower or higher, in its
    own size or weight). Returns the top of the line following the final row.

    `header="centred"` centres each name's lines on the header's height
    instead of starting them all at `top`: with names on one and on two
    lines, the one-line names sit half a line down, so the header is set on
    three baselines. `label=(x, text)` sets a bold word 1.3 mm above the
    header's first line, its left edge at `x`."""
    line = size / PT_PER_MM + 0.4
    lines = max((len(name.split("\n")) for _, name in columns), default=1)
    if label is not None:
        p.text(label[0], top - 1.3, label[1], size, bold=True, font=font)
    for x, name in columns:
        parts = name.split("\n")
        first = top + (lines - len(parts)) * line / 2 if header == "centred" else top
        for i, part in enumerate(parts):
            p.text(x, first + i * line, part, size, bold=True, font=font)
    y = top + (lines - 1) * line + pitch
    for row in rows:
        for (x, _), cell in zip(columns, row):
            if isinstance(cell, Cell):
                own = cell.size or size
                # The same baseline as the row's, then moved by dy.
                shift = (size - own) * (1 - DESCENT) / PT_PER_MM + cell.dy
                p.text(x, y + shift, cell.text, own, bold=cell.bold, font=font)
            elif cell:
                p.text(x, y, cell, size, font=font)
        y += pitch
    return y
