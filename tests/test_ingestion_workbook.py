"""Excel workbooks read as tables (ingestion/workbook.py), one per sheet, on workbooks the tests write."""
import datetime

import openpyxl
import pytest

from parseiropdf import ConversionError, convert, parse
from parseiropdf.docmodel.model import Heading, Table
from parseiropdf.ingestion.workbook import read_workbook


def _shape(doc):
    return [(b.level, b.text()) if isinstance(b, Heading) else [[c.text() for c in row] for row in b.rows]
            for b in doc.blocks]


def _book(tmp_path, sheets: dict, name="book.xlsx"):
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    for title, rows in sheets.items():
        ws = wb.create_sheet(title)
        for row in rows:
            ws.append(row)
    path = tmp_path / name
    wb.save(path)
    return path


def test_each_sheet_is_a_heading_and_a_table_in_sheet_order(tmp_path):
    doc = read_workbook(_book(tmp_path, {"Stock": [["Item", "Qty"], ["Bolt", 4]], "Prices": [["Item", "Price"],
                                                                                            ["Bolt", 1.5]]}))
    assert doc.reader == "workbook" and doc.source == "book.xlsx"
    assert _shape(doc) == [(2, "Stock"), [["Item", "Qty"], ["Bolt", "4"]],
                           (2, "Prices"), [["Item", "Price"], ["Bolt", "1.5"]]]


def test_an_empty_sheet_is_left_out_and_trailing_empty_rows_and_columns_are_cut(tmp_path):
    path = _book(tmp_path, {"Empty": [], "Data": [[" Item ", "Qty", None], ["Nut", None, None], [None, None, None]]})
    assert _shape(read_workbook(path)) == [(2, "Data"), [["Item", "Qty"], ["Nut", ""]]]


def test_a_formula_gives_its_value_a_merged_range_its_first_cell_and_a_date_its_day(tmp_path):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Sheet"
    ws.append(["Label", "Other", "When", "At"])
    ws.append(["Wide", None, datetime.datetime(2026, 12, 11), datetime.datetime(2026, 12, 11, 9, 30)])
    ws.merge_cells("A2:B2")
    ws["E1"] = "Sum"
    ws["E2"] = "=1+2"
    path = tmp_path / "f.xlsx"
    wb.save(path)
    # openpyxl writes a formula with an empty cached value: store one, as a spreadsheet application would.
    import zipfile
    with zipfile.ZipFile(path) as z:
        parts = {n: z.read(n) for n in z.namelist()}
    sheet = "xl/worksheets/sheet1.xml"
    assert parts[sheet].count(b"<f>1+2</f><v></v>") == 1
    parts[sheet] = parts[sheet].replace(b"<f>1+2</f><v></v>", b"<f>1+2</f><v>3</v>")
    with zipfile.ZipFile(path, "w") as z:
        for n, data in parts.items():
            z.writestr(n, data)
    rows = _shape(read_workbook(path))[1]
    assert rows[1] == ["Wide", "", "2026-12-11", "2026-12-11 09:30:00", "3"]


def test_a_workbook_reads_in_document_mode_and_has_no_pages(tmp_path):
    path = _book(tmp_path, {"Stock": [["Item", "Qty"], ["Bolt", 4]]})
    result = parse(path)
    assert result["mode"] == "document" and result["reader"] == "workbook"
    assert result["pages"][0]["number"] is None
    assert "|Bolt|4|" in convert(path).splitlines()
    with pytest.raises(ConversionError, match="no pages"):
        parse(path, pages="1")
    with pytest.raises(ConversionError, match="reads PDFs"):
        parse(path, mode="tables")


def test_a_formula_with_no_stored_value_gives_its_formula(tmp_path):
    path = _book(tmp_path, {"Stock": [["Item", "Qty", "Double"], ["Bolt", 4, "=B2*2"]]})
    assert _shape(read_workbook(path)) == [(2, "Stock"), [["Item", "Qty", "Double"], ["Bolt", "4", "=B2*2"]]]


def test_leading_empty_rows_and_columns_are_cut(tmp_path):
    path = _book(tmp_path, {"Stock": [[None, None, None], [None, None, None], [None, "Item", "Qty"],
                                      [None, "Bolt", 4]]})
    assert _shape(read_workbook(path)) == [(2, "Stock"), [["Item", "Qty"], ["Bolt", "4"]]]


def test_a_workbook_has_no_title_from_its_sheet_names(tmp_path):
    assert "title" not in parse(_book(tmp_path, {"Stock": [["Item"], ["Bolt"]]}))
