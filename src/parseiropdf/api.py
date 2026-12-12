"""The two readings behind one call: a PDF (or a Word file) to a result as data, to Markdown, or to JSON.

`mode="document"`: the document reader. A PDF whose structure tree tags its tables is read from the tree, an untagged
one that draws its table borders from the borders (a Word file from its table grid). The result is headings,
paragraphs and tables.

`mode="tables"`: the page reader. Each page gives its text lines and the tables its body holds, read from the words'
places and the lines the page draws.

`mode="auto"`: the document reader when it can read the file, the page reader otherwise.

`verify=True` checks the document reader's reading (verification.py) and adds what the checks found.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

from .docmodel.markdown import read_markdown
from .docmodel.model import Cell, Document, Heading, Paragraph, Run, Table
from .docmodel.render import render_markdown
from .ingestion.convert import ConversionError, content_hash, read_structured, to_markdown
from .pdf.bands import PageLayout
from .pdf.body_table import LAYERS, read_body_tables
from .pdf.document import Box, PdfDocument, PdfUnreadable, baseline_rows, read_pdf
from .pdf.reading import Layer
from .verification import SECOND_READERS, VERIFIED_READERS, closing_line, read_flags, unverifiable, verdict

# Version of the JSON form, bumped when a key is removed or changes its meaning.
FORMAT_VERSION = 1

MODES = ("auto", "document", "tables", "convert")
FORMATS = ("md", "json")
_NO_LIMIT = sys.maxsize


def parse_pages(spec) -> list[int] | None:
    """The page numbers of `spec`: None (every page), a string such as "1-3,7", or numbers. Sorted, once each."""
    if spec is None:
        return None
    if isinstance(spec, str):
        numbers: set[int] = set()
        for part in spec.split(","):
            part = part.strip()
            if not part:
                continue
            match = re.fullmatch(r"(\d+)(?:\s*-\s*(\d+))?", part)
            if match is None:
                raise ValueError(f"not a page or a range of pages: {part!r}")
            first = int(match.group(1))
            last = int(match.group(2) or first)
            if first < 1 or last < first:
                raise ValueError(f"not a range of pages: {part!r}")
            numbers.update(range(first, last + 1))
    else:
        numbers = {int(n) for n in spec}
        if any(n < 1 for n in numbers):
            raise ValueError("page numbers start at 1")
    if not numbers:
        raise ValueError("no pages named")
    return sorted(numbers)


_KINDS = {".docx": "Word", ".xlsx": "workbook", ".xsd": "schema", ".md": "Markdown", ".markdown": "Markdown"}


def _starts_as_pdf(path: Path) -> bool:
    with open(path, "rb") as f:
        return f.read(5) == b"%PDF-"


def parse(path, mode: str = "auto", pages=None, *, header_mm: float | None = None,
          footer_mm: float | None = None, shading: bool = False, verify: bool = False,
          second_reader: str = "auto") -> dict:
    """The file at `path` read as data: the JSON form of the README, as a dict.

    `mode`: "auto", "document" or "tables". `pages`: "1-3,7", or numbers; None for every page (PDFs only: a Word
    file has no pages). `header_mm`, `footer_mm`: for mode "tables", where the page's body starts, in mm from the
    top, and ends, in mm from the bottom, on a page that draws no separator line there (35 and 20 by default).
    `shading`: for the document reader, a cell filled red or green is read as the cell's colour and its text is
    kept; by default such a fill marks the text on it deleted or inserted, and deleted text is left out.
    `verify`: check the reading of the whole document, whatever `pages`, and add the result under "verification";
    `second_reader`: "auto" (the drawn borders or a converter), "docling", or "none" to skip the second reading.
    Raises ConversionError when the file cannot be read."""
    return _read(path, mode, pages, header_mm, footer_mm, shading, verify, second_reader)[0]


def _read(path, mode: str, pages, header_mm: float | None, footer_mm: float | None, shading: bool = False,
          verify: bool = False, second_reader: str = "auto") -> tuple[dict, str]:
    """The result as data and as Markdown, with its verification when asked for."""
    if second_reader not in SECOND_READERS:
        raise ValueError(f"second_reader must be among {', '.join(SECOND_READERS)}, not {second_reader!r}")
    result, markdown, doc = _read_file(path, mode, pages, header_mm, footer_mm, shading)
    if not verify:
        return result, markdown
    if doc is None or doc.reader not in VERIFIED_READERS:
        check = unverifiable(result["reader"])
    else:
        flags, stages = read_flags(doc, path, second_reader)
        check = verdict(stages, flags, flags, [], [])
    result["verification"] = check
    body = markdown.rstrip("\n")
    return result, (body + "\n\n" if body else "") + closing_line(check) + "\n"


def _read_file(path, mode: str, pages, header_mm: float | None, footer_mm: float | None,
               shading: bool) -> tuple[dict, str, Document | None]:
    """The result as data and as Markdown, and the document reader's reading when it read the file."""
    if mode not in MODES:
        raise ValueError(f"mode must be among {', '.join(MODES)}, not {mode!r}")
    path = Path(path)
    if not path.is_file():
        raise ConversionError(f"{path}: no such file")
    wanted = parse_pages(pages)
    # A file with no pages: a Word file, a workbook, a schema, Markdown, or anything else that is no PDF.
    paged = path.suffix.lower() == ".pdf" or _starts_as_pdf(path)
    kind = _KINDS.get(path.suffix.lower(), "non-PDF")
    if not paged and wanted is not None:
        raise ConversionError(f"{path.name}: a {kind} file has no pages to choose")
    if not paged and mode == "tables":
        raise ConversionError(f"{path.name}: mode 'tables' reads PDFs; use 'document' for a {kind} file")
    layout = None if header_mm is None and footer_mm is None else PageLayout(header_mm, footer_mm)

    if mode == "convert":
        return *_converted_result(path, wanted), None
    doc = None
    if mode in ("auto", "document"):
        doc = read_structured(path, shading=shading)
        if doc is None and mode == "document":
            raise ConversionError(
                f"{path.name}: the document reader finds no tagged tables and no ruled tables to read; "
                "mode 'tables' reads the page")
    if doc is not None:
        return *_document_result(doc, path.name, wanted), doc
    if not paged:
        return *_converted_result(path, wanted), None
    try:
        return *_tables_result(path, wanted, layout), None
    except ConversionError as unread:
        if mode != "auto":
            raise
        # Neither reader reads the file: the converters may. If they cannot either, the page reader's reason
        # is the reason given.
        try:
            return *_converted_result(path, wanted), None
        except ConversionError:
            raise unread from None


