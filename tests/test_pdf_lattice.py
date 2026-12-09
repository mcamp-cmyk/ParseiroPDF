"""The lattice engine: a table read from the grid it is drawn in, its header
from the grid's top rows, its records from the rulings and the content stream's order (Word.seq), in place
of the reader's tables whose header its grids hold. Generated reports with invented words (tests/pdfgen.py): each
page draws its grids in pieces, a piece per box side, and writes its words in the order a case asks.
"""
from __future__ import annotations

import dataclasses

import pytest

from parseiropdf.pdf import body_table, lattice
from parseiropdf.pdf.body_table import read_body_tables
from parseiropdf.pdf.document import read_pdf
from parseiropdf.pdf.lattice import Cell, grids, lattice_engine, replace
from parseiropdf.pdf.reading import (Engine, Evidence, HeaderCell, Layer, RowRead, Source, as_body_table, names,
                                       table)
from tests.pdfgen import PdfSpec, report_page

XS = [20, 45, 110, 150]                 # three columns
TOP = 60.0
PITCH = 5.0


def _page(pdf: PdfSpec):
    return report_page(pdf, body=False)


def rule(p, xs, ys, *, missing=(), white=()):
    """A grid drawn in pieces: a horizontal piece along each box's top and bottom, an upright one along each box's
    sides; ("h", j, i) in `missing` leaves out the piece at level ys[j] over band i, ("v", i, j) the one at xs[i]
    over band j; those in `white` are drawn in white."""
    for j, y in enumerate(ys):
        for i in range(len(xs) - 1):
            if ("h", j, i) not in missing:
                p.line(xs[i], y, xs[i + 1], grey=1 if ("h", j, i) in white else 0)
    for i, x in enumerate(xs):
        for j in range(len(ys) - 1):
            if ("v", i, j) not in missing:
                p.vline(x, ys[j], ys[j + 1], grey=1 if ("v", i, j) in white else 0)


def write(p, xs, ys, rows, bold=(0,), dy=1.0):
    """Each row's cells in its band, line by line, each 1.5 mm right of its cell's left side; rows in `bold` bold."""
    for j, row in enumerate(rows):
        for i, text in enumerate(row):
            if text:
                p.text(xs[i] + 1.5, ys[j] + dy, text, 9, bold=j in bold)


def levels(n: int, top: float = TOP, pitch: float = PITCH) -> list[float]:
    return [top + pitch * k for k in range(n + 1)]


def read(pdf: PdfSpec, layers=Layer.LATTICE):
    return read_body_tables(read_pdf(pdf.build()), layers=layers)


def body(pdf: PdfSpec):
    page = read_pdf(pdf.build()).pages[0]
    return page, body_table._body_lines(page, None)


HEADER = ["Place", "Walker", "Tally"]
ROWS = [["1", "Amber Quill", "12.5"], ["2", "Basil Reed", "11.0"], ["3", "Cedar Vale", "9.5"]]


def ruled_table(rows=ROWS, header=HEADER):
    pdf = PdfSpec()
    p = _page(pdf)
    ys = levels(len(rows) + 1)
    rule(p, XS, ys)
    write(p, XS, ys, [header] + rows)
    return pdf


# -- the grid ------------------------------------------------------------------------------------------------------

def test_a_grid_is_its_crossing_rulings_its_cells_the_smallest_boxes_ruled_on_four_sides():
    pdf = PdfSpec()
    p = pdf.page()
    rule(p, XS, levels(3))
    rule(p, [20, 60, 100], levels(2, top=150))                      # another grid, touching none
    [first, second] = grids(read_pdf(pdf.build()).pages[0])
    assert [round(x, 1) for x in first.xs] == XS and [round(y, 1) for y in first.ys] == levels(3)
    assert len(first.cells) == 9 and len(second.cells) == 4
    assert (first.box.x0, first.box.top, first.box.x1, first.box.bottom) == pytest.approx((20, 60, 150, 75), abs=0.2)


def test_boxes_with_no_side_drawn_between_them_are_one_cell():
    pdf = PdfSpec()
    p = pdf.page()
    rule(p, XS, levels(3), missing={("v", 1, 1), ("h", 2, 2)})
    [grid] = grids(read_pdf(pdf.build()).pages[0])
    assert len(grid.cells) == 7
    assert Cell(0, 1, 1, 1) in grid.cells and Cell(2, 2, 1, 2) in grid.cells


def test_a_box_open_to_the_grids_outside_is_no_cell():
    pdf = PdfSpec()
    p = pdf.page()
    rule(p, XS, levels(3), missing={("h", 0, 2)})
    [grid] = grids(read_pdf(pdf.build()).pages[0])
    assert len(grid.cells) == 8 and Cell(2, 2, 0, 0) not in grid.cells


@pytest.mark.parametrize("middle", ["white", "dotted"])
def test_a_ruling_drawn_in_white_or_in_dots_is_no_side(middle):
    pdf = PdfSpec()
    p = pdf.page()
    xs, ys = [20, 80, 140], levels(2)
    rule(p, xs, ys, missing={("v", 1, 0), ("v", 1, 1)})
    if middle == "white":
        p.vline(80, ys[0], ys[-1], grey=1)
    else:
        p.dots(80, ys[0], [0.6 * k for k in range(17)], vertical=True)
    [grid] = grids(read_pdf(pdf.build()).pages[0])
    assert len(grid.xs) == 2 and len(grid.cells) == 2


def test_a_shade_inside_a_grid_draws_no_side():
    """A light fill over part of a cell, as a producer shades a time: an area, its edges no rulings."""
    pdf = PdfSpec()
    p = pdf.page()
    p.fill(60, 61, 100, 69, grey=0.85)
    rule(p, XS, levels(2))
    [grid] = grids(read_pdf(pdf.build()).pages[0])
    assert len(grid.xs) == 4 and len(grid.ys) == 3 and len(grid.cells) == 6


# -- a grid read as a table ----------------------------------------------------------------------------------------

def test_a_ruled_table_is_read_from_its_grid_instead_of_the_readers():
    [t] = read(ruled_table())
    assert t.reading.source == Source(Engine.LATTICE, Evidence.GRID)
    assert t.columns == HEADER and t.rows == ROWS
    assert [len(r.parts) for r in t.reading.rows] == [1, 1, 1]
    assert t.reading.columns[0].x0 == pytest.approx(20, abs=0.2)
    assert t.reading.columns[-1].x1 == pytest.approx(150, abs=0.2)
    [off] = read(ruled_table(), layers=Layer(0))
    assert (off.columns, off.rows) == (HEADER, ROWS) and off.reading is None


def test_inside_the_grid_a_bold_line_filling_every_column_is_a_row():
    """Six walkers between two rulings drawn across the grid, then a total set in bold in a ruled row of its own: the
    reader reads the rulings as parting sections and takes the total for a new table's header; in its grid it is a
    row, whatever its weight, and the six lines, written in turn, are six rows."""
    walkers = [[str(k), f"Walker {k}", f"{k}.0"] for k in range(1, 7)]
    pdf = PdfSpec()
    p = _page(pdf)
    ys = [TOP, TOP + 5, TOP + 5 + 6 * 4.5, TOP + 10 + 6 * 4.5]
    rule(p, XS, ys)
    write(p, XS, ys[:1], [HEADER])
    for k, row in enumerate(walkers):
        for i, text in enumerate(row):
            p.text(XS[i] + 1.5, ys[1] + 0.8 + 4.5 * k, text, 9)
    write(p, XS, ys[2:], [["Sum", "Six walkers", "21.0"]])
    assert len(read(pdf, layers=Layer.SEAM)) == 2
    [t] = read(pdf)
    assert t.rows == walkers + [["Sum", "Six walkers", "21.0"]]


def _two_line_band(order: str, *, lower=("", "Dora Pike", "8.0"), parts=False):
    """A ruled table whose second record's band holds two printed lines, the rulings all drawn across: its first line
    ["2", "Basil Reed", "11.0"] and its second `lower`, written in `order`: "cells" (a record cell by cell, each
    cell's lines in turn), "lines" (line by line), or "columns" (the whole table column by column)."""
    pdf = PdfSpec()
    p = _page(pdf)
    ys = [TOP + k for k in (0, 5, 10, 19, 24)]
    rule(p, XS, ys)
    upper = ["2", "Basil Reed", "11.0"]
    grid = [[(HEADER[i], ys[0] + 1, True) for i in range(3)], [(ROWS[0][i], ys[1] + 1, False) for i in range(3)],
            [(upper[i], ys[2] + 1, False) for i in range(3)], [(lower[i], ys[2] + 5, False) for i in range(3)],
            [(ROWS[2][i], ys[3] + 1, False) for i in range(3)]]
    if order == "cells":
        seq = [(r, i) for r in (0, 1) for i in range(3)] + [(r, i) for i in range(3) for r in (2, 3)] + \
            [(4, i) for i in range(3)]
    elif order == "lines":
        seq = [(r, i) for r in range(5) for i in range(3)]
    else:
        seq = [(r, i) for i in range(3) for r in range(5)]
    for r, i in seq:
        text, top, bold = grid[r][i]
        if text:
            p.text(XS[i] + 1.5, top, text, 9, bold=bold)
    return pdf


def test_lines_of_a_band_the_stream_interleaves_are_one_record():
    """A record written cell by cell, each cell's two lines in turn: one row of two parts."""
    [t] = read(_two_line_band("cells"))
    assert t.rows == [ROWS[0], ["2", "Basil Reed Dora Pike", "11.0 8.0"], ROWS[2]]
    assert len(t.reading.rows[1].parts) == 2


def test_lines_of_a_band_written_in_turn_keep_the_readers_reading():
    """The same band written line by line: a producer writes a record's lines in turn when they are rows of its own
    table under one ruling (a match's two sides), as when they are records of a group, so the order shows
    neither, and the reader's reading stays (here one record, as RECORD_LINES has it)."""
    pdf = _two_line_band("lines")
    [reader] = read(pdf, layers=Layer.SEAM)
    [t] = read(pdf)
    assert t.rows == reader.rows == [ROWS[0], ["2", "Basil Reed Dora Pike", "11.0 8.0"], ROWS[2]]


def test_where_both_orders_agree_the_readers_reading_stays():
    """The lower line holds a word only in the upper line's last cell: written cell by cell or line by line, the stream
    is the same, so it shows nothing, and the reader's reading (one record) stays."""
    [t] = read(_two_line_band("lines", lower=("", "", "8.0")))
    assert t.rows == [ROWS[0], ["2", "Basil Reed", "11.0 8.0"], ROWS[2]]


def test_a_grid_written_by_columns_shows_nothing_by_its_order():
    """Written column by column, lines parted by a ruling are interleaved too: the order shows no record, and the
    reader's reading of the band stays, whatever the band's own lines show."""
    pdf = _two_line_band("columns")
    [reader] = read(pdf, layers=Layer.SEAM)
    [t] = read(pdf)
    assert t.rows == reader.rows


def test_with_no_place_in_the_stream_the_readers_reading_stays(monkeypatch):
    page, lines = body(_two_line_band("lines"))
    for line in lines:
        line.words = [dataclasses.replace(w, seq=-1) for w in line.words]
    readings = body_table.reader_engine(page, lines)
    [t] = replace(page, lines, readings)
    assert t.source.engine is Engine.LATTICE
    assert [len(r.parts) for r in t.rows] == [len(r.parts) for r in readings[0].rows]


