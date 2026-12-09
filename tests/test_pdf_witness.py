"""The witness and the grade (pdf/witness.py and the
hook in body_table.read_body_tables): with Layer.WITNESS on and the regions off, the page read a second time with the
region pass, and a table of the first reading that the second reads otherwise marked Mark.PARTS; the table changes in
nothing else. A table read from the page's grid says so (`grid`). And the words of a page's body as the reader places
them (body_table.body_words). Generated reports with invented words (tests/pdfgen.py).
"""
from __future__ import annotations

import dataclasses

from parseiropdf.pdf import body_table, regions, witness
from parseiropdf.pdf.body_table import body_words, read_body_tables
from parseiropdf.pdf.document import Box, Word, read_pdf
from parseiropdf.pdf.reading import (BodyTable, Engine, Evidence, HeaderCell, Layer, Mark, RowRead, Source,
                                       as_body_table, table)
from tests.pdfgen import PdfSpec, report_page
from tests.test_pdf_records import AS_READ, R1, R3, wrapped
from tests.test_pdf_regions import CARD, cards, levels, rule, write

DEFAULT = Layer.LATTICE | Layer.COLUMNS | Layer.RECORDS
ON = DEFAULT | Layer.WITNESS


def read(pdf: PdfSpec, layers=ON) -> list[BodyTable]:
    return read_body_tables(read_pdf(pdf.build()), layers=layers)


def card(mark: bool = True):
    """The left card of `cards` alone, one frame, with the "Q" set beside it."""
    pdf = PdfSpec()
    p = report_page(pdf, body=False)
    xs, ys = [15, 50, 72, 94], levels(3)
    rule(p, xs, ys)
    write(p, xs, ys, CARD)
    if mark:
        p.text(96, ys[1] + 1, "Q", 9)
    return pdf


def same(a: list[BodyTable], b: list[BodyTable]) -> bool:
    """Every table the same in its columns, rows, boxes, groups and lines left out, and in its reading but its
    marks."""
    return a == b and [t.reading for t in a] == [t.reading for t in b]


# -- the witness, on pages ---------------------------------------------------------------------------------------

def test_two_tables_set_side_by_side_in_two_frames_that_the_default_reads_as_one_are_marked():
    pdf = cards()
    [across] = read(pdf)
    assert across.columns == ["Tally", "Mark"] * 2
    assert across.marks == {Mark.PARTS}
    assert same(read(pdf), read(pdf, DEFAULT))


def test_the_same_page_with_one_frame_is_not_marked():
    tables = read(card())
    assert tables and all(t.marks == frozenset() for t in tables)
    assert same(tables, read(card(), DEFAULT))


def test_tables_both_readings_read_alike_are_not_marked():
    """With no mark in the gap the lattice reads each card, and the region pass stands them as read."""
    left, right = read(cards(mark=False))
    assert (left.marks, right.marks) == (frozenset(), frozenset())


def test_the_records_pass_is_applied_to_both_readings():
    """A record of two printed lines, joined by the records pass in the first reading, is joined in the second too:
    no difference. Without the records pass, the two readings are alike as well."""
    [t] = read(wrapped())
    assert t.rows == [R1, ["2", "Basil Lanemoss", "Reed", "11.0"], R3]
    assert t.marks == frozenset()
    [t] = read(wrapped(), ON & ~Layer.RECORDS)
    assert t.rows == AS_READ and t.marks == frozenset()


def test_with_the_regions_on_nothing_is_marked(monkeypatch):
    calls = []
    real = regions.read
    monkeypatch.setattr(regions, "read", lambda *a: calls.append(1) or real(*a))
    tables = read(cards(), ON | Layer.REGIONS)
    assert len(tables) == 2 and not any(t.marks for t in tables)
    assert len(calls) == 1                              # the regions layer's own pass, no second reading
    assert same(tables, read(cards(), DEFAULT | Layer.REGIONS))


def test_on_by_default(monkeypatch):
    """The witness is on by default: the two cards read with no layers given are one table that carries
    the mark, the region pass called once."""
    assert body_table.LAYERS == DEFAULT | Layer.WITNESS
    calls = []
    real = regions.read
    monkeypatch.setattr(regions, "read", lambda *a: calls.append(1) or real(*a))
    [across] = read_body_tables(read_pdf(cards().build()))
    assert across.marks == {Mark.PARTS} and len(calls) == 1


def test_with_the_layer_off_no_table_is_marked_and_the_page_is_read_once(monkeypatch):
    """With the layers given without the witness, with the seam alone, and with LAYERS set to the default less the
    witness and no layers given, the region pass is never called and no table is marked."""
    def refuse(*args):
        raise AssertionError("read a second time")
    monkeypatch.setattr(regions, "read", refuse)
    for layers in (DEFAULT, Layer.SEAM):
        tables = read_body_tables(read_pdf(cards().build()), layers=layers)
        assert tables and not any(t.marks for t in tables)
    monkeypatch.setattr(body_table, "LAYERS", DEFAULT)
    tables = read_body_tables(read_pdf(cards().build()))
    assert tables and not any(t.marks for t in tables)


# -- the rule, on readings -----------------------------------------------------------------------------------------

def _word(text: str, x: float, top: float) -> Word:
    return Word(text, Box(x, top, x + 5, top + 3), "ArialMT", 9.0, False)


ROWS = [[_word("1", 20, 60), _word("Amber", 40, 60)], [_word("2", 20, 65), _word("Basil", 40, 65)]]


