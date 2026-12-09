"""Records against wrapped lines: a pass over the tables as read that joins
to the record above it a line that is one cell of text, where the content stream writes that line inside the record.
Generated reports with invented words (tests/pdfgen.py), each written in the order a case asks: a table read from its
words, the reader's, whose second record has a second printed line.
"""
from __future__ import annotations

import dataclasses
from collections import Counter

import pytest

from parseiropdf.pdf import body_table, columns, lattice, records
from parseiropdf.pdf.body_table import read_body_tables
from parseiropdf.pdf.document import read_pdf
from parseiropdf.pdf.drawing import drawing
from parseiropdf.pdf.reading import Engine, Evidence, Layer, RowRead, Source, as_body_table
from tests.pdfgen import PdfSpec, report_page

XS = [20, 45, 80, 110]
HEADER = ["Place", "Walker", "Club", "Tally"]
R1 = ["1", "Amber", "Quill", "12.5"]
R2 = ["2", "Basil", "Reed", "11.0"]
R3 = ["3", "Cedar", "Dune", "9.5"]
TOPS = (66, 70.5, 79.5)                 # the three records' first lines; a second line of the second at 75


def wrapped(more=((1, 75, "Lanemoss"),), *, order="cells", r2=R2, tops=TOPS, bold=False, early=False, rule=None,
            dotted=None):
    """A header set in bold and three records under it, the second with the lines of `more` set under its first line,
    each (column, top, text). Written in `order`: "cells", the second record cell by cell, each cell's lines in turn
    (a line of `more` written with the cell of its column); "lines", line by line; "columns", the whole table column by
    column. `early`: the second record's first word written before the first record's last. `rule`: a ruling drawn
    from x0 to x1 at a top, (x0, top, x1); `dotted`, the same drawn in dots. The lines of `more` in bold when
    `bold`."""
    pdf = PdfSpec()
    p = report_page(pdf, body=False)
    t1, t2, t3 = tops
    head = [(k, 60, text, True) for k, text in enumerate(HEADER)]
    first = [(k, t1, text, False) for k, text in enumerate(R1)]
    cells = [[(k, t2, text, False)] + [(c, top, text, bold) for c, top, text in more if c == k]
             for k, text in enumerate(r2)]
    last = [(k, t3, text, False) for k, text in enumerate(R3)]
    if order == "cells":
        second = [item for cell in cells for item in cell]
        items = head + (first[:-1] + second[:1] + first[-1:] + second[1:] if early else first + second) + last
    elif order == "lines":
        items = head + first + [cell[0] for cell in cells] + [item for cell in cells for item in cell[1:]] + last
    else:
        items = [item for k in range(len(XS))
                 for item in [head[k], first[k], *cells[k], last[k]]]
    for k, top, text, b in items:
        if text:
            p.text(XS[k], top, text, 9, bold=b)
    if rule is not None:
        p.line(*rule)
    if dotted is not None:
        x0, top, x1 = dotted
        p.dots(x0, top, [k * 1.02 for k in range(int((x1 - x0) / 1.02) + 1)], size=0.17)
    return pdf


def readings(pdf: PdfSpec):
    """The page and its tables as the default reads them (the lattice and the columns engine on)."""
    page = read_pdf(pdf.build()).pages[0]
    lines = body_table._body_lines(page, None)
    found = body_table.reader_engine(page, lines)
    found = lattice.replace(page, lines, found)
    return page, columns.replace(page, lines, found)


def regrouped(pdf: PdfSpec):
    page, found = readings(pdf)
    return [as_body_table(reading) for reading in records.regroup(page, found)]


def rows_of(pdf: PdfSpec):
    [t] = regrouped(pdf)
    return t.rows


AS_READ = [R1, R2, ["", "Lanemoss", "", ""], R3]


# -- what is joined ------------------------------------------------------------------------------------------------

def test_a_cells_second_line_written_before_the_rows_later_cells_is_one_record_its_text_in_the_order_of_its_lines():
    """1. A second line of the Walker cell, written with its cell, before the record's Club and Tally."""
    pdf = wrapped()
    [before] = [as_body_table(r) for r in readings(pdf)[1]]
    assert before.rows == AS_READ
    [t] = regrouped(pdf)
    assert t.rows == [R1, ["2", "Basil Lanemoss", "Reed", "11.0"], R3]
    assert [len(r.parts) for r in t.reading.rows] == [1, 2, 1]
    assert t.columns == HEADER and t.unplaced == 0


