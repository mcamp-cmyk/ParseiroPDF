"""The region pass: a page cut where two frames of its drawing stand apart (A:
two tables abreast; S: a frame under a table's frame), and a table the page's reading took across a cut read again in
its regions. Generated reports with invented words (tests/pdfgen.py), each drawing its frames as boxes or ruled grids.
"""
from __future__ import annotations

import dataclasses
import math

import pytest

from parseiropdf.pdf import body_table, lattice, regions
from parseiropdf.pdf.body_table import read_body_tables
from parseiropdf.pdf.document import Box, read_pdf
from parseiropdf.pdf.reading import Engine, Evidence, HeaderCell, Layer, RowRead, Source, table
from parseiropdf.pdf.regions import Cut
from tests.pdfgen import PdfSpec, report_page

WHOLE = Layer.LATTICE | Layer.COLUMNS
ON = WHOLE | Layer.REGIONS
CARD = [["", "Tally", "Mark"], ["Field", "1/2", "50"], ["Range", "3/4", "75"]]
HEADER = ["Place", "Walker", "Tally"]
ROWS = [["1", "Amber Quill", "12.5"], ["2", "Basil Reed", "11.0"]]
XS = [20, 45, 110, 150]


def rule(p, xs, ys):
    """A grid drawn in pieces: a horizontal piece along each box's top and bottom, an upright one along its sides."""
    for y in ys:
        for x0, x1 in zip(xs, xs[1:]):
            p.line(x0, y, x1)
    for x in xs:
        for y0, y1 in zip(ys, ys[1:]):
            p.vline(x, y0, y1)


def write(p, xs, ys, rows, bold=(0,), dy=1.0):
    """Each row's cells in its band, 1.5 mm right of its cell's left side; the rows in `bold` bold."""
    for j, row in enumerate(rows):
        for i, text in enumerate(row):
            if text:
                p.text(xs[i] + 1.5, ys[j] + dy, text, 9, bold=j in bold)


def levels(n: int, top: float = 60.0, pitch: float = 5.0) -> list[float]:
    return [top + pitch * k for k in range(n + 1)]


def page_of(pdf: PdfSpec):
    page = read_pdf(pdf.build()).pages[0]
    return page, body_table._body_lines(page, None)


def read(pdf: PdfSpec, layers=ON):
    return read_body_tables(read_pdf(pdf.build()), layers=layers)


def texts(region) -> list[str]:
    return [" ".join(w.text for w in line.words) for line in region.lines]


def cards(mark: bool = True, *, box: bool = False):
    """Two ruled cards abreast, each a header of its own ("Tally", "Mark") over its rows, a picture between them that
    stops the reader's sides; with `mark`, a "Q" set in the gap, nearer the left card. With `box`, both drawn in a box
    of one cell under a bold line of their own."""
    pdf = PdfSpec()
    p = report_page(pdf, body=False)
    top = 62.0 if box else 60.0
    if box:
        p.rect(12, 55, 198, 92)
        p.text(14, 56.5, "Round One", 9, bold=True)
    ys = levels(3, top=top)
    for xs in ([15, 50, 72, 94], [115, 150, 172, 194]):
        rule(p, xs, ys)
        write(p, xs, ys, CARD)
    p.image(99, top - 2, 110, top + 18)
    if mark:
        p.text(96, ys[1] + 1, "Q", 9)
    return pdf


# -- A: two tables abreast -----------------------------------------------------------------------------------------

def test_two_ruled_tables_abreast_are_two_tables_the_mark_in_the_gap_in_the_nearer_ones_row():
    """The reader reads one table across both cards, the "Q" in the gap in no grid, so the lattice replaces nothing.
    Cut midway across the gap: the left card's region reads the reader's table with the "Q" in its row, the right
    card's the lattice's."""
    pdf = cards()
    [across] = read(pdf, WHOLE)
    assert across.columns == ["Tally", "Mark"] * 2
    page, lines = page_of(pdf)
    cut = regions.cut(page, lines)
    assert [r.cut for r in cut] == [Cut.NONE, Cut.ABREAST, Cut.ABREAST]
    assert [[f.headings for f in r.frames] for r in cut] == [[], [2], [2]]
    assert cut[1].x1 == pytest.approx(104.5, abs=0.2)
    left, right = read(pdf)
    assert left.columns == right.columns == ["Tally", "Mark"]
    assert left.rows == [["Field 1/2", "50 Q"], ["Range 3/4", "75"]]
    assert right.rows == [["Field 1/2", "50"], ["Range 3/4", "75"]]
    assert left.reading.source.engine is Engine.READER and right.reading.source.engine is Engine.LATTICE
    assert all(t.reading.source.evidence & Evidence.REGION for t in (left, right))


def test_with_no_table_across_a_cut_the_tables_stand(monkeypatch):
    """Without the mark the lattice reads both cards on the page read whole: the page is cut, but no table lies across
    the cut, so the tables are those read whole, and no region is read again."""
    pdf = cards(mark=False)
    page, lines = page_of(pdf)
    assert len(regions.cut(page, lines)) == 3
    whole = read(pdf, WHOLE)

    def refuse(*args):
        raise AssertionError("a region read again")
    monkeypatch.setattr(regions, "_region", refuse)
    assert read(pdf) == whole
    assert not any(t.reading.source.evidence & Evidence.REGION for t in read(pdf))


def lists(pairs: bool = False, rise: float = 0.0):
    """Three boxes abreast, each a header alone ("Tag", "Walker" in bold), over lists set in no frame whose lines run
    across the three; with `pairs`, a line of two label pairs under them: a pair under the first list, a pair under
    the second."""
    pdf = PdfSpec()
    p = report_page(pdf, body=False)
    names = [[("4", "Amber Quill"), ("7", "Basil Reed"), ("9", "Cedar Vale")],
             [("2", "Dune Fern"), ("5", "Elm Hall"), ("8", "Fen Moss")],
             [("1", "Gale Pike"), ("3", "Heath Row"), ("6", "Iris Lake")]]
    for k, x in enumerate((12, 78, 144)):
        up = rise if k == 2 else 0.0
        p.rect(x, 58 - up, x + 60, 65 - up)
        p.text(x + 2, 59.5 - up, "Tag", 9, bold=True).text(x + 14, 59.5 - up, "Walker", 9, bold=True)
        for r, (tag, name) in enumerate(names[k]):
            p.text(x + 2, 68 + 4.5 * r, tag, 9).text(x + 14, 68 + 4.5 * r, name, 9)
    if pairs:
        p.text(14, 84, "Scorer: Amber Quill", 9).text(80, 84, "Judge: Basil Reed", 9)
    return pdf, names


def test_three_header_frames_abreast_over_lists_written_across_are_three_tables():
    """Each box is a header alone (every word bold): under two of them the cut runs on downwards through the lines in
    no frame, so each list is read under its own header."""
    pdf, names = lists()
    [across] = read(pdf, WHOLE)
    assert across.columns == ["Tag", "Walker"] * 3 and len(across.rows) == 3
    page, lines = page_of(pdf)
    cut = regions.cut(page, lines)
    assert [r.cut for r in cut] == [Cut.NONE] + [Cut.ABREAST] * 3
    assert [len(r.lines) for r in cut[1:]] == [4, 4, 4]
    tables = read(pdf)
    assert [t.columns for t in tables] == [["Tag", "Walker"]] * 3
    assert [t.rows for t in tables] == [[[tag, name] for tag, name in rows] for rows in names]


def test_the_tables_are_given_in_reading_order_band_by_band():
    """A second table under the first list, wholly in its region: the three lists first, left to right (the third
    set a millimetre higher, on the others' first line), then it."""
    pdf, names = lists(rise=1.0)
    p = pdf.pages[0]
    p.text(14, 84, "Lap", 9, bold=True).text(26, 84, "Split", 9, bold=True)
    p.text(14, 88.5, "1", 9).text(26, 88.5, "1:02", 9)
    p.text(14, 93, "2", 9).text(26, 93, "1:05", 9)
    tables = read(pdf)
    assert [t.rows[0] for t in tables] == [list(rows[0]) for rows in names] + [["1", "1:02"]]