HEADER = (HeaderCell("Place", None, 0, 0, 0), HeaderCell("Walker", None, 1, 1, 0))


def _row(*lines) -> RowRead:
    """A row read over the printed `lines`, each given as its cells' words."""
    return RowRead(tuple(tuple(tuple(cell) for cell in line) for line in lines))


def _reading(rows=ROWS, names=("Place", "Walker"), page: int = 1, source=Source(Engine.READER, Evidence.HEADER_WORDS)):
    """A table of two columns named `names` on `page`, each of `rows` a record of one line, a word a cell."""
    header = [HeaderCell(name, None, k, k, 0) for k, name in enumerate(names)]
    return table(page, [(20, 30), (40, 60)], header, [_row([[w] for w in row]) for row in rows], (), source)


def test_a_rows_words_in_another_order_or_another_cell_are_the_same_row():
    flipped = table(1, [(20, 30), (40, 60)], HEADER,
                    [_row([[ROWS[0][1]], [ROWS[0][0]]]), _row([[], [ROWS[1][1], ROWS[1][0]]])], (),
                    Source(Engine.LATTICE, Evidence.GRID))
    [t] = witness.mark([_reading()], [flipped])
    assert t.marks == frozenset()


def test_rows_split_or_joined_differently_are_a_difference():
    joined = table(1, [(20, 30), (40, 60)], HEADER, [_row([[w] for w in ROWS[0]], [[w] for w in ROWS[1]])], (),
                   Source(Engine.READER, Evidence.HEADER_WORDS))
    [t] = witness.mark([_reading()], [joined])
    assert t.marks == {Mark.PARTS}


def test_a_record_whose_second_line_differs_is_a_difference():
    more = [_word("Fern", 40, 70), _word("Vale", 40, 70)]
    a = table(1, [(20, 30), (40, 60)], HEADER, [_row([[w] for w in ROWS[0]], [[], [more[0]]])], (),
              Source(Engine.READER, Evidence.HEADER_WORDS))
    b = table(1, [(20, 30), (40, 60)], HEADER, [_row([[w] for w in ROWS[0]], [[], [more[1]]])], (),
              Source(Engine.READER, Evidence.HEADER_WORDS))
    assert witness.mark([a], [a])[0].marks == frozenset()
    assert witness.mark([a], [b])[0].marks == {Mark.PARTS}


def test_a_table_on_another_page_with_the_same_rows_is_no_twin():
    [t] = witness.mark([_reading()], [_reading(page=2)])
    assert t.marks == {Mark.PARTS}


def test_a_table_with_no_row_is_compared_by_its_page_and_its_column_names():
    [t] = witness.mark([_reading([])], [_reading([])])
    assert t.marks == frozenset()
    for other in (_reading([], names=("Place", "Rider")), _reading([], page=2), _reading()):
        [t] = witness.mark([_reading([])], [other])
        assert t.marks == {Mark.PARTS}


def test_a_mark_changes_nothing_else_and_no_comparison_sees_it():
    a = _reading()
    [t] = witness.mark([a], [])
    assert t.marks == {Mark.PARTS} and t == a and repr(t) == repr(a)
    assert dataclasses.replace(t, marks=frozenset()) == t
    assert as_body_table(t) == as_body_table(a) and as_body_table(t).marks == {Mark.PARTS}
    assert witness.mark([], [a]) == []


# -- the grade -----------------------------------------------------------------------------------------------------

def test_grid_is_true_for_a_lattice_table_and_false_for_the_readers_with_a_ruled_band():
    left, right = read(cards(mark=False), DEFAULT)
    assert (left.grid, right.grid) == (True, True)
    assert left.reading.source.evidence & Evidence.GRID
    [across] = read(cards(), DEFAULT)
    assert across.reading.source.engine is Engine.READER
    assert across.reading.source.evidence & (Evidence.RULED | Evidence.HEADER_BAND)
    assert across.grid is False


def test_a_table_with_no_reading_has_no_mark_and_no_grid():
    [t] = read_body_tables(read_pdf(cards().build()), layers=Layer(0))
    assert t.reading is None and t.marks == frozenset() and t.grid is False
    assert dataclasses.replace(read(cards())[0]).marks == frozenset()     # a table made again carries no reading


# -- the body --------------------------------------------------------------------------------------------------------

def test_body_words_are_those_between_the_separators_and_none_without_one():
    pdf = PdfSpec()
    p = report_page(pdf, body=False)
    p.text(20, 60, "Walker", 9, bold=True).text(20, 66, "Amber", 9)
    p.text(20, 30, "Above", 9)
    words = body_words(read_pdf(pdf.build()).pages[0], None)
    assert [w.text for w in words if w.box.top > 50] == ["Walker", "Amber"]
    assert "Above" not in [w.text for w in words]
    pdf = PdfSpec()
    p = report_page(pdf, body=False, header_rule=[])
    p.text(20, 60, "Walker", 9, bold=True)
    assert body_words(read_pdf(pdf.build()).pages[0], None) is None


def test_body_words_leave_out_a_note_drawn_over_the_body():
    pdf = PdfSpec()
    p = report_page(pdf, body=False)
    p.text(20, 60, "Walker", 9, bold=True).text(20, 66, "Amber", 9)
    p.sticky(100, 58, 150, 80)
    p.text(105, 62, "Noted", 9)
    page = read_pdf(pdf.build()).pages[0]
    assert "Noted" in [w.text for w in page.words]
    assert "Noted" not in [w.text for w in body_words(page, None)]