def test_a_ruling_over_part_of_the_cells_shows_records():
    """A group's name in one cell beside its two members, each ruled off from the next over the members' columns only:
    the rulings show records, and a band's two lines, written line by line, are one record."""
    pdf = PdfSpec()
    p = _page(pdf)
    ys = [TOP, TOP + 5, TOP + 14, TOP + 19, TOP + 24]
    rule(p, XS, ys, missing={("h", 3, 0)})
    write(p, XS, ys, [HEADER])
    for top, row in ((ys[1] + 1, ["1", "Amber Quill", "12.5"]), (ys[1] + 5, ["", "Elm Row", "3.5"]),
                     (ys[2] + 1, ["Pair", "Basil Reed", "11.0"]), (ys[3] + 1, ["", "Cedar Vale", "9.5"])):
        for i, text in enumerate(row):
            if text:
                p.text(XS[i] + 1.5, top, text, 9)
    [t] = read(pdf)
    assert t.rows == [["1", "Amber Quill Elm Row", "12.5 3.5"], ["Pair", "Basil Reed", "11.0"],
                      ["", "Cedar Vale", "9.5"]]


def test_a_ruling_drawn_only_where_neither_line_has_a_word_parts_nothing():
    """two lines are one record when no ruling is drawn between them over a column where either has a word."""
    pdf = PdfSpec()
    p = _page(pdf)
    ys = levels(4)
    rule(p, XS, ys, missing={("h", 2, 1), ("h", 2, 2)})
    write(p, XS, ys, [HEADER, ["", "Amber Quill", "12.5"], ["", "Elm Row", "3.5"], ROWS[2]])
    [t] = read(pdf)
    assert t.rows == [["", "Amber Quill Elm Row", "12.5 3.5"], ROWS[2]]


# -- the header ------------------------------------------------------------------------------------------------------

def test_the_header_is_as_deep_as_the_readers_band_then_its_bold_rows():
    """The reader's header ends at its band's bottom: a bold line in the next ruled row is the first row, and the grid's
    header is one row deep; read with no reader's table, it is two (its leading bold rows)."""
    pdf = PdfSpec()
    p = _page(pdf)
    rows = [["0", "Opening pair", "0.0"]] + ROWS
    ys = levels(len(rows) + 1)
    rule(p, XS, ys)
    write(p, XS, ys, [HEADER] + rows, bold=(0, 1))
    page, lines = body(pdf)
    readings = body_table.reader_engine(page, lines)
    assert readings[0].source.evidence & Evidence.HEADER_BAND
    [t] = replace(page, lines, readings)
    assert names(t.header, len(t.columns)) == HEADER and len(t.rows) == 4
    [alone] = lattice_engine(page, lines)
    assert [c.name for c in alone.columns] == ["Place 0", "Walker Opening pair", "Tally 0.0"] and len(alone.rows) == 3


def test_a_header_in_plain_type_is_told_by_the_type_of_the_column_under_it():
    """No bold row, so the reader reads no table: the grid's first row holds no figure where the column under it
    holds figures alone, and it is the header."""
    pdf = PdfSpec()
    p = _page(pdf)
    ys = levels(4)
    rule(p, XS, ys)
    write(p, XS, ys, [HEADER] + ROWS, bold=())
    assert read(pdf, layers=Layer.SEAM) == []
    [t] = read(pdf)
    assert t.columns == HEADER and t.rows == ROWS


@pytest.mark.parametrize("first", [["4", "Dora Pike", "8.0"], ["Elm", "Fern Moss", "Grove"]])
def test_a_grid_with_no_header_row_is_furniture(first):
    """Plain type, and a first row of the same type as the column under it (or no column of figures): no table."""
    pdf = PdfSpec()
    p = _page(pdf)
    ys = levels(4)
    rule(p, XS, ys)
    rows = [first] + ([["Ash", r[1], "Holt"] for r in ROWS] if first[0] == "Elm" else ROWS)
    write(p, XS, ys, rows, bold=())
    assert read(pdf) == []


def test_a_header_naming_one_column_or_over_no_word_is_no_table():
    pdf = PdfSpec()
    p = _page(pdf)
    ys = levels(3)
    rule(p, XS, ys)
    write(p, XS, ys, [["Walker", "", ""], ["Amber Quill", "12.5", "3"], ["Basil Reed", "11.0", "2"]])
    page, lines = body(pdf)
    assert lattice_engine(page, lines) == []
    pdf = PdfSpec()
    p = _page(pdf)
    rule(p, XS, levels(3))
    write(p, XS, levels(3), [HEADER])
    page, lines = body(pdf)
    assert lattice_engine(page, lines) == []


def test_a_header_cell_spanning_columns_names_each_label_first_and_one_spanning_all_names_none():
    xs = [20, 60, 80, 100, 140]
    ys = levels(5)
    pdf = PdfSpec()
    p = _page(pdf)
    rule(p, xs, ys, missing={("v", 1, 0), ("v", 2, 0), ("v", 3, 0), ("h", 2, 0), ("h", 2, 3), ("v", 2, 1)})
    write(p, xs, ys, [["Season Totals", "", "", ""], ["Walker", "Rounds", "", "Tally"], ["", "R1", "R2", ""],
                      ["Amber Quill", "7", "8", "15"], ["Basil Reed", "6", "6", "12"]], bold=(0, 1, 2))
    [t] = read(pdf)
    assert t.columns == ["Walker", "Rounds R1", "Rounds R2", "Tally"]
    assert sorted((h.text, h.first, h.last, h.tier) for h in t.reading.header) == [
        ("R1", 1, 1, 1), ("R2", 2, 2, 1), ("Rounds", 1, 2, 0), ("Tally", 3, 3, 0), ("Walker", 0, 0, 0)]
    assert t.rows == [["Amber Quill", "7", "8", "15"], ["Basil Reed", "6", "6", "12"]]


def test_a_column_under_no_heading_joins_the_column_on_its_left():
    xs = [20, 45, 100, 110, 150]
    ys = levels(3)
    pdf = PdfSpec()
    p = _page(pdf)
    rule(p, xs, ys)
    write(p, xs, ys, [["Place", "Walker", "", "Tally"], ["1", "Amber Quill", "Q", "12.5"],
                      ["2", "Basil Reed", "", "11.0"]])
    [t] = read(pdf)
    assert t.columns == HEADER and t.rows == [["1", "Amber Quill Q", "12.5"], ["2", "Basil Reed", "11.0"]]
    assert t.reading.columns[1].x1 == pytest.approx(110, abs=0.2)


@pytest.mark.parametrize("turn", [90, 270])
def test_a_turned_heading_is_read_along_its_turn(turn):
    xs = [20, 45, 110, 122, 150]
    ys = [TOP, TOP + 22, TOP + 27, TOP + 32]
    pdf = PdfSpec()
    p = _page(pdf)
    rule(p, xs, ys)
    write(p, xs, ys, [["Place", "Walker", "", "Tally"]] + [r[:2] + ["4"] + r[2:] for r in ROWS[:2]])
    if turn == 90:
        p.turned_text(117.5, ys[1] - 1, "Elm 3-0", turn=90, size=8, bold=True)
    else:
        p.turned_text(114.5, ys[0] + 1, "Elm 3-0", turn=270, size=8, bold=True)
    [t] = read(pdf)
    assert t.columns == ["Place", "Walker", "Elm 3-0", "Tally"]


def test_a_drawn_cells_words_go_to_the_column_of_its_first_word():
    """A cell drawn over the second and third columns, its line one segment running from the second into the third:
    its words are one cell's, in the column of its first word. (the words were two segments, the last one set
    apart in the third column; they are one run now, and the case of segments is the next test's.)"""
    pdf = PdfSpec()
    p = _page(pdf)
    ys = levels(3)
    rule(p, XS, ys, missing={("v", 2, 1)})
    write(p, XS, ys, [HEADER, [], ROWS[1]])
    p.text(90, ys[1] + 1, "Opening pair named here", 9)
    [t] = read(pdf)
    assert t.rows == [["", "Opening pair named here", ""], ROWS[1]]


def test_a_drawn_cells_segments_go_each_to_the_column_of_its_first_word():
    """a cell drawn over the second and third columns holding two segments: each goes to the column holding the
    middle of its first word, the first running into the third column with it."""
    pdf = PdfSpec()
    p = _page(pdf)
    ys = levels(3)
    rule(p, XS, ys, missing={("v", 2, 1)})
    write(p, XS, ys, [HEADER, [], ROWS[1]])
    p.text(85, ys[1] + 1, "Opening pair named here", 9).text(131, ys[1] + 1, "Elm", 9)
    [t] = read(pdf)
    assert t.rows == [["", "Opening pair named here", "Elm"], ROWS[1]]


def test_a_groups_heading_the_reader_flags_stays_flagged():
    """A group's heading set across the table in a cell of its own: the reader flags it (rule 4); the grid's row of
    its words keeps the flag, so that a caller leaves it out as before."""
    pdf = PdfSpec()
    p = _page(pdf)
    ys = levels(4)
    rule(p, XS, ys, missing={("v", 1, 1), ("v", 2, 1)})
    write(p, XS, ys, [HEADER, ["Northern pool, first round", "", ""], ROWS[0], ROWS[1]])
    [reader] = read(pdf, layers=Layer.SEAM)
    assert reader.groups == (0,)
    [t] = read(pdf)
    assert t.reading.source.engine is Engine.LATTICE
    assert t.rows[0] == ["Northern pool, first round", "", ""] and t.groups == (0,)


# -- instead of the reader's tables ---------------------------------------------------------------------------------

def _abreast():
    """Two ruled tables set beside each other, 10 mm apart, each its own grid."""
    pdf = PdfSpec()
    p = _page(pdf)
    ys = levels(3)
    left, right = [15, 30, 90], [100, 115, 175]
    for xs, rows in ((left, ROWS[:2]), (right, ROWS[1:])):
        rule(p, xs, ys)
        write(p, xs, ys, [HEADER[:2]] + [[r[0], r[1]] for r in rows])
    return pdf


def _one_table(page, lines, readings):
    """The reader's tables of a page read as one: every row's words in one table, its header the first's."""
    rows = [record for r in readings for record in r.rows]
    return table(page.number, [(c.x0, c.x1) for c in readings[0].columns], readings[0].header, rows, (),
                 Source(Engine.READER, Evidence.HEADER_BAND))


def test_grids_side_by_side_replace_the_one_table_the_reader_reads_across_them():
    page, lines = body(_abreast())
    one = _one_table(page, lines, body_table.reader_engine(page, lines))
    out = replace(page, lines, [one])
    assert [t.source.engine for t in out] == [Engine.LATTICE, Engine.LATTICE]
    assert [[[w.text for w in part[1]] for r in t.rows for part in r.parts] for t in out] == [
        [["Amber", "Quill"], ["Basil", "Reed"]], [["Basil", "Reed"], ["Cedar", "Vale"]]]


def _longer(pdf: PdfSpec, *, under: float = 80):
    """The page, its lines, and the reader's table of a ruled table with a row more: the words set under `under`."""
    page, lines = body(pdf)
    readings = body_table.reader_engine(page, lines)
    words = [w for line in lines for w in line.words if w.box.top > under]
    return page, lines, dataclasses.replace(readings[0], rows=readings[0].rows + (RowRead(((tuple(words),),)),))