def test_the_engines_read_each_regions_tables_in_reading_order():
    """The engines that replace are given a region's tables in reading order: a table standing in it under the one the
    reader reads there again comes after it."""
    pdf, _ = lists()
    p = pdf.pages[0]
    p.text(14, 84, "Lap", 9, bold=True).text(26, 84, "Split", 9, bold=True)
    p.text(14, 88.5, "1", 9).text(26, 88.5, "1:02", 9)
    page, lines = page_of(pdf)
    [across] = body_table.reader_engine(page, lines)
    lap, split, one, time = [w for line in lines[-2:] for w in line.words]
    standing = table(page.number, [(14, 24), (26, 40)], [HeaderCell("Lap", lap.box, 0, 0, 0),
                                                          HeaderCell("Split", split.box, 1, 1, 0)],
                     [RowRead((((one,), (time,)),))], (), across.source)
    given = []

    def spy(page, lines, readings):
        given.append([min(w.box.top for w in lattice._words(r)) for r in readings])
        return readings
    regions.read(page, lines, [dataclasses.replace(across, rows=across.rows[:3]), standing], [spy])
    assert [len(g) for g in given] == [0, 2, 1, 1] and all(g == sorted(g) for g in given)


def test_a_frames_weight_is_its_own_words_not_its_lines():
    """The third box's heading set in plain type level with the two headers alone: they are still headers alone,
    and the cut between them runs down through their lists."""
    pdf = PdfSpec()
    p = report_page(pdf, body=False)
    for k, x in enumerate((12, 78, 144)):
        p.rect(x, 58, x + 60, 65)
        p.text(x + 2, 59.5, "Tag", 9, bold=True).text(x + 14, 59.5, "Walker", 9, bold=k < 2)
        for r in range(3):
            p.text(x + 2, 68 + 4.5 * r, str(r + 1), 9).text(x + 14, 68 + 4.5 * r, f"Walker {k}{r}", 9)
    page, lines = page_of(pdf)
    assert [f.alone for f in regions.frames(page, lines)] == [True, True, False]
    cut = regions.cut(page, lines)
    assert [r.cut for r in cut] == [Cut.NONE, Cut.ABREAST, Cut.ABREAST]
    assert len(cut[1].lines) == 4


def test_two_label_pairs_on_a_line_across_a_cut_are_no_row_on_either_side():
    """The page read whole reads no row of the line of two label pairs; read again on a side, half that line would be
    one pair, a row. The reader is given only the words of the table read across: the line is in no table."""
    pdf, names = lists(pairs=True)
    assert not any("Scorer:" in cell for t in read(pdf, WHOLE) for row in t.rows for cell in row)
    tables = read(pdf)
    assert [t.rows for t in tables] == [[[tag, name] for tag, name in rows] for rows in names]


def test_a_region_is_read_again_on_its_view():
    """The reader reads a region again on the page as the region shows it (its words, the segments cut at them): each
    header alone's two headings are two columns, with the columns engine off as on."""
    pdf, _ = lists()
    assert [t.columns for t in read(pdf, Layer.LATTICE | Layer.REGIONS)] == [["Tag", "Walker"]] * 3


def test_under_tables_abreast_that_are_not_headers_alone_the_cut_stops_at_their_foot():
    """A line set under the cards in no frame, a word under each: the cut runs down no further than the cards' foot,
    so the line lies in the region under them, whole."""
    pdf = cards()
    pdf.pages[0].text(30, 82, "Wind", 9).text(130, 82, "Calm", 9)
    page, lines = page_of(pdf)
    cut = regions.cut(page, lines)
    assert [r.cut for r in cut] == [Cut.NONE, Cut.ABREAST, Cut.ABREAST, Cut.NONE]
    assert texts(cut[-1]) == ["Wind Calm"]


def test_a_word_running_across_the_gap_cuts_nothing():
    """A word on the cards' height running across the whole gap between them: no cut."""
    pdf = cards()
    pdf.pages[0].text(90, 71, "Crosswindreading", 9)
    page, lines = page_of(pdf)
    assert len(regions.cut(page, lines)) == 1


def test_a_ruling_running_across_the_gap_cuts_nothing():
    pdf = cards()
    pdf.pages[0].line(15, 61, 194)
    page, lines = page_of(pdf)
    assert len(regions.cut(page, lines)) == 1


def test_a_ruling_set_in_the_gap_but_not_across_it_does_not_hold_the_cut():
    pdf = cards()
    pdf.pages[0].line(96, 73, 104)
    page, lines = page_of(pdf)
    assert [r.cut for r in regions.cut(page, lines)] == [Cut.NONE, Cut.ABREAST, Cut.ABREAST]


def test_under_headers_alone_the_cut_stops_at_a_word_running_across_a_gap():
    """Under the three header boxes the cut runs down through the lists to the first word running across a gap (a
    sentence's words, each narrower than the gap, run across none)."""
    pdf, _ = lists()
    p = pdf.pages[0]
    p.text(40, 84, "Course set on the hill", 9)
    p.text(50, 88.5, "Measurementsheldover", 9)
    page, lines = page_of(pdf)
    cut = regions.cut(page, lines)
    assert [r.cut for r in cut] == [Cut.NONE] + [Cut.ABREAST] * 3 + [Cut.NONE]
    assert (texts(cut[1])[-1], texts(cut[2])[-1]) == ("Course set on the", "hill")
    assert texts(cut[-1]) == ["Measurementsheldover"]


def test_under_headers_alone_the_cut_stops_at_the_next_frame_under_them():
    """A box under the first list, wider than its header (no group of its stack) and across no gap: the cut stops at its
    top, and the line under it is whole."""
    pdf, _ = lists()
    p = pdf.pages[0]
    p.rect(8, 84, 70, 91)
    p.text(14, 85.5, "Total", 9).text(30, 85.5, "Nine", 9)
    p.text(40, 94, "Course set on the hill", 9)
    page, lines = page_of(pdf)
    cut = regions.cut(page, lines)
    assert [r.cut for r in cut] == [Cut.NONE] + [Cut.ABREAST] * 3 + [Cut.NONE]
    assert texts(cut[-1]) == ["Total Nine", "Course set on the hill"]


def test_two_tables_left_and_right_at_two_heights_are_not_abreast():
    pdf = PdfSpec()
    p = report_page(pdf, body=False)
    for xs, top in (([15, 50, 72, 94], 60.0), ([115, 150, 172, 194], 90.0)):
        ys = levels(3, top=top)
        rule(p, xs, ys)
        write(p, xs, ys, CARD)
    page, lines = page_of(pdf)
    assert len(regions.cut(page, lines)) == 1


def test_a_header_alone_and_its_stack_share_a_height_with_a_table_beside_the_stack():
    """A table set beside the groups under a header alone, lower than the header: it shares the height the header
    takes with its stack, and the two are cut apart."""
    pdf, _ = groups()
    p = pdf.pages[0]
    ys = levels(3, top=70)
    rule(p, [160, 175, 195], ys)
    write(p, [160, 175, 195], ys, [["Slot", "Mark"], ["1", "50"], ["2", "75"]])
    page, lines = page_of(pdf)
    assert [r.cut for r in regions.cut(page, lines)][:3] == [Cut.NONE, Cut.ABREAST, Cut.ABREAST]


