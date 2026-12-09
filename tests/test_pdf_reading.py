"""The engines' contract and the switch in read_body_tables: with no layer
on, the reader reads as it always has; with the seam alone, it reads the same tables through the contract, and what
it gives through it is lossless. Generated reports with invented words (tests/pdfgen.py).
"""
from __future__ import annotations

import pytest

from parseiropdf.pdf import body_table
from parseiropdf.pdf.body_table import BodyTable, read_body_tables
from parseiropdf.pdf.document import Box, Word, read_pdf
from parseiropdf.pdf.reading import (ColumnRead, Engine, Evidence, HeaderCell, Layer, RowRead, Source, TableReading,
                                       as_body_table, names, table)
from tests.pdfgen import Cell, PdfSpec, body_table as set_table, report_page

COLUMNS = [(20, "Place"), (40, "Token"), (60, "Walker"), (150, "Tally")]
ROWS = [["1", "301", "Amber Quill", "12.5"], ["2", "302", "Basil Reed", "11.0"], ["3", "303", "Cedar Vale", "9.5"]]


def through_the_seam(doc, profile=None) -> list[BodyTable]:
    """`doc` read with no layer on and with the seam alone: the same tables, field by field, each read through the
    contract lossless (its columns are its header's names, and as_body_table gives it back). The tables read with no
    layer on."""
    off = read_body_tables(doc, profile, layers=Layer(0))
    on = read_body_tables(doc, profile, layers=Layer.SEAM)
    assert on == off
    for got, want in zip(on, off):
        assert [getattr(got, f) for f in ("page", "columns", "rows", "boxes", "unplaced", "groups")] == \
            [getattr(want, f) for f in ("page", "columns", "rows", "boxes", "unplaced", "groups")]
        reading = got.reading
        assert names(reading.header, len(reading.columns)) == got.columns
        assert as_body_table(reading) == got
    return off


def _readings(pdf: PdfSpec) -> list[TableReading]:
    doc = read_pdf(pdf.build())
    through_the_seam(doc)
    return [t.reading for t in read_body_tables(doc, layers=Layer.SEAM)]


def _page(pdf: PdfSpec):
    return report_page(pdf, body=False)


def _texts(part) -> list[list[str]]:
    return [[w.text for w in words] for words in part]


def test_a_header_read_from_its_words_gives_a_cell_of_its_own_words_over_each_column():
    pdf = PdfSpec()
    set_table(_page(pdf), COLUMNS, ROWS)
    [reading] = _readings(pdf)
    assert [c.name for c in reading.columns] == ["Place", "Token", "Walker", "Tally"]
    assert [(c.text, c.first, c.last, c.tier) for c in reading.header] == [
        ("Place", 0, 0, 0), ("Token", 1, 1, 0), ("Walker", 2, 2, 0), ("Tally", 3, 3, 0)]
    assert all(c.box is not None for c in reading.header)
    assert reading.source == Source(Engine.READER, Evidence.HEADER_WORDS)
    assert [[_texts(part) for part in row.parts] for row in reading.rows] == [
        [[["1"], ["301"], ["Amber", "Quill"], ["12.5"]]], [[["2"], ["302"], ["Basil", "Reed"], ["11.0"]]],
        [[["3"], ["303"], ["Cedar", "Vale"], ["9.5"]]]]
    assert reading.left_out == ()
    assert reading.columns[0].x0 == pytest.approx(20.0, abs=0.01)


def test_a_label_over_two_columns_is_one_cell_over_both_above_their_own():
    """A label set over two headings, read from its words: one cell over both, tier 0; each heading's own words
    a cell under it, tier 1; the names, the label first."""
    pdf = PdfSpec()
    columns = [(20, "Place"), (35, "Entry\nNumber"), (60, "Walker"), (110, "S1"), (122, "S2"), (134, "S3"),
               (160, "Final\nTally")]
    set_table(_page(pdf), columns, [["1", "201", "Amber Quill", "7", "8", "9", "24"]], header="centred",
              label=(124, "Stages"))
    [reading] = _readings(pdf)
    assert [c.name for c in reading.columns] == ["Place", "Entry Number", "Walker", "S1", "Stages S2", "Stages S3",
                                                 "Final Tally"]
    label = [c for c in reading.header if c.tier == 0 and c.first != c.last]
    assert [(c.text, c.first, c.last) for c in label] == [("Stages", 4, 5)]
    assert sorted((c.text, c.first, c.tier) for c in reading.header if c.first in (4, 5) and c.first == c.last) == [
        ("S2", 4, 1), ("S3", 5, 1)]