def test_a_cell_of_three_lines_is_one_record_of_three_lines():
    """6."""
    pdf = wrapped(((1, 75, "Lanemoss"), (1, 79.5, "Fenwick")), tops=(66, 70.5, 84))
    [t] = regrouped(pdf)
    assert t.rows == [R1, ["2", "Basil Lanemoss Fenwick", "Reed", "11.0"], R3]
    assert [len(r.parts) for r in t.reading.rows] == [1, 3, 1]


# -- what is not ---------------------------------------------------------------------------------------------------

def test_the_same_line_in_the_rows_last_cell_is_a_row_of_its_own():
    """2. Written with the last cell, it is written after the record's last word: the stream shows nothing."""
    assert rows_of(wrapped(((3, 75, "Lanemoss"),))) == [R1, R2, ["", "", "", "Lanemoss"], R3]


def test_the_same_line_written_after_its_record_is_a_row_of_its_own():
    assert rows_of(wrapped(order="lines")) == AS_READ


def test_a_second_line_of_two_cells_is_a_row_of_its_own():
    """3. A line with two cells holds a cell of its own."""
    pdf = wrapped(((1, 75, "Lanemoss"), (2, 75, "Vale")))
    assert rows_of(pdf) == [R1, R2, ["", "Lanemoss", "Vale", ""], R3]


def test_a_second_line_of_figures_alone_is_a_row_of_its_own():
    """4. A cell of figures alone is a value."""
    assert rows_of(wrapped(((1, 75, "57.25"),))) == [R1, R2, ["", "57.25", "", ""], R3]


def test_a_second_line_in_a_column_the_record_leaves_empty_written_inside_the_record_is_its_cell():
    """5. Whether a line of the record fills the column is not asked (the design's condition 3: no page of the open
    sets, nor of the 415 unlabelled pages, reads otherwise without it): written inside the record, it is its cell.
    Written after the record, it is a row of its own."""
    pdf = wrapped(((2, 75, "Lanemoss"),), r2=["2", "Basil", "", "11.0"])
    assert rows_of(pdf) == [R1, ["2", "Basil", "Lanemoss", "11.0"], R3]
    pdf = wrapped(((2, 75, "Lanemoss"),), r2=["2", "Basil", "", "11.0"], order="lines")
    assert rows_of(pdf) == [R1, ["2", "Basil", "", "11.0"], ["", "", "Lanemoss", ""], R3]


def test_a_table_written_column_by_column_is_untouched():
    """7. Written by columns, every line is written inside the line above: the order shows nothing."""
    pdf = wrapped(order="columns")
    page, found = readings(pdf)
    assert records.regroup(page, found) == found
    assert [as_body_table(r).rows for r in found] == [AS_READ]


def test_a_table_with_a_record_written_inside_the_record_above_it_is_untouched():
    """8. The second record's first word written before the first record's last: the table is not written by rows."""
    pdf = wrapped(early=True)
    page, found = readings(pdf)
    assert records.regroup(page, found) == found
    assert [as_body_table(r).rows for r in found] == [AS_READ]


def test_a_second_line_whose_height_overlaps_the_line_under_it_is_not_joined():
    """9. Two printed lines do not lie across each other: a line that does is set half a line off, or clipped."""
    assert rows_of(wrapped(tops=(66, 70.5, 77))) == AS_READ


def test_a_second_line_whose_height_overlaps_the_records_last_line_is_not_joined():
    assert rows_of(wrapped(((1, 72.7, "Lanemoss"),))) == AS_READ


def test_lines_set_closer_than_snap_apart_are_clear_of_each_other():
    """The line under it set to overlap its height by less than SNAP: the record goes on."""
    [t] = regrouped(wrapped(tops=(66, 70.5, 78.0)))
    assert t.rows == [R1, ["2", "Basil Lanemoss", "Reed", "11.0"], R3]