def test_a_readers_table_reaching_under_the_grids_foot_leaves_the_line_under_it():
    """The reader's table runs on past the grid's foot to a line in no grid: the line lies under the foot, so the grid
    replaces the table and the line is in no table (a note, a line of officials)."""
    pdf = ruled_table()
    pdf.pages[0].text(21.5, 81.5, "4", 9).text(46.5, 81.5, "Dora Pike", 9).text(111.5, 81.5, "8.0", 9)
    page, lines, longer = _longer(pdf)
    [t] = replace(page, lines, [longer])
    assert t.source.engine is Engine.LATTICE and len(t.rows) == 3
    assert "Dora" not in {w.text for r in t.rows for part in r.parts for cell in part for w in cell}


def test_a_sentence_under_the_grids_foot_leaves_the_readers_table():
    """A sentence set under the grid, which the reader reads as its table's last row: it lies under the foot, in no
    grid, and the grid's table replaces the reader's."""
    pdf = ruled_table()
    pdf.pages[0].text(21.5, TOP + 4 * PITCH + 1, "Tallies kept by the club", 9)
    page, lines = body(pdf)
    [reading] = body_table.reader_engine(page, lines)
    assert [w.text for w in reading.rows[-1].parts[0][0]][:1] == ["Tallies"]
    [t] = replace(page, lines, [reading])
    assert t.source.engine is Engine.LATTICE and len(t.rows) == 3


def test_a_mark_beside_a_row_in_no_grid_keeps_the_readers_reading():
    """A mark set beside the grid, level with one of its rows, in no grid: it lies neither under the foot nor over
    the upper edge, and the reader's reading stands."""
    pdf = ruled_table()
    pdf.pages[0].text(152, TOP + 2 * PITCH + 1, "*", 9)
    page, lines = body(pdf)
    readings = body_table.reader_engine(page, lines)
    assert "*" in {w.text for r in readings for w in _row_words(r)}
    assert replace(page, lines, readings) == readings


def _row_words(reading):
    return [w for r in reading.rows for part in r.parts for cell in part for w in cell]


def test_a_grid_holding_no_table_of_the_reader_is_read_as_a_table_of_its_own_in_reading_order():
    pdf = PdfSpec()
    p = _page(pdf)
    ys = levels(4)
    rule(p, XS, ys)
    write(p, XS, ys, [HEADER] + ROWS, bold=())
    below = levels(3, top=120)
    rule(p, XS, below)
    write(p, XS, below, [HEADER] + ROWS[:2])
    tables = read(pdf)
    assert [len(t.rows) for t in tables] == [3, 2]
    assert [t.reading.source.engine for t in tables] == [Engine.LATTICE, Engine.LATTICE]


def test_a_page_with_no_grid_keeps_the_readers_tables():
    pdf = PdfSpec()
    p = _page(pdf)
    write(p, XS, levels(4), [HEADER] + ROWS)
    page, lines = body(pdf)
    readings = body_table.reader_engine(page, lines)
    assert replace(page, lines, readings) is readings


def test_with_the_switch_off_no_grid_is_read(monkeypatch):
    """The default reads through the lattice (and the columns engine); with the switch
    set off, no grid is read."""
    assert body_table.LAYERS & Layer.LATTICE

    def refuse(*args):
        raise AssertionError("read through the lattice")
    monkeypatch.setattr(lattice, "replace", refuse)
    monkeypatch.setattr(body_table, "LAYERS", Layer(0))
    [t] = read(ruled_table(), layers=None)
    assert t.columns == HEADER and t.reading is None


def test_a_table_made_again_from_another_carries_no_reading():
    """dataclasses.replace (a caller trimming a table's rows) gives a table that keeps no reading: it no longer reads
    it."""
    [t] = read(ruled_table())
    assert t.reading is not None and as_body_table(t.reading) == t
    trimmed = dataclasses.replace(t, rows=t.rows[:1], boxes=t.boxes[:1])
    assert trimmed.reading is None
    assert HeaderCell("Place", None, 0, 0, 0) in t.reading.header or t.reading.header[0].text == "Place"


# -- the rules a grid's words and rows are read by ---------------------------------------------------------------------

def test_a_cell_spanning_rows_with_a_word_on_each_line_keeps_each_line_in_its_own_row():
    """A first column drawn as one cell over two rows, a word printed on each row's line; the other columns ruled
    between the rows: each line is its row's, the tall cell's words with it."""
    pdf = PdfSpec()
    p = _page(pdf)
    ys = levels(3)
    rule(p, XS, ys, missing={("h", 2, 0)})
    write(p, XS, ys, [HEADER, ["Slot 1", "Amber Quill", "12.5"], ["Slot 1", "Basil Reed", "11.0"]])
    [t] = read(pdf)
    assert t.rows == [["Slot 1", "Amber Quill", "12.5"], ["Slot 1", "Basil Reed", "11.0"]]


def test_a_line_of_its_own_in_cells_spanning_two_rows_belongs_to_the_first():
    """A pair's name and its total in cells drawn over two ruled rows, printed on a line of its own between them
    (a cell spanning several rows belongs to the first of them)."""
    pdf = PdfSpec()
    p = _page(pdf)
    ys = levels(3)
    rule(p, XS, ys, missing={("h", 2, 0), ("h", 2, 2)})
    write(p, XS, ys, [HEADER])
    p.text(46.5, ys[1] + 1, "For", 9).text(46.5, ys[2] + 1, "Against", 9)
    p.text(21.5, ys[1] + 3.5, "Elm", 9).text(111.5, ys[1] + 3.5, "33.0", 9)
    [t] = read(pdf)
    assert t.rows == [["Elm", "For", "33.0"], ["", "Against", ""]]


@pytest.mark.parametrize("cell", [["Amber Quill", "Holt"], ["Venue:", "Elm Hall"]])
def test_values_set_apart_in_a_cell_drawn_as_one_draw_no_column(cell):
    """Two segments in one cell one band wide (a name and a place, a label and its value): the grid does not draw the
    columns they stand in, and reads no table."""
    pdf = PdfSpec()
    p = _page(pdf)
    ys = levels(3)
    rule(p, XS, ys)
    write(p, XS, ys, [HEADER, ["1", "", "12.5"], ROWS[1]], bold=(0,))
    p.text(46.5, ys[1] + 1, cell[0], 9).text(85, ys[1] + 1, cell[1], 9)
    page, lines = body(pdf)
    assert lattice_engine(page, lines) == []


def test_a_mark_set_beside_a_value_in_its_cell_is_the_values():
    pdf = PdfSpec()
    p = _page(pdf)
    ys = levels(3)
    rule(p, XS, ys)
    write(p, XS, ys, [HEADER] + ROWS[:2])
    p.text(125, ys[1] + 1, "*", 9)
    [t] = read(pdf)
    assert t.reading.source.engine is Engine.LATTICE and t.rows[0] == ["1", "Amber Quill", "12.5 *"]


def test_a_body_of_one_ruled_row_of_several_lines_is_a_frame_and_one_line_a_row():
    pdf = PdfSpec()
    p = _page(pdf)
    ys = [TOP, TOP + 5, TOP + 20]
    rule(p, XS, ys)
    write(p, XS, ys[:1], [HEADER])
    for k, row in enumerate(ROWS):
        for i, text in enumerate(row):
            p.text(XS[i] + 1.5, ys[1] + 1 + 4.5 * k, text, 9)
    page, lines = body(pdf)
    assert lattice_engine(page, lines) == []
    [t] = lattice_engine(*body(ruled_table(rows=ROWS[:1])))
    assert len(t.rows) == 1


@pytest.mark.parametrize("again", ["repeated", "new sides"])
def test_a_new_row_of_column_headings_in_the_grid_starts_another_table(again):
    """a bold row in two cells or more that repeats the header, or that is drawn with sides no row above draws,
    heads a table of its own: the grid holds two, and reads as no one table."""
    pdf = PdfSpec()
    p = _page(pdf)
    ys = levels(5)
    second = HEADER if again == "repeated" else ["Pace", "Cadence", "Split", ""]
    if again == "new sides":
        rule(p, XS, ys[:4])
        rule(p, [20, 45, 80, 110, 150], ys[3:])
    else:
        rule(p, XS, ys)
    write(p, XS if again == "repeated" else [20, 45, 80, 110, 150], ys, [[], [], [], second, []], bold=(3,))
    write(p, XS, ys, [HEADER] + ROWS[:2])
    p.text(21.5, ys[4] + 1, "4", 9).text(46.5, ys[4] + 1, "Dora Pike", 9)
    page, lines = body(pdf)
    assert lattice_engine(page, lines) == []


def test_a_row_of_headings_under_labels_joins_the_header():
    """Two labels each over three cells, the row under them a heading in each cell, of another type than the column
    under it: the header's second tier, each column named by its label and its heading."""
    xs = [20, 60, 75, 90, 105, 120, 135, 150]
    ys = levels(4)
    pdf = PdfSpec()
    p = _page(pdf)
    rule(p, xs, ys, missing={("v", k, 0) for k in (2, 3, 5, 6)} | {("h", 1, 0)})
    write(p, xs, ys, [["Walker", "Elm", "", "", "Oak", "", ""]], bold=(0,))
    write(p, xs, ys, [[], ["", "R1", "R2", "R3", "R1", "R2", "R3"]], bold=())
    write(p, xs, ys, [[], [], ["Amber Quill", "7", "8", "9", "6", "5", "4"],
                      ["Basil Reed", "6", "6", "6", "7", "7", "7"]], bold=())
    page, lines = body(pdf)
    [t] = lattice_engine(page, lines)
    assert names(t.header, len(t.columns)) == ["Walker", "Elm R1", "Elm R2", "Elm R3", "Oak R1", "Oak R2", "Oak R3"]
    assert len(t.rows) == 2


# -- a label and its value in a cell drawn across columns, in a lower tier of headings -------------------------

TIER_XS = [20, 31, 80, 100, 120, 140]
TIER_BODY = [["1", "Amber Quill", "7", "8", "9"], ["2", "Basil Reed", "6", "6", "6"], ["3", "Cedar Vale", "5", "4", "3"]]


def _tier(first, beside=("R1", "R2", "R3"), *, wide=True):
    """A grid of two tiers over a body. Its upper tier, bold: a cell over upright bands 0 and 1 ("Elm") and a label
    over the three bands of figures ("Rounds"); or, not `wide`, a cell over band 0 ("No.") and a label over bands 1
    to 4 ("Elm"). Its lower tier: the cell asked, over bands 0 and 1 (or band 1 alone), holding `first`'s words, each
    (x from the cell's left side, line 0 or 1, text, bold); and `beside` in the three cells beside it, in plain
    type. The body: band 0 figures, band 1 names, bands 2 to 4 figures. Read with no reader's table, the header's
    depth of 1 comes from the bold rule (the upper tier all bold, the lower tier not)."""
    xs = TIER_XS
    ys = [TOP, TOP + 5, TOP + 14] + [TOP + 14 + PITCH * (k + 1) for k in range(len(TIER_BODY))]
    pdf = PdfSpec()
    p = _page(pdf)
    upper = {("v", 1, 0), ("v", 3, 0), ("v", 4, 0)} if wide else {("v", 2, 0), ("v", 3, 0), ("v", 4, 0)}
    rule(p, xs, ys, missing=upper | ({("v", 1, 1)} if wide else set()))
    write(p, xs, ys, [["Elm", "", "Rounds", "", ""] if wide else ["No.", "Elm", "", "", ""]], bold=(0,))
    left = xs[0] if wide else xs[1]
    for dx, line, text, bold in first:
        p.text(left + dx, ys[1] + 1 + 4.5 * line, text, 9, bold=bold)
    write(p, xs, ys, [[], ["", "", *beside]] + TIER_BODY, bold=())
    page, lines = body(pdf)
    [t] = lattice_engine(page, lines)
    return t