def test_a_header_drawn_as_a_band_of_cells_with_a_label_over_three_gives_a_cell_a_column_named_as_read():
    """A header drawn in a band, a label's cell over three numbered cells: read from the cells, which keep no words;
    a cell a column, its text the column's name."""
    pdf = PdfSpec()
    p = _page(pdf)
    p.text(112, 57.0, "Lap Spans", 9, bold=True)
    for x, word in ((20, "Place"), (35, "Walker"), (150, "Tally")):
        p.text(x, 59.0, word, 9, bold=True)
    for k in range(3):
        p.text(111 + 10 * k, 61.4, str(k + 1), 9, bold=True)
    for top, cells in ((67.0, ["1", "Amber Quill", "31.2", "30.8", "30.5", "92.5"]),
                       (72.6, ["2", "Basil Reed", "31.9", "31.1", "30.9", "93.9"])):
        for x, cell in zip((20, 35, 111, 121, 131, 150), cells):
            p.text(x, top, cell, 9)
    p.pieces(56.0, [18, 33, 108, 138, 175]).pieces(65.5, [18, 33, 108, 138, 175]).pieces(60.8, [108, 118, 128, 138])
    [reading] = _readings(pdf)
    titles = ["Place", "Walker", "Lap Spans 1", "Lap Spans 2", "Lap Spans 3", "Tally"]
    assert [c.name for c in reading.columns] == titles
    assert [(c.text, c.first, c.last, c.tier) for c in reading.header] == [
        (title, k, k, 0) for k, title in enumerate(titles)]
    # Each cell's box spans the words naming its column: the label over each of its three, with the column's
    # own number under it (the lattice engine finds the reader's header by them).
    assert [round(c.box.top, 1) for c in reading.header] == [59.0, 59.0, 57.0, 57.0, 57.0, 59.0]
    assert all(c.box.top < c.box.bottom for c in reading.header)
    assert reading.header[2].box.x0 == pytest.approx(111.0, abs=0.1)
    assert reading.source.evidence == Evidence.HEADER_BAND


def test_a_groups_heading_is_a_row_flagged_of_one_line_its_words_in_column_one():
    pdf = PdfSpec()
    p = _page(pdf)
    top = set_table(p, COLUMNS, [])
    p.text(20, top, "Northern Pool - First Round", 9, bold=True)
    for k, row in enumerate(ROWS[:2]):
        for (x, _), cell in zip(COLUMNS, row):
            p.text(x, top + 5.6 * (k + 1), cell, 9)
    [reading] = _readings(pdf)
    group, *rows = reading.rows
    assert group.group and not any(row.group for row in rows)
    assert [_texts(part) for part in group.parts] == [[["Northern", "Pool", "-", "First", "Round"], [], [], []]]
    assert as_body_table(reading).groups == (0,)


GRID_CELLS = [18, 40, 110, 150]
GRID_NAMES = ["Place", "Entry", "Tally"]


def test_a_record_ruled_on_three_lines_is_one_row_of_three_parts_in_order():
    """Records ruled off from each other in a drawn grid: a record of three printed lines is one row, its parts
    the three lines in order, joined in their columns."""
    pdf = PdfSpec()
    p = _page(pdf)
    top = 60.0
    p.pieces(top, GRID_CELLS).pieces(top + 5.0, GRID_CELLS)
    for x in GRID_CELLS[1:-1]:
        p.vline(x, top, top + 5.0)
    for x, name in zip(GRID_CELLS, GRID_NAMES):
        p.text(x + 1.5, top + 1.0, name, 9, bold=True)
    y = top + 5.0
    for record in ([["1", "Amber Fox", "10"]],
                   [["2", "Basil Crane", "11"], ["", "Clove Stream", ""], ["", "Dill Harbour", ""]]):
        for k, line in enumerate(record):
            for x, cell in zip(GRID_CELLS, line):
                if cell:
                    p.text(x + 1.5, y + 1.0 + 4.0 * k, cell, 9)
        y += 4.0 * len(record) + 0.6
        p.pieces(y, GRID_CELLS)
    p.vline(GRID_CELLS[0], top, y).vline(GRID_CELLS[-1], top, y)
    [reading] = _readings(pdf)
    one, three = reading.rows
    assert len(one.parts) == 1
    assert [_texts(part) for part in three.parts] == [[["2"], ["Basil", "Crane"], ["11"]], [[], ["Clove", "Stream"], []],
                                                      [[], ["Dill", "Harbour"], []]]
    assert Evidence.RULED in reading.source.evidence
    assert as_body_table(reading).rows == [["1", "Amber Fox", "10"], ["2", "Basil Crane Clove Stream Dill Harbour", "11"]]


def test_a_line_with_a_word_outside_every_column_is_left_out_with_its_words():
    pdf = PdfSpec()
    p = _page(pdf)
    y = set_table(p, COLUMNS, ROWS[:2])
    p.text(20, y, "3", 9).text(40, y, "303", 9).text(185, y, "Q", 9)
    p.text(20, y + 5.6, "4", 9).text(40, y + 5.6, "304", 9)
    [reading] = _readings(pdf)
    assert [[w.text for w in line] for line in reading.left_out] == [["3", "303", "Q"]]
    assert len(reading.rows) == 3 and as_body_table(reading).unplaced == 1