def test_under_a_header_alone_abreast_of_a_table_the_cut_stops_at_their_foot():
    """The cut runs on downwards only under two headers alone: beside a ruled table, the list under a header alone is
    cut no further than the table's foot."""
    pdf = PdfSpec()
    p = report_page(pdf, body=False)
    p.rect(15, 58, 90, 65)
    p.text(17, 59.5, "Tag", 9, bold=True).text(35, 59.5, "Walker", 9, bold=True)
    names = [("1", "Amber Quill"), ("2", "Basil Reed"), ("3", "Cedar Vale"), ("4", "Dune Fern")]
    for r, (tag, name) in enumerate(names):
        p.text(17, 68 + 4.5 * r, tag, 9).text(35, 68 + 4.5 * r, name, 9)
    ys = levels(4, top=58)
    rule(p, [110, 150, 190], ys)
    write(p, [110, 150, 190], ys, [["Slot", "Mark"], ["1", "50"], ["2", "75"], ["3", "80"]])
    page, lines = page_of(pdf)
    cut = regions.cut(page, lines)
    assert [r.cut for r in cut] == [Cut.NONE, Cut.ABREAST, Cut.ABREAST, Cut.NONE]
    assert texts(cut[-1]) == ["3 Cedar Vale", "4 Dune Fern"]


def test_under_headers_alone_the_cut_stops_at_a_ruling_running_across_a_gap():
    pdf, _ = lists()
    p = pdf.pages[0]
    p.line(10, 83, 200)
    p.text(40, 84.5, "Course set on the hill", 9)
    page, lines = page_of(pdf)
    cut = regions.cut(page, lines)
    assert [r.cut for r in cut] == [Cut.NONE] + [Cut.ABREAST] * 3 + [Cut.NONE]
    assert texts(cut[-1]) == ["Course set on the hill"]


def test_a_frame_above_a_header_alone_is_none_of_its_stack():
    """A header alone set under the left card, within its sides: the card above it is no group of its stack, and the
    cards are still two tables abreast."""
    pdf = cards()
    p = pdf.pages[0]
    p.rect(15, 80, 94, 87)
    p.text(17, 81.5, "Lap", 9, bold=True).text(52, 81.5, "Split", 9, bold=True)
    page, lines = page_of(pdf)
    assert [r.cut for r in regions.cut(page, lines)] == [Cut.NONE, Cut.ABREAST, Cut.ABREAST, Cut.NONE]


def test_a_frame_of_a_headers_stack_is_not_cut_from_a_table_beside_it():
    """A group with a header of its own under a header alone, a table beside the group: the pair is the header's,
    whose height a word runs across, and the group is not paired on its own."""
    pdf = PdfSpec()
    p = report_page(pdf, body=False)
    p.rect(15, 58, 80, 65)
    p.text(17, 59.5, "Tag", 9, bold=True).text(40, 59.5, "Walker", 9, bold=True)
    p.text(72, 61, "Overrunningtitleword", 9)
    p.rect(15, 67, 80, 80)
    p.text(17, 68.5, "Lap", 9, bold=True).text(40, 68.5, "Split", 9, bold=True)
    p.text(17, 73, "1", 9).text(40, 73, "1:02", 9)
    ys = levels(2, top=67, pitch=6.5)
    rule(p, [100, 140, 180], ys)
    write(p, [100, 140, 180], ys, [["Slot", "Mark"], ["1", "50"]])
    page, lines = page_of(pdf)
    assert len(regions.cut(page, lines)) == 1


def test_the_frames_between_two_tables_abreast_are_taken_with_them():
    """A panel between two cards, with no header: the page is cut at the middle of each gap, the panel a strip."""
    pdf = PdfSpec()
    p = report_page(pdf, body=False)
    ys = levels(3)
    for xs in ([15, 40, 60, 75], [125, 150, 170, 185]):
        rule(p, xs, ys)
        write(p, xs, ys, CARD)
    p.rect(85, 65, 115, 75)
    p.text(88, 66, "Winner", 9).text(88, 70.5, "Elm Row", 9)
    page, lines = page_of(pdf)
    cut = regions.cut(page, lines)
    assert [r.cut for r in cut] == [Cut.NONE] + [Cut.ABREAST] * 3
    assert texts(cut[2]) == ["Winner", "Elm Row"]


def test_frames_between_two_tables_that_overlap_across_cut_nothing():
    """Two boxes set one over the other between the cards: neighbours that overlap across, their words running across
    the gap between them, give no gap to cut at."""
    pdf = cards(mark=False)
    p = pdf.pages[0]
    p.rect(96, 60, 113, 66).rect(96, 68, 113, 75)
    p.text(98, 61.5, "Winner", 9).text(98, 69.5, "Runner", 9)
    page, lines = page_of(pdf)
    assert len(regions.cut(page, lines)) == 1


def test_a_ruling_running_across_the_gap_beside_a_narrower_group_cuts_nothing():
    """Two headers alone abreast over their groups, the left group narrower than its header; a ruling on the groups'
    height runs across the gap from beside it: the two are not cut apart."""
    pdf = PdfSpec()
    p = report_page(pdf, body=False)
    for x0, x1 in ((15, 90), (110, 185)):
        p.rect(x0, 58, x1, 65)
        p.text(x0 + 2, 59.5, "Tag", 9, bold=True).text(x0 + 20, 59.5, "Walker", 9, bold=True)
    p.rect(15, 67, 60, 80).rect(110, 67, 185, 80)
    for x in (15, 110):
        p.text(x + 2, 68.5, "1", 9).text(x + 20, 68.5, "Amber Quill", 9)
        p.text(x + 2, 73.5, "2", 9).text(x + 20, 73.5, "Basil Reed", 9)
    without = PdfSpec()
    without.pages = [dataclasses.replace(p, ops=list(p.ops), fonts=set(p.fonts))]
    p.line(70, 76, 120)
    page, lines = page_of(without)
    assert [r.cut for r in regions.cut(page, lines)][:3] == [Cut.NONE, Cut.ABREAST, Cut.ABREAST]
    page, lines = page_of(pdf)
    assert len(regions.cut(page, lines)) == 1


def test_a_frame_of_one_heading_beside_a_grid_is_not_cut_from_it():
    """A frame of ranks with one heading set left of a grid with a header of its own: its ranks are the table's, and
    two frames abreast are two tables only when each sets two headings or more."""
    pdf = PdfSpec()
    p = report_page(pdf, body=False)
    ys = levels(3)
    rule(p, [12, 28], ys)
    write(p, [12, 28], ys, [["Rank"], ["1"], ["2"]])
    xs = [32, 60, 120, 160]
    rule(p, xs, ys)
    write(p, xs, ys, [["Walker", "Club", "Tally"], ["Amber Quill", "North", "12.5"], ["Basil Reed", "South", "11.0"]])
    page, lines = page_of(pdf)
    assert len(regions.cut(page, lines)) == 1
    [t] = read(pdf)
    assert t.columns == ["Rank", "Walker", "Club", "Tally"] and t.rows[0] == ["1", "Amber Quill", "North", "12.5"]


def test_boxed_values_abreast_with_no_header_are_not_cut():
    """Two values of a row boxed abreast: frames with no header of their own cut nothing."""
    pdf = PdfSpec()
    p = report_page(pdf, body=False)
    xs = [20, 40, 100, 130]
    for i, h in enumerate(HEADER + ["Time"]):
        p.text(xs[i], 60, h, 9, bold=True)
    rows = [r + [t] for r, t in zip(ROWS + [["3", "Cedar Vale", "9.5"]], ["1:02", "1:05", "1:09"])]
    for r, row in enumerate(rows):
        for i, text in enumerate(row):
            p.text(xs[i], 66 + 4.5 * r, text, 9)
    p.rect(98, 65, 115, 69.5).rect(128, 65, 145, 69.5)
    page, lines = page_of(pdf)
    assert len(regions.frames(page, lines)) == 2
    assert len(regions.cut(page, lines)) == 1
    assert read(pdf) == read(pdf, WHOLE)


def test_a_box_holding_two_grids_abreast_is_no_frame_and_the_grids_are_cut():
    pdf = cards(box=True)
    page, lines = page_of(pdf)
    found = regions.frames(page, lines)
    assert [f.headings for f in found] == [2, 2]
    assert [r.cut for r in regions.cut(page, lines)] == [Cut.NONE, Cut.ABREAST, Cut.ABREAST]
    left, right = read(pdf)
    assert left.rows[0] == ["Field 1/2", "50 Q"] and right.reading.source.engine is Engine.LATTICE