LABEL = 1.5 + len("Lead:") * 0.556 * 9 / (72 / 25.4)          # where the label "Lead:" ends, from the cell's side


def test_a_label_and_its_value_in_a_cell_drawn_across_columns_join_the_header():
    """A: a bold label and its regular value, one segment, in a cell drawn over bands 0 and 1 of the lower tier (the
    label over a column of figures, the value over a column of names): the value is no value of the column, the
    cell is not asked, and the three headings over figures decide. The tier joins the header; the first column is
    named by the cells over it, the label and its value with them."""
    t = _tier([(1.5, 0, "Lead:", True), (LABEL + 1, 0, "Ivy Rook", False)])
    assert [c.name for c in t.columns] == ["Elm Lead: Ivy Rook", "Rounds R1", "Rounds R2", "Rounds R3"]
    assert len(t.rows) == 3


def test_a_label_set_apart_from_its_value_joins_the_header_and_names_each_band():
    """B: as A, the label and its value set apart (two segments): segments are not read, the tier joins the header,
    and the cell, a header cell over two bands holding headings set apart, names each band from its words over it
    (unchanged)."""
    t = _tier([(1.5, 0, "Lead:", True), (16, 0, "Ivy Rook", False)])
    assert [c.name for c in t.columns] == ["Elm Lead:", "Elm Ivy Rook", "Rounds R1", "Rounds R2", "Rounds R3"]
    assert len(t.rows) == 3


@pytest.mark.parametrize("case", ["the value bold too", "the label regular too"])
def test_a_cell_drawn_across_columns_not_running_from_bold_to_regular_is_asked(case):
    """C and D: the cell's line ends bold, or starts regular: no label and its value, the cell is asked; its name
    over the column of names is that column's kind, and the tier stays the first row."""
    bold = case == "the value bold too"
    t = _tier([(1.5, 0, "Lead:", bold), (LABEL + 1, 0, "Ivy Rook", bold)])
    assert [c.name for c in t.columns] == ["Elm", "Rounds"]
    assert len(t.rows) == 4 and t.rows[0].parts[0][0]


def test_a_label_and_its_value_in_a_cell_one_band_wide_are_asked():
    """E: a bold word then a regular one, one segment, in a cell one band wide over the column of names, under a
    label spanning it and the three headings: no cell drawn across columns, the cell is asked as today, and the tier
    stays the first row."""
    t = _tier([(1.5, 0, "Lead:", True), (LABEL + 1, 0, "Ivy Rook", False)], wide=False)
    assert [c.name for c in t.columns] == ["No.", "Elm"]
    assert len(t.rows) == 4


def test_beside_a_label_and_its_value_the_rows_other_cells_decide():
    """F: as A, figures in the three cells beside it, over figures: the row's other cells are the columns' values,
    and the tier stays the first row."""
    t = _tier([(1.5, 0, "Lead:", True), (LABEL + 1, 0, "Ivy Rook", False)], beside=("7", "8", "9"))
    assert [c.name for c in t.columns] == ["Elm", "Rounds"]
    assert len(t.rows) == 4


def test_a_label_over_its_value_on_a_line_of_its_own_is_asked():
    """G: as A, the value on a line of its own under the label: no printed line of the cell runs from a bold word to
    a regular one, the cell is asked, and the tier stays in the body."""
    t = _tier([(1.5, 0, "Lead:", True), (LABEL + 1, 1, "Ivy Rook", False)])
    assert [c.name for c in t.columns] == ["Elm", "Rounds"]


def test_every_row_bold_the_header_is_told_by_the_columns_type():
    pdf = PdfSpec()
    p = _page(pdf)
    ys = levels(4)
    rule(p, XS, ys)
    write(p, XS, ys, [HEADER] + ROWS, bold=(0, 1, 2, 3))
    page, lines = body(pdf)
    [t] = lattice_engine(page, lines)
    assert [c.name for c in t.columns] == HEADER and len(t.rows) == 3


def test_a_grid_drawn_inside_a_frame_reads_its_own_words():
    """A ruled table drawn inside a box that also holds a line of its own: the table's words are the inner grid's, and
    the box, holding one line, is no table; the inner grid's table replaces the reader's."""
    pdf = PdfSpec()
    p = _page(pdf)
    p.rect(15, 52, 160, 85)
    p.text(17, 53.5, "Course Notes", 9, bold=True)
    ys = levels(4)
    rule(p, XS, ys)
    write(p, XS, ys, [HEADER] + ROWS)
    [t] = read(pdf)
    assert t.reading.source.engine is Engine.LATTICE
    assert t.columns == HEADER and t.rows == ROWS


def _beside(box_xs, box_rows, *, box_top=1, box_bottom=3, bold=()):
    """A ruled table of two columns at [15, 30, 90], and beside it a box drawn from ys[box_top] to ys[box_bottom] at
    `box_xs` holding `box_rows` (one per band from the table's top), its rows in `bold` bold."""
    pdf = PdfSpec()
    p = _page(pdf)
    ys = levels(3)
    rule(p, [15, 30, 90], ys)
    write(p, [15, 30, 90], ys, [HEADER[:2], ROWS[0][:2], ROWS[1][:2]])
    rule(p, box_xs, ys[box_top:box_bottom + 1], missing={("v", 1, 0)} if len(box_xs) > 2 and box_top == 0 else set())
    write(p, box_xs, ys, box_rows, bold=bold)
    return pdf


def test_a_ruled_table_beside_a_box_that_is_no_table_replaces_the_readers_reading():
    """The reader reads the table's header and leaves out its lines, which run on into a box drawn beside it that is
    no table (a name per band, no heading): the table's grid replaces the reader's table, and the box's words, in a
    grid drawn beside the one holding the header (sharing no part of its width), are in no table."""
    pdf = _beside([100, 175], [[], ["Bench Elm"], ["Coach Oak"]])
    page, lines = body(pdf)
    [reader] = body_table.reader_engine(page, lines)
    assert any(w.text == "Bench" for line in reader.left_out for w in line)
    [t] = replace(page, lines, [reader])
    assert t.source.engine is Engine.LATTICE
    assert names(t.header, len(t.columns)) == HEADER[:2]
    assert [[[w.text for w in cell] for cell in r.parts[0]] for r in t.rows] == [
        [["1"], ["Amber", "Quill"]], [["2"], ["Basil", "Reed"]]]


@pytest.mark.parametrize("box", ["over values", "alone"])
def test_a_header_cell_in_a_grid_that_is_no_table_keeps_the_readers_reading(box):
    """The box beside has a bold title on the header's line, which the reader reads as a heading of its table: a
    header cell in a grid that is no table, so the reader's reading stands, whether the box holds the table's values
    under its title or the title alone."""
    if box == "over values":
        pdf = _beside([100, 130, 175], [["Totals by walker", "", ""], ["Amber", "12"], ["Basil", "11"]], box_top=0,
                      bold=(0,))
    else:
        pdf = _beside([100, 175], [["Totals by walker"]], box_top=0, box_bottom=1, bold=(0,))
    page, lines = body(pdf)
    readings = body_table.reader_engine(page, lines)
    assert "Totals by walker" in [h.text for h in readings[0].header] and len(readings[0].rows) == 2
    assert replace(page, lines, readings) == readings


@pytest.mark.parametrize("title", [False, True])
def test_a_box_under_the_table_leaves_the_readers_table(title):
    """A box drawn under the table, as wide as it, holding a line the reader reads as the table's last row, with or
    without a title set on the box's top: the box is a grid that replaces nothing, drawn wholly under the foot of the
    grid holding the header, and the title lies under that foot in no grid (the rule it is set on is the box's, no
    line to write on); the grid's table replaces the reader's, and the title and the box's line are in no table (what
    a box under a table holds is read again with the blocks)."""
    pdf = PdfSpec()
    p = _page(pdf)
    ys = levels(3)
    rule(p, XS, ys)
    write(p, XS, ys, [HEADER] + ROWS[:2])
    low = ys[-1] + (8 if title else 3)
    if title:                                       # set on the box's top rule, a rule of a grid
        p.text(21.5, low - 3.25, "Stewards", 9, bold=True)
    rule(p, [20, 150], [low, low + 6])
    p.text(21.5, low + 1, "Warden", 9).text(46.5, low + 1, "Elm Hall", 9)
    page, lines = body(pdf)
    readings = body_table.reader_engine(page, lines)
    assert "Warden" in {w.text for r in readings for w in _row_words(r)}
    [t] = replace(page, lines, readings)
    assert t.source.engine is Engine.LATTICE and len(t.rows) == 2


def test_a_word_in_the_frame_around_the_grid_keeps_the_readers_reading():
    """A frame drawn around the table, a line set in it under the grid that the reader reads as a row: the frame holds
    the grid, so the line lies in no grid beside, and the reader's reading stands."""
    pdf = PdfSpec()
    p = _page(pdf)
    p.rect(15, 55, 160, 92)
    ys = levels(3)
    rule(p, XS, ys)
    write(p, XS, ys, [HEADER] + ROWS[:2])
    p.text(21.5, ys[-1] + 4, "3", 9).text(46.5, ys[-1] + 4, "Cedar Vale", 9).text(111.5, ys[-1] + 4, "9.5", 9)
    page, lines = body(pdf)
    readings = body_table.reader_engine(page, lines)
    assert len(readings[0].rows) == 3
    assert replace(page, lines, readings) == readings


def _panel():
    """Two ruled tables flanking a panel drawn under their header, which holds a name in each band and no
    heading: the reader reads one table across the three."""
    pdf = PdfSpec()
    p = _page(pdf)
    ys = levels(3)
    for xs, rows in (([12, 25, 70], ROWS[:2]), ([140, 153, 198], ROWS[1:])):
        rule(p, xs, ys)
        write(p, xs, ys, [HEADER[:2]] + [r[:2] for r in rows])
    rule(p, [80, 130], ys[1:])
    write(p, [80, 130], ys, [[], ["Winner"], ["Elm Row"]], bold=())
    return pdf


def test_tables_flanking_a_panel_both_replace_the_readers_table_across_the_three():
    """The panel overlaps in width neither grid holding the header (each grid's own width, not the span from the left
    grid to the right one): its words are in no table, and both tables replace the reader's, left to right."""
    page, lines = body(_panel())
    [reader] = body_table.reader_engine(page, lines)
    assert names(reader.header, len(reader.columns)) == HEADER[:2] * 2 and len(reader.rows) == 2
    out = replace(page, lines, [reader])
    assert [t.source.engine for t in out] == [Engine.LATTICE, Engine.LATTICE]
    assert [[" ".join(w.text for w in r.parts[0][1]) for r in t.rows] for t in out] == [
        ["Amber Quill", "Basil Reed"], ["Basil Reed", "Cedar Vale"]]


def test_a_grid_shared_with_a_table_that_stands_replaces_no_table():
    """The reader reads the grid as two tables, the second holding a mark set beside the grid on its last row's line,
    in no grid: the second stands, so the grid it shares replaces neither, though the first lies wholly in it."""
    pdf = ruled_table()
    pdf.pages[0].text(152, TOP + 3 * PITCH + 1, "*", 9)
    page, lines = body(pdf)
    [reading] = body_table.reader_engine(page, lines)
    assert "*" in {w.text for w in _row_words(reading)}
    first = dataclasses.replace(reading, rows=reading.rows[:1])
    second = dataclasses.replace(reading, rows=reading.rows[1:3])
    assert replace(page, lines, [first, second]) == [first, second]