def test_the_line_under_it_is_the_next_records_first_line():
    """The next record read as two printed lines, its first overlapping the line's height: not joined."""
    page, [reading] = readings(wrapped(tops=(66, 70.5, 77)))
    [first] = reading.rows[3].parts
    second = tuple(tuple(dataclasses.replace(w, box=dataclasses.replace(w.box, top=w.box.top + 9,
                                                                        bottom=w.box.bottom + 9), seq=w.seq + 100)
                         for w in cell) for cell in first)
    rows = reading.rows[:3] + (RowRead((first, second)),)
    reading = dataclasses.replace(reading, rows=rows)
    [t] = records.regroup(page, [reading])
    assert t is reading


def test_a_ruling_over_the_records_own_lines_parts_no_line_from_it():
    """Only the record's last line and the line are looked between: a ruling drawn under the record's first line,
    beside its second, does not part its third."""
    more = ((1, 75, "Lanemossvale"), (1, 79.5, "Fen"))
    pdf = wrapped(more, tops=(66, 70.5, 84), rule=(43, 74.3, 50))
    [t] = regrouped(pdf)
    assert t.rows == [R1, ["2", "Basil Lanemossvale Fen", "Reed", "11.0"], R3]


def test_a_ruling_drawn_between_the_line_and_the_record_over_the_line_parts_them():
    """10. A border between two lines parts them."""
    assert rows_of(wrapped(rule=(43, 74.3, 78))) == AS_READ


def test_a_ruling_between_them_drawn_beside_the_line_does_not_part_them():
    [t] = regrouped(wrapped(rule=(108, 74.3, 125)))
    assert t.rows == [R1, ["2", "Basil Lanemoss", "Reed", "11.0"], R3]


def test_a_ruling_over_the_line_drawn_under_it_does_not_part_it_from_the_record():
    [t] = regrouped(wrapped(rule=(43, 78.8, 78)))
    assert t.rows == [R1, ["2", "Basil Lanemoss", "Reed", "11.0"], R3]


def test_a_dotted_ruling_between_them_does_not_part_them():
    """A rule drawn in dots (a leader's, a guide's) is no border."""
    pdf = wrapped(dotted=(43, 74.3, 78))
    page, _ = readings(pdf)
    assert [r.dotted for r in drawing(page).horizontal if 74 < r.level < 75] == [True]
    [t] = regrouped(pdf)
    assert t.rows == [R1, ["2", "Basil Lanemoss", "Reed", "11.0"], R3]


def test_a_row_of_two_printed_lines_is_not_joined():
    """A row the reading already gives two lines is a record of its own."""
    page, [reading] = readings(wrapped())
    rows = reading.rows[:2] + (RowRead(reading.rows[2].parts + reading.rows[3].parts),)
    reading = dataclasses.replace(reading, rows=rows)
    [t] = records.regroup(page, [reading])
    assert t is reading


def test_a_line_joined_to_a_groups_heading_keeps_its_flag():
    """A row joined is the record's parts and then the line's, the record's flag kept."""
    page, [reading] = readings(wrapped())
    rows = tuple(dataclasses.replace(row, group=True) if q == 1 else row for q, row in enumerate(reading.rows))
    [t] = records.regroup(page, [dataclasses.replace(reading, rows=rows)])
    assert [len(row.parts) for row in t.rows] == [1, 2, 1]
    assert as_body_table(t).groups == (1,)


def test_a_groups_heading_is_not_joined_and_stays_flagged():
    """11. The second line flagged as a group's heading: a heading is a row of its own."""
    page, [reading] = readings(wrapped())
    rows = tuple(dataclasses.replace(row, group=True) if q == 2 else row for q, row in enumerate(reading.rows))
    reading = dataclasses.replace(reading, rows=rows)
    [t] = records.regroup(page, [reading])
    assert t is reading
    assert as_body_table(t).groups == (2,)


def test_a_second_line_in_column_one_written_inside_the_record_leaves_the_table_as_read():
    """8. A line that starts at the table's left, written inside the line above: the table is not written by rows
    (a group's heading, bold, flagged, is such a line)."""
    for bold in (False, True):
        pdf = wrapped(((0, 75, "Novices"),), bold=bold)
        page, found = readings(pdf)
        assert records.regroup(page, found) == found
        [t] = [as_body_table(r) for r in found]
        assert t.rows == [R1, R2, ["Novices", "", "", ""], R3]
        assert t.groups == ((2,) if bold else ())