def _side(p, cells, rows) -> None:
    top = 62.0
    p.pieces(top, cells).pieces(top + 5.0, cells)
    for x, name in zip(cells, ["Place", "Walker", "Mark", "Tally"]):
        p.text(x + 1.5, top + 1.0, name, 9, bold=True)
    for k, row in enumerate(rows):
        for x, cell in zip(cells, row):
            p.text(x + 1.5, top + 6.0 + 5.0 * k, cell, 9)
    bottom = top + 5.0 + 5.0 * len(rows)
    p.line(cells[0], bottom, cells[-1])
    for x in cells[1:-1]:
        p.vline(x, top, top + 5.0)
    p.vline(cells[0], top, bottom).vline(cells[-1], top, bottom)


def test_two_tables_set_side_by_side_are_two_readings_each_read_on_its_side():
    pdf = PdfSpec()
    p = _page(pdf)
    _side(p, [18, 32, 66, 82, 100], [["1", "Ash Walker", "QQA", "12.5"], ["2", "Birch Stone", "QQB", "11.0"]])
    _side(p, [106, 120, 154, 170, 188], [["3", "Dale Moor", "QQD", "9.0"], ["4", "Elm Grove", "QQE", "8.5"]])
    left, right = _readings(pdf)
    assert left.source.evidence == right.source.evidence == Evidence.HEADER_BAND | Evidence.SIDE
    assert as_body_table(left).rows[0] == ["1", "Ash Walker", "QQA", "12.5"]
    assert as_body_table(right).rows[0] == ["3", "Dale Moor", "QQD", "9.0"]


def _word(text: str, x0: float, top: float = 50.0) -> Word:
    return Word(text, Box(x0, top, x0 + 5.0, top + 3.0), "ArialMT", 9.0, False)


def test_names_take_the_cells_over_each_column_the_upper_tier_first():
    header = [HeaderCell("Low", None, 0, 0, 1), HeaderCell("Lone", None, 2, 2, 0), HeaderCell("Top", None, 0, 1, 0),
              HeaderCell("Right", None, 1, 1, 1), HeaderCell(str(), None, 2, 2, 1)]
    assert names(header, 3) == ["Top Low", "Top Right", "Lone"]


def test_a_cell_is_its_parts_in_order_each_left_to_right_joined_by_a_space_its_box_their_union():
    a, b, c, d = _word("Bb", 30.0), _word("Aa", 20.0), _word("Cc", 20.0, 55.0), _word("Ee", 60.0, 55.0)
    reading = table(4, [(18.0, 40.0), (40.0, 80.0)], [HeaderCell("One", None, 0, 0, 0), HeaderCell("Two", None, 1, 1, 0)],
                    [RowRead((((a, b), ()), ((c,), (d,)))), RowRead((((), ()),), group=True)], [(d,), (a, c)],
                    Source(Engine.READER, Evidence.HEADER_WORDS))
    assert reading.columns == (ColumnRead("One", 18.0, 40.0), ColumnRead("Two", 40.0, 80.0))
    got = as_body_table(reading)
    assert (got.page, got.columns, got.rows, got.unplaced, got.groups) == (
        4, ["One", "Two"], [["Aa Bb Cc", "Ee"], [str(), str()]], 2, (1,))
    assert got.boxes[0] == [Box(20.0, 50.0, 35.0, 58.0), d.box] and got.boxes[1] == [None, None]
    assert got.reading is reading


def test_with_no_layer_on_the_reader_never_reads_through_the_contract(monkeypatch):
    """With no layer on, read_body_tables reads as it always has, and never makes a table of a reading. Switched on,
    every table is made of its reading. The module's default, LAYERS, is the lattice, the columns
    engine, the records pass and the witness."""
    pdf = PdfSpec()
    set_table(_page(pdf), COLUMNS, ROWS)
    doc = read_pdf(pdf.build())
    assert body_table.LAYERS == Layer.LATTICE | Layer.COLUMNS | Layer.RECORDS | Layer.WITNESS
    monkeypatch.setattr(body_table, "LAYERS", Layer(0))
    made = []

    def counted(reading):
        made.append(reading)
        return as_body_table(reading)
    monkeypatch.setattr(body_table, "as_body_table", counted)
    [off] = read_body_tables(doc)
    assert made == [] and off.reading is None
    monkeypatch.setattr(body_table, "LAYERS", Layer.SEAM)
    [on] = read_body_tables(doc)
    assert len(made) == 1 and on.reading is made[0] and on == off
    [given] = read_body_tables(doc, layers=Layer(0))
    assert given.reading is None


def test_a_table_read_with_a_cell_set_lower_and_a_bold_cell_is_the_same_through_the_seam():
    pdf = PdfSpec()
    set_table(_page(pdf), COLUMNS, [["1", Cell("301", dy=0.4), "Amber Quill", Cell("12.5", bold=True)]] + ROWS[1:])
    _readings(pdf)
