"""Excel workbooks (.xlsx) read as tables: one per sheet, under a heading with the sheet's name."""
from __future__ import annotations

import datetime
from pathlib import Path

from ..docmodel.model import Cell, Document, Heading, Run, Table
from .convert import ConversionError, content_hash


def _text(value) -> str:
    """A cell's value as text: none is empty, a time of midnight is its day, padding is trimmed."""
    if value is None:
        return ""
    if isinstance(value, datetime.datetime) and value.time() == datetime.time():
        return value.date().isoformat()
    if isinstance(value, datetime.date):
        return value.isoformat(sep=" ") if isinstance(value, datetime.datetime) else value.isoformat()
    return str(value).strip()


def read_workbook(path: Path, *, source: str | None = None) -> Document:
    """The workbook at `path`: for each sheet with a value, a Heading (level 2, the sheet's name) and a Table of
    its rows, the empty rows and columns after the last value cut. A formula gives the value the workbook stores
    for it; a merged range its text in its first cell."""
    import openpyxl

    path = Path(path)
    try:
        book = openpyxl.load_workbook(path, data_only=True)
    except Exception as exc:                                    # noqa: BLE001 -- openpyxl raises many types
        raise ConversionError(f"{path.name}: not a readable workbook ({exc})") from exc
    blocks: list = []
    try:
        for sheet in book.worksheets:
            rows = [[_text(v) for v in row] for row in sheet.iter_rows(values_only=True)]
            while rows and not any(rows[-1]):
                rows.pop()
            width = max((max((k + 1 for k, v in enumerate(row) if v), default=0) for row in rows), default=0)
            if not width:
                continue
            blocks.append(Heading(2, [Run(sheet.title)]))
            blocks.append(Table([[Cell([Run(v)] if v else []) for v in row[:width] + [""] * (width - len(row))]
                                 for row in rows]))
    finally:
        book.close()
    return Document(source=source or path.name, sha256=content_hash(path), reader="workbook", blocks=blocks)