def test_a_word_whose_place_in_the_stream_is_not_known_is_not_joined():
    """12. Every place known: the second line's word, then the record's last word, with none."""
    pdf = wrapped()
    for unknown in ("Lanemoss", "11.0"):
        page, found = readings(pdf)
        [reading] = found
        rows = tuple(dataclasses.replace(row, parts=tuple(tuple(tuple(
            dataclasses.replace(w, seq=-1) if w.text == unknown else w for w in cell) for cell in part)
            for part in row.parts)) for row in reading.rows)
        reading = dataclasses.replace(reading, rows=rows)
        [t] = records.regroup(page, [reading])
        assert t is reading


def test_a_table_of_the_lattice_is_returned_as_given():
    """13. A grid's sides say what its records are: the same table, field by field."""
    page, [reading] = readings(wrapped())
    grid = dataclasses.replace(reading, source=Source(Engine.LATTICE, Evidence.GRID))
    [t] = records.regroup(page, [grid])
    assert t is grid


def test_every_word_of_every_row_is_in_a_row_after_in_its_column():
    """14. A row joined holds the parts of both rows: no word lost, none moved to another column, nothing else
    changed."""
    for pdf in (wrapped(), wrapped(((1, 75, "Lanemoss"), (1, 79.5, "Fenwick")), tops=(66, 70.5, 84))):
        page, found = readings(pdf)
        after = records.regroup(page, found)

        def placed(tables):
            return Counter((t, id(w), k) for t, reading in enumerate(tables) for row in reading.rows
                           for part in row.parts for k, cell in enumerate(part) for w in cell)
        assert placed(after) == placed(found)
        for a, b in zip(after, found):
            assert (a.page, a.columns, a.header, a.left_out, a.source) == (b.page, b.columns, b.header, b.left_out,
                                                                           b.source)
            assert len(a.rows) < len(b.rows)


def test_the_tables_are_returned_in_their_order_and_a_table_with_nothing_joined_as_given():
    pdf = wrapped(order="lines")
    page, found = readings(pdf)
    after = records.regroup(page, found)
    assert len(after) == len(found) and all(a is b for a, b in zip(after, found))
    assert records.regroup(page, []) == []


# -- the switch ----------------------------------------------------------------------------------------------------

def test_read_body_tables_runs_the_pass_last_when_its_layer_is_on():
    """Layer.RECORDS: the pass over the tables as every engine on read them, the regions' among them."""
    pdf = wrapped()
    joined = [R1, ["2", "Basil Lanemoss", "Reed", "11.0"], R3]
    for on in (Layer.LATTICE | Layer.COLUMNS, Layer.LATTICE | Layer.COLUMNS | Layer.REGIONS, Layer.SEAM):
        [t] = read_body_tables(read_pdf(pdf.build()), layers=on | Layer.RECORDS)
        assert t.rows == joined
        [t] = read_body_tables(read_pdf(pdf.build()), layers=on)
        assert t.rows == AS_READ
    assert read_body_tables(read_pdf(pdf.build()), layers=Layer.LATTICE | Layer.COLUMNS | Layer.RECORDS) == \
        regrouped(pdf)


def test_on_by_default_and_with_the_layer_off_the_pass_is_not_run(monkeypatch):
    """The records pass is on by default, the witness with it;
    with its layer off it is not run."""
    assert body_table.LAYERS == Layer.LATTICE | Layer.COLUMNS | Layer.RECORDS | Layer.WITNESS
    assert read_body_tables(read_pdf(wrapped().build())) == regrouped(wrapped())

    def refuse(*args):
        raise AssertionError("regrouped")
    monkeypatch.setattr(records, "regroup", refuse)
    monkeypatch.setattr(body_table, "LAYERS", Layer.LATTICE | Layer.COLUMNS)
    doc = read_pdf(wrapped().build())
    assert [t.rows for t in read_body_tables(doc)] == [AS_READ]
    read_body_tables(doc, layers=Layer.LATTICE | Layer.COLUMNS | Layer.REGIONS)
    with pytest.raises(AssertionError, match="regrouped"):
        read_body_tables(doc, layers=body_table.LAYERS | Layer.RECORDS)