def convert(path, to: str = "md", mode: str = "auto", pages=None, *, header_mm: float | None = None,
            footer_mm: float | None = None, shading: bool = False, verify: bool = False,
            second_reader: str = "auto") -> str:
    """The file at `path` as Markdown (`to="md"`) or JSON (`to="json"`); the arguments are those of `parse`. With
    `verify`, the Markdown ends with a comment saying whether the reading is verified, and why not."""
    if to not in FORMATS:
        raise ValueError(f"to must be among {', '.join(FORMATS)}, not {to!r}")
    result, markdown = _read(path, mode, pages, header_mm, footer_mm, shading, verify, second_reader)
    return json.dumps(result, ensure_ascii=False, indent=2) + "\n" if to == "json" else markdown


# -- the document reader ---------------------------------------------------------------------------------------------

def _block_page(block) -> int | None:
    """The 1-based page a block starts on (the document model counts pages from 0); None when it does not say."""
    page = block.page if isinstance(block, Table) else next((r.page for r in block.runs if r.page is not None), None)
    return None if page is None else page + 1


def _cell(cell: Cell) -> dict:
    out: dict = {"text": "" if cell.continued else cell.text()}
    if cell.col_span != 1:
        out["colspan"] = cell.col_span
    if cell.row_span != 1:
        out["rowspan"] = cell.row_span
    if cell.continued:
        out["continued"] = True
    return out


def _document_table(block: Table, page: int | None) -> dict:
    first, *rest = block.rows
    header, column = [], 0
    for cell in first:
        header.append({"text": "" if cell.continued else cell.text(), "first": column,
                       "last": column + cell.col_span - 1, "tier": 0})
        column += cell.col_span
    return {"type": "table", "page": page, "header": header, "rows": [[_cell(c) for c in row] for row in rest]}


def _document_result(doc: Document, source: str, wanted: list[int] | None) -> tuple[dict, str]:
    kept, current = [], None
    for block in doc.blocks:
        page = _block_page(block)
        current = page if page is not None else current
        if isinstance(block, Table) and not block.rows:
            continue
        if not isinstance(block, Table) and not block.text():
            continue
        if wanted is None or current in wanted:
            kept.append((current, block))
    pages: list[dict] = []
    for page, block in kept:
        if not pages or pages[-1]["number"] != page:
            pages.append({"number": page, "blocks": []})
        if isinstance(block, Table):
            entry = _document_table(block, page)
        elif isinstance(block, Heading):
            entry = {"type": "heading", "level": block.level, "text": block.text()}
        else:
            entry = {"type": "paragraph", "text": block.text()}
        pages[-1]["blocks"].append(entry)
    shown = Document(doc.source, doc.sha256, doc.reader, [block for _, block in kept], doc.artefacts, doc.regions)
    result = {"version": FORMAT_VERSION, "source": source, "sha256": doc.sha256, "mode": "document",
              "reader": doc.reader, "pages": pages}
    return result, render_markdown(shown)


