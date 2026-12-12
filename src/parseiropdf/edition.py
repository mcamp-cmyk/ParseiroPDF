"""A document's title and edition, as the file and its cover state them."""
from __future__ import annotations

import datetime
import re
from pathlib import Path

from .sections import _headings

# The cover and its revision table come first: an edition is read from these lines only, so that a version a later
# page quotes ("as of version 1.0 ...") is not taken for the document's.
EDITION_LINES = 200

_MONTHS = ("january", "february", "march", "april", "may", "june", "july", "august", "september", "october",
           "november", "december")
_MONTH = "(" + "|".join(_MONTHS) + ")"
_VERSION = re.compile(r"\b(?:release\s+(\d+)\s+)?(version):?\s+(\d+(?:\.\d+)*)\b", re.IGNORECASE)
_DAY_MONTH = re.compile(r"\b(\d{1,2})\s+" + _MONTH + r"\s+(\d{4})\b", re.IGNORECASE)
_MONTH_DAY = re.compile(r"\b" + _MONTH + r"\s+(\d{1,2}),\s+(\d{4})\b", re.IGNORECASE)
# Table rules, emphasis and heading marks between the words.
_MARKUP = re.compile(r"[|*#`]+")


def title_of(path, markdown: str, *, headings: bool = True) -> str | None:
    """The PDF's own title (its document information's Title) when it has one, else (with `headings`) the
    Markdown's first heading outside a code fence; None when neither says."""
    path = Path(path)
    with open(path, "rb") as f:
        is_pdf = f.read(5) == b"%PDF-"
    if is_pdf:
        title = _pdf_title(path)
        if title:
            return title
    if not headings:
        return None
    found = _headings(markdown.splitlines(keepends=True))
    return next((text for _, (_, text) in sorted(found.items()) if text), None)


def _pdf_title(path: Path) -> str:
    import pypdfium2 as pdfium

    from .pdf.pdfium import PDFIUM_LOCK

    with PDFIUM_LOCK:
        try:
            pdf = pdfium.PdfDocument(str(path))
        except pdfium.PdfiumError:
            return ""
        try:
            return " ".join(pdf.get_metadata_value("Title").split())
        finally:
            pdf.close()


def edition_of(markdown: str) -> dict | None:
    """{"version", "release", "date"} as the first EDITION_LINES lines state them, each key only when found ("date"
    in ISO form); None when they state none."""
    found: dict = {}
    for line in markdown.splitlines()[:EDITION_LINES]:
        line = " ".join(_MARKUP.sub(" ", line).split())
        version = None if "version" in found else _version(line)
        if version:
            release, found["version"] = version
            if release:
                found["release"] = release
        if "date" not in found:
            date = _date(line)
            if date:
                found["date"] = date
        if "version" in found and "date" in found:
            break
    return found or None


def _version(line: str) -> tuple[str | None, str] | None:
    """(release, version) where the line states its own edition: "Release 3 Version 2", a line opening with
    "Version 2.3", or a capitalised "Version 2.3" further in. A lower-case "version" in running text is another
    thing's ("Python version 3.11"), and a whole number is a version only after a release or opening the line."""
    for match in _VERSION.finditer(line):
        release, word, number = match.groups()
        label = bool(release) or match.start() == 0
        if (label or word[0].isupper()) and (label or "." in number):
            return release, number
    return None


def _date(line: str) -> str | None:
    for pattern, order in ((_DAY_MONTH, (1, 2, 3)), (_MONTH_DAY, (2, 1, 3))):
        for match in pattern.finditer(line):
            day, month, year = (match.group(k) for k in order)
            try:
                return datetime.date(int(year), _MONTHS.index(month.lower()) + 1, int(day)).isoformat()
            except ValueError:          # 31 February: no date
                continue
    return None