def _band_of_lines(order: str, n: int = 5, partial: bool = False):
    """A ruled table whose second band holds `n` printed lines with no ruling between them, written in `order`:
    "cells" (the band's record written cell by cell, each cell's lines in turn), "lines" (line by line), or "columns"
    (the whole table column by column); then two rows of one line. With `partial`, the ruling between those two is
    drawn over part of the columns only (beside a cell spanning both), so that the rulings show records."""
    pdf = PdfSpec()
    p = _page(pdf)
    ys = [TOP, TOP + 5, TOP + 5 + 4.5 * n, TOP + 10 + 4.5 * n, TOP + 15 + 4.5 * n]
    rule(p, XS, ys, missing={("h", 3, 0)} if partial else set())
    band = [[str(k), f"Walker {k}", f"{k}.0"] for k in range(1, n + 1)]
    cells = [(HEADER[i], ys[0] + 1, True, 0, i) for i in range(3)]
    cells += [(band[k][i], ys[1] + 0.8 + 4.5 * k, False, k + 1, i) for k in range(n) for i in range(3)]
    tail = [["Pair", "Elm Row", "3.5"], ["", "Fen Moss", "2.5"]]
    cells += [(tail[r][i], ys[2 + r] + 1, False, n + 1 + r, i) for r in range(2) for i in range(3)]
    key = {"cells": lambda c: (c[3] > 0, c[3] > n, c[4] if 0 < c[3] <= n else 0, c[3], c[4]),
           "lines": lambda c: (c[3], c[4]), "columns": lambda c: (c[4], c[3])}[order]
    for text, top, bold, _, i in sorted(cells, key=key):
        if text:
            p.text(XS[i] + 1.5, top, text, 9, bold=bold)
    return pdf, band, tail


def test_a_record_of_five_lines_written_cell_by_cell_is_one_row():
    """Five lines in one ruled band, the rulings all drawn across: the reader reads five rows (RECORD_LINES); the
    stream, writing each cell's five lines before the next cell, shows one record."""
    pdf, band, tail = _band_of_lines("cells")
    assert len(read(pdf, layers=Layer.SEAM)[0].rows) == 7
    [t] = read(pdf)
    assert t.rows[0] == [" ".join(r[i] for r in band) for i in range(3)] and t.rows[1:] == tail


def test_five_lines_of_a_grid_written_by_columns_keep_the_readers_reading():
    """The same band, the whole table written column by column: lines parted by a ruling are interleaved too, the
    order shows no record, and the reader's five rows stay."""
    pdf, band, tail = _band_of_lines("columns")
    [t] = read(pdf)
    assert t.rows == band + tail


def test_a_ruling_over_part_of_the_columns_makes_a_bands_lines_one_record():
    """Nine lines written line by line in one band, which the reader reads as nine rows (RECORD_LINES): one record,
    the rulings showing records, one drawn over part of the columns beside a cell spanning two rows."""
    pdf, band, tail = _band_of_lines("lines", n=9, partial=True)
    assert len(read(pdf, layers=Layer.SEAM)[0].rows) == 11                     # the reader: line by line
    [t] = read(pdf)
    assert t.rows[0] == [" ".join(r[i] for r in band) for i in range(3)]


def test_a_new_header_row_in_plain_type_with_new_sides_is_a_row():
    """A totals row in plain type drawn with a side no row above draws (a label's cell split under the first column):
    a row of the table, not another table's header (a new table asks a row of headings)."""
    pdf = PdfSpec()
    p = _page(pdf)
    ys = levels(4)
    rule(p, XS, ys[:4])
    rule(p, [20, 32, 45, 110, 150], ys[3:])
    write(p, XS, ys, [HEADER] + ROWS[:2])
    p.text(21.5, ys[3] + 1, "All", 9).text(33.5, ys[3] + 1, "2", 9).text(111.5, ys[3] + 1, "23.5", 9)
    [t] = read(pdf)
    assert t.reading.source.engine is Engine.LATTICE and len(t.rows) == 3


def test_a_title_over_a_box_of_two_cells_heads_no_table():
    """A box under one title: the row of two cells under it, a label and its value, is no row of headings."""
    pdf = PdfSpec()
    p = _page(pdf)
    ys = levels(3)
    rule(p, [40, 90, 160], ys, missing={("v", 1, 0)})
    write(p, [40, 90, 160], ys, [["Event information", "", ""], ["Isolation zone", "9:00"], ["Call room", "9:30"]],
          bold=(0,))
    page, lines = body(pdf)
    assert lattice_engine(page, lines) == []


def test_a_row_of_values_under_a_label_is_no_row_of_headings():
    """A label drawn over two columns, the first row under it holding what the column under it holds (a number over
    numbers, a name over names), its other cells empty: the first row, not a row of headings."""
    xs = [20, 30, 80, 110, 150]
    ys = levels(5)
    pdf = PdfSpec()
    p = _page(pdf)
    rule(p, xs, ys, missing={("v", 1, 0)})
    write(p, xs, ys, [["Team Elm", "", "Tally", "Time"], ["1", "Amber Quill", "", ""],
                      ["2", "Basil Reed", "11", "9.1"], ["3", "Cedar Vale", "10", "8.7"]], bold=(0,))
    page, lines = body(pdf)
    [t] = lattice_engine(page, lines)
    assert [c.name for c in t.columns] == ["Team Elm", "Tally", "Time"] and len(t.rows) == 3


def test_a_header_cell_holding_headings_set_apart_names_each_column_under_them():
    """Three headings set apart in one header cell drawn over three columns of values: each names the column under it
    (headings set a word space apart), not one heading of three words over a column."""
    xs = XS + [175]
    pdf = PdfSpec()
    p = _page(pdf)
    ys = levels(3)
    rule(p, xs, ys, missing={("v", 1, 0), ("v", 2, 0)})
    write(p, xs, ys, [HEADER + ["Note"]] + [r + ["Q"] for r in ROWS[:2]])
    [t] = read(pdf)
    assert t.reading.source.engine is Engine.LATTICE
    assert t.columns == HEADER + ["Note"] and t.rows == [r + ["Q"] for r in ROWS[:2]]


def test_the_readers_header_over_no_row_sets_the_grids_header():
    """A blank form, every line bold and no figure under the header: the reader's header drawn in this grid sets the
    header's depth, the bold labels under it are its rows."""
    pdf = PdfSpec()
    p = _page(pdf)
    ys = levels(3)
    rule(p, XS, ys)
    write(p, XS, ys, [["Arrow", "Notes", "Tally"], ["First", "", ""], ["Second", "", ""]], bold=(0, 1, 2))
    page, lines = body(pdf)
    readings = body_table.reader_engine(page, lines)
    assert readings and readings[0].source.evidence & Evidence.HEADER_BAND
    [t] = replace(page, lines, readings)
    assert [c.name for c in t.columns] == ["Arrow", "Notes", "Tally"] and len(t.rows) == 2
    assert lattice_engine(page, lines) == []


def test_a_readers_word_in_a_box_of_the_grid_open_to_its_outside_keeps_the_readers_reading():
    """The reader reads a word set in the grid's hull but in a box open to its outside (no cell): no grid holds it,
    and the reader's table stands."""
    pdf = PdfSpec()
    p = _page(pdf)
    ys = levels(4)
    rule(p, XS, ys, missing={("h", 4, 2), ("v", 3, 3)})
    write(p, XS, ys, [HEADER] + ROWS)
    page, lines = body(pdf)
    readings = body_table.reader_engine(page, lines)
    assert replace(page, lines, readings) == readings


def test_a_readers_header_in_no_grid_keeps_the_readers_reading():
    """None of the reader's header cells lies in a grid (a title set over two grids): its reading stands."""
    page, lines = body(ruled_table())
    [reading] = body_table.reader_engine(page, lines)
    box = type(lines[0].words[0].box)
    above = tuple(HeaderCell(h.text, box(h.box.x0, 40, h.box.x1, 44), h.first, h.last, 0) for h in reading.header)
    moved = dataclasses.replace(reading, header=above)
    assert replace(page, lines, [moved]) == [moved]


def test_a_readers_header_cell_over_the_grid_in_no_grid_is_left_with_the_title():
    """One cell of the reader's header lies over the grid in no grid, the others in it: the header cells that lie in a
    grid are in the grid read as a table, which replaces the reader's table."""
    page, lines = body(ruled_table())
    [reading] = body_table.reader_engine(page, lines)
    word = lines[0].words[0]
    above = HeaderCell("Season", type(word.box)(20, 40, 40, 44), 0, 2, 0)
    moved = dataclasses.replace(reading, header=reading.header + (above,))
    [t] = replace(page, lines, [moved])
    assert t.source.engine is Engine.LATTICE and [h.text for h in t.header] == HEADER


# -- the header alone; a region that is no rectangle ---------------------------------------------------------------

def test_a_grid_holding_the_readers_header_down_to_its_last_row_is_the_header_alone():
    """A header drawn as a grid of two rows, its headings over their numbers, the table's rows set under it with no
    ruling: the reader's header reaches the grid's last row with words, so the grid is the header alone, no row of it
    a table's (not read again from its bold rows: then its second line would be a row)."""
    pdf = PdfSpec()
    p = _page(pdf)
    ys = levels(2)
    rule(p, XS, ys)
    write(p, XS, ys, [HEADER, ["(1)", "(2)", "(3)"]], bold=(0,))
    for k, row in enumerate(ROWS):
        for i, text in enumerate(row):
            p.text(XS[i] + 1.5, ys[-1] + 1.5 + 4.5 * k, text, 9)
    page, lines = body(pdf)
    [reading] = body_table.reader_engine(page, lines)
    [numbers] = [line.words for line in lines if line.words[0].text == "(1)"]
    assert [w.text for w in numbers] == ["(1)", "(2)", "(3)"]
    header = reading.header + tuple(HeaderCell(w.text, w.box, k, k, 1) for k, w in enumerate(numbers))
    two_lines = dataclasses.replace(reading, header=header, rows=reading.rows[1:])
    assert lattice_engine(page, lines, [two_lines]) == []
    assert replace(page, lines, [two_lines]) == [two_lines]


def test_a_region_of_boxes_that_does_not_fill_its_hull_is_no_cell():
    """Boxes joined in an L, no side drawn between them, do not fill the rectangle they span: no cell, its words in
    none; the box in its corner is a cell of its own, and keeps its word."""
    pdf = PdfSpec()
    p = _page(pdf)
    ys = levels(3)
    rule(p, XS, ys, missing={("v", 1, 1), ("h", 2, 0)})
    write(p, XS, ys, [HEADER, ["1", "", "12.5"], ["", "Basil Reed", "11.0"]])
    page, lines = body(pdf)
    [grid] = grids(page)
    assert Cell(0, 1, 1, 2) not in grid.cells and Cell(1, 1, 2, 2) in grid.cells
    assert len(grid.cells) == 6
    [t] = lattice_engine(page, lines)
    assert [[" ".join(w.text for w in cell) for cell in r.parts[0]] for r in t.rows] == [
        ["", "", "12.5"], ["", "Basil Reed", "11.0"]]