def test_a_frame_between_two_tables_abreast_but_under_them_is_not_taken_with_them():
    """A box set between the cards across, under their foot: it shares none of their height, so the gap cut is the
    cards' own, and the box lies in the region under them."""
    pdf = cards(mark=False)
    p = pdf.pages[0]
    p.rect(96, 85, 113, 92)
    p.text(98, 86.5, "Winner", 9)
    page, lines = page_of(pdf)
    cut = regions.cut(page, lines)
    assert [r.cut for r in cut] == [Cut.NONE, Cut.ABREAST, Cut.ABREAST, Cut.NONE]
    assert cut[1].x1 == pytest.approx(104.5, abs=0.2) and texts(cut[-1]) == ["Winner"]


def test_what_lies_above_and_under_two_tables_abreast_is_cut_again():
    """Two boxes of label lines one under the other over the cards, and two under them: what lies above the cards and
    what lies under them are each cut again, under a frame under a frame."""
    pdf = PdfSpec()
    p = report_page(pdf, body=False)
    for top, label, value in ((50, "Wind", "Calm"), (58, "Track", "Dry"), (95, "Warden", "Elm Hall"),
                              (103, "Clerk", "Fen Moss")):
        p.rect(15, top, 194, top + 6)
        p.text(17, top + 1.5, label, 9).text(120, top + 1.5, value, 9)
    ys = levels(3, top=70)
    for xs in ([15, 50, 72, 94], [115, 150, 172, 194]):
        rule(p, xs, ys)
        write(p, xs, ys, CARD)
    page, lines = page_of(pdf)
    cut = regions.cut(page, lines)
    assert [r.cut for r in cut] == [Cut.NONE, Cut.STACKED, Cut.ABREAST, Cut.ABREAST, Cut.NONE, Cut.STACKED]
    assert [(round(r.y0), round(r.y1)) for r in cut[1:5]] == [(58, 70), (70, 85), (70, 85), (85, 103)]


def two_headers(**kwargs):
    """Two boxes abreast, each a header alone ("Tag", "Walker" in bold), over a list of four lines set in no frame; the
    page given to each keyword's drawing (`kwargs`: name, function of the page)."""
    pdf = PdfSpec()
    p = report_page(pdf, body=False)
    for k, x in enumerate((12, 78)):
        p.rect(x, 58, x + 60, 65)
        p.text(x + 2, 59.5, "Tag", 9, bold=True).text(x + 14, 59.5, "Walker", 9, bold=True)
        for r in range(4):
            p.text(x + 2, 68 + 4.5 * r, str(r + 1), 9).text(x + 14, 68 + 4.5 * r, f"Walker {k}{r}", 9)
    for draw in kwargs.values():
        draw(p)
    return pdf


def test_under_headers_alone_a_frame_set_beside_the_row_does_not_stop_the_cut():
    """A box set right of the two headers, its top level with their lists: it lies under neither, and the cut runs on
    down through the lists."""
    pdf = two_headers(box=lambda p: p.rect(150, 74, 200, 82).text(152, 75.5, "Wind", 9))
    page, lines = page_of(pdf)
    cut = regions.cut(page, lines)
    assert [r.cut for r in cut] == [Cut.NONE, Cut.ABREAST, Cut.ABREAST]
    assert texts(cut[1]) == ["Tag Walker"] + [f"{r + 1} Walker 0{r}" for r in range(4)]


def test_under_headers_alone_a_ruling_at_their_foot_does_not_stop_the_cut():
    """A box of lines under the left header, of its stack, and a ruling drawn on from the box's foot across the gap,
    0.1 mm under it: the ruling lies at the row's foot, not under it, and the cut runs on down through the lines under
    the box."""
    pdf = PdfSpec()
    p = report_page(pdf, body=False)
    for x in (12, 78):
        p.rect(x, 58, x + 60, 65)
        p.text(x + 2, 59.5, "Tag", 9, bold=True).text(x + 14, 59.5, "Walker", 9, bold=True)
    p.rect(12, 67, 60, 80)
    for r in range(5):
        top = 68 + 4.5 * r + (r >= 3)
        p.text(14, top, str(r + 1), 9).text(26, top, f"Walker 0{r}", 9)
        p.text(80, 68 + 4.5 * r, str(r + 1), 9).text(92, 68 + 4.5 * r, f"Walker 1{r}", 9)
    p.line(65, 80.1, 120)
    page, lines = page_of(pdf)
    cut = regions.cut(page, lines)
    assert [r.cut for r in cut] == [Cut.NONE, Cut.ABREAST, Cut.ABREAST]
    assert [len(r.lines) for r in cut[1:]] == [6, 6]


def test_a_dotted_ruling_across_the_gap_does_not_hold_the_cut():
    """A rule dotted across the gap between the cards (dots of 0.17 mm every 1.02 mm) is a ruling of dots, none of a
    table's drawing: the cards are still cut apart."""
    pdf = cards()
    pdf.pages[0].dots(85, 73.5, [k * 1.02 for k in range(40)], size=0.17)
    page, lines = page_of(pdf)
    assert [r.cut for r in regions.cut(page, lines)] == [Cut.NONE, Cut.ABREAST, Cut.ABREAST]


@pytest.mark.parametrize("gap, grids", [(0.2, 1), (2.0, 2), (-3.0, 1)], ids=["within touch", "apart", "overlapping"])
def test_two_frames_drawn_closer_than_touch_are_one_grid(gap, grids):
    """What the region pass takes of the lattice: two ruled cards set side by side, sharing their height, closer than
    TOUCH or overlapping, are one grid; so two frames abreast are wholly apart, and a frame lying in another lies
    there without a tolerance."""
    pdf = PdfSpec()
    p = report_page(pdf, body=False)
    ys = levels(3)
    for xs in ([15, 50, 80], [80 + gap, 110 + gap, 140 + gap]):
        rule(p, xs, ys)
        write(p, xs, ys, CARD)
    page, _ = page_of(pdf)
    assert len(lattice.grids(page)) == grids


def open_grid(p):
    """A grid of three cells whose lower right corner is open (a diagram's): "Slot" and "Walker" in bold over "1"."""
    for y, x0, x1 in ((60, 20, 100), (70, 20, 100), (80, 20, 60)):
        p.line(x0, y, x1)
    p.vline(20, 60, 80).vline(60, 60, 80).vline(100, 60, 70)
    p.text(22, 61.5, "Slot", 9, bold=True).text(62, 61.5, "Walker", 9, bold=True).text(22, 71.5, "1", 9)


def test_a_box_reaching_past_a_grids_side_from_its_open_corner_is_not_abreast_of_it():
    """A box with a header of its own set in the grid's open corner and reaching 0.2 mm left of its side: drawn
    apart from it (its sides touch none of the grid's), and not wholly right of it, so the two are not abreast."""
    pdf = PdfSpec()
    p = report_page(pdf, body=False)
    open_grid(p)
    p.rect(99.8, 73, 160, 78)
    p.text(102, 74, "Note", 9, bold=True).text(130, 74, "Fen", 9, bold=True)
    page, lines = page_of(pdf)
    assert [f.headings for f in regions.frames(page, lines)] == [2, 2]
    assert len(regions.cut(page, lines)) == 1


# -- S: a frame under a table's frame ------------------------------------------------------------------------------

def ruled(rows=ROWS, top: float = 60.0, xs=XS):
    pdf = PdfSpec()
    p = report_page(pdf, body=False)
    ys = levels(len(rows) + 1, top=top)
    rule(p, xs, ys)
    write(p, xs, ys, [HEADER] + rows)
    return pdf, p, ys


