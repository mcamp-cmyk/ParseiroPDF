"""Character accounting: every character a page holds is somewhere in the model.

A reader can lose text without failing: a tag-tree reader that cannot reach a
table's elements from the tree's root drops its rows, and a benchmark that
counts wrong rows still passes. Accounting compares, page by page, the
characters the document has with the characters of the model's runs (kept,
deleted, inserted and page furniture alike), so a reading that loses or
invents text fails.

Whitespace is not counted (readers decide spacing). Characters drawn under an
ActualText span are not counted either: the span's text replaces them, and
is counted instead, the structure tree's spans against the model's
ActualText runs (a document that draws its words as outlines has no
characters to count there).
"""
from __future__ import annotations

import collections
import ctypes
from pathlib import Path

from ..pdf.pdfium import holding_pdfium_lock
from .flags import Flag
from .model import Cell, Document, Heading, Paragraph, Table


def model_runs(doc: Document):
    """Every run of a model: blocks in order, then page furniture."""
    for block in doc.blocks:
        if isinstance(block, Table):
            for row in block.rows:
                for cell in row:
                    yield from cell.runs
        elif isinstance(block, (Heading, Paragraph)):
            yield from block.runs
    yield from doc.artefacts


def _chars(text: str) -> list[str]:
    return [c for c in text if not c.isspace()]


@holding_pdfium_lock
def account_pdf(doc: Document, path: Path) -> list[Flag]:
    import pypdfium2 as pdfium
    import pypdfium2.raw as raw

    from ..pdf.symbols import pdfium_font, symbol_char, utf16_chars

    by_page: dict[int, collections.Counter] = collections.defaultdict(collections.Counter)
    actual_boxes: dict[int, list] = collections.defaultdict(list)
    for run in model_runs(doc):
        if run.actual:
            if run.page is not None and run.bbox is not None:
                actual_boxes[run.page].append(run.bbox)
            continue
        if run.page is not None:
            by_page[run.page].update(_chars(run.text))
        elif run.text.strip():
            by_page[-1].update(_chars(run.text))

    flags: list[Flag] = []
    pdf = pdfium.PdfDocument(str(path))
    l, r, b, t = (ctypes.c_double() for _ in range(4))
    try:
        for index in range(len(pdf)):
            page = pdf[index]
            textpage = page.get_textpage()
            want = by_page.get(index, collections.Counter())
            missing: list[tuple[int, str]] = []
            counted = 0     # position among the characters counted, for grouping
            try:
                count = raw.FPDFText_CountChars(textpage.raw)
                codes = [raw.FPDFText_GetUnicode(textpage.raw, i) for i in range(count)]
                text = utf16_chars(codes)
                for i, cp in enumerate(codes):
                    if raw.FPDFText_IsGenerated(textpage.raw, i) == 1 or not text[i]:
                        continue
                    # U+0002 is the hyphen Word draws where it broke a word.
                    ch = "-" if cp == 0x02 else text[i] if cp not in (0x0D, 0x0A, 0xFFFE) else " "
                    if 0xF000 <= cp <= 0xF0FF:      # an icon, as the readers read it
                        ch = symbol_char(cp, pdfium_font(textpage, i))
                    if ch.isspace():
                        continue
                    if actual_boxes.get(index):
                        raw.FPDFText_GetCharBox(textpage.raw, i, l, r, b, t)
                        x, y = (l.value + r.value) / 2, (b.value + t.value) / 2
                        if any(x0 - 0.5 <= x <= x1 + 0.5 and y0 - 0.5 <= y <= y1 + 0.5
                               for x0, y0, x1, y1 in actual_boxes[index]):
                            continue
                    counted += 1
                    if want[ch] > 0:
                        want[ch] -= 1
                    else:
                        missing.append((counted, ch))
            finally:
                textpage.close()
                page.close()
            flags.extend(_grouped(doc.source, index, missing))
            extra = +want
            if extra:
                flags.append(Flag("accounting-extra", doc.source, index,
                                  f"{sum(extra.values())} characters in the model are not on the page",
                                  "".join(sorted(extra.elements()))[:200]))
    finally:
        pdf.close()
    if by_page.get(-1):
        flags.append(Flag("accounting-extra", doc.source, None,
                          "characters in the model belong to no page",
                          "".join(sorted(by_page[-1].elements()))[:200]))
    return flags + _account_actual_text(doc, path)


def _account_actual_text(doc: Document, path: Path) -> list[Flag]:
    """The structure tree's ActualText against the model's ActualText runs."""
    from ..ingestion.tagged_pdf import actual_texts

    spans = actual_texts(path)
    if not spans:
        return []
    tree = collections.Counter(c for _, text in spans for c in _chars(text))
    model = collections.Counter(c for run in model_runs(doc) if run.actual for c in _chars(run.text))
    flags = []
    missing, extra = tree - model, model - tree
    if missing:
        page = next((p for p, text in spans if set(_chars(text)) & set(missing)), None)
        flags.append(Flag("accounting", doc.source, page,
                          f"{sum(missing.values())} characters of the structure tree's "
                          f"ActualText are not in the model",
                          "".join(sorted(missing.elements()))[:200]))
    if extra:
        flags.append(Flag("accounting-extra", doc.source, None,
                          f"{sum(extra.values())} ActualText characters in the model are not "
                          f"in the structure tree", "".join(sorted(extra.elements()))[:200]))
    return flags


def _grouped(source: str, page: int, missing: list[tuple[int, str]]) -> list[Flag]:
    """Contiguous missing characters as one flag each."""
    flags, group, last = [], [], None
    for index, ch in missing:
        if last is not None and index != last + 1 and group:
            flags.append(group)
            group = []
        group.append(ch)
        last = index
    if group:
        flags.append(group)
    return [Flag("accounting", source, page, f"{len(g)} characters on the page are not in the model",
                 "".join(g)[:200]) for g in flags]


_W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
_FALLBACK = "{http://schemas.openxmlformats.org/markup-compatibility/2006}Fallback"


def account_docx(doc: Document, path: Path) -> list[Flag]:
    """Every character of the body's text (w:t, and tracked deletions'
    w:delText) is in the model. Fallback copies (mc:Fallback) are not text of
    their own."""
    import zipfile

    from lxml import etree

    with zipfile.ZipFile(path) as z:
        root = etree.fromstring(z.read("word/document.xml"))
    texts: list[str] = []

    def walk(el):
        for child in el:
            if child.tag == _FALLBACK:
                continue
            if child.tag in (_W + "t", _W + "delText") and child.text:
                texts.append(child.text)
            walk(child)

    walk(root.find(_W + "body"))
    want = collections.Counter(c for run in model_runs(doc) for c in _chars(run.text))
    missing: list[tuple[int, str]] = []
    counted = 0
    for text in texts:
        for ch in _chars(text):
            counted += 1
            if want[ch] > 0:
                want[ch] -= 1
            else:
                missing.append((counted, ch))
    flags = _grouped(doc.source, None, missing)
    extra = +want
    if extra:
        flags.append(Flag("accounting-extra", doc.source, None,
                          f"{sum(extra.values())} characters in the model are not in the document",
                          "".join(sorted(extra.elements()))[:200]))
    return flags