# -- the conditions each held ----------------------------------------------------------------------------------------

def test_rulings_within_touch_of_one_level_are_one_level():
    """An upright side drawn 0.2 mm off its level in the final row, the row between drawing none: one level."""
    pdf = PdfSpec()
    p = pdf.page()
    ys = levels(3)
    rule(p, XS, ys, missing={("v", 1, 1), ("v", 1, 2)})
    p.vline(45.2, ys[2], ys[3])
    [grid] = grids(read_pdf(pdf.build()).pages[0])
    assert len(grid.xs) == 4 and len(grid.cells) == 8 and Cell(0, 1, 1, 1) in grid.cells


def test_upright_sides_stopping_short_of_the_top_within_touch_meet_it():
    """The uprights drawn from 0.2 mm under the top ruling: they touch it, and the grid's top is the table's."""
    pdf = PdfSpec()
    p = _page(pdf)
    ys = levels(3)
    rule(p, XS, ys, missing={("v", i, 0) for i in range(4)})
    for x in XS:
        p.vline(x, ys[0] + 0.2, ys[1])
    write(p, XS, ys, [HEADER] + ROWS[:2])
    [grid] = grids(read_pdf(pdf.build()).pages[0])
    assert grid.ys[0] == pytest.approx(TOP, abs=0.2) and len(grid.cells) == 9


@pytest.mark.parametrize("turn", [90, 270])
def test_a_turned_heading_on_two_lines_reads_its_first_line_first(turn):
    """Turned anticlockwise, a heading's first line lies leftmost; turned clockwise, rightmost."""
    xs = [20, 45, 110, 124, 150]
    ys = [TOP, TOP + 22, TOP + 27, TOP + 32]
    pdf = PdfSpec()
    p = _page(pdf)
    rule(p, xs, ys)
    write(p, xs, ys, [["Place", "Walker", "", "Tally"]] + [r[:2] + ["4"] + r[2:] for r in ROWS[:2]])
    first, second = (115.5, 119.5) if turn == 90 else (119.5, 115.5)
    top = ys[1] - 1 if turn == 90 else ys[0] + 1
    p.turned_text(first, top, "Elm", turn=turn, size=8, bold=True)
    p.turned_text(second, top, "Row", turn=turn, size=8, bold=True)
    [t] = read(pdf)
    assert t.columns == ["Place", "Walker", "Elm Row", "Tally"]


def test_a_header_cells_words_are_read_line_by_line():
    """A heading on two lines, its first set further right than its second's first word: line by line."""
    pdf = PdfSpec()
    p = _page(pdf)
    ys = [TOP, TOP + 8.5, TOP + 13.5, TOP + 18.5]
    rule(p, XS, ys)
    write(p, XS, ys, [["Place", "", "Tally"]] + ROWS[:2], dy=0.8)
    p.text(53, ys[0] + 0.8, "Best", 9, bold=True).text(46.5, ys[0] + 4.3, "Lap Time", 9, bold=True)
    [t] = read(pdf)
    assert t.columns == ["Place", "Best Lap Time", "Tally"]


def test_a_line_with_no_place_in_the_stream_shows_no_record():
    """Five lines of a band written line by line, the four lower ones with no place in the stream: whether they are
    written after the first is not known, so they show nothing, and the reader's five rows stay."""
    pdf, band, tail = _band_of_lines("lines")
    page, lines = body(pdf)
    first = TOP + 5 + 0.8 + 2
    for line in lines:
        line.words = [dataclasses.replace(w, seq=-1) if first < w.box.top < TOP + 5 + 4.5 * 5 else w
                      for w in line.words]
    readings = body_table.reader_engine(page, lines)
    [t] = replace(page, lines, readings)
    assert t.source.engine is Engine.LATTICE
    assert [[" ".join(w.text for w in cell) for cell in r.parts[0]] for r in t.rows] == band + tail


def test_a_readers_header_read_from_no_band_sets_no_depth():
    """The reader's header read from words, not from a band of cells: the grid's header is its own, its two bold
    rows (with the reader's band, one row: test_the_header_is_as_deep_as_the_readers_band_then_its_bold_rows)."""
    pdf = PdfSpec()
    p = _page(pdf)
    rows = [["0", "Opening pair", "0.0"]] + ROWS
    ys = levels(len(rows) + 1)
    rule(p, XS, ys)
    write(p, XS, ys, [HEADER] + rows, bold=(0, 1))
    page, lines = body(pdf)
    [reading] = body_table.reader_engine(page, lines)
    words = dataclasses.replace(reading, source=Source(Engine.READER, Evidence.HEADER_WORDS))
    [t] = lattice_engine(page, lines, [words])
    assert [c.name for c in t.columns] == ["Place 0", "Walker Opening pair", "Tally 0.0"] and len(t.rows) == 3


def test_the_highest_of_the_readers_headers_in_the_grid_sets_its_depth():
    """Two of the reader's headers drawn in one grid, the second on a bold line under its first row: the highest sets
    the header's depth, and the bold line is a row."""
    pdf = PdfSpec()
    p = _page(pdf)
    ys = levels(5)
    rule(p, XS, ys)
    write(p, XS, ys, [HEADER, ROWS[0], ["Elm", "Oak", "Ash"], ROWS[1], ROWS[2]], bold=(0, 2))
    page, lines = body(pdf)
    [reading] = body_table.reader_engine(page, lines)
    bold = [w for line in lines for w in line.words if w.text in ("Elm", "Oak", "Ash")]
    lower = dataclasses.replace(reading, header=tuple(HeaderCell(w.text, w.box, k, k, 0) for k, w in enumerate(bold)))
    [t] = lattice_engine(page, lines, [lower, reading])
    assert [c.name for c in t.columns] == HEADER and len(t.rows) == 4


def _labelled(row):
    """A header of a heading, a label over two bands and a heading; `row` the first under it; two rows of figures."""
    xs = [20, 60, 80, 100, 140]
    ys = levels(5)
    pdf = PdfSpec()
    p = _page(pdf)
    rule(p, xs, ys, missing={("v", 2, 0)})
    write(p, xs, ys, [["Walker", "Elm", "", "Tally"], row, ["Amber Quill", "7", "8", "15"],
                      ["Basil Reed", "6", "6", "12"], ["Cedar Vale", "5", "4", "9"]], bold=(0,))
    return pdf


def test_a_row_with_a_word_under_no_label_is_no_row_of_headings():
    """Under the label its row has words in two cells, but a word under a heading of one band too: no row of
    headings, a row."""
    [t] = read(_labelled(["", "R1", "R2", "Max"]))
    assert t.columns == ["Walker", "Elm", "Tally"]
    assert t.rows[0] == ["", "R1 R2", "Max"]


def test_a_row_with_one_cell_under_a_label_is_no_row_of_headings():
    """A word in one cell under the label, of another kind than the column under it (a start not taken): no row of
    headings, a row."""
    [t] = read(_labelled(["", "NST", "", ""]))
    assert t.columns == ["Walker", "Elm", "Tally"]
    assert t.rows[0] == ["", "NST", ""]


def test_a_first_column_under_no_heading_joins_the_column_on_its_right():
    pdf = PdfSpec()
    p = _page(pdf)
    ys = levels(3)
    rule(p, XS, ys)
    write(p, XS, ys, [["", "Walker", "Tally"]] + ROWS[:2])
    [t] = read(pdf)
    assert t.columns == ["Walker", "Tally"] and t.rows == [["1 Amber Quill", "12.5"], ["2 Basil Reed", "11.0"]]
    assert t.reading.columns[0].x0 == pytest.approx(20, abs=0.2)


def test_grids_one_under_the_other_replace_the_readers_table_top_to_bottom():
    """The reader's table across two ruled tables drawn one under the other, the lower one wider to the left: they
    replace it top to bottom, not left to right."""
    pdf = PdfSpec()
    p = _page(pdf)
    ys = levels(3)
    rule(p, [30, 55, 110, 150], ys)
    write(p, [30, 55, 110, 150], ys, [HEADER] + ROWS[:2])
    low = levels(2, top=82)
    rule(p, XS, low)
    write(p, XS, low, [HEADER, ROWS[2]])
    page, lines = body(pdf)
    one = _one_table(page, lines, body_table.reader_engine(page, lines))
    out = replace(page, lines, [one])
    assert [[r.parts[0][0][0].text for r in t.rows] for t in out] == [["1", "2"], ["3"]]


def test_a_first_row_repeating_the_header_is_a_row():
    """A new table asks a row of headings under the body's first: the first row, bold and repeating the header, is a row."""
    pdf = PdfSpec()
    p = _page(pdf)
    ys = levels(4)
    rule(p, XS, ys)
    write(p, XS, ys, [HEADER, HEADER, ROWS[0], ROWS[1]], bold=(0, 1))
    page, lines = body(pdf)
    [t] = lattice_engine(page, lines, body_table.reader_engine(page, lines))
    assert len(t.rows) == 3


def test_a_heading_over_values_of_two_kinds_is_no_value():
    """A row of headings under labels, the column under one of them holding a figure and a word (a start not taken):
    its heading is not of the one kind the column holds, and the row joins the header."""
    xs = [20, 60, 75, 90, 105, 120, 135, 150]
    ys = levels(4)
    pdf = PdfSpec()
    p = _page(pdf)
    rule(p, xs, ys, missing={("v", k, 0) for k in (2, 3, 5, 6)} | {("h", 1, 0)})
    write(p, xs, ys, [["Walker", "Elm", "", "", "Oak", "", ""]], bold=(0,))
    write(p, xs, ys, [[], ["", "R1", "R2", "R3", "R1", "R2", "R3"]], bold=())
    write(p, xs, ys, [[], [], ["Amber Quill", "7", "8", "9", "6", "5", "4"],
                      ["Basil Reed", "6", "6", "6", "NST", "7", "7"]], bold=())
    page, lines = body(pdf)
    [t] = lattice_engine(page, lines)
    assert names(t.header, len(t.columns)) == ["Walker", "Elm R1", "Elm R2", "Elm R3", "Oak R1", "Oak R2", "Oak R3"]


def test_a_header_cell_joining_a_word_of_an_open_corner_lies_in_the_grid():
    """A small table's corner left open, the team's code in it, beside the first heading: the reader joins the two
    in one header cell, whose middle lies in the open corner, no cell of the grid but in its box. The header lies in
    the grid, which replaces the reader's table (a cell of the reader's header may join words of several boxes)."""
    xs = [20, 46, 70, 90]
    ys = levels(3)
    pdf = PdfSpec()
    p = _page(pdf)
    rule(p, xs, ys, missing={("h", 0, 0), ("v", 0, 0)})
    write(p, xs, ys, [["Elm", "M/A", "%"], ["2PT", "3/5", "60"], ["3PT", "1/4", "25"]])
    page, lines = body(pdf)
    readings = body_table.reader_engine(page, lines)
    assert [h.text for h in readings[0].header] == ["Elm M/A", "%"]
    [t] = replace(page, lines, readings)
    assert t.source.engine is Engine.LATTICE and [c.name for c in t.columns] == ["M/A", "%"]


def test_a_readers_table_whose_header_is_read_from_no_words_stands():
    """A table of the reader whose header cells were read from no words: nothing places its header, so no grid is
    known to hold it, and it stands."""
    page, lines = body(ruled_table())
    [reading] = body_table.reader_engine(page, lines)
    headless = dataclasses.replace(reading, header=tuple(dataclasses.replace(h, box=None) for h in reading.header))
    assert replace(page, lines, [headless]) == [headless]