def test_a_box_of_label_lines_under_a_table_holds_none_of_its_rows():
    """The reader reads the box's two lines as rows of the table. The box is a frame drawn wholly under the grid's
    foot, so the lattice replaces the table already, the box's lines in no table (lattice.replace); cut at the box's
    top, the region pass reads the same: the grid's table alone."""
    pdf, p, ys = ruled()
    b = ys[-1] + 3
    p.rect(20, b, 150, b + 12)
    p.text(21.5, b + 1.5, "Warden", 9).text(46.5, b + 1.5, "Elm Hall", 9)
    p.text(21.5, b + 6.5, "Clerk", 9).text(46.5, b + 6.5, "Fen Moss", 9)
    [whole] = read(pdf, WHOLE)
    assert whole.columns == HEADER and whole.rows == ROWS and whole.reading.source.engine is Engine.LATTICE
    page, lines = page_of(pdf)
    assert [r.cut for r in regions.cut(page, lines)] == [Cut.NONE, Cut.STACKED]
    [t] = read(pdf)
    assert t.columns == HEADER and t.rows == ROWS and t.reading.source.engine is Engine.LATTICE


def test_a_box_holding_an_empty_box_is_still_a_frame():
    """An empty box drawn in the box of label lines (a place to sign) is no frame, so the box is no container."""
    pdf, p, ys = ruled()
    b = ys[-1] + 3
    p.rect(20, b, 150, b + 12)
    p.rect(110, b + 2, 145, b + 10)
    p.text(21.5, b + 1.5, "Warden", 9).text(46.5, b + 1.5, "Elm Hall", 9)
    p.text(21.5, b + 6.5, "Clerk", 9).text(46.5, b + 6.5, "Fen Moss", 9)
    page, lines = page_of(pdf)
    assert [r.cut for r in regions.cut(page, lines)] == [Cut.NONE, Cut.STACKED]
    [t] = read(pdf)
    assert t.rows == ROWS


def test_a_frames_segments_are_those_that_start_in_it():
    """A box under a table holding one value, and a line's last word run into it from a segment starting outside it:
    one segment starts in the box, and it cuts nothing."""
    pdf, p, ys = ruled()
    b = ys[-1] + 3
    p.rect(60, b, 150, b + 6)
    p.text(100, b + 1.5, "Final", 9)
    p.tight_text(36, b + 1.5, ["Windspeedvalue", "2.1"], 9, gap_pt=2.5)
    page, lines = page_of(pdf)
    [_, box] = regions.frames(page, lines)
    assert box.segments == 1
    assert len(regions.cut(page, lines)) == 1


def test_a_grid_of_several_cells_holding_a_frame_in_its_hull_is_still_a_frame():
    """Only a box of one cell is a container: a grid of three cells whose open corner holds a box keeps its frame."""
    pdf = PdfSpec()
    p = report_page(pdf, body=False)
    open_grid(p)
    p.rect(70, 73, 95, 78)
    p.text(72, 74, "Note", 9)
    page, lines = page_of(pdf)
    assert len(lattice.grids(page)) == 2
    assert [f.cells for f in regions.frames(page, lines)] == [3, 1]


def test_a_boxed_value_under_a_table_is_no_block_and_cuts_nothing():
    """A box holding one segment (a value, a label) under a table's frame: no cut."""
    pdf, p, ys = ruled()
    b = ys[-1] + 3
    p.rect(20, b, 60, b + 6)
    p.text(21.5, b + 1.5, "Final", 9)
    page, lines = page_of(pdf)
    assert len(regions.cut(page, lines)) == 1


@pytest.mark.parametrize("sides", [[20, 45, 110, 150], [20, 45, 90, 110, 150], [20, 45, 150], [20, 45.2, 110.2, 150]],
                         ids=["the same", "one more", "two joined", "within touch"])
def test_a_table_going_on_in_a_grid_under_it_with_its_columns_is_not_cut(sides):
    """A grid set under the table that draws its inner sides again, within TOUCH, or whose inner sides the table draws
    (its columns, or a part of them joined) is the table going on: not cut, its rows the table's."""
    pdf, p, ys = ruled()
    low = levels(2, top=ys[-1] + 1.5)
    rule(p, sides, low)
    write(p, XS, low, [["3", "Cedar Vale", "9.5"], ["4", "Dune Fern", "8.0"]], bold=())
    page, lines = page_of(pdf)
    assert len(regions.cut(page, lines)) == 1
    [t] = read(pdf)
    assert t.rows == ROWS + [["3", "Cedar Vale", "9.5"], ["4", "Dune Fern", "8.0"]]


def test_a_grid_under_the_table_drawing_other_columns_is_cut():
    """It draws one of the table's inner sides again, not every one, and the table draws not every one of its own."""
    pdf, p, ys = ruled()
    low = levels(2, top=ys[-1] + 1.5)
    rule(p, [20, 45, 80, 150], low)
    write(p, [20, 45, 80, 150], low, [["Wind", "Calm", "North"], ["Track", "Dry", "Fast"]], bold=())
    page, lines = page_of(pdf)
    assert [r.cut for r in regions.cut(page, lines)] == [Cut.NONE, Cut.STACKED]


def test_the_frame_under_a_table_that_cuts_it_is_the_nearest():
    """A table going on through two grids under it, each drawing the columns of the one above it again, the second
    not the table's: each frame is weighed against the nearest frame under it, and nothing is cut."""
    pdf, p, ys = ruled()
    middle = levels(2, top=ys[-1] + 1.5)
    rule(p, [20, 45, 80, 110, 150], middle)
    write(p, [20, 45, 80, 110], middle, [["3", "Cedar", "Vale", "9.5"], ["4", "Dune", "Fern", "8.0"]], bold=())
    low = levels(2, top=middle[-1] + 1.5)
    rule(p, [20, 80, 150], low)
    write(p, [20, 80], low, [["Wind", "Calm"], ["Track", "Dry"]], bold=())
    page, lines = page_of(pdf)
    assert len(regions.cut(page, lines)) == 1


def test_a_frame_under_a_table_but_beside_it_cuts_nothing():
    """A box of label lines set lower than a header alone, beside the rows under it: it shares none of the header's
    extent across."""
    pdf = PdfSpec()
    p = report_page(pdf, body=False)
    p.rect(15, 58, 120, 65)
    for x, h in ((17, "Tag"), (32, "Walker"), (92, "Tally")):
        p.text(x, 59.5, h, 9, bold=True)
    for r, (tag, name, tally) in enumerate([("1", "Amber Quill", "12.5"), ("2", "Basil Reed", "11.0"),
                                           ("3", "Cedar Vale", "9.5"), ("4", "Dune Fern", "8.0")]):
        p.text(17, 68 + 4.5 * r, tag, 9).text(32, 68 + 4.5 * r, name, 9).text(92, 68 + 4.5 * r, tally, 9)
    p.rect(130, 75, 195, 88)
    p.text(132, 76.5, "Warden", 9).text(155, 76.5, "Elm Hall", 9)
    p.text(132, 81.5, "Clerk", 9).text(155, 81.5, "Fen Moss", 9)
    page, lines = page_of(pdf)
    assert len(regions.cut(page, lines)) == 1


def test_a_bold_title_box_over_rows_is_no_header_of_its_own_and_heads_no_stack():
    """A box holding one bold word over a box of rows: a header alone with one heading has no stack, and the rows' box
    is cut from it."""
    pdf = PdfSpec()
    p = report_page(pdf, body=False)
    p.rect(15, 58, 150, 65)
    p.text(17, 59.5, "Results", 9, bold=True)
    p.rect(15, 67, 150, 78)
    for r, row in enumerate(ROWS):
        for x, text in zip((17, 47, 112), row):
            p.text(x, 68 + 4.5 * r, text, 9)
    page, lines = page_of(pdf)
    assert [r.cut for r in regions.cut(page, lines)] == [Cut.NONE, Cut.STACKED]