# -- the converters ---------------------------------------------------------------------------------------------------

def _converted_result(path: Path, wanted: list[int] | None) -> tuple[dict, str]:
    """The file read by a converter: its Markdown as the converter wrote it, and that Markdown read back into
    blocks for the JSON."""
    if wanted is not None:
        raise ConversionError(f"{path.name}: the converters do not say where a page ends, so pages cannot be chosen")
    markdown, backend = to_markdown(path)
    doc = read_markdown(markdown, source=path.name, reader=backend, sha256=content_hash(path))
    result, _ = _document_result(doc, path.name, None)
    result["mode"] = "convert"
    return result, markdown


# -- the page reader ---------------------------------------------------------------------------------------------------

def _table_boxes(table) -> list[Box]:
    boxes = [b for row in table.boxes for b in row if b is not None]
    if table.reading is not None:
        boxes += [cell.box for cell in table.reading.header if cell.box is not None]
    return boxes


def _inside(box: Box, outer: Box, slack: float = 0.05) -> bool:
    return (outer.x0 - slack <= box.x0 and box.x1 <= outer.x1 + slack
            and outer.top - slack <= box.top and box.bottom <= outer.bottom + slack)


def _table_block(table) -> dict:
    if table.reading is not None:
        header = [{"text": cell.text, "first": cell.first, "last": cell.last, "tier": cell.tier}
                  for cell in sorted(table.reading.header, key=lambda c: (c.tier, c.first))]
    else:
        header = [{"text": name, "first": k, "last": k, "tier": 0} for k, name in enumerate(table.columns)]
    out = {"type": "table", "page": table.page, "columns": list(table.columns), "header": header,
           "rows": [[{"text": text} for text in row] for row in table.rows]}
    if table.groups:
        out["groups"] = list(table.groups)
    if table.marks:
        out["marks"] = sorted(mark.name.lower() for mark in table.marks)
    return out


def _page_items(page, tables) -> list[tuple[float, int, dict, object]]:
    """The page's blocks with where each starts: its tables, then its lines of text outside every table's cells."""
    items: list[tuple[float, int, dict, object]] = []
    covered: list[Box] = []
    for table in tables:
        boxes = _table_boxes(table)
        covered += boxes
        top = min((b.top for b in boxes), default=0.0)
        items.append((top, 0, _table_block(table), table))
    words = [w for w in page.words if not any(_inside(w.box, box) for box in covered)]
    for row in baseline_rows(words):
        text = " ".join(w.text for w in row)
        items.append((min(w.box.top for w in row), 1, {"type": "paragraph", "text": text}, None))
    items.sort(key=lambda item: (item[0], item[1]))
    return items


def _model_of(items) -> list:
    """The blocks of the document model that render as Markdown what `items` say."""
    blocks: list = []
    for _, _, block, table in items:
        if table is None:
            blocks.append(Paragraph([Run(block["text"])]))
        else:
            rows = [[Cell([Run(name)]) for name in table.columns]]
            rows += [[Cell([Run(text)]) for text in row] for row in table.rows]
            blocks.append(Table(rows, table.page))
    return blocks


def _tables_result(path: Path, wanted: list[int] | None, layout: PageLayout | None) -> tuple[dict, str]:
    try:
        data = path.read_bytes()
        doc: PdfDocument = read_pdf(data, _NO_LIMIT, wanted)
    except (PdfUnreadable, OSError) as exc:
        raise ConversionError(f"{path.name}: not a readable PDF ({exc})") from exc
    if not doc.pages:           # no page asked for exists: nothing is read, as in document mode
        return {"version": FORMAT_VERSION, "source": path.name, "sha256": content_hash(path), "mode": "tables",
                "reader": "tables", "pages": []}, ""
    if not any(page.words for page in doc.pages):
        raise ConversionError(f"{path.name}: the pages have no text layer (a scan needs OCR, which this does not do)")
    tables = read_body_tables(doc, layout, layers=LAYERS | Layer.BODY)
    pages, markdown = [], []
    for page in doc.pages:
        items = _page_items(page, [t for t in tables if t.page == page.number])
        pages.append({"number": page.number, "blocks": [block for _, _, block, _ in items]})
        text = render_markdown(Document(path.name, "", "tables", _model_of(items)))
        markdown.append(f"<!-- page {page.number} -->\n{text.lstrip(chr(10))}")
    result = {"version": FORMAT_VERSION, "source": path.name, "sha256": content_hash(path), "mode": "tables",
              "reader": "tables", "pages": pages}
    return result, "\n".join(markdown)