def test_a_box_under_one_of_two_tables_the_reader_reads_as_one_leaves_its_reading():
    """Two ruled tables set beside each other, the reader's table across both, and under the left one a box holding a line the
    reader reads as a row: the box is not beside the grids holding the header (it shares the left one's width), but
    it is drawn wholly under their foot, so both grids replace the reader's table, and the box's line is in no
    table."""
    pdf = _abreast()
    p = pdf.pages[0]
    rule(p, [15, 90], [79, 85])
    p.text(16.5, 80, "Warden", 9).text(31.5, 80, "Elm Hall", 9)
    page, lines = body(pdf)
    readings = body_table.reader_engine(page, lines)
    one = _one_table(page, lines, readings)
    header = tuple(h for r in readings for h in r.header)
    one = dataclasses.replace(one, header=header)
    words = [w for line in lines for w in line.words if w.box.top > 79]
    one = dataclasses.replace(one, rows=one.rows + (RowRead(((tuple(words[:1]), tuple(words[1:])),)),))
    out = replace(page, lines, [one])
    assert [t.source.engine for t in out] == [Engine.LATTICE, Engine.LATTICE]
    assert "Warden" not in {w.text for t in out for w in _row_words(t)}


def test_a_box_beside_drawn_level_with_the_tables_side_is_beside():
    """A box set lower right of the table, its left side drawn within the drawing's tolerance of the table's right
    side's line: it overlaps the table in width by less than that tolerance, so it is beside, its words, which the
    reader reads as a row, are in no table, and the table replaces the reader's."""
    pdf = PdfSpec()
    p = _page(pdf)
    ys = levels(3)
    rule(p, [15, 30, 90], ys)
    write(p, [15, 30, 90], ys, [HEADER[:2], ROWS[0][:2], ROWS[1][:2]])
    rule(p, [89.8, 130], [ys[-1] + 1, ys[-1] + 7])
    p.text(91.3, ys[-1] + 2, "Elm Hall", 9)
    page, lines = body(pdf)
    [reading] = body_table.reader_engine(page, lines)
    hall = [w for line in lines for w in line.words if w.text in ("Elm", "Hall")]
    longer = dataclasses.replace(reading, rows=reading.rows + (RowRead((((), tuple(hall)),)),))
    [t] = replace(page, lines, [longer])
    assert t.source.engine is Engine.LATTICE and len(t.rows) == 2


def test_a_word_in_a_box_open_to_the_outside_of_a_grid_with_no_word_lies_in_the_cell_around_it():
    """Three small boxes drawn in a cell of the table, the middle one open at its top and holding a word of the row:
    the small grid holds no word in a cell, so the word lies in the table's cell, and the table replaces the
    reader's."""
    pdf = ruled_table(rows=[["1", "", "12.5"]] + ROWS[1:])
    p = pdf.pages[0]
    rule(p, [80, 84, 96, 100], [TOP + 5.8, TOP + 9.2], missing={("h", 0, 1)})
    p.text(86, TOP + 6, "Quill", 9)
    page, lines = body(pdf)
    readings = body_table.reader_engine(page, lines)
    assert readings[0].rows[0].parts[0][1][0].text == "Quill"
    [t] = replace(page, lines, readings)
    assert t.source.engine is Engine.LATTICE and [w.text for w in t.rows[0].parts[0][1]] == ["Quill"]


def test_the_grids_kept_on_a_page_are_found_again_when_its_drawing_is():
    """The grids are kept with the drawing they are found from: a page drawn anew is ruled anew."""
    page = read_pdf(ruled_table().build()).pages[0]
    [grid] = grids(page)
    assert grids(page) == [grid]
    page.edges = [e for e in page.edges if e.vertical or e.box.top < TOP + PITCH]
    assert grids(page) == []


# -- a ruled row of values is no header row -----------------------------------------------------------------

LOW = 2.25          # the header's words set so low in their cell that their feet lie 0.4 mm under its rule


def _written(header_rows, rows, dys, bold=(0,), bold_cells=()):
    """A grid of one row a line, each line's words written `dys` mm under its row's top (the first row's by default);
    the rows in `bold` are set bold, and so are the cells `(row, column)` in `bold_cells`."""
    pdf = PdfSpec()
    p = _page(pdf)
    every = header_rows + rows
    ys = levels(len(every))
    rule(p, XS, ys)
    for j, row in enumerate(every):
        for i, text in enumerate(row):
            p.text(XS[i] + 1.5, ys[j] + (dys if j == 0 else 1.0), text, 9, bold=j in bold or (j, i) in bold_cells)
    return pdf


def test_a_header_set_low_in_its_cell_takes_no_record_of_figures_with_it():
    """The reader's header reaches the first record, under the rule the header's words reach under; the grid gives
    the record back: a row of figures alone under cells of figures alone is a row of the column's values."""
    pdf = _written([["Rank", "Walker", "Tally"]], ROWS, LOW)
    page, lines = body(pdf)
    [reading] = body_table.reader_engine(page, lines)
    assert [h.text for h in reading.header][0] == "Rank 1"              # the reader's header holds a record
    [t] = read(pdf)
    assert t.columns == ["Rank", "Walker", "Tally"] and t.rows == ROWS


def test_a_lower_header_row_of_headings_over_figures_stays_in_the_header():
    pdf = _written([["Place", "Walker", "Tally"], ["Rank", "Name", "Points"]], ROWS, LOW, bold=(0, 1))
    [t] = read(pdf)
    assert t.columns == ["Place Rank", "Walker Name", "Tally Points"]
    assert len(t.rows) == 3


def test_a_lower_header_row_holding_a_figure_over_a_column_of_words_stays_in_the_header():
    rows = [["1", "Amber Quill", "Home"], ["2", "Basil Reed", "Away"], ["3", "Cedar Vale", "Home"]]
    pdf = _written([["Season", "Walker", "Tally"], ["Rank", "9", "Points"]], rows, LOW)
    [t] = read(pdf)
    assert t.columns == ["Season Rank", "Walker 9", "Tally Points"]
    assert len(t.rows) == 3


def test_a_first_row_of_figures_over_figures_is_the_header_and_never_asked():
    rows = [["1", "2", "3"], ["4", "5", "6"], ["7", "8", "9"]]
    pdf = _written([["2024", "2025", "2026"]], rows, 1.0)
    [t] = read(pdf)
    assert t.columns == ["2024", "2025", "2026"] and len(t.rows) == 3
    page, lines = body(pdf)
    [grid_read] = lattice_engine(page, lines, body_table.reader_engine(page, lines))       # the grid is a table itself
    assert len(grid_read.header) == 3 and len(grid_read.rows) == 3


def test_a_row_whose_column_holds_a_word_under_it_is_no_row_of_values():
    """Figures in a column, but a record under them holds a word there: the reader's header keeps the row."""
    rows = [["1", "Amber Quill", "12.5"], ["2", "Basil Reed", "11.0"], ["n/a", "Cedar Vale", "n/a"]]
    [t] = read(_written([["Rank", "Walker", "Tally"]], rows, LOW))
    assert t.columns == ["Rank 1", "Walker Amber Quill", "Tally 12.5"] and len(t.rows) == 2


# -- a reader's table run past its grids' foot or top ------------------------------------------------------------

def test_a_line_of_names_under_three_grids_one_under_another_leaves_the_readers_table():
    """The reader's table across three ruled tables drawn one under another, and a line of names under the last: the
    line lies under the foot of the grid holding the header, in no grid, and the three grids replace the table."""
    pdf = PdfSpec()
    p = _page(pdf)
    tops = [TOP, TOP + 20, TOP + 40]
    for top, row in zip(tops, ROWS):
        ys = levels(2, top=top)
        rule(p, XS, ys)
        write(p, XS, ys, [HEADER, row])
    p.text(21.5, TOP + 52, "Stewards: Elm Hall, Ash Moor", 9)
    page, lines = body(pdf)
    one = _one_table(page, lines, body_table.reader_engine(page, lines))
    one = dataclasses.replace(one, rows=one.rows + (RowRead((([w for line in lines for w in line.words
                                                                if w.box.top > TOP + 51],),)),))
    out = replace(page, lines, [one])
    assert [t.source.engine for t in out] == [Engine.LATTICE] * 3
    assert [[r.parts[0][0][0].text for r in t.rows] for t in out] == [["1"], ["2"], ["3"]]


def test_a_mark_beside_a_row_keeps_the_reading_of_a_table_beside_a_box_that_is_no_table():
    """A ruled table, a box beside it that is no table (a name per band), and a mark set beside the box in line with
    a row, in no grid: the box's words are beside, but the mark lies on a line of the grid's rows, neither under its
    foot nor over its top, and the reader's reading stands, the box's lines its rows."""
    pdf = _beside([100, 175], [[], ["Bench Elm"], ["Coach Oak"]])
    pdf.pages[0].text(180, TOP + PITCH + 1, "*", 9)
    page, lines = body(pdf)
    [reader] = body_table.reader_engine(page, lines)
    words = [w for line in lines for w in line.words if w.box.top > TOP + PITCH and w.box.x0 > 95]
    longer = dataclasses.replace(reader, left_out=reader.left_out + (tuple(words),))
    assert replace(page, lines, [longer]) == [longer]


@pytest.mark.parametrize("over", ["a word", "a frame"])
def test_a_readers_line_over_the_grids_top_leaves_its_table(over):
    """A line the reader's table holds set over the top of the grid holding its header, in no grid or in a frame that
    replaces nothing: it lies over the upper edge, and the grid replaces the table."""
    pdf = ruled_table()
    p = pdf.pages[0]
    if over == "a frame":
        rule(p, [20, 150], [TOP - 9, TOP - 3])
    p.text(21.5, TOP - 8, "Course of the north", 9)
    page, lines, longer = _longer(pdf, under=0)
    longer = dataclasses.replace(longer, rows=longer.rows[:-1] + (RowRead(((tuple(
        w for line in lines for w in line.words if w.box.bottom < TOP),),)),))
    [t] = replace(page, lines, [longer])
    assert t.source.engine is Engine.LATTICE and len(t.rows) == 3


def _box_under(rows, xs):
    """A ruled table, and a grid of `rows` drawn under it at `xs`, none bold."""
    pdf = ruled_table()
    p = pdf.pages[0]
    ys = levels(len(rows), top=TOP + 4 * PITCH + 4)
    rule(p, xs, ys)
    write(p, xs, ys, rows, bold=())
    return pdf


def test_a_grid_of_headings_under_the_table_keeps_the_readers_reading():
    """Under the table a grid whose first row holds headings in several cells, its other rows a label each and cells
    left blank to write in (a box of signatures): it draws a table of its own that is not read, so it holds the
    reader's table, whose rows it took, as today."""
    pdf = _box_under([["", "Judge North", "Judge South", "Judge West"], ["Name:", "", "", ""], ["Mark:", "", "", ""]],
                     [20, 45, 80, 115, 150])
    page, lines = body(pdf)
    readings = body_table.reader_engine(page, lines)
    assert "Judge" in {w.text for r in readings for w in _row_words(r)}
    assert replace(page, lines, readings) == readings