def test_a_box_set_in_a_grids_open_corner_is_not_under_it():
    """A box of two segments set in the grid's open corner, its top above the grid's foot: it starts beside the
    grid's lower cell, not under the grid, and nothing is cut."""
    pdf = PdfSpec()
    p = report_page(pdf, body=False)
    open_grid(p)
    p.rect(65, 73, 140, 78)
    p.text(67, 74, "Note", 9).text(110, 74, "Fen", 9)
    page, lines = page_of(pdf)
    assert len(regions.cut(page, lines)) == 1


def test_a_frame_a_cut_runs_across_lies_in_neither_part():
    """Right, a box under a box, cut at the lower one's top; left, a tall box of lines the cut runs across, and a box
    of two segments under it. The tall box lies in neither part, so it cuts nothing in either: the box under it is
    not cut from it."""
    pdf = PdfSpec()
    p = report_page(pdf, body=False)
    p.rect(160, 55, 195, 70)
    p.text(162, 57, "Gate", 9).text(180, 57, "North", 9)
    p.rect(160, 90, 195, 105)
    p.text(162, 92, "Slot", 9).text(182, 92, "Fen", 9)
    p.rect(15, 60, 150, 100)
    for k, top in enumerate((62, 70, 78, 86, 94)):
        p.text(17, top, f"Walker{k}", 9)
    p.rect(15, 110, 150, 120)
    p.text(17, 112, "Warden", 9).text(90, 112, "Elm Hall", 9)
    page, lines = page_of(pdf)
    cut = regions.cut(page, lines)
    assert [r.cut for r in cut] == [Cut.NONE, Cut.STACKED]
    assert [len(r.frames) for r in cut] == [1, 2]


def test_the_highest_frame_with_a_frame_under_it_cuts_first():
    """Left, a tall box of lines over a box of two segments; right, a box over a box of two segments, the lower one's
    top above the tall box's foot. The tall box is the highest frame with a frame under it: the page is cut under it
    first, then above that cut under the right box, across the tall box, which then lies in no part."""
    pdf = PdfSpec()
    p = report_page(pdf, body=False)
    p.rect(15, 60, 90, 100)
    for k, top in enumerate((62, 70, 78, 86, 94)):
        p.text(17, top, f"Walker{k}", 9)
    p.rect(110, 65, 190, 80)
    p.text(112, 67, "Gate", 9)
    p.rect(110, 85, 190, 95)
    p.text(112, 87, "Slot", 9).text(160, 87, "Fen", 9)
    p.rect(15, 105, 90, 115)
    p.text(17, 107, "Warden", 9).text(60, 107, "Elm", 9)
    page, lines = page_of(pdf)
    cut = regions.cut(page, lines)
    assert [r.cut for r in cut] == [Cut.NONE, Cut.STACKED, Cut.STACKED]
    assert [round(r.y0) for r in cut[1:]] == [85, 105]


def groups(reach: float = 0.0, left: bool = True, right: bool = True):
    """A header alone ("Tag", "Walker", "Tally" in a box) over two boxed groups of rows, each `reach` mm wider than
    the header on its left and its right (on those asked)."""
    pdf = PdfSpec()
    p = report_page(pdf, body=False)
    xs = [15, 30, 90, 150]
    p.rect(15, 58, 150, 65)
    for i, h in enumerate(["Tag", "Walker", "Tally"]):
        p.text(xs[i] + 2, 59.5, h, 9, bold=True)
    rows = [[("1", "Amber Quill", "12.5"), ("2", "Basil Reed", "11.0")],
            [("3", "Cedar Vale", "9.5"), ("4", "Dune Fern", "8.0")]]
    top = 67.0
    for group in rows:
        p.rect(15 - reach * left, top, 150 + reach * right, top + 2 + 4.5 * len(group))
        for r, row in enumerate(group):
            for i, text in enumerate(row):
                p.text(xs[i] + 2, top + 1 + 4.5 * r, text, 9)
        top += 4 + 4.5 * len(group)
    return pdf, [list(row) for group in rows for row in group]


@pytest.mark.parametrize("reach", [0.0, 2.0])
def test_a_header_frame_over_boxed_groups_is_one_region(reach):
    """The groups are the header's stack: they reach beyond neither of its sides by more than STACK_REACH."""
    pdf, rows = groups(reach)
    page, lines = page_of(pdf)
    [region] = regions.cut(page, lines)
    assert [f.alone for f in region.frames] == [True, False, False]
    [t] = read(pdf)
    assert t.columns == ["Tag", "Walker", "Tally"] and t.rows == rows


@pytest.mark.parametrize("left, right", [(True, True), (True, False), (False, True)])
def test_a_table_across_a_cut_that_no_region_reads_stands(left, right):
    """The groups reach beyond the header's left side, its right one, or both: no stack, and the page is cut at each
    group's top. No region reads a table again (a header with no row; rows with no header), so the table read across
    the cuts stands as read."""
    pdf, rows = groups(6.0, left, right)
    page, lines = page_of(pdf)
    assert [r.cut for r in regions.cut(page, lines)] == [Cut.NONE, Cut.STACKED, Cut.STACKED]
    [t] = read(pdf)
    assert t.rows == rows and t.reading == read(pdf, WHOLE)[0].reading


def test_a_frame_beside_a_headers_stack_does_not_end_it():
    """A box set beside the header's groups, sharing none of the header's extent across, is no frame under the header:
    the groups under it are still its stack."""
    pdf, _ = groups()
    p = pdf.pages[0]
    p.rect(160, 70, 195, 82)
    p.text(162, 71.5, "Wind", 9).text(178, 71.5, "Calm", 9)
    page, lines = page_of(pdf)
    assert [r.cut for r in regions.cut(page, lines)] == [Cut.NONE]


def test_a_headers_stack_ends_at_the_first_frame_reaching_beyond_its_sides():
    """Two headers alone abreast, each over a group; under the left one a wider box, then a group within its sides
    again: the stack ends at the wide box, so the cut runs down to it and no further."""
    pdf = PdfSpec()
    p = report_page(pdf, body=False)
    for x in (15, 110):
        p.rect(x, 58, x + 80, 65)
        p.text(x + 2, 59.5, "Tag", 9, bold=True).text(x + 20, 59.5, "Walker", 9, bold=True)
        p.rect(x, 67, x + 80, 74)
        p.text(x + 2, 68.5, "1", 9).text(x + 20, 68.5, "Amber Quill", 9)
    p.rect(11, 76, 99, 83)
    p.text(13, 77.5, "Wind", 9).text(40, 77.5, "Calm", 9)
    p.rect(15, 85, 95, 92)
    p.text(17, 86.5, "2", 9).text(35, 86.5, "Basil Reed", 9)
    page, lines = page_of(pdf)
    cut = regions.cut(page, lines)
    assert [r.cut for r in cut][:3] == [Cut.NONE, Cut.ABREAST, Cut.ABREAST]
    assert texts(cut[1]) == ["Tag Walker", "1 Amber Quill"]


def test_a_table_within_one_region_stands_field_by_field():
    """A table set over the cut page's tables, wholly in one region, is the table read whole: the same reading."""
    pdf, p, ys = ruled(top=110)
    p.text(20, 60, "Slot", 9, bold=True).text(45, 60, "Runner", 9, bold=True)
    p.text(20, 65, "3", 9).text(45, 65, "Gale Pike", 9)
    p.text(20, 69.5, "4", 9).text(45, 69.5, "Heath Row", 9)
    b = ys[-1] + 3
    p.rect(20, b, 150, b + 12)
    p.text(21.5, b + 1.5, "Warden", 9).text(46.5, b + 1.5, "Elm Hall", 9)
    p.text(21.5, b + 6.5, "Clerk", 9).text(46.5, b + 6.5, "Fen Moss", 9)
    first, _ = read(pdf, WHOLE)
    above, table = read(pdf)
    assert above.reading == first.reading and above.reading.source.engine is Engine.READER
    assert table.rows == ROWS and table.reading.source.engine is Engine.LATTICE


# -- frames --------------------------------------------------------------------------------------------------------

