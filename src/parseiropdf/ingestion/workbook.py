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
    its rows, the empty rows and columns around the values cut. A formula gives the value the workbook stores for
    it, or its formula where it stores none (a workbook a program wrote); a merged range its text in its first
    cell."""
    import openpyxl

    path = Path(path)
    try:
        book = openpyxl.load_workbook(path, data_only=True)
    except Exception as exc:                                    # noqa: BLE001 -- openpyxl raises many types
        raise ConversionError(f"{path.name}: not a readable workbook ({exc})") from exc
    blocks: list = []
    formulas = None             # the workbook as written, loaded once a cell stores no value
    try:
        for sheet in book.worksheets:
            rows = []
            for r, row in enumerate(sheet.iter_rows(values_only=True), start=1):
                texts = []
                for c, value in enumerate(row, start=1):
                    if value is None:
                        formulas = formulas or openpyxl.load_workbook(path)
                        written = formulas[sheet.title].cell(r, c).value
                        value = written if isinstance(written, str) and written.startswith("=") else None
                    texts.append(_text(value))
                rows.append(texts)
            while rows and not any(rows[-1]):
                rows.pop()
            while rows and not any(rows[0]):
                rows.pop(0)
            width = max((max((k + 1 for k, v in enumerate(row) if v), default=0) for row in rows), default=0)
            if not width:
                continue
            first = min(next(k for k, v in enumerate(row) if v) for row in rows if any(row))
            blocks.append(Heading(2, [Run(sheet.title)]))
            blocks.append(Table([[Cell([Run(v)] if v else []) for v in (row + [""] * (width - len(row)))[first:width]]
                                 for row in rows]))
    finally:
        book.close()
        if formulas is not None:
            formulas.close()
    return Document(source=source or path.name, sha256=content_hash(path), reader="workbook", blocks=blocks)