@pytest.mark.parametrize("rows, xs", [
    ([["Laps", "12"], ["Walkers", "3"], ["Best", "9.5"]], [20, 60, 150]),        # labels and their values
    ([["Kept by:", ""], ["Role:", ""], ["Sign:", ""]], [20, 60, 150]),            # labels and blanks
    ([["Laps", "12", "14"], ["Walkers", "3", "4"]], [20, 60, 100, 150]),          # a label and values in a row
    ([["Judge North", "Judge South"], ["Ash Moor", "Elm Hall"]], [20, 80, 150]),  # headings over names
    ([["Judge North", "Judge South"]], [20, 80, 150]),                            # headings alone
    ([["Laps", "12", "14"], ["Walkers", "", ""]], [20, 60, 100, 150]),            # values over blanks
], ids=["values", "blanks", "row of values", "headings over names", "headings alone", "values over blanks"])
def test_a_grid_under_the_table_drawing_no_headings_over_blanks_leaves_the_readers_table(rows, xs):
    """Under the table a grid that draws no headings over blanks (a first row with words in one cell, or a cell of
    figures alone, or rows under it as full, or none): it is drawn wholly under the foot and replaces nothing, and
    the table's grid replaces the reader's table that took its lines (a frame:
    test_a_box_under_the_table_leaves_the_readers_table)."""
    page, lines = body(_box_under(rows, xs))
    readings = body_table.reader_engine(page, lines)
    assert rows[0][0].split()[0] in {w.text for r in readings for w in _row_words(r) + [x for l in r.left_out
                                                                                        for x in l]}
    out = replace(page, lines, readings)
    assert [t.source.engine for t in out][:1] == [Engine.LATTICE] and len(out[0].rows) == 3


def test_a_signature_block_set_on_rules_under_the_table_keeps_the_readers_reading():
    """Under the table, in no grid, two headings and a label set on rules drawn to write on, outside every grid (a
    signature block): the label's line stands on such a rule, so it is a form's line, not a note, and the reader's
    table, which took the block's lines, stands as today."""
    pdf = ruled_table()
    p = pdf.pages[0]
    y = TOP + 4 * PITCH + 4
    p.text(60, y, "Name", 9).text(110, y, "Signature", 9)
    p.text(21.5, y + 6, "Steward:", 9)
    for level in (y + 9.25, y + 16.25):
        p.line(58, level, 105).line(108, level, 150)
    page, lines = body(pdf)
    readings = body_table.reader_engine(page, lines)
    assert "Steward:" in {w.text for r in readings for w in _row_words(r)}
    assert replace(page, lines, readings) == readings


@pytest.mark.parametrize("sides", [XS, [20, 45, 90, 110, 150], [20, 45, 150]], ids=["the same", "one more", "joined"])
def test_a_grid_under_the_table_drawing_its_columns_again_keeps_the_readers_reading(sides):
    """Under the table a grid with no header, drawing the table's inner sides again (or every one of its own among
    the table's): the table goes on in it, and the reader's table, whose rows run on into it, stands (the region pass
    reads it, regions.py)."""
    pdf = ruled_table(rows=ROWS[:2])
    p = pdf.pages[0]
    low = levels(2, top=TOP + 3 * PITCH + 1.5)
    rule(p, sides, low)
    write(p, XS, low, [ROWS[2], ["4", "Dune Fern", "8.0"]], bold=())
    page, lines = body(pdf)
    readings = body_table.reader_engine(page, lines)
    assert "Dune" in {w.text for r in readings for w in _row_words(r)}
    assert replace(page, lines, readings) == readings


# -- a row of values must be as full as the rows under it -----------------------------------------------

FULL = [["1", "10", "12.5"], ["2", "11", "11.0"], ["3", "12", "9.5"]]
LABELS = ["Rank", "Lifts", "Tally"]


def _fill_cases():
    """(case, the header's rows, the rows, bold rows, the columns and how many rows the grid reads): each reads
    to the same tables whatever the rule's other conditions, so that a mutation of one is caught by a case."""
    return [
        # a line of sub-headings under the labels: figures in two bands of three, where the rows under it hold
        # figures in all three (a numbered line of headings, not a record)
        ("sub-headings", [LABELS, ["", "1", "2"]], FULL, (0, 1), ["Rank", "Lifts 1", "Tally 2"], 3),
        # a record with a word in a band where the rows under it hold none (it is the fuller): still a record
        ("fuller record", [LABELS], [["1", "Zed", "12.5"], ["2", "", "11.0"], ["3", "", "9.5"]], (0,),
         LABELS, 3),
        # the rows under it, singly: a band the first of them holds (or the last) is a band asked
        ("first under row", [LABELS], [["1", "", "12.5"], ["2", "10", "11.0"], ["3", "", "9.5"]], (0,),
         ["Rank 1", "Lifts", "Tally 12.5"], 2),
        ("last under row", [LABELS], [["1", "", "12.5"], ["2", "", "11.0"], ["3", "10", "9.5"]], (0,),
         ["Rank 1", "Lifts", "Tally 12.5"], 2),
        # a band of names under it that it leaves blank: the rule asks every band with words, not the figure bands
        # only, so the row is the header's (a record keeps its name)
        ("names under it", [LABELS], [["1", "", "12.5"], ["2", "Zed", "11.0"], ["3", "Ivy", "9.5"]], (0,),
         ["Rank 1", "Lifts", "Tally 12.5"], 2),
        # the case the rule was made for: a full record under a header set low
        ("full record", [LABELS], FULL, (0,), LABELS, 3),
    ]


def _read_case(header_rows, rows, bold, bold_cells=()):
    t, = read(_written(header_rows, rows, LOW, bold=bold, bold_cells=bold_cells))
    return t.columns, len(t.rows)


@pytest.mark.parametrize("case, header_rows, rows, bold, columns, count", _fill_cases(),
                         ids=[c[0] for c in _fill_cases()])
def test_a_row_of_figures_under_the_header_is_a_record_only_when_it_has_words_where_the_rows_under_it_do(
        case, header_rows, rows, bold, columns, count):
    """lattice._values: a ruled row of figures the reader's header took is given back to the body only when it holds
    words in every upright band in which any row under it does (a line of sub-headings holds some of them)."""
    assert _read_case(header_rows, rows, bold) == (columns, count)


# -- ... and set as the rows under it, not as the header's first row ------------------------------------

NUMBERED = ["7", "8", "9"]


def _weight_cases():
    """(case, the header's rows, the rows, bold rows, bold cells, the columns and how many rows the grid reads).
    The weight is the set of the words' bold flags (bold, plain or mixed), the row's, the rows' under it, the header's
    first row's."""
    middle = {(j, 1) for j in range(1, 4)}                  # a record whose name is bold: its words are mixed
    return [
        # a numbered row set as the header (bold) over figures set plain: full, and still the header's
        ("numbered row set as the header", [LABELS, NUMBERED], FULL, (0, 1), (),
         ["Rank 7", "Lifts 8", "Tally 9"], 3),
        # the same row, set bold where the header is plain: not set as the rows under it either
        ("numbered row bold, header plain", [LABELS, NUMBERED], FULL, (1,), (),
         ["Rank 7", "Lifts 8", "Tally 9"], 3),
        # a record set as the records (mixed, the header bold): given back to the body, as a record is
        ("record set as the records", [LABELS], [["1", "Zed", "12.5"], ["2", "Ivy", "11.0"], ["3", "Kit", "9.5"]],
         (0,), middle, LABELS, 3),
        # a row set as the header's first row and as the rows under it alike (all bold): the weight tells nothing, the
        # row stays where the reader put it
        ("every row bold", [LABELS], FULL, (0, 1, 2, 3), (), ["Rank 1", "Lifts 10", "Tally 12.5"], 2),
        # a plain row over a plain record and a record with one bold figure: the rows under it, all of them, are
        # mixed, and the row is not set as they are (the weight is all the rows' under it, not the next one's)
        ("one bold figure in the last record", [LABELS], FULL, (0,), {(3, 1)},
         ["Rank 1", "Lifts 10", "Tally 12.5"], 2),
    ]


@pytest.mark.parametrize("case, header_rows, rows, bold, cells, columns, count", _weight_cases(),
                         ids=[c[0] for c in _weight_cases()])
def test_a_full_row_of_figures_is_a_record_only_when_set_as_the_rows_under_it_not_as_the_headers_first_row(
        case, header_rows, rows, bold, cells, columns, count):
    """lattice._values: beside the fill, the row's words are set as the rows under it (bold, plain or mixed, all
    alike) and not as the header's first row; nothing else is asked (no drawing, no title)."""
    assert _read_case(header_rows, rows, bold, cells) == (columns, count)


_FILL_CONDITION = "if not set().union(*below) <= set(mine):"
_UNDER_WEIGHT = "if mine_weight != _weight([w for b in under for w in band_words[b]]):"
_HEAD_WEIGHT = "if mine_weight == _weight(band_words[head]):"
# Each condition of the fill, mutated in memory: (old text, new text). A mutated rule must read one case other than
# it is asked to.
_MUTATIONS = {
    "the fill is not asked": (_FILL_CONDITION, "if False:"),
    "any band shared is enough": (_FILL_CONDITION, "if not set().union(*below) & set(mine):"),
    "the row's bands equal theirs": (_FILL_CONDITION, "if not set().union(*below) == set(mine):"),
    "theirs are the row's, reversed": (_FILL_CONDITION, "if not set(mine) <= set().union(*below):"),
    "the first row under it only": (_FILL_CONDITION, "if not set(below[0]) <= set(mine):"),
    "the last row under it only": (_FILL_CONDITION, "if not set(below[-1]) <= set(mine):"),
    "the weight under it is not asked": (_UNDER_WEIGHT, "if False:"),
    "the weight is not the rows' under it": (_UNDER_WEIGHT, _UNDER_WEIGHT.replace("!=", "==")),
    "the rows' under it weighed as the header's first row": (
        _UNDER_WEIGHT, "if mine_weight != _weight(band_words[head]):"),
    "the row weighed as the header's first row": (
        _UNDER_WEIGHT, "if _weight(band_words[head]) != _weight([w for b in under for w in band_words[b]]):"),
    "the weight is the next row's only": (
        _UNDER_WEIGHT, "if mine_weight != _weight(band_words[under[0]]):"),
    "the header's weight is not asked": (_HEAD_WEIGHT, "if False:"),
    "the weight is the header's first row's": (_HEAD_WEIGHT, _HEAD_WEIGHT.replace("==", "!=")),
    "the figure bands under it only": (
        _FILL_CONDITION,
        "if not {i for row in below for i, ws in row.items() if _profile(ws) == FIGURES} <= set(mine):"),
}


def _mutated_values(old: str, new: str):
    import inspect
    source = inspect.getsource(lattice._values)
    assert old in source, old
    namespace = dict(vars(lattice))
    exec(source.replace(old, new), namespace)
    return namespace["_values"]


@pytest.mark.parametrize("name", sorted(_MUTATIONS))
def test_each_condition_of_the_rule_is_caught_by_a_case(name, monkeypatch):
    monkeypatch.setattr(lattice, "_values", _mutated_values(*_MUTATIONS[name]))
    read_as = [(case, _read_case(h, r, b)) for case, h, r, b, _c, _n in _fill_cases()]
    read_as += [(case, _read_case(h, r, b, cells)) for case, h, r, b, cells, _c, _n in _weight_cases()]
    asked = [(case, (c, n)) for case, _h, _r, _b, c, n in _fill_cases()]
    asked += [(case, (c, n)) for case, _h, _r, _b, _cells, c, n in _weight_cases()]
    assert read_as != asked, f"{name}: no case reads differently"