def test_a_grid_inside_a_cell_of_a_table_is_no_frame():
    """Boxes of marks drawn inside a column's cells, one per row: none is a frame, so no box under another cuts the
    table between its rows."""
    pdf = PdfSpec()
    p = report_page(pdf, body=False)
    ys = levels(4, pitch=6)
    rule(p, XS, ys)
    write(p, XS, ys, [HEADER] + ROWS + [["3", "Cedar Vale", "9.5"]], dy=1.5)
    for j in (1, 2):
        p.rect(112, ys[j] + 0.8, 140, ys[j + 1] - 0.8)
        p.text(134, ys[j] + 1.5, "+", 9)
    page, lines = page_of(pdf)
    assert len(regions.frames(page, lines)) == 1
    assert len(regions.cut(page, lines)) == 1
    assert read(pdf) == read(pdf, WHOLE)


def test_a_frames_headings_are_its_leading_bold_lines_segments_those_over_one_another_one():
    """A heading set on two lines over one column is one heading; a frame of plain words has none; every word bold, it
    is a header alone."""
    pdf = PdfSpec()
    p = report_page(pdf, body=False)
    p.rect(15, 58, 150, 70)
    p.text(17, 59.5, "Tag", 9, bold=True).text(60, 59.5, "Walker", 9, bold=True).text(60, 63.5, "Name", 9, bold=True)
    p.text(17, 66, "1", 9).text(60, 66, "Amber Quill", 9)
    p.rect(15, 80, 150, 86)
    p.text(17, 81.5, "Slot", 9, bold=True).text(60, 81.5, "Walker", 9, bold=True)
    page, lines = page_of(pdf)
    first, second = regions.frames(page, lines)
    assert (first.headings, first.alone, first.segments) == (2, False, 5)
    assert (second.headings, second.alone) == (2, True)


def test_a_word_in_a_grids_open_corner_is_none_of_its_words():
    """A word is a frame's when it lies in one of its cells: one set in the grid's open corner, within the hull of
    its cells, is not."""
    pdf = PdfSpec()
    p = report_page(pdf, body=False)
    open_grid(p)
    p.text(72, 74, "Note", 9)
    page, lines = page_of(pdf)
    [frame] = regions.frames(page, lines)
    assert len(frame.words) == 3


def test_the_grids_are_found_once_a_page(monkeypatch):
    found = []
    real = lattice._components
    monkeypatch.setattr(lattice, "_components", lambda hs, vs: found.append(1) or real(hs, vs))
    read(cards())
    assert len(found) == 1


def test_with_the_layer_off_nothing_is_cut(monkeypatch):
    """With the regions layer off (and the witness, which runs the pass as a second reading), the pass is never run:
    with the layers given, and with LAYERS set to them and no layers given."""
    def refuse(*args):
        raise AssertionError("cut")
    monkeypatch.setattr(regions, "read", refuse)
    assert not body_table.LAYERS & Layer.REGIONS
    read(cards(), layers=WHOLE)
    monkeypatch.setattr(body_table, "LAYERS", WHOLE)
    read(cards(), layers=None)


# -- reading -------------------------------------------------------------------------------------------------------

def at(lines, text: str, x: float):
    """The body's word `text` starting nearest `x` mm."""
    return min((w for line in lines for w in line.words if w.text == text), key=lambda w: abs(w.box.x0 - x))


def left_card(page, lines):
    """A table the reader might read of the left card alone: its header, and its first row (its second too, with
    `both`)."""
    def read_of(both: bool = False):
        rows = [RowRead((((at(lines, label, 17),), (at(lines, tally, 51),), (at(lines, mark, 73),)),))
                for label, tally, mark in (("Field", "1/2", "50"), ("Range", "3/4", "75"))[:1 + both]]
        return table(page.number, [(15, 50), (50, 72), (72, 94)],
                     [HeaderCell("Tally", at(lines, "Tally", 51).box, 1, 1, 0),
                      HeaderCell("Mark", at(lines, "Mark", 73).box, 2, 2, 0)], rows, (), SOURCE)
    return read_of


SOURCE = Source(Engine.READER, Evidence.HEADER_BAND)


def test_a_tables_place_in_reading_order_is_its_highest_box():
    """A long table left, a short one right whose top lies under the long one's first line: the long one starts
    highest (its highest box, not its lowest), and comes first."""
    pdf = PdfSpec()
    p = report_page(pdf, body=False)
    ys = levels(6)
    rule(p, [15, 50, 90], ys)
    write(p, [15, 50, 90], ys, [["Slot", "Walker"]] + [[str(k), f"Walker{k}"] for k in range(1, 6)])
    low = levels(2, top=72)
    rule(p, [120, 150, 190], low)
    write(p, [120, 150, 190], low, [["Gate", "Tally"], ["North", "12.5"]])
    readings = [t.reading for t in read(pdf, WHOLE)]
    assert [r.columns[0].name for r in regions._order(readings[::-1])] == ["Slot", "Gate"]


def test_the_engines_read_every_line_of_a_region():
    """A table of the left card standing in its region (its header and first row) and one read across the cut holding
    the rest of both cards' rows: in each region the lattice reads the card's grid from every line there, not only
    the words read again, and replaces what the reader read."""
    pdf = cards()
    page, lines = page_of(pdf)
    standing = left_card(page, lines)()
    held = {id(w) for w in lattice._words(standing)} | {id(at(lines, "Tally", 51)), id(at(lines, "Mark", 73))}
    across = table(page.number, [], [], [], [[w for w in line.words if id(w) not in held] for line in lines
                                              if line.words[0].box.top > 63], SOURCE)
    out = regions.read(page, lines, [standing, across], [lattice.replace])
    assert [(t.source.engine, len(t.rows)) for t in out] == [(Engine.LATTICE, 2), (Engine.LATTICE, 2)]


def test_a_table_across_a_cut_one_of_whose_words_a_table_standing_holds_is_not_kept():
    """A table read across the cut is kept as read only when no table of a region holds a word of it, whether standing
    there or read again: here a table of the left card stands, and one across holds its "Range" and the right card's,
    which no region reads again."""
    pdf = cards()
    page, lines = page_of(pdf)
    standing = left_card(page, lines)(both=True)
    across = table(page.number, [], [], [], [[at(lines, "Range", 17), at(lines, "Range", 116)]], SOURCE)
    assert regions.read(page, lines, [standing, across]) == [standing]


def test_a_regions_view_shows_its_words_the_segments_cut_at_them_and_its_drawing():
    pdf = cards()
    page, lines = page_of(pdf)
    words = [w for line in lines for w in line.words if w.box.top > 58 and w.box.x0 < 100]
    ids = {id(w) for w in words}
    view = regions._view(page, words, -math.inf, 104.5)
    assert len(view.words) == len(words) and {id(w) for w in view.words} == ids
    assert sorted(id(w) for s in view.segments for w in s.words) == sorted(ids)
    assert view.edges and all(e.box.centre <= 104.5 for e in view.edges)


def test_a_line_holding_words_of_two_regions_is_beside_in_each():
    """The lists' lines and the line of two label pairs run across the cuts: in the first list's region they are
    beside (body_table, rule 8); a word set under them in that region alone is not."""
    pdf, _ = lists(pairs=True)
    pdf.pages[0].text(14, 90, "Lap", 9)
    page, lines = page_of(pdf)
    first = regions.cut(page, lines)[1]
    assert texts(first)[-2:] == ["Scorer: Amber Quill", "Lap"]
    assert [line.beside for line in first.lines] == [True] * 5 + [False]


def test_a_line_beside_is_no_running_text_to_a_regions_reader():
    """Three lists under headers drawn in cells, read across the cuts, the first list's second line one run of words
    nearly as wide as its table. Read again in its region, that line, beside the other lists' lines, is a row: no
    running text beneath the table (body_table, rule 4)."""
    pdf = PdfSpec()
    p = report_page(pdf, body=False)
    names = [[("4", "Amber Quill"), ("7", "Basil Reed"), ("9", "Cedar Vale")],
             [("2", "Dune Fern"), ("5", "Elm Hall"), ("8", "Fen Moss")],
             [("1", "Gale Pike"), ("3", "Heath Row"), ("6", "Iris Lake")]]
    for k, x in enumerate((12, 78, 144)):
        rule(p, [x, x + 12, x + 60], [58, 65])
        p.text(x + 2, 59.5, "Tag", 9, bold=True).text(x + 14, 59.5, "Walker", 9, bold=True)
        for r, (tag, name) in enumerate(names[k]):
            if k == 0 and r == 1:
                p.tight_text(x + 2, 68 + 4.5 * r, ["Slot", "shut", "by", "the", "warden", "until", "the", "dusk"], 9)
            else:
                p.text(x + 2, 68 + 4.5 * r, tag, 9).text(x + 14, 68 + 4.5 * r, name, 9)
    page, lines = page_of(pdf)
    across = table(page.number, [], [], [], [line.words for line in lines if line.words[0].box.top > 55], SOURCE)
    assert [len(t.rows) for t in regions.read(page, lines, [across])] == [3, 3, 3]


def test_a_page_of_one_region_weighs_no_table(monkeypatch):
    """With one region nothing is read again: no table's words are looked at."""
    def refuse(*args):
        raise AssertionError("held")
    pdf, _, _ = ruled()
    monkeypatch.setattr(regions, "_held", refuse)
    assert read(pdf) == read(pdf, WHOLE)


# -- what a region reads again -------------------------------------------------------------------------------

def labels(framed: bool = False, under: str = "rosters"):
    """A box over two labels set abreast in bold ("Harrow", "Lindel"), a line of a figure under each; under them, two
    ruled rosters abreast whose header row is in plain type (`under="rosters"`), or a box of two label lines
    (`under="box"`). The page read whole reads one table headed by the labels, whose rows run through what lies under
    them. With `framed`, the labels and their line drawn in a box of their own."""
    pdf = PdfSpec()
    p = report_page(pdf, body=False)
    p.rect(15, 40, 194, 46)
    p.text(17, 41.5, "Final", 9).text(120, 41.5, "Three to one", 9)
    if framed:
        p.rect(15, 50, 194, 61)
    p.text(20, 52, "Harrow", 9, bold=True).text(120, 52, "Lindel", 9, bold=True)
    p.text(20, 56.5, "2", 9).text(120, 56.5, "1", 9)
    if under == "rosters":
        ys = levels(4, top=66)
        for xs, names in (([15, 30, 94], (("4", "Amber Quill"), ("7", "Basil Reed"), ("9", "Cedar Vale"))),
                          ([115, 130, 194], (("2", "Dune Fern"), ("5", "Elm Hall"), ("8", "Fen Moss")))):
            rule(p, xs, ys)
            write(p, xs, ys, [["No", "Name"]] + [list(n) for n in names], bold=())
    else:
        p.rect(15, 66, 194, 78)
        p.text(20, 67.5, "Warden", 9).text(120, 67.5, "Elm Hall", 9)
        p.text(20, 72.5, "Clerk", 9).text(120, 72.5, "Fen Moss", 9)
    return pdf


def test_a_table_read_again_headed_in_no_frame_is_no_table():
    """Two labels abreast in no frame over two framed rosters: the page read whole reads one table across the cut, the
    labels its header and the rosters' lines its rows. Cut at the rosters' top, the lattice reads each roster; what is
    left above, the labels over their figures, is read again with its header in no frame: no table. The figures under
    the labels are in no table, and the table read across is not put back."""
    pdf = labels()
    [whole] = read(pdf, WHOLE)
    assert whole.columns == ["Harrow", "Lindel"] and len(whole.rows) == 5
    tables = read(pdf)
    assert [(t.reading.source.engine, t.columns) for t in tables] == [(Engine.LATTICE, ["No", "Name"])] * 2
    assert [t.rows[0] for t in tables] == [["4", "Amber Quill"], ["2", "Dune Fern"]]
    assert not any(b is not None and b.top < 60 for t in tables for row in t.boxes for b in row)


def test_a_table_read_again_headed_in_a_frame_stands():
    """The same labels and their figures drawn in a box: read again in its region, the table is headed in a frame, and
    stands."""
    tables = read(labels(framed=True))
    assert [t.columns for t in tables] == [["Harrow", "Lindel"], ["No", "Name"], ["No", "Name"]]
    assert tables[0].rows == [["2", "1"]] and tables[0].reading.source.evidence & Evidence.REGION


def test_the_words_of_a_table_read_again_headed_in_no_frame_are_read_again_for_the_valve():
    """The labels over a box of two label lines: the table read across holds both. Read again, the labels head a table
    in no frame and the box's lines alone are no table: nothing is read, and the table read across is not put back,
    since a table of a region (none kept) read its labels."""
    pdf = labels(under="box")
    [whole] = read(pdf, WHOLE)
    assert whole.rows == [["2", "1"], ["Warden", "Elm Hall"], ["Clerk", "Fen Moss"]]
    assert read(pdf) == []


def banded(pdf, top: float = 85.0, xs=(20, 40, 110, 150)):
    """A ruled grid whose header row is in bold, and its first row too (an innings' heading); the reader reads its
    header in the header row's band, and the lattice the grid with that header on the page read whole."""
    p = pdf.pages[0]
    ys = levels(5, top=top)
    rule(p, list(xs), ys)
    write(p, list(xs), ys, [["Over", "Bowler", "Runs"], ["16", "Second spell", ""], ["16.1", "Gale to Pike", "1"],
                            ["16.2", "Gale to Row", "4"], ["16.3", "Gale to Pike", "0"]], bold=(0, 1))
    return pdf


def test_a_table_standing_in_a_region_stands_as_read():
    """The grid under the cards, read by the lattice on the page read whole with the reader's header, stands in its
    region: the lattice reading it there again, with no reader's header, would take its bold first row into the
    header. It is the page's table, field by field."""
    pdf = banded(cards())
    whole = read(pdf, WHOLE)[-1]
    assert whole.columns == ["Over", "Bowler", "Runs"] and whole.rows[0] == ["16", "Second spell", ""]
    on = read(pdf)
    assert on[-1].reading == whole.reading
    assert [t.reading.source.engine for t in on] == [Engine.READER, Engine.LATTICE, Engine.LATTICE]


def test_a_table_standing_in_a_region_stands_beside_another_of_its_engine():
    """A grid of plain words set beside the banded one, its own table read by the lattice: each stands as read, the
    one holding none of the other's words."""
    pdf = banded(cards(), xs=(20, 40, 90, 110))
    p = pdf.pages[0]
    ys = levels(3, top=85)
    rule(p, [140, 165, 194], ys)
    write(p, [140, 165, 194], ys, [["Gate", "Tally"], ["North", "12"], ["South", "9"]], bold=())
    whole = read(pdf, WHOLE)
    on = read(pdf)
    assert [t.reading for t in on[-2:]] == [t.reading for t in whole[-2:]]


def test_a_header_lies_in_a_frame_when_a_cell_of_it_does_its_middle_within_touch():
    def frame(x0, top, x1, bottom):
        return regions.Frame(Box(x0, top, x1, bottom), 0, 0, False, 0, 1, (), frozenset())

    def headed(*boxes):
        return table(1, [(0, 10)] * len(boxes), [HeaderCell("Slot", b, k, k, 0) for k, b in enumerate(boxes)], [],
                     (), SOURCE)
    cell = Box(45, 58, 55, 62)                          # its middle (50, 60)
    assert regions._framed(headed(cell), [frame(40, 55, 60, 65)])
    assert regions._framed(headed(cell), [frame(50.2, 60.2, 70, 70)])
    assert not regions._framed(headed(cell), [frame(40, 70, 60, 80), frame(70, 55, 90, 65)])
    assert regions._framed(headed(None, Box(0, 0, 4, 4), cell), [frame(40, 55, 60, 65)])
    assert not regions._framed(headed(None), [frame(40, 55, 60, 65)])
