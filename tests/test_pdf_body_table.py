"""The body table of a results PDF, read by column: generated
reports with invented names, laid out with a header and a footer (tests/pdfgen.py).
"""
from __future__ import annotations

import pytest

from parseiropdf.pdf.body_table import BodyTable, _body_lines, _Column, _holding, _place, read_body_tables
from parseiropdf.pdf.document import Box, Segment, Word, read_pdf
from tests.pdfgen import Cell, PdfSpec, body_table, report_page, text_width_mm
from tests.test_pdf_reading import through_the_seam

COLUMNS = [(20, "Rank"), (40, "Tag"), (60, "Name"), (150, "Result")]
ROWS = [
    ["1", "101", "Alpha Partner", "2:10.45"],
    ["2", "102", "Bravo Partner", "2:11.02"],
    ["3", "103", "Charlie Partner", "2:11.80"],
    ["4", "104", "Delta Partner", "2:12.33"],
    ["5", "105", "Echo Partner", "2:13.90"],
]


def tables(pdf: PdfSpec, **kwargs) -> list[BodyTable]:
    return read_body_tables(read_pdf(pdf.build()), **kwargs)


@pytest.fixture(autouse=True)
def _through_the_seam_too(monkeypatch):
    """Every case is read again through the engines' contract (pdf/reading.py, the seam alone): the
    same tables, field by field, lossless (tests/test_pdf_reading.py, through_the_seam)."""
    monkeypatch.setitem(globals(), "read_body_tables", through_the_seam)


def page(pdf: PdfSpec, **kwargs):
    return report_page(pdf, body=False, **kwargs)


def test_a_table_reads_back_its_columns_and_rows():
    pdf = PdfSpec()
    body_table(page(pdf), COLUMNS, ROWS)
    [table] = tables(pdf)
    assert table.page == 1
    assert table.columns == ["Rank", "Tag", "Name", "Result"]
    assert table.rows == ROWS
    assert table.unplaced == 0
    # Each cell's box covers its words: the name's two words, in its column.
    name = table.boxes[2][2]
    assert name.x0 == pytest.approx(60, abs=0.1)
    assert all(len(row) == 4 for row in table.boxes)


def test_a_row_without_a_rank_keeps_its_other_cells_in_their_columns():
    pdf = PdfSpec()
    rows = [ROWS[0], ["", "102", "Bravo Partner", "NCP"], ROWS[2]]
    body_table(page(pdf), COLUMNS, rows)
    [table] = tables(pdf)
    assert table.rows[1] == ["", "102", "Bravo Partner", "NCP"]
    assert table.boxes[1][0] is None
    assert table.boxes[1][1] is not None


def test_a_table_continued_onto_another_page_reads_as_one_table_per_page():
    pdf = PdfSpec()
    body_table(page(pdf, number=1, of=2), COLUMNS, ROWS[:3])
    body_table(page(pdf, number=2, of=2), COLUMNS, ROWS[3:])
    first, second = tables(pdf)
    assert (first.page, second.page) == (1, 2)
    assert first.columns == second.columns == ["Rank", "Tag", "Name", "Result"]
    assert first.rows == ROWS[:3]
    assert second.rows == ROWS[3:]


def test_a_page_of_free_text_only_gives_no_table():
    pdf = PdfSpec()
    p = page(pdf)
    p.text(20, 60, "The event was put off until the next session.", 9)
    p.text(20, 66, "Further information follows.", 9)
    assert tables(pdf) == []


def test_text_above_the_header_row_does_not_belong_to_the_table():
    pdf = PdfSpec()
    p = page(pdf)
    p.text(20, 54, "Lot 1", 10, bold=True)
    p.text(20, 58, "Some explanatory words", 8)
    body_table(p, COLUMNS, ROWS[:2], top=64)
    [table] = tables(pdf)
    assert table.columns == ["Rank", "Tag", "Name", "Result"]
    assert table.rows == ROWS[:2]


def test_a_page_whose_separators_cannot_be_placed_gives_no_table():
    pdf = PdfSpec()
    body_table(pdf.page(), COLUMNS, ROWS)            # no header, no footer
    assert tables(pdf) == []


def test_a_header_on_two_lines_joins_the_words_one_above_the_other():
    pdf = PdfSpec()
    columns = [(20, "Rank"), (40, "Name"), (110, "Reaction\nTime"), (150, "Result")]
    body_table(page(pdf), columns, [["1", "Alpha Partner", "0.61", "2:10.45"],
                                    ["2", "Bravo Partner", "0.64", "2:11.02"]])
    [table] = tables(pdf)
    assert table.columns == ["Rank", "Name", "Reaction Time", "Result"]
    assert table.rows == [["1", "Alpha Partner", "0.61", "2:10.45"],
                          ["2", "Bravo Partner", "0.64", "2:11.02"]]


def test_a_word_between_two_columns_goes_to_the_nearest():
    pdf = PdfSpec()
    p = page(pdf)
    y = body_table(p, COLUMNS, ROWS[:1])
    # Between Name (60..~73) and Result (150..): nearer Result by centres.
    p.text(20, y, "2", 9).text(40, y, "102", 9).text(130, y, "+0.57", 9)
    [table] = tables(pdf)
    assert table.rows[1] == ["2", "102", "", "+0.57"]


# A word under no heading stays with the words it is set with (rule 5): the words of one segment, set a word space
# apart, are one cell's.

def test_a_name_wider_than_its_heading_stays_whole_in_its_column():
    """A name 53 mm wide under a heading 7 mm wide, the next column's cell 5 mm after it: the name's last word lies
    under no heading and nearer the next heading's centre, yet it stays in the name's cell, with the word of its
    segment that lies under the heading."""
    pdf = PdfSpec()
    columns = [(20, "Rank"), (35, "Name"), (93, "Code"), (110, "Result")]
    rows = [["1", "Ottoline Abernathy-Quarrington", "QZA", "2:10.45"], ["2", "Bram Ives", "QZB", "2:11.02"]]
    assert 35 + text_width_mm(rows[0][1], 9) == pytest.approx(88, abs=0.1)
    body_table(page(pdf), columns, rows)
    [table] = tables(pdf)
    assert table.columns == ["Rank", "Name", "Code", "Result"]
    assert table.rows == rows


def test_a_segment_under_no_heading_goes_whole_to_the_column_nearest_it():
    """A name set between two headings, under neither, 10 mm right of the first (30 to 97 mm, the headings at 20
    and 110 mm): its first word is nearest the heading on its left, its last word nearest the one on its right.
    The segment goes whole to the column nearest its centre, the one on the left."""
    pdf = PdfSpec()
    columns = [(20, "Code"), (110, "Mark"), (150, "Result")]
    rows = [["Quentin Rosalind Fairweather-Lindqvist", "", "2:10.45"], ["Bram Ives", "x", "2:11.02"]]
    p = page(pdf)
    y = body_table(p, columns, [])
    for top, row in zip((y, y + 5.6), rows):
        for x, cell in zip((30, 110, 150), row):
            if cell:
                p.text(x, top, cell, 9)
    [table] = tables(pdf)
    assert table.columns == ["Code", "Mark", "Result"]
    assert table.rows == rows


def test_a_word_between_two_words_of_its_segment_under_two_headings_goes_with_the_nearer():
    """A name and the next column's code a word space apart are one segment: its first word lies under the
    name's heading, its last under the code's. A word between them goes with the nearer of the two (a stated
    limit: the reader on words cannot tell where the name ends)."""
    pdf = PdfSpec()
    columns = [(20, "Rank"), (35, "Name"), (66, "Code"), (90, "Result")]
    p = page(pdf)
    y = body_table(p, columns, [["1", "Bram Ives", "QZB", "2:10.45"]])
    p.text(20, y, "2", 9).text(35, y, "Ines Ostrova Kell QQZ", 9).text(90, y, "2:11.02", 9)
    [table] = tables(pdf)
    assert table.rows[1] == ["2", "Ines Ostrova", "Kell QQZ", "2:11.02"]


# A tie in rule 5 goes to the left, as it did before a word stayed with its segment: kept on purpose. A generated
# page cannot set two distances exactly equal (its positions are rounded to a thousandth of a point, then read
# back in millimetres), so these set the words and the headings in whole millimetres, and place them directly.

def _segment(*words: tuple[str, float, float]) -> Segment:
    """A segment of a row of 9 pt type: each word (text, left edge, right edge), in mm."""
    return Segment(tuple(Word(text, Box(x0, 70.0, x1, 73.0), "ArialMT", 9.0, False) for text, x0, x1 in words))


def test_a_segment_under_no_heading_midway_between_two_columns_goes_to_the_left_one():
    """A word set under no heading, its centre at 53 mm, between two headings (40 to 46 mm, and 60 to 66 mm) and
    10 mm from the centre of either: it goes to the column on the left."""
    columns = [_Column(["Rank"], 20, 26), _Column(["Lap"], 40, 46), _Column(["Leg"], 60, 66),
               _Column(["Result"], 100, 110)]
    assert _place(_segment(("Mid", 50, 56)), columns, gap=5) == [1]


def test_a_word_a_word_space_from_words_under_two_headings_goes_with_the_left_one():
    """A word under no heading between two words of its segment, 3 mm from each: the one on its left under the
    name's heading, the one on its right under the code's. It goes with the one on its left."""
    columns = [_Column(["Rank"], 20, 26), _Column(["Name"], 30, 40), _Column(["Code"], 50, 56)]
    segment = _segment(("Ida", 32, 38), ("Vale", 41, 47), ("QZA", 50, 55))
    assert _place(segment, columns, gap=4) == [1, 1, 2]


def test_a_cell_starting_more_than_a_column_gap_left_of_the_first_column_still_leaves_its_line_out():
    """A stated limit (body_table.py's docstring): a date set right-aligned under a narrow first heading starts
    10.6 mm left of it, more than the column gap (4.9 mm). The segment starts outside the table, so its word under
    no heading fits no column, though another word of it lies under the heading: the line is left out and
    counted. A change to this is a change of the reader's rules, made on purpose. Drawn in a band of cells, the
    date is read (test_a_date_set_right_aligned_left_of_its_heading_is_read_in_its_drawn_cell)."""
    pdf = PdfSpec()
    columns = [(30, "Date"), (42, "Start"), (58, "Event")]
    p = page(pdf)
    y = body_table(p, columns, [["14 AUG", "9:30", "Final"]])
    date = "SAT 15 AUG"
    p.text(30 + text_width_mm("Date", 9) - text_width_mm(date, 9), y, date, 9)
    p.text(42, y, "10:00", 9).text(58, y, "Semifinal", 9)
    [table] = tables(pdf)
    assert table.rows == [["14 AUG", "9:30", "Final"]]
    assert table.unplaced == 1


def test_a_line_with_a_word_outside_every_column_is_counted_and_left_out():
    pdf = PdfSpec()
    p = page(pdf)
    y = body_table(p, COLUMNS, ROWS[:2])
    p.text(20, y, "3", 9).text(40, y, "103", 9).text(185, y, "Q", 9)
    p.text(20, y + 5.6, "4", 9).text(40, y + 5.6, "104", 9)
    [table] = tables(pdf)
    assert table.rows == ROWS[:2] + [["4", "104", "", ""]]
    assert table.unplaced == 1


def test_a_continuation_line_stays_a_row_of_its_own():
    pdf = PdfSpec()
    body_table(page(pdf), COLUMNS, [ROWS[0], ["", "", "Team One", ""], ROWS[1]])
    [table] = tables(pdf)
    assert table.rows == [ROWS[0], ["", "", "Team One", ""], ROWS[1]]


def test_a_legend_after_the_table_is_not_read_as_rows():
    pdf = PdfSpec()
    p = page(pdf)
    y = body_table(p, COLUMNS, ROWS[:3])
    p.text(20, y + 4, "Legend:", 8, bold=True)
    p.text(20, y + 8, "NCP", 8).text(40, y + 8, "Did not finish", 8)
    p.text(20, y + 12, "A", 8).text(40, y + 12, "Approved", 8)
    [table] = tables(pdf)
    assert table.rows == ROWS[:3]


def _note(p, top: float, label: str, text: str, more: str, size: float = 8) -> None:
    """A note of two lines at the table's left edge: `label` in bold, then `text` in plain type on its line,
    one word space after it, and `more` on the line under it."""
    p.text(20, top, label, size, bold=True)
    p.text(20 + text_width_mm(label + " ", size), top, text, size)
    p.text(20, top + 4, more, size)


def test_a_note_under_the_rows_its_first_words_bold_and_ending_in_a_colon_ends_the_table():
    """A note set under the rows, its label in bold and ending in a colon, its text going on in plain type over
    two lines: it ends the table as a legend's heading does. Its lines are no rows, and nothing of the table is
    left out."""
    pdf = PdfSpec()
    p = page(pdf)
    y = body_table(p, COLUMNS, ROWS)
    _note(p, y + 4, "Stock Note:", "lot slots go by arrival times here, quickest in slot four,",
          "slowest outside.")
    [table] = tables(pdf)
    assert table.rows == ROWS
    assert table.unplaced == 0


def test_a_line_in_plain_type_whose_first_word_ends_in_a_colon_is_still_a_row():
    """Only a note whose first words are bold ends the table: a line of one segment beginning with a plain
    word ending in a colon is read as rows are, and so are the rows after it."""
    pdf = PdfSpec()
    p = page(pdf)
    y = body_table(p, COLUMNS, ROWS[:2])
    p.text(60, y, "Reserve: Echo Partner", 9)
    p.text(20, y + 5.6, "3", 9).text(40, y + 5.6, "103", 9).text(60, y + 5.6, "Charlie Partner", 9)
    [table] = tables(pdf)
    assert table.rows == ROWS[:2] + [["", "", "Reserve: Echo Partner", ""], ["3", "103", "Charlie Partner", ""]]


def test_a_line_of_one_segment_whose_bold_first_words_end_in_no_colon_is_still_a_row():
    """Only a label ending in a colon makes a note: a line of one segment, a family name in bold then a given name
    in plain type, is read as rows are, and so are the rows after it."""
    pdf = PdfSpec()
    p = page(pdf)
    y = body_table(p, COLUMNS, ROWS[:2])
    p.text(60, y, "FOXTROT", 9, bold=True).text(60 + text_width_mm("FOXTROT ", 9), y, "Fern", 9)
    p.text(20, y + 5.6, "3", 9).text(40, y + 5.6, "103", 9).text(60, y + 5.6, "Charlie Partner", 9)
    [table] = tables(pdf)
    assert table.rows == ROWS[:2] + [["", "", "FOXTROT Fern", ""], ["3", "103", "Charlie Partner", ""]]
    assert table.unplaced == 0


def test_a_row_of_several_segments_whose_first_cell_is_a_bold_label_is_still_a_row():
    """Only a line of one segment makes a note: a row whose first cell is a bold label ending in a colon, its other
    cells set apart from it in plain type, is read as rows are, and so are the rows after it."""
    pdf = PdfSpec()
    rows = [list(row) for row in ROWS]
    rows[3][0] = Cell("Best:", bold=True)
    body_table(page(pdf), COLUMNS, rows)
    [table] = tables(pdf)
    assert table.rows == ROWS[:3] + [["Best:", "104", "Delta Partner", "2:12.33"], ROWS[4]]
    assert table.unplaced == 0


# A bold line of one segment inside a table (rule 4): a group's heading is a row of the table, the rows after it are
# read; any other such line ends the table.

GROUPED = [["Northern Pool - First Round", "", "", ""], ROWS[0], ROWS[1],
           ["Southern Pool", "", "", ""], ROWS[2], ROWS[3]]


def _grouped(p, top: float, x: float = 20, rows=GROUPED, size: float = 9) -> float:
    """`rows` set at COLUMNS from `top`, 5.6 mm apart: a row whose only cell is its first is a group's heading, in
    bold, its left edge at `x`. Returns the top of the line following the final row."""
    for row in rows:
        if not any(row[1:]):
            p.text(x, top, row[0], size, bold=True)
        else:
            for (cx, _), cell in zip(COLUMNS, row):
                if cell:
                    p.text(cx, top, cell, size)
        top += 5.6
    return top


def test_a_bold_group_heading_at_the_tables_left_edge_is_a_row_and_the_rows_under_it_are_read():
    """Two groups, each under a bold heading of one segment set at the table's left edge, where the first
    column's heading starts: each heading is a row, its words whole in column one though they run on under
    the next headings, and marked in `groups`; the rows under each are read."""
    pdf = PdfSpec()
    p = page(pdf)
    _grouped(p, body_table(p, COLUMNS, []))
    [table] = tables(pdf)
    assert table.columns == ["Rank", "Tag", "Name", "Result"]
    assert table.rows == GROUPED
    assert table.groups == (0, 3)
    assert table.unplaced == 0


def test_a_group_heading_whose_first_letter_sits_a_little_left_of_the_first_heading_is_a_row():
    """A heading 0.2 mm left of the first column's heading (a capital's side bearing): within
    0.17 of its type size, 0.54 mm in 9 pt type, it starts in column one."""
    pdf = PdfSpec()
    p = page(pdf)
    _grouped(p, body_table(p, COLUMNS, []), x=19.8)
    [table] = tables(pdf)
    assert table.rows == GROUPED and table.groups == (0, 3)


def test_a_bold_line_set_left_of_the_first_column_still_ends_the_table():
    """A bold line of one segment starting 3 mm left of the first column's heading, rows under it: it does not
    begin within the first column, so it ends the table as before, and the rows under it are no rows of it."""
    pdf = PdfSpec()
    p = page(pdf)
    y = body_table(p, COLUMNS, ROWS[:2])
    _grouped(p, y, x=17, rows=[["Southern Pool", "", "", ""], ROWS[2], ROWS[3]])
    [table] = tables(pdf)
    assert table.rows == ROWS[:2] and table.groups == ()


def test_a_bold_title_right_of_the_first_column_still_ends_the_table():
    """A bold line of one segment centred under the rows, starting right of the first column's heading, rows under
    it: a title, not a group's heading, so it ends the table as before."""
    pdf = PdfSpec()
    p = page(pdf)
    y = body_table(p, COLUMNS, ROWS[:2])
    _grouped(p, y, x=80, rows=[["Southern Pool", "", "", ""], ROWS[2], ROWS[3]])
    [table] = tables(pdf)
    assert table.rows == ROWS[:2] and table.groups == ()


def test_a_bold_title_over_the_next_tables_header_is_no_row_of_the_table_above():
    """A bold line of one segment at the left edge, directly over a second table's header: the second table's title,
    not a member of the first, which ends at it."""
    pdf = PdfSpec()
    p = page(pdf)
    y = body_table(p, COLUMNS, ROWS[:2])
    p.text(20, y, "Second Round", 9, bold=True)
    body_table(p, COLUMNS, ROWS[2:], top=y + 6)
    first, second = tables(pdf)
    assert (first.rows, first.groups) == (ROWS[:2], ())
    assert (second.rows, second.groups) == (ROWS[2:], ())


def test_a_bold_line_over_a_line_of_one_segment_still_ends_the_table():
    """A bold line of one segment at the left edge over a line of one segment (a box of one line, or a second
    heading under it): the line under it is no row of the table, so the bold line is no group's heading, and it
    ends the table as before."""
    pdf = PdfSpec()
    p = page(pdf)
    y = body_table(p, COLUMNS, ROWS[:2])
    p.text(20, y, "Warden", 9, bold=True)
    p.text(20, y + 5.6, "Quill Arbiter (QQZ)", 9)
    [table] = tables(pdf)
    assert table.rows == ROWS[:2] and table.groups == ()
    assert table.unplaced == 0


def test_two_bold_lines_of_one_segment_in_a_row_end_the_table():
    """A stated limit (body_table.py's docstring): two bold lines of one segment at the left edge, one over the
    other, then rows (a group's heading over a second heading of its own). The line under the first is no row of
    the table, so the first is no group's heading, and it ends the table: the rows under the two are dropped, and
    not counted in `unplaced`."""
    pdf = PdfSpec()
    p = page(pdf)
    y = body_table(p, COLUMNS, ROWS[:2])
    _grouped(p, y, rows=[["Southern Pool", "", "", ""], ["Second Round", "", "", ""], ROWS[2], ROWS[3]])
    [table] = tables(pdf)
    assert table.rows == ROWS[:2] and table.groups == ()
    assert table.unplaced == 0


def test_a_bold_line_over_a_line_the_table_cannot_place_still_ends_the_table():
    """A bold line of one segment at the left edge over a line one of whose words fits no column (set far right of
    every heading): the line under it is no row of the table, so the bold line ends the table, and nothing is
    left out of it."""
    pdf = PdfSpec()
    p = page(pdf)
    y = body_table(p, COLUMNS, ROWS[:2])
    p.text(20, y, "Southern Pool", 9, bold=True)
    p.text(20, y + 5.6, "3", 9).text(40, y + 5.6, "103", 9).text(185, y + 5.6, "Q", 9)
    [table] = tables(pdf)
    assert table.rows == ROWS[:2] and table.groups == ()
    assert table.unplaced == 0


def test_a_bold_line_closing_the_body_is_no_row():
    """A bold line of one segment at the left edge, closing the body: no row under it, no group's heading."""
    pdf = PdfSpec()
    p = page(pdf)
    y = body_table(p, COLUMNS, ROWS[:2])
    p.text(20, y, "Results Final", 9, bold=True)
    [table] = tables(pdf)
    assert table.rows == ROWS[:2] and table.groups == ()


def test_a_first_group_heading_set_within_a_line_pitch_under_the_header_joins_the_header():
    """A stated limit (body_table.py's docstring), pinned as read today. The two
    groups of GROUPED, the first one's heading set 4.5 mm under the header row: in 9 pt type that is within a line
    pitch, 1.5 type sizes or 4.76 mm, so the header takes the heading in as a further header line (rule 2). Its
    words join the labels of the columns they lie under, or name a column of their own, and its group has no
    heading row. Set 4.8 mm under, it is a group's heading."""
    pdf = PdfSpec()
    p = page(pdf)
    _grouped(p, body_table(p, COLUMNS, [], pitch=4.5))
    [table] = tables(pdf)
    assert table.columns == ["Rank Northern", "Tag Pool -", "First", "Name Round", "Result"]
    assert table.rows == [["1", "101", "", "Alpha Partner", "2:10.45"],
                          ["2", "102", "", "Bravo Partner", "2:11.02"],
                          ["Southern Pool", "", "", "", ""],
                          ["3", "103", "", "Charlie Partner", "2:11.80"],
                          ["4", "104", "", "Delta Partner", "2:12.33"]]
    assert table.groups == (2,)
    pdf = PdfSpec()
    p = page(pdf)
    _grouped(p, body_table(p, COLUMNS, [], pitch=4.8))
    [table] = tables(pdf)
    assert (table.columns, table.rows, table.groups) == (["Rank", "Tag", "Name", "Result"], GROUPED, (0, 3))


def test_a_bold_line_of_one_segment_with_no_colon_over_a_row_is_taken_for_a_group_heading():
    """A stated limit (body_table.py's docstring): a bold "Legend" with no colon, set at the table's left edge
    under the rows, over lines of two segments (a mark, then what it means) that fit the columns. It is read as
    a group's heading, and it and its lines as rows of the table. Written "Legend:", it ends the table (the
    legend test above)."""
    pdf = PdfSpec()
    p = page(pdf)
    y = body_table(p, COLUMNS, ROWS[:3])
    p.text(20, y + 4, "Legend", 8, bold=True)
    p.text(20, y + 8, "NCP", 8).text(40, y + 8, "Withdrew", 8)
    p.text(20, y + 12, "A", 8).text(40, y + 12, "Approved", 8)
    [table] = tables(pdf)
    assert table.rows == ROWS[:3] + [["Legend", "", "", ""], ["NCP", "Withdrew", "", ""],
                                     ["A", "Approved", "", ""]]
    assert table.groups == (3,)
    assert table.unplaced == 0


def test_two_tables_on_one_page_are_both_read():
    pdf = PdfSpec()
    p = page(pdf)
    y = body_table(p, COLUMNS, ROWS[:2])
    teams = [(20, "Rank"), (40, "Team"), (150, "Points")]
    body_table(p, teams, [["1", "Team One", "12"], ["2", "Team Two", "9"]], top=y + 6)
    first, second = tables(pdf)
    assert first.columns == ["Rank", "Tag", "Name", "Result"]
    assert first.rows == ROWS[:2]
    assert second.columns == ["Rank", "Team", "Points"]
    assert second.rows == [["1", "Team One", "12"], ["2", "Team Two", "9"]]
    assert first.page == second.page == 1


# A header set on three baselines: each two-line name takes the upper and the
# bottom one, each one-line name is centred on the middle one.
CENTRED = [(20, "Place"), (35, "Entry\nNumber"), (60, "Name"), (130, "Slot\nCode"),
           (160, "Total\nScore")]
ENTRIES = [
    ["1", "201", "Alpha Partner", "L4", "88.50"],
    ["2", "202", "Bravo Partner", "L5", "87.25"],
    ["3", "203", "Charlie Partner", "L3", "86.00"],
]


def test_a_header_on_three_baselines_is_one_header():
    pdf = PdfSpec()
    body_table(page(pdf), CENTRED, ENTRIES, header="centred")
    [table] = tables(pdf)
    assert table.columns == ["Place", "Entry Number", "Name", "Slot Code", "Total Score"]
    assert table.rows == ENTRIES
    assert table.unplaced == 0


def test_a_two_line_cell_split_by_a_centred_cell_stays_one_column():
    pdf = PdfSpec()
    columns = [(20, "Place"), (35, "Entry\nNumber"), (60, "Name"), (130, "Slot\nCode")]
    body_table(page(pdf), columns, [row[:4] for row in ENTRIES], header="centred")
    found = tables(pdf)
    assert len(found) == 1
    names = [name for table in found for name in table.columns]
    assert "Number" not in names and "Code" not in names
    assert found[0].columns == ["Place", "Entry Number", "Name", "Slot Code"]


def test_a_label_just_above_the_header_joins_the_column_under_it():
    pdf = PdfSpec()
    columns = [(20, "Rank"), (40, "Name"), (110, "Reaction\nTime"), (150, "Total\nScore")]
    body_table(page(pdf), columns, [["1", "Alpha Partner", "0.61", "88.50"],
                                    ["2", "Bravo Partner", "0.64", "87.25"]],
               label=(150, "Overall"))
    [table] = tables(pdf)
    assert table.columns == ["Rank", "Name", "Reaction Time", "Overall Total Score"]
    assert table.rows == [["1", "Alpha Partner", "0.61", "88.50"],
                          ["2", "Bravo Partner", "0.64", "87.25"]]
    assert table.unplaced == 0


def test_a_bold_line_a_full_line_above_the_header_stays_out_of_it():
    pdf = PdfSpec()
    p = page(pdf)
    p.text(60, 55, "Group One", 9, bold=True)       # 5 mm above, over Name
    body_table(p, COLUMNS, ROWS[:2], top=60)
    [table] = tables(pdf)
    assert table.columns == ["Rank", "Tag", "Name", "Result"]
    assert table.rows == ROWS[:2]


def test_two_tables_with_three_baseline_headers_are_both_read():
    pdf = PdfSpec()
    p = page(pdf)
    y = body_table(p, CENTRED, ENTRIES[:2], header="centred")
    crews = [(20, "Place"), (40, "Crew\nName"), (160, "Total\nScore")]
    body_table(p, crews, [["1", "Crew One", "12"], ["2", "Crew Two", "9"]],
               top=y + 6, header="centred")
    first, second = tables(pdf)
    assert first.columns == ["Place", "Entry Number", "Name", "Slot Code", "Total Score"]
    assert first.rows == ENTRIES[:2]
    assert second.columns == ["Place", "Crew Name", "Total Score"]
    assert second.rows == [["1", "Crew One", "12"], ["2", "Crew Two", "9"]]


# A row's cells set on slightly different baselines (rule 2). In 9 pt type the reader joins words whose
# baselines lie within 0.27 of the type size, 0.86 mm, and which overlap no word of the line.

def test_a_mark_in_smaller_type_set_a_little_higher_is_in_its_row():
    """A mark in 8 pt type, its baseline 0.6 mm above its row's, set right of the last column under no heading:
    it belongs to the row's line, and joins the last column's cell."""
    pdf = PdfSpec()
    rows = [row + [None] for row in ROWS]
    rows[1][4] = Cell("Q", dy=-0.6, size=8)
    body_table(page(pdf), COLUMNS + [(170, "")], rows)
    [table] = tables(pdf)
    assert table.columns == ["Rank", "Tag", "Name", "Result"]
    assert table.rows == [ROWS[0], ["2", "102", "Bravo Partner", "2:11.02 Q"]] + ROWS[2:]
    assert table.unplaced == 0


def test_a_mark_is_measured_against_its_rows_type_size_the_larger():
    """A mark in 7 pt type, its baseline 0.6 mm above its 9 pt row's: the bottoms of their boxes lie 0.75 mm
    apart, 0.24 of the row's type size, the larger of the two, but 0.30 of the mark's own. Measured against the
    larger size, it is in its row."""
    pdf = PdfSpec()
    rows = [row + [None] for row in ROWS]
    rows[1][4] = Cell("Q", dy=-0.6, size=7)
    body_table(page(pdf), COLUMNS + [(170, "")], rows)
    [table] = tables(pdf)
    assert table.rows == [ROWS[0], ["2", "102", "Bravo Partner", "2:11.02 Q"]] + ROWS[2:]
    assert table.unplaced == 0


def test_a_cell_set_half_a_millimetre_lower_is_in_its_row():
    pdf = PdfSpec()
    rows = [list(row) for row in ROWS]
    rows[2][1] = Cell("103", dy=0.5)
    body_table(page(pdf), COLUMNS, rows)
    [table] = tables(pdf)
    assert table.rows == ROWS


def test_a_bold_cell_in_larger_type_set_a_little_lower_is_in_its_row():
    pdf = PdfSpec()
    rows = [list(row) for row in ROWS]
    rows[3][3] = Cell("2:12.33", dy=0.5, size=10, bold=True)
    body_table(page(pdf), COLUMNS, rows)
    [table] = tables(pdf)
    assert table.rows == ROWS


def test_a_bold_row_whose_plain_number_is_set_a_little_lower_is_a_row_not_a_header():
    """A winner's line: every cell bold but its number, which is plain and set 0.5 mm lower. Read as one line it
    is not all bold, so it is a row of the table, not the header row of another."""
    pdf = PdfSpec()
    rows = [list(row) for row in ROWS]
    rows[0] = [Cell("1", dy=0.5)] + [Cell(cell, bold=True) for cell in ROWS[0][1:]]
    body_table(page(pdf), COLUMNS, rows)
    [table] = tables(pdf)
    assert table.columns == ["Rank", "Tag", "Name", "Result"]
    assert table.rows == ROWS


def _lines_under(pdf: PdfSpec, top: float) -> list[str]:
    """The text of each line the reader groups, and the comparison reads (message_content_check), under `top`."""
    lines = _body_lines(read_pdf(pdf.build()).pages[0], None)
    return [" ".join(w.text for w in line.words) for line in lines if line.bottom > top]


def test_two_header_lines_in_different_cells_1_3_mm_apart_stay_two_lines():
    """In 10 pt type, a heading set 1.3 mm above the header row, over a cell of its own: 0.37 of the type size,
    more than a row's cells are set apart, so the two stay two lines (their words overlap vertically by more than
    60% of their height: a rule by overlap would join them)."""
    pdf = PdfSpec()
    p = page(pdf)
    p.text(20, 60, "Seed", 10, bold=True)
    for x, name in ((40, "Rank"), (60, "Name"), (150, "Result")):
        p.text(x, 61.3, name, 10, bold=True)
    p.text(20, 68, "7", 10).text(40, 68, "1", 10).text(60, 68, "Alpha Partner", 10).text(150, 68, "2:10.45", 10)
    assert _lines_under(pdf, 55) == ["Seed", "Rank Name Result", "7 1 Alpha Partner 2:10.45"]
    [table] = tables(pdf)
    assert table.columns == ["Seed", "Rank", "Name", "Result"]
    assert table.rows == [["7", "1", "Alpha Partner", "2:10.45"]]


def test_a_header_on_three_baselines_1_3_mm_apart_stays_three_lines():
    """A label 1.3 mm above two of the headings, and their second words 1.3 mm under them, as a results header
    sets them: the header keeps its three lines, each word in the column it is set over."""
    pdf = PdfSpec()
    p = page(pdf)
    p.text(70, 60, "Rounds", 9, bold=True)
    for x, name in ((20, "Rank"), (32, "Name"), (70, "First"), (85, "Second"), (150, "Total")):
        p.text(x, 61.3, name, 9, bold=True)
    p.text(70, 62.6, "Try", 9, bold=True).text(85, 62.6, "Try", 9, bold=True)
    p.text(20, 69, "1", 9).text(32, 69, "Alpha Partner", 9).text(70, 69, "12", 9).text(85, 69, "14", 9)
    p.text(150, 69, "26", 9)
    assert _lines_under(pdf, 55) == ["Rounds", "Rank Name First Second Total", "Try Try", "1 Alpha Partner 12 14 26"]
    [table] = tables(pdf)
    assert table.rows == [["1", "Alpha Partner", "12", "14", "26"]]


def test_two_lines_of_one_heading_in_small_type_stay_two_lines_though_both_lie_near_the_header_row():
    """A narrow column's heading set in 5 pt type on two lines, centred on a header row in 12 pt type: each line's
    bottom lies 0.95 mm from the row's, 0.22 of the row's type size, so each is near enough to join it. The first
    joins it; the second overlaps the first horizontally, so it stays a line of its own, and the heading is one
    column named by both lines."""
    pdf = PdfSpec()
    p = page(pdf)
    for x, name in ((20, "Rank"), (40, "Name"), (150, "Result")):
        p.text(x, 60, name, 12, bold=True)                         # bottoms at 64.23
    p.text(110, 61.52, "Reaction", 5, bold=True)                   # bottom at 63.28
    p.text(110, 63.42, "Time", 5, bold=True)                       # bottom at 65.18
    rows = [["1", "Alpha Partner", "0.61", "2:10.45"], ["2", "Bravo Partner", "0.64", "2:11.02"]]
    for top, row in zip((69, 74.6), rows):
        for x, cell in zip((20, 40, 110, 150), row):
            p.text(x, top, cell, 9)
    assert _lines_under(pdf, 55)[:2] == ["Rank Name Reaction Result", "Time"]
    [table] = tables(pdf)
    assert table.columns == ["Rank", "Name", "Reaction Time", "Result"]
    assert table.rows == rows


def test_a_label_spanning_several_columns_names_each_one_it_overlaps():
    """A label set over a group of columns, read from its words (rule 3): "Rounds" spans R2 and the left end
    of R3, so it names both, its words first; R1, a heading of one line set where the header's one-line headings
    are, is no heading under it and keeps its own name."""
    pdf = PdfSpec()
    columns = [(20, "Place"), (35, "Entry\nNumber"), (60, "Name"), (110, "R1"),
               (122, "R2"), (134, "R3"), (160, "Total\nScore")]
    # "Rounds" spans 124 to 134.6 mm: over R2 (122 to 125.5) and the left end of R3 (134 to 137.5).
    body_table(page(pdf), columns, [["1", "201", "Alpha Partner", "7", "8", "9", "24"]],
               header="centred", label=(124, "Rounds"))
    [table] = tables(pdf)
    assert table.columns == ["Place", "Entry Number", "Name", "R1", "Rounds R2", "Rounds R3",
                             "Total Score"]
    assert table.rows == [["1", "201", "Alpha Partner", "7", "8", "9", "24"]]


# A label over headings, read from its words. In 9 pt type a header's lines lie 1.79 mm apart when its headings
# are centred on its height: the first line holds a label and the first lines of two-line headings, the second the
# headings of one line, the third the second lines and the headings set under the label.
LINE = 9 / 2.834645669 + 0.4


def _split_times(p, centred: bool = True) -> list[list[str]]:
    """"Split Times" over four headings S1 to S4, its words over S2 and S3 only; "Entry Number" and "Total Score" on
    two lines; Place, Name and Gap on one, half a line down when `centred`, else on the lowest line with S1 to S4.
    Returns the rows set under it."""
    low, middle = 60 + LINE, 60 + (LINE / 2 if centred else LINE)
    p.text(112, 60, "Split Times", 9, bold=True)
    p.text(35, 60, "Entry", 9, bold=True).text(170, 60, "Total", 9, bold=True)
    for x, name in ((20, "Place"), (60, "Name"), (155, "Gap")):
        p.text(x, middle, name, 9, bold=True)
    for x, name in ((35, "Number"), (100, "S1"), (112, "S2"), (124, "S3"), (136, "S4"), (170, "Score")):
        p.text(x, low, name, 9, bold=True)
    rows = [["1", "201", "Alpha Partner", "1:01", "2:02", "3:03", "4:04", "+0", "88.50"],
            ["2", "202", "Bravo Partner", "1:02", "2:04", "3:06", "4:08", "+4", "87.25"]]
    for top, row in zip((low + 5.6, low + 11.2), rows):
        for x, cell in zip((20, 35, 60, 100, 112, 124, 136, 155, 170), row):
            p.text(x, top, cell, 9)
    return rows


def test_a_label_in_a_centred_header_names_the_headings_set_under_it_beside_those_it_overlaps():
    """Headings centred on the header's height: the one-line headings lie half a line down, so S1 and S4, set on the
    lowest line with nothing over them, are each the lower portion of a heading whose upper part is the label beside
    them. The label names all four; Gap, a heading of one line beside S4, keeps its own name. The old reader
    named S2 alone ("Split Times S2", "S1", "S3", "S4")."""
    pdf = PdfSpec()
    rows = _split_times(page(pdf))
    [table] = tables(pdf)
    assert table.columns == ["Place", "Entry Number", "Name", "Split Times S1", "Split Times S2", "Split Times S3",
                             "Split Times S4", "Gap", "Total Score"]
    assert table.rows == rows and table.unplaced == 0


def test_a_label_in_a_header_set_on_its_lowest_line_names_only_the_headings_it_overlaps():
    """The control: the one-line headings set on the lowest line, beside S1 to S4. Nothing says S1 and S4 lie under
    the label: they keep their own names, and the label names the two it overlaps."""
    pdf = PdfSpec()
    rows = _split_times(page(pdf), centred=False)
    [table] = tables(pdf)
    assert table.columns == ["Place", "Entry Number", "Name", "S1", "Split Times S2", "Split Times S3", "S4", "Gap",
                             "Total Score"]
    assert table.rows == rows and table.unplaced == 0


def test_a_label_narrower_than_the_gap_between_its_headings_names_the_two_beside_it():
    """A centred header whose label, "Awards", is set between its two headings, Kind and Count, overlapping neither
: it names both and is no column of its own. Event, a heading of one line, keeps its own name. The old reader
    read "Kind", "Awards" and "Count", three columns."""
    pdf = PdfSpec()
    p = page(pdf)
    p.text(35, 60, "Entry", 9, bold=True).text(124.5, 60, "Awards", 9, bold=True)
    for x, name in ((20, "Place"), (60, "Name"), (90, "Event")):
        p.text(x, 60 + LINE / 2, name, 9, bold=True)
    for x, name in ((35, "Number"), (110, "Kind"), (140, "Count")):
        p.text(x, 60 + LINE, name, 9, bold=True)
    rows = [["1", "201", "Alpha Partner", "Sprint", "Fine", "2"], ["2", "202", "Bravo Partner", "Relay", "Medium", "1"]]
    for top, row in zip((60 + LINE + 5.6, 60 + LINE + 11.2), rows):
        for x, cell in zip((20, 35, 60, 90, 110, 140), row):
            p.text(x, top, cell, 9)
    [table] = tables(pdf)
    assert table.columns == ["Place", "Entry Number", "Name", "Event", "Awards Kind", "Awards Count"]
    assert table.rows == rows and table.unplaced == 0


def test_a_label_over_two_headings_of_a_two_line_header_names_both():
    """A label set over two headings of the header row, overlapping each: it names both, its words first. The
    old reader gave it to the one it overlaps most and read the other alone ("Season Plays", "Points")."""
    pdf = PdfSpec()
    p = page(pdf)
    p.text(118, 60, "Season", 9, bold=True)
    for x, name in ((20, "Rank"), (35, "Name"), (112, "Plays"), (126, "Points"), (160, "Total")):
        p.text(x, 62, name, 9, bold=True)
    rows = [["1", "Alpha Partner", "12", "30", "42"], ["2", "Bravo Partner", "11", "28", "39"]]
    for top, row in zip((69, 74.6), rows):
        for x, cell in zip((20, 35, 112, 126, 160), row):
            p.text(x, top, cell, 9)
    [table] = tables(pdf)
    assert table.columns == ["Rank", "Name", "Season Plays", "Season Points", "Total"]
    assert table.rows == rows and table.unplaced == 0


def _faults(p, underline: bool) -> list[list[str]]:
    """"Faults" set over "Against" (which it overlaps) and "For" (which it does not), a piece of border drawn under it
    from 115 to 150 mm when `underline`; "Parts" over "Total" on the line between, so the header takes the label's
    line in. Returns the rows."""
    p.text(120, 60, "Faults", 9, bold=True).text(80, 61.6, "Parts", 9, bold=True)
    for x, name in ((20, "Rank"), (35, "Name"), (80, "Total"), (116, "Against"), (140, "For")):
        p.text(x, 64.0, name, 9, bold=True)
    if underline:
        p.line(115, 63.45, 150)
    rows = [["1", "Alpha Partner", "12", "3", "5"], ["2", "Bravo Partner", "9", "4", "2"]]
    for top, row in zip((70, 75.6), rows):
        for x, cell in zip((20, 35, 80, 116, 140), row):
            p.text(x, top, cell, 9)
    return rows


def test_a_labels_underline_names_the_headings_under_it_that_it_does_not_overlap():
    """The label's underline runs over "Against" and "For": it names both. The old reader gave it to the one
    it overlaps and read "For" alone."""
    pdf = PdfSpec()
    rows = _faults(page(pdf), underline=True)
    [table] = tables(pdf)
    assert table.columns == ["Rank", "Name", "Parts Total", "Faults Against", "Faults For"]
    assert table.rows == rows and table.unplaced == 0


def test_a_label_with_no_underline_names_only_the_heading_it_overlaps():
    """The control: with nothing drawn under the label, "For", which it does not overlap, keeps its own name."""
    pdf = PdfSpec()
    rows = _faults(page(pdf), underline=False)
    [table] = tables(pdf)
    assert table.columns == ["Rank", "Name", "Parts Total", "Faults Against", "For"]
    assert table.rows == rows and table.unplaced == 0


def test_a_heading_over_one_heading_of_a_two_line_header_names_only_it():
    """The control: a word set over one heading only is that heading's first line, as before; the heading beside it,
    with nothing over it, keeps its own name."""
    pdf = PdfSpec()
    p = page(pdf)
    p.text(126, 60, "Bonus", 9, bold=True)
    for x, name in ((20, "Rank"), (35, "Name"), (112, "Plays"), (126, "Points"), (160, "Total")):
        p.text(x, 62, name, 9, bold=True)
    rows = [["1", "Alpha Partner", "12", "30", "42"]]
    for x, cell in zip((20, 35, 112, 126, 160), rows[0]):
        p.text(x, 69, cell, 9)
    [table] = tables(pdf)
    assert table.columns == ["Rank", "Name", "Plays", "Bonus Points", "Total"]
    assert table.rows == rows and table.unplaced == 0


# Two headings set closer than the segments of a line are (rule 3). In the tests' font a space character is
# 0.556 em wide, wider than HEADING_GAP_EM: a heading of two words printed with a space between them stays one.

def _close(p, how: str) -> list[list[str]]:
    """"Pos" and "Partner" 5 pt apart in 9 pt type (0.56 em), moved right with no space printed between them
    (`how` "moved"), or printed with a space ("spaced", as wide), or moved right by a word space ("word", 2.8 pt,
    0.31 em: a report generator's word spaces); Club and Points apart. Returns the rows."""
    if how == "spaced":
        p.text(20, 60, "Pos Partner", 9, bold=True)
    else:
        p.tight_text(20, 60, ["Pos", "Partner"], 9, gap_pt=2.8 if how == "word" else 5.0, bold=True)
    partner = 20 + text_width_mm("Pos", 9) + (2.8 if how == "word" else 5.0) / 2.834645669
    p.text(90, 60, "Club", 9, bold=True).text(150, 60, "Points", 9, bold=True)
    rows = [["1", "Alpha Partner", "North Club", "42"], ["2", "Bravo Partner", "South Club", "39"]]
    for top, row in zip((66, 71.6), rows):
        for x, cell in zip((20, partner, 90, 150), row):
            p.text(x, top, cell, 9)
    return rows


def test_headings_set_close_with_no_space_printed_between_them_are_two_columns():
    """"Pos" and "Partner" lie in one segment, 0.56 em apart with no space printed between them: two headings,
    each a column, each row's rank and name in its own. The old reader read "Pos Partner", one column, its cells
    "1 Alpha Partner"."""
    pdf = PdfSpec()
    rows = _close(page(pdf), "moved")
    [table] = tables(pdf)
    assert table.columns == ["Pos", "Partner", "Club", "Points"]
    assert table.rows == rows and table.unplaced == 0


@pytest.mark.parametrize("how", ["spaced", "word"])
def test_a_heading_of_two_words_with_a_space_printed_or_moved_by_a_word_space_is_one_column(how):
    """The controls: the same two words with a space printed between them, as wide, are one heading; so are two moved
    right by a word space, as a report generator sets them."""
    pdf = PdfSpec()
    rows = _close(page(pdf), how)
    [table] = tables(pdf)
    assert table.columns == ["Pos Partner", "Club", "Points"]
    assert table.rows == [[f"{rank} {name}", club, points] for rank, name, club, points in rows]


def _reach(p) -> list[list[str]]:
    """"Reach" and "Personal" moved 5 pt apart with no space between them (two headings set close, one segment) over
    "cm" and "Best", one under each; Rank, Name and Total on the lower line. Returns the rows."""
    p.tight_text(110, 60, ["Reach", "Personal"], 9, gap_pt=5.0, bold=True)
    for x, name in ((20, "Rank"), (35, "Name"), (112, "cm"), (124, "Best"), (170, "Total")):
        p.text(x, 62, name, 9, bold=True)
    rows = [["1", "Alpha Partner", "181", "6.41", "12"], ["2", "Bravo Partner", "176", "6.54", "10"]]
    for top, row in zip((68, 73.6), rows):
        for x, cell in zip((20, 35, 112, 124, 170), row):
            p.text(x, top, cell, 9)
    return rows


def test_two_headings_set_close_over_a_heading_each_are_no_label():
    """"Reach" and "Personal", set close in one segment, over "cm" and "Best": cut apart, each names the heading
    under it; read as one segment over two, they would be a label over both. The old reader named the one it
    overlaps most, "Reach Personal Best", and read "cm" alone."""
    pdf = PdfSpec()
    rows = _reach(page(pdf))
    [table] = tables(pdf)
    assert table.columns == ["Rank", "Name", "Reach cm", "Personal Best", "Total"]
    assert table.rows == rows and table.unplaced == 0


def test_two_lower_lines_of_headings_set_against_each_other_name_their_own_columns():
    """"Time" over "Ahead" and "Mean Rate" over "Pace (km/h)", each right-aligned in its cell, the lower lines set
    0.16 em apart with no space between them, read as one word "AheadPace": read as its two parts, each lower
    line joins the heading over it. The old reader gave the word to the first column ("Time AheadPace") and named
    the second "Mean Rate (km/h)"."""
    pdf = PdfSpec()
    p = page(pdf)
    ahead = text_width_mm("Ahead", 9)
    end = 130 + ahead + 1.44 / 2.834645669 + text_width_mm("Pace (km/h)", 9)
    for x, name in ((20, "Rank"), (35, "Name")):
        p.text(x, 61.8, name, 9, bold=True)
    p.text(130 + ahead, 60, "Time", 9, bold=True, align="right")
    p.text(end, 60, "Mean Rate", 9, bold=True, align="right")
    p.tight_text(130, 63.6, ["Ahead", "Pace (km/h)"], 9, gap_pt=1.44, bold=True)
    rows = [["1", "Alpha Partner", "+0", "41.5"], ["2", "Bravo Partner", "+12", "40.9"]]
    for top, row in zip((69, 74.6), rows):
        p.text(20, top, row[0], 9).text(35, top, row[1], 9)
        p.text(130 + ahead, top, row[2], 9, align="right").text(end, top, row[3], 9, align="right")
    [table] = tables(pdf)
    assert table.columns == ["Rank", "Name", "Time Ahead", "Mean Rate Pace (km/h)"]
    assert table.rows == rows and table.unplaced == 0


def test_a_mark_just_right_of_the_last_column_joins_its_cell():
    """A short mark set right of the last column under no heading of its
    own (a qualifier) lies within the column gap, which is the
    narrowest space between two segments of one header line: it joins the
    last column's cell, and its row is read."""
    pdf = PdfSpec()
    p = page(pdf)
    end = body_table(p, CENTRED, ENTRIES[:2], header="centred")
    for i in range(2):
        p.text(180, end - (2 - i) * 5.6, "Q", 9)
    [table] = tables(pdf)
    assert table.columns == ["Place", "Entry Number", "Name", "Slot Code", "Total Score"]
    assert table.unplaced == 0
    assert [row[4] for row in table.rows] == ["88.50 Q", "87.25 Q"]


def test_a_header_never_reaches_up_into_the_table_above():
    """A bold label just above the second table's header, less than a type
    size above it and directly under the first table's last row, joins the
    second table's header: the first table keeps all its rows."""
    pdf = PdfSpec()
    p = page(pdf)
    y = body_table(p, COLUMNS, ROWS[:3])
    teams = [(20, "Rank"), (40, "Team"), (150, "Points")]
    body_table(p, teams, [["1", "Team One", "12"], ["2", "Team Two", "9"]],
               top=y + 1.3, label=(40, "Mixed"))
    first, second = tables(pdf)
    assert first.columns == ["Rank", "Tag", "Name", "Result"]
    assert first.rows == ROWS[:3]
    assert first.unplaced == 0
    assert second.columns == ["Rank", "Mixed Team", "Points"]
    assert second.rows == [["1", "Team One", "12"], ["2", "Team Two", "9"]]


def test_a_header_never_takes_the_header_of_a_table_above_with_no_rows():
    """The one layout where a header could reach a line an earlier table
    took: a header with no rows in small type (its header reaches 1.5 x 2.5
    mm down) that ends 4 mm above a header in larger type (which reaches up
    one type size, 4.2 mm). The upper header stays the first's: read from
    its words over a header row, with no row under it, it gives no table
    (rule 4), and none of its words joins the second's header."""
    pdf = PdfSpec()
    p = page(pdf)
    body_table(p, COLUMNS, [], size=7, top=60)                 # ends at 62.47
    teams = [(20, "Rank"), (40, "Team"), (150, "Points")]
    body_table(p, teams, [["1", "Team One", "12"]], size=12, top=62.24)   # ends at 66.47
    [second] = tables(pdf)
    assert second.columns == ["Rank", "Team", "Points"]
    assert second.rows == [["1", "Team One", "12"]]


# A header drawn in a band of cells (rules 3 and 5). A report generator may draw a piece of border per cell along
# the upper edge of a header's band and along its bottom, whether it shows or not. In 9 pt type, body_table's header words
# lie from 60 to 63.2 mm; their band's borders are drawn here at 58.5 and 64.5 mm, and the first row lies at 65.6 mm.
# Each test reads its page with the band and without it: without it, the page is read as before.

BAND = (58.5, 64.5)
# "Try X" and "Try Y" set 1 mm apart, less than a word space: one segment.
TRIES = [(20, "Rank"), (35, "Name"), (110, "Try X"), (110 + text_width_mm("Try X", 9) + 1.0, "Try Y"),
         (150, "Mark")]
TRY_ENDS = [18, 33, 108, 119.3, 140, 175]
TRY_COLUMNS = ["Rank", "Name", "Try X", "Try Y", "Mark"]
TRY_ROWS = [["1", "Alpha Partner", "6.12", "6.30", "6.12"], ["2", "Bravo Partner", "6.41", "6.38", "6.38"]]


def _drawn(p, ends, band=BAND, *, top_ends=None, bottom_ends=None, inner=(), grey: float = 0.0) -> None:
    """A header's band: a piece of border between each two neighbouring `ends` along its top and its bottom
    (`top_ends` and `bottom_ends` when they differ), and along each level of `inner`, (how far down, its ends)."""
    p.pieces(band[0], top_ends or ends, grey=grey).pieces(band[1], bottom_ends or ends, grey=grey)
    for y, xs in inner:
        p.pieces(y, xs, grey=grey)


def _read(draw, band: bool = True) -> list[BodyTable]:
    """The tables of a page that `draw(p, band)` sets, with its header's band or without it."""
    pdf = PdfSpec()
    draw(page(pdf), band)
    return tables(pdf)


def _named(table: BodyTable, words: str) -> bool:
    """The invariant: every word of the header is in one column's name."""
    return sorted(w for name in table.columns for w in name.split()) == sorted(words.split())


def _tries(p, band: bool) -> None:
    body_table(p, TRIES, TRY_ROWS)
    if band:
        _drawn(p, TRY_ENDS)


def test_headings_a_word_space_apart_in_two_drawn_cells_are_two_columns():
    """"Try X" and "Try Y" are one segment, and their band draws a cell for each: they are two columns, and each
    row's two times are each in its own. Read by its words, the header makes one column of the two."""
    [table] = _read(_tries)
    assert table.columns == TRY_COLUMNS
    assert table.rows == TRY_ROWS and table.unplaced == 0
    assert _named(table, "Rank Name Try X Try Y Mark")
    [words] = _read(_tries, band=False)
    assert words.columns == ["Rank", "Name", "Try X Try Y", "Mark"]
    assert words.rows[0][2] == "6.12 6.30"


def test_a_name_set_a_word_space_from_the_next_cell_stays_in_its_drawn_cell():
    """A name 72 mm wide ends 1 mm before the code, less than a word space: one segment. Its last word lies under
    no heading, and read by its words goes with the code, the nearer word of its segment under one. Its centre
    lies in the name's drawn cell: it stays there."""
    name = "Ottoline Wilhelmina Abernathy-Quarrington"
    code = 35 + text_width_mm(name, 9) + 1.0
    columns = [(20, "Rank"), (35, "Name"), (code, "Code"), (150, "Result")]
    rows = [["1", name, "QZA", "2:10.45"], ["2", "Bram Ives", "QZB", "2:11.02"]]

    def draw(p, band):
        body_table(p, columns, rows)
        if band:
            _drawn(p, [18, 33, code - 0.5, 140, 175])
    [table] = _read(draw)
    assert table.columns == ["Rank", "Name", "Code", "Result"] and table.rows == rows
    assert _named(table, "Rank Name Code Result")
    [words] = _read(draw, band=False)
    assert words.rows[0][1:3] == ["Ottoline Wilhelmina", "Abernathy-Quarrington QZA"]


def test_a_date_set_right_aligned_left_of_its_heading_is_read_in_its_drawn_cell():
    """The stated limit read by words (a date set right-aligned under a narrow first heading, starting more than a
    column gap left of it, leaves its line out) does not hold in a drawn band: the date's cell begins where the
    band does, and the date's words lie in it."""
    columns = [(30, "Date"), (42, "Start"), (58, "Event")]

    def draw(p, band):
        y = body_table(p, columns, [["14 AUG", "9:30", "Final"]])
        date = "SAT 15 AUG"
        p.text(30 + text_width_mm("Date", 9) - text_width_mm(date, 9), y, date, 9)
        p.text(42, y, "10:00", 9).text(58, y, "Semifinal", 9)
        if band:
            _drawn(p, [10, 40, 56, 120])
    [table] = _read(draw)
    assert table.rows == [["14 AUG", "9:30", "Final"], ["SAT 15 AUG", "10:00", "Semifinal"]]
    assert table.unplaced == 0 and _named(table, "Date Start Event")
    [words] = _read(draw, band=False)
    assert (words.rows, words.unplaced) == ([["14 AUG", "9:30", "Final"]], 1)


def test_a_mark_in_a_drawn_cell_with_no_heading_joins_the_column_on_its_left():
    """A card set in a cell of its own, with no heading, between the score's cell and the total's: it joins the
    score's. Read by its words, it goes with the total, set within a word space of it."""
    columns = [(20, "Rank"), (35, "Name"), (100, "Score"), (141, "Total")]
    rows = [["1", "Alpha Partner", "9.5", "19.0"], ["2", "Bravo Partner", "9.1", "18.2"]]

    def draw(p, band):
        y = body_table(p, columns, rows)
        p.text(135, y - 5.6, "YC", 9)
        if band:
            _drawn(p, [18, 33, 98, 130, 140, 170])
    [table] = _read(draw)
    assert table.columns == ["Rank", "Name", "Score", "Total"]
    assert table.rows[1] == ["2", "Bravo Partner", "9.1 YC", "18.2"]
    [words] = _read(draw, band=False)
    assert words.rows[1][2:] == ["9.1", "YC 18.2"]


def test_a_mark_far_right_in_the_last_drawn_cell_is_read():
    """A mark 33 mm right of the last heading, inside its drawn cell: it is that column's. Read by its words, it lies
    further out than the column gap (7.9 mm), and its line is left out."""
    columns = [(20, "Rank"), (35, "Name"), (150, "Code")]
    rows = [["1", "Alpha Partner", "QZA"], ["2", "Bravo Partner", "QZB"]]

    def draw(p, band):
        y = body_table(p, columns, rows)
        p.text(190, y - 5.6, "Q", 9)
        if band:
            _drawn(p, [18, 33, 148, 200])
    [table] = _read(draw)
    assert table.rows[1] == ["2", "Bravo Partner", "QZB Q"] and table.unplaced == 0
    [words] = _read(draw, band=False)
    assert (len(words.rows), words.unplaced) == (1, 1)


def test_a_header_in_one_drawn_box_is_read_by_its_words():
    """A header framed as one closed box: its band is one cell, which says nothing of its columns."""
    def draw(p, band):
        _tries(p, False)
        if band:
            p.rect(18, BAND[0], 175, BAND[1])
    assert _read(draw) == _read(draw, band=False)
    assert _read(draw)[0].columns == ["Rank", "Name", "Try X Try Y", "Mark"]


@pytest.mark.parametrize("border", [0, 1])
def test_a_header_with_a_drawn_border_on_one_side_only_is_read_by_its_words(border):
    """A rule over the header and none under it, or one under it and none over it: no band."""
    def draw(p, band):
        _tries(p, False)
        if band:
            p.pieces(BAND[border], TRY_ENDS)
    assert _read(draw) == _read(draw, band=False)


def test_a_band_drawn_in_white_is_not_read():
    """White borders cannot be seen on the page: the header is read by its words."""
    def draw(p, band):
        _tries(p, False)
        if band:
            _drawn(p, TRY_ENDS, grey=1)
    assert _read(draw) == _read(draw, band=False)


@pytest.mark.parametrize("above, drawn", [(4.5, True), (8.5, False)])
def test_a_band_lies_within_8_mm_of_its_headers_words(above, drawn):
    """A header of one line may sit 4.5 mm under its top border; a border 8.5 mm above its words is not its band's."""
    def draw(p, band):
        _tries(p, False)
        if band:
            _drawn(p, TRY_ENDS, band=(60 - above, BAND[1]))
    [table] = _read(draw)
    assert (table.columns == TRY_COLUMNS) is drawn


def test_a_border_beside_the_header_over_none_of_its_words_is_not_its_bands():
    """A rule drawn right of the header, 0.5 mm above its words, nearer them than the band's top border but over
    none of them (a box beside the table): the band is the one drawn over the words."""
    def draw(p, band):
        _tries(p, True)
        p.line(178, 59.5, 200)
    [table] = _read(draw)
    assert table.columns == TRY_COLUMNS


def test_the_sides_of_drawn_cells_are_no_borders_of_the_band():
    """A ruled header drawn as a word processor draws one: the sides of some cells drawn as vertical lines, each
    in two parts, the lower ending 1 mm above the band's bottom border (a part of a row of two lines). The band is
    still the one between the horizontal borders, and gives every cell."""
    def draw(p, band):
        body_table(p, TRIES, TRY_ROWS, pitch=7.0)
        _drawn(p, TRY_ENDS, band=(58.5, 66.6))
        for x in (18, 108, 140, 175):
            p.vline(x, 58.5, 64.6).vline(x, 64.6, 66.6)
    [table] = _read(draw)
    assert table.columns == TRY_COLUMNS and table.rows == TRY_ROWS


# The band's top border may also close a row above it, and its bottom border open the first row: a producer cuts
# each where either's cells meet. "Set" and "Score" are one heading, set at 110 and 117.1 mm.
SCORES = [(20, "Rank"), (35, "Name"), (110, "Set Score"), (150, "Total")]
SCORE_ENDS = [18, 33, 108, 140, 175]
SCORE_CUT = [18, 33, 108, 116.2, 140, 175]


@pytest.mark.parametrize("cut", ["top", "bottom"])
def test_a_border_cut_where_the_band_s_other_border_is_not_cuts_no_cell(cut):
    """A border cut between "Set" and "Score" along the band's top only, or its bottom only: no side of a cell."""
    def draw(p, band):
        body_table(p, SCORES, [["1", "Alpha Partner", "6", "29"], ["2", "Bravo Partner", "4", "27"]])
        _drawn(p, SCORE_ENDS, top_ends=SCORE_CUT if cut == "top" else None,
               bottom_ends=SCORE_CUT if cut == "bottom" else None)
    [table] = _read(draw)
    assert table.columns == ["Rank", "Name", "Set Score", "Total"]


@pytest.mark.parametrize("side", ["above", "under"])
def test_the_band_lies_between_the_borders_nearest_the_header_above_and_under_it(side):
    """The border cut between "Set" and "Score" along the band's top only (or its bottom only), and a rule drawn whole
    further from the header's words, 7 mm above them (or 7.3 mm under them, under the first row), within reach too:
    the band lies between the borders nearest the words, so the cut is along its top (or bottom), and no side. Were
    the further rule the band's border, the cut border would lie inside the band and cut "Set" from "Score"."""
    def draw(p, band):
        body_table(p, SCORES, [["1", "Alpha Partner", "6", "29"], ["2", "Bravo Partner", "4", "27"]])
        _drawn(p, SCORE_ENDS, top_ends=SCORE_CUT if side == "above" else None,
               bottom_ends=SCORE_CUT if side == "under" else None)
        p.line(18, 53.0 if side == "above" else 70.5, 175)
    [table] = _read(draw)
    assert table.columns == ["Rank", "Name", "Set Score", "Total"]
    assert table.rows == [["1", "Alpha Partner", "6", "29"], ["2", "Bravo Partner", "4", "27"]]


def _staged(p, twice: bool = False, band: bool = True) -> None:
    """A header on three lines: a label "Glimp" over four cells numbered 1 to 4, drawn over them as a cell of its
    own (a border between them, 60.8 mm down), beside Rank, Name and Score; the band's borders at 56 and 65.5 mm.
    The numbers are set at their cells' right sides, the label from 117 to 125.8 mm: over the second cell's number
    and just over the first's. `twice`: each border drawn again 0.15 mm lower, its ends 0.15 mm right, as a line and
    a thin rectangle may. `band`: drawn at all."""
    p.text(117, 57.0, "Glimp", 9, bold=True)
    for x, word in ((20, "Rank"), (35, "Name"), (155, "Score")):
        p.text(x, 59.0, word, 9, bold=True)
    for k in range(4):
        p.text(116 + 10 * k, 61.4, str(k + 1), 9, bold=True)
    for top, cells in ((67.0, ["1", "Alpha Partner", "7", "8", "6", "9", "30"]),
                       (72.6, ["2", "Bravo Partner", "5", "4", "9", "8", "26"])):
        for x, cell in zip((20, 35, 116, 126, 136, 146, 155), cells):
            p.text(x, top, cell, 9)
    for shift in ((0.0, 0.15) if twice else (0.0,)) if band else ():
        ends = [x + shift for x in (18, 33, 108, 148, 175)]
        _drawn(p, ends, band=(56.0 + shift, 65.5 + shift),
               inner=[(60.8 + shift, [x + shift for x in (108, 118, 128, 138, 148)])])


@pytest.mark.parametrize("twice", [False, True])
def test_a_border_drawn_inside_the_band_cuts_its_cells(twice):
    """The border between the label and its four numbers cuts the band into the numbers' cells: each is a column.
    The label's cell, the lowest border drawn above it, lies over the four, each holding a number set under it: it
    names each of them, its word first. Drawn twice, 0.15 mm apart, the borders read as drawn once. Read by its
    words, the label names the number it overlaps most, the first."""
    pdf = PdfSpec()
    _staged(page(pdf), twice)
    [table] = tables(pdf)
    assert table.columns == ["Rank", "Name", "Glimp 1", "Glimp 2", "Glimp 3", "Glimp 4", "Score"]
    assert table.rows == [["1", "Alpha Partner", "7", "8", "6", "9", "30"],
                          ["2", "Bravo Partner", "5", "4", "9", "8", "26"]]
    assert _named(table, "Rank Name Score Glimp Glimp Glimp Glimp 1 2 3 4")
    pdf = PdfSpec()
    _staged(page(pdf), band=False)
    [words] = tables(pdf)
    assert words.columns == ["Rank", "Name", "Glimp 1", "2", "3", "4", "Score"]


@pytest.mark.parametrize("cut, columns, cells", [
    ("bottom", ["Rank", "Name", "Plays Home", "Plays Away"], ["12", "9"]),
    ("top", ["Rank", "Name", "Plays Home Away"], ["12 9"]),
])
def test_headings_under_a_label_with_no_border_beneath_it_keep_the_cells_cut_along_the_bottom(cut, columns, cells):
    """A label "Plays" set over two headings, "Home" and "Away", in a cell of its own with no border beneath it: the
    band's top is not cut over the two, its bottom is, between them, where the space between two segments of the
    header's lowest line lies. That cut is a side: each heading has its cell, and the label, its cell the top's piece
    over both, names each. Cut along the top only, the border is no side (the rule of the band's top and bottom): the
    two headings share one cell."""
    whole, split = [18, 33, 108, 175], [18, 33, 108, 140, 175]

    def draw(p, band):
        body_table(p, [(20, "Rank"), (35, "Name"), (120, "Home"), (150, "Away")],
                   [["1", "Alpha Partner", "12", "9"]], label=(128, "Plays"))
        _drawn(p, whole, top_ends=split if cut == "top" else whole, bottom_ends=split if cut == "bottom" else whole)
    [table] = _read(draw)
    assert table.columns == columns
    assert table.rows == [["1", "Alpha Partner"] + cells]
    assert _named(table, "Rank Name Plays Home Away" + (" Plays" if cut == "bottom" else ""))


def test_of_two_cuts_along_the_bottom_between_two_headings_the_one_nearer_the_middle_is_the_side():
    """The band's bottom cut twice between "Home" and "Away", at 139 and 140.5 mm (a narrow piece where the first
    row's cells meet): one side only, the cut nearer the midpoint of the gap from "Home" to "Away" (138.5 mm). The
    label, its centre at 139.7 mm between the two cuts, names the two columns its cell lies over, and no narrow cell
    of its own."""
    def draw(p, band):
        body_table(p, [(20, "Rank"), (35, "Name"), (120, "Home"), (150, "Away")],
                   [["1", "Alpha Partner", "12", "9"]], label=(135.3, "Plays"))
        _drawn(p, [18, 33, 108, 175], bottom_ends=[18, 33, 108, 139, 140.5, 175])
    [table] = _read(draw)
    assert table.columns == ["Rank", "Name", "Plays Home", "Plays Away"]
    assert table.rows == [["1", "Alpha Partner", "12", "9"]]


def test_a_level_drawn_left_of_the_first_side_along_the_band_s_top_and_bottom_cuts_its_cells():
    """The band's top drawn from the second cell only (33 mm: a row of labels' cells over the columns after the
    first), its bottom from 18 mm, and a level between them drawn from 18 to 33 mm: a piece inside the band, left of
    the first end its top and bottom share but within their outer ends. That is the first cell's border: the rank's
    heading names that cell, not the name's."""
    def draw(p, band):
        body_table(p, TRIES, TRY_ROWS)
        _drawn(p, TRY_ENDS, top_ends=TRY_ENDS[1:], inner=[(61.5, [18, 33])])
    [table] = _read(draw)
    assert table.columns == TRY_COLUMNS and table.rows == TRY_ROWS


def test_a_drawn_cell_before_the_first_heading_joins_the_first_column():
    """A cell with no heading at the band's left edge, before the rank's: it joins the rank's column, and a mark
    set in it is read there."""
    def draw(p, band):
        y = body_table(p, TRIES, TRY_ROWS)
        p.text(11, y, "*", 9).text(20, y, "3", 9).text(35, y, "Charlie Partner", 9)
        _drawn(p, [10] + TRY_ENDS)
    [table] = _read(draw)
    assert table.columns == TRY_COLUMNS
    assert table.rows[2] == ["* 3", "Charlie Partner", "", "", ""] and table.unplaced == 0


def test_a_heading_beyond_the_bands_last_side_names_the_last_cell():
    """A heading set right of the band's last side: it joins the nearest cell, the last, so that every word of the
    header is in a column's name."""
    columns = [(20, "Rank"), (35, "Name"), (110, "Result"), (145, "Note")]

    def draw(p, band):
        body_table(p, columns, [["1", "Alpha Partner", "2:10.45", ""]])
        _drawn(p, [18, 33, 108, 140])
    [table] = _read(draw)
    assert table.columns == ["Rank", "Name", "Result Note"]
    assert _named(table, "Rank Name Result Note")


def test_a_heading_before_the_bands_first_side_names_the_first_cell():
    """A heading set from 9 mm, its centre left of the band's first side (18 mm): it joins the nearest cell, the
    first, so that every word of the header is in a column's name; the rank set in that cell is read under it."""
    columns = [(9, "Position"), (35, "Name"), (110, "Result")]

    def draw(p, band):
        y = body_table(p, columns, [[None, "Alpha Partner", "2:10.45"]])
        p.text(20, y - 5.6, "1", 9)
        _drawn(p, [18, 33, 108, 140])
    [table] = _read(draw)
    assert table.columns == ["Position", "Name", "Result"]
    assert table.rows == [["1", "Alpha Partner", "2:10.45"]]


def test_a_centre_on_a_side_two_drawn_cells_share_is_the_left_cells():
    """Set in whole millimetres, as a generated page cannot set them."""
    assert _holding(20.0, [(10.0, 20.0), (20.0, 30.0)]) == 0
    assert _holding(9.0, [(10.0, 20.0), (20.0, 30.0)]) is None


def test_a_line_of_one_segment_over_a_drawn_side_stays_whole_in_the_column_it_starts_in():
    """A plain line of one segment set from the rank's cell into the name's (a sub-heading): it is not cut at the
    side, its words stay in the rank's column."""
    def draw(p, band):
        y = body_table(p, TRIES, TRY_ROWS[:1])
        p.text(20, y, "Spare lots follow", 9)
        _drawn(p, TRY_ENDS)
    [table] = _read(draw)
    assert table.rows[1] == ["Spare lots follow", "", "", "", ""]


def test_two_drawn_cells_set_within_a_word_space_alone_on_their_line_are_read_in_the_first():
    """A stated limit: a time and a name set in neighbouring drawn cells 1.2 mm apart (within a word space), with
    nothing else on their line, are a line of one segment, which goes whole to the column of its first word: the name
    is read in the time's cell. With a club set apart on the line too, each word goes to the cell it lies in."""
    columns = [(20, "Time"), (32, "Name"), (110, "Club")]

    def draw(p, band):
        y = body_table(p, columns, [["10:15", "Alpha Partner", "QZA"]])
        p.text(22, y, "10:30", 9).text(22 + text_width_mm("10:30", 9) + 1.2, y, "Bravo Partner", 9)
        _drawn(p, [18, 31, 100, 140])
    [table] = _read(draw)
    assert table.columns == ["Time", "Name", "Club"]
    assert table.rows == [["10:15", "Alpha Partner", "QZA"], ["10:30 Bravo Partner", "", ""]]


@pytest.mark.parametrize("text, ends", [
    ("Times kept by two clocks on the east wall, copied by the slot clerks.", True),     # 0.78 of the table
    ("Two clocks on the east wall kept every time of this round.", False),               # 0.65
])
def test_running_text_under_a_drawn_table_ends_it(text, ends):
    """A plain line of one segment wider than 0.7 of the drawn table (157 mm): running text under it, a note with no
    label. It ends the table, as a note does. A narrower one is a row, its words whole in the column it starts in.
    Read by its words, either is a row."""
    def draw(p, band):
        y = body_table(p, TRIES, TRY_ROWS)
        p.text(20, y + 2, text, 9)
        if band:
            _drawn(p, TRY_ENDS)
    [table] = _read(draw)
    assert table.rows == (TRY_ROWS if ends else TRY_ROWS + [[text, "", "", "", ""]])
    [words] = _read(draw, band=False)
    assert len(words.rows) == 3


def test_a_word_outside_the_drawn_band_fits_no_column():
    """A mark 10 mm right of the band's last side: it fits no column, and its line is left out and counted."""
    def draw(p, band):
        y = body_table(p, TRIES, TRY_ROWS)
        p.text(20, y, "3", 9).text(35, y, "Charlie Partner", 9).text(185, y, "Q", 9)
        _drawn(p, TRY_ENDS)
    [table] = _read(draw)
    assert (table.rows, table.unplaced) == (TRY_ROWS, 1)


def test_a_box_beside_the_table_is_no_part_of_its_band():
    """A box drawn right of the table, from 180 to 200 mm, its top side 2.5 mm under the band's top border: a piece
    drawn between the band's top and bottom, but beyond the outer ends of the pieces along them (18 and 175 mm). It
    cuts no cell and widens no column: a mark set in the box fits no column, and its line is left out."""
    def draw(p, band):
        y = body_table(p, TRIES, TRY_ROWS)
        p.text(20, y, "3", 9).text(35, y, "Charlie Partner", 9).text(185, y, "Q", 9)
        _drawn(p, TRY_ENDS)
        p.rect(180, 61, 200, 90)
    [table] = _read(draw)
    assert table.columns == TRY_COLUMNS
    assert (table.rows, table.unplaced) == (TRY_ROWS, 1)


def test_a_group_heading_left_of_the_first_heading_inside_its_drawn_cell_is_a_row():
    """A bold group heading 3 mm left of the first heading, inside the first column's drawn cell (where its cell
    begins): it starts in column one, so it is a group's heading. Read by words, it ends the table (above)."""
    def draw(p, band):
        y = body_table(p, COLUMNS, ROWS[:2])
        _grouped(p, y, x=17, rows=[["Southern Pool", "", "", ""], ROWS[2], ROWS[3]])
        if band:
            _drawn(p, [15, 38, 58, 148, 175])
    [table] = _read(draw)
    assert table.rows == ROWS[:2] + [["Southern Pool", "", "", ""], ROWS[2], ROWS[3]]
    assert table.groups == (2,)
    [words] = _read(draw, band=False)
    assert words.rows == ROWS[:2] and words.groups == ()


# Labels over several drawn cells (rule 3): a word whose cell, the lowest border drawn above it that spans its centre,
# lies over no fewer than two of the band's cells that hold headings set under it, names each of them, its words first.

def _lapped(p, band: bool = True) -> None:
    """Rank, Name and Total, and a label of two words, "Batch Times", set over three cells numbered 1 to 3, a border
    drawn under the label (60.8 mm down) and none under Rank, Name or Total; the band's borders at 56 and 65.5 mm.
    The label's words lie over the first cell (114.6 mm) and the second (123.5 mm)."""
    p.text(112, 57.0, "Batch Times", 9, bold=True)
    for x, word in ((20, "Rank"), (35, "Name"), (150, "Total")):
        p.text(x, 59.0, word, 9, bold=True)
    for k in range(3):
        p.text(111 + 10 * k, 61.4, str(k + 1), 9, bold=True)
    for top, cells in ((67.0, ["1", "Alpha Partner", "31.2", "30.8", "30.5", "92.5"]),
                       (72.6, ["2", "Bravo Partner", "31.9", "31.1", "30.9", "93.9"])):
        for x, cell in zip((20, 35, 111, 121, 131, 150), cells):
            p.text(x, top, cell, 9)
    if band:
        _drawn(p, [18, 33, 108, 138, 175], band=(56.0, 65.5), inner=[(60.8, [108, 118, 128, 138])])


def test_a_label_drawn_over_three_cells_names_each_of_them():
    """The label's cell lies over the three numbered cells: each is named by the label, then its number. Read on one
    level, its words were cut between the first two cells. Read by its words, it names the same: the two
    numbers it overlaps, and the third one, placed on the lowest line beside them in a header whose one-line headings
    lie half a line up (test_a_label_in_a_centred_header_names_the_headings_set_under_it_beside_those_it_overlaps)."""
    [table] = _read(_lapped)
    assert table.columns == ["Rank", "Name", "Batch Times 1", "Batch Times 2", "Batch Times 3", "Total"]
    assert table.rows == [["1", "Alpha Partner", "31.2", "30.8", "30.5", "92.5"],
                          ["2", "Bravo Partner", "31.9", "31.1", "30.9", "93.9"]]
    assert _named(table, "Rank Name Total " + "Batch Times " * 3 + "1 2 3")
    [words] = _read(_lapped, band=False)
    assert words.columns == table.columns


def test_a_labelled_header_over_rows_drawn_as_cells_keeps_its_rows():
    """The same header over rows each drawn between borders, the first row's top border the band's bottom: the row is
    in a band touching the header's, but it is no header row, so no row of labels joins the header from under it."""
    def draw(p, band):
        _lapped(p)
        for y in (71.1, 76.7):
            p.pieces(y, [18, 33, 108, 118, 128, 138, 175])
    [table] = _read(draw)
    assert table.columns == ["Rank", "Name", "Batch Times 1", "Batch Times 2", "Batch Times 3", "Total"]
    assert len(table.rows) == 2


def test_a_border_drawn_above_the_band_is_no_labels_cell():
    """Rank set on the label's line, in a cell whose top border is not drawn (the band's top runs from 33 mm), closed
    by a level drawn under it; a rule drawn whole over the table 6 mm above the band. The rule spans Rank's centre and
    lies over every cell, but it is no border of the band: Rank names its own cell."""
    def draw(p, band):
        p.text(112, 57.0, "Batch Times", 9, bold=True).text(20, 56.5, "Rank", 9, bold=True)
        for x, word in ((35, "Name"), (150, "Total")):
            p.text(x, 59.0, word, 9, bold=True)
        for k in range(3):
            p.text(111 + 10 * k, 61.4, str(k + 1), 9, bold=True)
        for x, cell in zip((20, 35, 111, 121, 131, 150), ["1", "Alpha Partner", "31.2", "30.8", "30.5", "92.5"]):
            p.text(x, 67.0, cell, 9)
        p.line(18, 50.0, 175)
        _drawn(p, [18, 33, 108, 138, 175], band=(56.0, 65.5), top_ends=[33, 108, 138, 175],
               inner=[(60.8, [108, 118, 128, 138]), (60.5, [18, 33])])
    [table] = _read(draw)
    assert table.columns == ["Rank", "Name", "Batch Times 1", "Batch Times 2", "Batch Times 3", "Total"]
    assert table.rows == [["1", "Alpha Partner", "31.2", "30.8", "30.5", "92.5"]]


def test_headings_under_a_border_drawn_whole_over_their_cells_each_name_their_own():
    """A header of one line under a top border drawn as one piece, its bottom cut between the headings: each heading's
    lowest border above lies over every cell, but no heading is set under it. Each names its own cell."""
    columns = [(20, "Rank"), (35, "Name"), (110, "Score"), (150, "Total")]

    def draw(p, band):
        body_table(p, columns, [["1", "Alpha Partner", "6", "29"]])
        _drawn(p, [18, 33, 108, 140, 175], top_ends=[18, 175])
    [table] = _read(draw)
    assert table.columns == ["Rank", "Name", "Score", "Total"]
    assert table.rows == [["1", "Alpha Partner", "6", "29"]]


def test_a_word_over_two_cells_with_a_heading_under_one_only_names_its_own_cell():
    """A word, "Team", in a cell drawn over two: the club's cell, with its heading set under it, and a mark's cell with
    no heading. It is no label: it names the cell its centre lies in, and the mark's cell joins that column, the mark
    set in it read there."""
    def draw(p, band):
        p.text(110, 57.0, "Team", 9, bold=True)
        for x, word in ((20, "Rank"), (35, "Partner"), (155, "Total")):
            p.text(x, 59.0, word, 9, bold=True)
        p.text(110, 61.4, "Club", 9, bold=True)
        for x, cell in zip((20, 35, 110, 142, 155), ["1", "Alpha Partner", "QZA", "x", "30"]):
            p.text(x, 67.0, cell, 9)
        _drawn(p, [18, 33, 108, 150, 175], band=(56.0, 65.5), bottom_ends=[18, 33, 108, 140, 150, 175],
               inner=[(60.8, [108, 140, 150])])
    [table] = _read(draw)
    assert table.columns == ["Rank", "Partner", "Team Club", "Total"]
    assert table.rows == [["1", "Alpha Partner", "QZA x", "30"]]


def test_a_label_names_only_the_cells_with_a_heading_under_it():
    """"Batch Times" in a cell drawn over three: two numbered, the third a mark's cell with no heading. The label names
    the two numbered cells; the mark's cell, under no heading, joins the column on its left, its mark read there."""
    def draw(p, band):
        p.text(112, 57.0, "Batch Times", 9, bold=True)
        for x, word in ((20, "Rank"), (35, "Name"), (150, "Total")):
            p.text(x, 59.0, word, 9, bold=True)
        for k in range(2):
            p.text(111 + 10 * k, 61.4, str(k + 1), 9, bold=True)
        for x, cell in zip((20, 35, 111, 121, 131, 150), ["1", "Alpha Partner", "31.2", "30.8", "Q", "62.0"]):
            p.text(x, 67.0, cell, 9)
        _drawn(p, [18, 33, 108, 138, 175], band=(56.0, 65.5), bottom_ends=[18, 33, 108, 118, 128, 138, 175],
               inner=[(60.8, [108, 118, 128, 138])])
    [table] = _read(draw)
    assert table.columns == ["Rank", "Name", "Batch Times 1", "Batch Times 2", "Total"]
    assert table.rows == [["1", "Alpha Partner", "31.2", "30.8 Q", "62.0"]]


def _peaked(p) -> None:
    """Rank, Name, Mark and Total set in four drawn cells (sides at 18, 33, 108, 140 and 175 mm), the band's bottom
    cut per cell 64 mm down, a row under it; "Peak" set alone a line above Mark, in Mark's cell: Mark's heading on two
    lines, its upper half alone on the header's upper line. The band's top is left to the test."""
    p.text(110, 56.5, "Peak", 9, bold=True)
    for x, word in ((20, "Rank"), (35, "Name"), (110, "Mark"), (150, "Total")):
        p.text(x, 59.5, word, 9, bold=True)
    for x, cell in zip((20, 35, 110, 150), ["1", "Alpha Partner", "7.5", "30"]):
        p.text(x, 66.0, cell, 9)
    p.pieces(64.0, [18, 33, 108, 140, 175])


PEAKED = (["Rank", "Name", "Peak Mark", "Total"], [["1", "Alpha Partner", "7.5", "30"]])


def test_a_word_under_a_top_border_drawn_whole_is_no_label():
    """The band's top drawn as one piece over every cell: the lowest border over "Peak" lies over all four cells, each
    with a heading under it, but a piece over every cell of the band is no label's cell. "Peak" names its own cell."""
    pdf = PdfSpec()
    p = page(pdf)
    _peaked(p)
    p.line(18, 55.0, 175)
    [table] = tables(pdf)
    assert (table.columns, table.rows) == PEAKED


@pytest.mark.parametrize("left", [18, 33])
@pytest.mark.parametrize("order", ["box first", "cells first"])
@pytest.mark.parametrize("dy", [-0.3, -0.05, 0.0, 0.05, 0.3])
def test_a_box_drawn_on_the_bands_top_is_no_labels_cell(dy, order, left):
    """The band's top cut per cell 55 mm down, and a title box drawn directly above it from `left` mm to the band's
    right side (over every cell, or over Name, Mark and Total), its bottom side `dy` mm under the cells' top, within
    SNAP: of the pieces over "Peak" within SNAP of the lowest, the narrowest is its cell's top, which lies over Mark's
    cell alone. "Peak" names its own cell, whichever is lower and whichever is drawn first."""
    pdf = PdfSpec()
    p = page(pdf)
    _peaked(p)
    p.text(left + 2, 50.0, "Pool Two", 9, bold=True)

    def box():
        p.line(left, 48.5, 175).line(left, 55.0 + dy, 175).vline(left, 48.5, 55.0 + dy).vline(175, 48.5, 55.0 + dy)
    if order == "box first":
        box()
    p.pieces(55.0, [18, 33, 108, 140, 175])
    if order == "cells first":
        box()
    [table] = tables(pdf)
    assert (table.columns, table.rows) == PEAKED


def test_a_label_over_labels_is_read_by_the_lowest_border_over_each():
    """Three levels: "Session" in a cell drawn over Batch Times' and Total's, "Batch Times" in a cell drawn over three
    numbered cells. Over "Batch Times" lie two pieces, the band's top over its cell and Total's, and its own cell's top
    under it: the lowest is its cell, so it names the numbered cells only, and "Session" names all four."""
    pdf = PdfSpec()
    p = page(pdf)
    p.text(140, 55.6, "Session", 9, bold=True)
    for x, word in ((20, "Rank"), (35, "Name"), (112, "Batch Times"), (150, "Total")):
        p.text(x, 58.0, word, 9, bold=True)
    for k in range(3):
        p.text(111 + 10 * k, 61.0, str(k + 1), 9, bold=True)
    for x, cell in zip((20, 35, 111, 121, 131, 150), ["1", "Alpha Partner", "31.2", "30.8", "30.5", "92.5"]):
        p.text(x, 67.0, cell, 9)
    p.pieces(55.0, [18, 33, 108, 175]).pieces(57.6, [108, 138, 175]).pieces(60.5, [108, 118, 128, 138])
    p.pieces(65.5, [18, 33, 108, 118, 128, 138, 175])
    [table] = tables(pdf)
    assert table.columns == ["Rank", "Name", "Session Batch Times 1", "Session Batch Times 2", "Session Batch Times 3",
                             "Session Total"]
    assert table.rows == [["1", "Alpha Partner", "31.2", "30.8", "30.5", "92.5"]]


# A row of labels set in a band of its own over the header's (rule 2): the top level of one header.

def _laned(p, apart: float = 0.0) -> None:
    """"Side X" and "Side Y", bold, each in a cell drawn over two of the header's (Tag and Name), set more than a line
    pitch above the header, in a band from 56 to 61.5 mm; the header (Lot, then each side's Tag and Name) in a band
    from 61.5 + `apart` to 67 mm: with `apart`, the label band's bottom is drawn 61.5 mm down, the header band's top
    `apart` mm lower. Lot's cell lies under no label."""
    p.text(55, 57.5, "Side X", 9, bold=True).text(126, 57.5, "Side Y", 9, bold=True)
    for x, word in ((20, "Lot"), (36, "Tag"), (52, "Name"), (106, "Tag"), (122, "Name")):
        p.text(x, 62.5, word, 9, bold=True)
    for top, cells in ((68.5, ["1", "11", "Alpha Partner", "12", "Bravo Partner"]),
                       (74.1, ["2", "13", "Charlie Partner", "14", "Delta Partner"])):
        for x, cell in zip((20, 36, 52, 106, 122), cells):
            p.text(x, top, cell, 9)
    cells = [18, 33, 50, 104, 120, 175]
    p.pieces(56.0, [33, 104, 175]).pieces(61.5, cells).pieces(67.0, cells)
    if apart:
        p.pieces(61.5 + apart, cells)


def test_a_row_of_labels_in_a_band_touching_the_headers_names_its_columns():
    """The labels' band's bottom is the header band's top: the two are one header, each label naming the two columns
    its cell lies over, label first; Lot keeps its name. Read by their words, or with the bands 1 mm apart, the
    labels are a table of their own with no rows."""
    pdf = PdfSpec()
    _laned(page(pdf))
    [table] = tables(pdf)
    assert table.columns == ["Lot", "Side X Tag", "Side X Name", "Side Y Tag", "Side Y Name"]
    assert table.rows == [["1", "11", "Alpha Partner", "12", "Bravo Partner"],
                          ["2", "13", "Charlie Partner", "14", "Delta Partner"]]
    pdf = PdfSpec()
    _laned(page(pdf), apart=1.0)
    labels, header = tables(pdf)
    assert (labels.columns, labels.rows) == (["Side X", "Side Y"], [])
    assert header.columns == ["Lot", "Tag", "Name", "Tag", "Name"] and len(header.rows) == 2


def test_a_row_of_labels_joins_a_header_whose_first_groups_heading_is_set_close_under_it():
    """The row of labels and the header of _laned, then a group's first heading set 4.7 mm under the header row,
    within a line pitch, under its band, and two rows each drawn between borders. The header ends at its band's
    bottom, so the labels join the header's columns, not the group's heading: the heading is a row, marked a group."""
    pdf = PdfSpec()
    p = page(pdf)
    p.text(55, 57.5, "Side X", 9, bold=True).text(126, 57.5, "Side Y", 9, bold=True)
    for x, word in ((20, "Lot"), (36, "Tag"), (52, "Name"), (106, "Tag"), (122, "Name")):
        p.text(x, 62.5, word, 9, bold=True)
    p.text(20, 67.2, "Group One", 9, bold=True)
    rows = [["1", "11", "Alpha Partner", "12", "Bravo Partner"], ["2", "13", "Charlie Partner", "14", "Delta Partner"]]
    for top, cells in zip((72.8, 78.4), rows):
        for x, cell in zip((20, 36, 52, 106, 122), cells):
            p.text(x, top, cell, 9)
    cells = [18, 33, 50, 104, 120, 175]
    p.pieces(56.0, [33, 104, 175])
    for y in (61.5, 67.0, 71.5, 77.1, 82.7):
        p.pieces(y, cells)
    [table] = tables(pdf)
    assert table.columns == ["Lot", "Side X Tag", "Side X Name", "Side Y Tag", "Side Y Name"]
    assert table.rows == [["Group One", "", "", "", ""]] + rows and table.groups == (0,)


def test_a_header_under_a_drawn_header_with_no_label_over_it_is_a_second_table():
    """A header drawn in a band (Pool, Venue, Day), and directly under it, in a band whose top is its bottom, a
    second header with a label of its own, "Batch Times", over three numbered cells. No word of the upper header is a
    label over the lower's columns: the label under it does not join them. They are two tables."""
    pdf = PdfSpec()
    p = page(pdf)
    for x, word in ((20, "Pool"), (35, "Venue"), (150, "Day")):
        p.text(x, 57.0, word, 9, bold=True)
    for x, word in ((20, "Rank"), (35, "Name"), (112, "Batch Times"), (150, "Total")):
        p.text(x, 62.5, word, 9, bold=True)
    for k in range(3):
        p.text(111 + 10 * k, 65.4, str(k + 1), 9, bold=True)
    for x, cell in zip((20, 35, 111, 121, 131, 150), ["1", "Alpha Partner", "31.2", "30.8", "30.5", "92.5"]):
        p.text(x, 71.0, cell, 9)
    p.pieces(56.0, [18, 33, 108, 138, 175]).pieces(61.5, [18, 33, 108, 138, 175])
    p.pieces(65.0, [108, 118, 128, 138]).pieces(69.5, [18, 33, 108, 118, 128, 138, 175])
    upper, lower = tables(pdf)
    assert (upper.columns, upper.rows) == (["Pool", "Venue", "Day"], [])
    assert lower.columns == ["Rank", "Name", "Batch Times 1", "Batch Times 2", "Batch Times 3", "Total"]
    assert lower.rows == [["1", "Alpha Partner", "31.2", "30.8", "30.5", "92.5"]]


# A bold line among the rows of a table drawn as cells (rule 4).

SCORE_COLUMNS = [(20, "Rank"), (35, "Name"), (110, "Score"), (150, "Total")]
SCORE_ENDS = [18, 33, 108, 140, 175]


def _scored(p, rows, bold: set[int] = frozenset(), ruled: bool = True, header_band: bool = True) -> None:
    """A table with SCORE_COLUMNS: its header in a band (58.5 to 64.5 mm), and `rows` from 65.6 mm, 5.6 mm apart, the
    rows numbered in `bold` set in bold; `ruled`: each row drawn as cells, between borders 1.1 mm above it and 4.5 mm
    under it."""
    body_table(p, SCORE_COLUMNS, [[Cell(c, bold=True) if k in bold and c else c for c in row]
                                  for k, row in enumerate(rows)])
    if header_band:
        _drawn(p, SCORE_ENDS)
    if ruled:
        for k in range(len(rows)):
            p.pieces(64.5 + 5.6 * (k + 1), SCORE_ENDS)


SCORE_ROWS = [["1", "Alpha Partner", "6", "29"], ["2", "Bravo Partner", "4", "27"], ["", "Total", "10", "56"]]


@pytest.mark.parametrize("ruled, words", [
    (True, [(["Total", "10", "56"], [])]),
    (False, []),
])
def test_a_bold_total_stays_with_the_columns_above_it(ruled, words):
    pdf = PdfSpec()
    _scored(page(pdf), SCORE_ROWS, bold={2}, ruled=ruled)
    assert [(t.columns, t.rows) for t in tables(pdf)] == [(["Rank", "Name", "Score", "Total"], SCORE_ROWS)]
    pdf = PdfSpec()
    _scored(page(pdf), SCORE_ROWS, bold={2}, ruled=ruled, header_band=False)
    assert [(t.columns, t.rows) for t in tables(pdf)] == [(["Rank", "Name", "Score", "Total"], SCORE_ROWS[:2])] + words


def test_a_bold_line_under_ruled_rows_with_no_border_under_it_is_another_tables_header():
    """The ruled table of the test above, with no border drawn under its bold last line: the line's top border is the
    border under the row above, but it lies between no two borders, so it is in no grid. It is read as the header of
    another table, which, read from its words, of three columns, with no row under it, gives none (rule 4): it is no
    row of the first."""
    pdf = PdfSpec()
    p = page(pdf)
    body_table(p, SCORE_COLUMNS, [[Cell(c, bold=True) if k == 2 and c else c for c in row]
                                  for k, row in enumerate(SCORE_ROWS)])
    _drawn(p, SCORE_ENDS)
    for k in range(2):
        p.pieces(64.5 + 5.6 * (k + 1), SCORE_ENDS)
    [first] = tables(pdf)
    assert (first.columns, first.rows) == (["Rank", "Name", "Score", "Total"], SCORE_ROWS[:2])


def test_a_second_tables_header_in_a_band_of_its_own_under_the_rows_is_a_second_table():
    """Three rows drawn in no cells, then, directly under the last, a second table's header in a band of its own whose
    top border lies along the last row's foot: that row lies between no borders, so the header is no row of a grid it
    is drawn in. It starts a second table."""
    pdf = PdfSpec()
    p = page(pdf)
    _scored(p, SCORE_ROWS[:2] + [["3", "Charlie Partner", "2", "20"]], ruled=False)
    teams = [(20, "Rank"), (35, "Team"), (150, "Points")]
    body_table(p, teams, [["1", "Team One", "12"]], top=83.0)
    _drawn(p, [18, 33, 140, 175], band=(81.5, 87.5))
    first, second = tables(pdf)
    assert first.columns == ["Rank", "Name", "Score", "Total"] and len(first.rows) == 3
    assert (second.columns, second.rows) == (["Rank", "Team", "Points"], [["1", "Team One", "12"]])


def test_a_second_ruled_tables_header_set_apart_from_the_rows_above_is_a_second_table():
    """Two tables each drawn as cells, the second's header band 2 mm under the first's last row: the header lies in a
    band of its own whose top is not the border under the row above. It starts a second table."""
    pdf = PdfSpec()
    p = page(pdf)
    _scored(p, SCORE_ROWS[:2])
    teams = [(20, "Rank"), (35, "Team"), (150, "Points")]
    body_table(p, teams, [["1", "Team One", "12"]], top=79.4)
    _drawn(p, [18, 33, 140, 175], band=(77.9, 83.9))
    first, second = tables(pdf)
    assert (first.columns, first.rows) == (["Rank", "Name", "Score", "Total"], SCORE_ROWS[:2])
    assert (second.columns, second.rows) == (["Rank", "Team", "Points"], [["1", "Team One", "12"]])


def test_a_bold_first_row_in_the_drawn_grid_is_data():
    pdf = PdfSpec()
    rows = SCORE_ROWS[:2] + [["3", "Charlie Partner", "2", "20"]]
    _scored(page(pdf), rows, bold={0})
    [table] = tables(pdf)
    assert table.columns == ["Rank", "Name", "Score", "Total"]
    assert table.rows == rows


# Group headings (rule 4): bold or plain, in one segment, or under a table drawn as cells in its first cell only.

TEAM_COLUMNS = [(20, "Team"), (95, "Pool"), (115, "Seed"), (150, "Since")]


def _teams(p, heading: str, band: bool = True, bold: bool = True, at: float | None = None) -> None:
    """Two groups under a drawn header (Team's cell 18 to 92 mm): "QQA - Quintland" and `heading`, a bold line of the
    group's code then its name set 4.5 mm apart (two segments; the name at `at` mm when given), each over an
    partner's row."""
    y = body_table(p, TEAM_COLUMNS, [])
    p.text(20, y, "QQA - Quintland", 9, bold=True)
    for top, name in ((y + 5.6, "Ash Walker"), (y + 16.8, "Birch Rowan")):
        p.text(20, top, name, 9).text(95, top, "B", 9).text(150, top, "Week 12", 9)
    code, rest = heading.split(" ", 1)
    at = 20 + text_width_mm(code, 9) + 4.5 if at is None else at
    p.text(20, y + 11.2, code, 9, bold=bold).text(at, y + 11.2, rest, 9, bold=bold)
    if band:
        _drawn(p, [18, 92, 112, 140, 175])


def test_a_bold_line_of_two_segments_in_the_first_drawn_cell_is_a_groups_heading():
    """A group's heading set as two segments, both in the first drawn cell: a group's heading, its words in the first
    column. Read by its words, a bold line of two segments is a header row: it ends the table."""
    pdf = PdfSpec()
    _teams(page(pdf), "QQB - Brightmoor")
    [table] = tables(pdf)
    assert [row[0] for row in table.rows] == ["QQA - Quintland", "Ash Walker", "QQB - Brightmoor", "Birch Rowan"]
    assert table.groups == (0, 2)
    pdf = PdfSpec()
    _teams(page(pdf), "QQB - Brightmoor", band=False)
    first, second = tables(pdf)
    assert (len(first.rows), first.groups) == (2, (0,))
    assert second.columns == ["QQB", "- Brightmoor"]


def test_a_line_of_two_segments_in_the_first_drawn_cell_is_a_groups_heading_only_in_bold():
    """The same line in plain type is a row, not a group's heading."""
    pdf = PdfSpec()
    _teams(page(pdf), "QQB - Brightmoor", bold=False)
    [table] = tables(pdf)
    assert table.rows[2][0] == "QQB - Brightmoor" and table.groups == (0,)


def test_an_aligned_bold_subtotal_is_a_row_outside_the_group_column():
    pdf = PdfSpec()
    _teams(page(pdf), "Subtotal 2", at=95)
    [table] = tables(pdf)
    assert [row[0] for row in table.rows] == ["QQA - Quintland", "Ash Walker", "Subtotal", "Birch Rowan"]
    assert table.rows[2][1] == "2"
    assert table.groups == (0,)


PHASES = [["Final Round", "", "", ""], ["Picked by the jury", "", "", ""], ROWS[0], ROWS[1],
          ["Late entrants", "", "", ""], ROWS[2]]


def test_a_heading_in_plain_type_set_over_the_next_columns_is_a_groups_heading():
    """A bold group's heading over a second heading in plain type, then rows, and a plain heading between the rows:
    each heading starts in column one, the plain ones set on over the next columns. Each is a group's heading,
    and the rows under them are read."""
    pdf = PdfSpec()
    p = page(pdf)
    y = body_table(p, COLUMNS, [])
    for k, row in enumerate(PHASES):
        if not any(row[1:]):
            p.text(20, y + 5.6 * k, row[0], 9, bold=(k == 0))
        else:
            for (x, _), cell in zip(COLUMNS, row):
                p.text(x, y + 5.6 * k, cell, 9)
    [table] = tables(pdf)
    assert table.rows == PHASES and table.groups == (0, 1, 4)


def test_a_line_in_plain_type_within_the_first_column_under_a_bold_line_is_no_heading():
    """A bold line over a line in plain type set within the first column (a value, not a heading), then a row: the
    plain line is no group's heading, so the bold line is none either, and it ends the table."""
    pdf = PdfSpec()
    p = page(pdf)
    y = body_table(p, COLUMNS, ROWS[:1])
    p.text(20, y, "Residence", 9, bold=True)
    p.text(20, y + 5.6, "QQZ", 9)
    p.text(20, y + 11.2, "3", 9).text(40, y + 11.2, "103", 9).text(60, y + 11.2, "Charlie Partner", 9)
    [table] = tables(pdf)
    assert table.rows == ROWS[:1] and table.groups == ()


@pytest.mark.parametrize("rest, group", [("Secondname Thirdname", False),
                                         ("Secondname Thirdname-Fourthname Fifthname", True)])
def test_read_by_its_words_the_first_column_ends_where_the_second_columns_header_starts(rest, group):
    """A table read from its words, names in its first column (Name, from 20 mm; Code from 90 mm): a long name wraps,
    the rest of it alone on the line under it, in plain type, then a row. The first column runs to where Code's
    header starts, not to where the word "Name" ends: a rest ending before Code is a row of its own, no group's
    heading; one running on past Code's start is set across the table, a group's heading."""
    pdf = PdfSpec()
    p = page(pdf)
    rows = [["Alpha Partner", "QZA", "2001"], ["Bravo Longname-Doublebarrel", "QZB", "2002"], [rest, "", ""],
            ["Charlie Partner", "QZC", "2003"]]
    body_table(p, [(20, "Name"), (90, "Code"), (120, "Year")], rows, pitch=4.6)
    [table] = tables(pdf)
    assert table.columns == ["Name", "Code", "Year"]
    assert table.rows == rows and table.groups == ((2,) if group else ())


# A header drawn in a band ends at the band's bottom border (rule 2).

@pytest.mark.parametrize("bottom", [64.0, 64.8])
def test_a_first_group_heading_set_within_a_line_pitch_under_a_drawn_header_is_a_groups_heading(bottom):
    """GROUPED, the first group's heading set 4.5 mm under the header row (its top 64.5 mm down), within a line pitch:
    under the header's drawn band, so a row, a group's heading, not a line of the header (read by its words, it joins
    the header: test_a_first_group_heading_set_within_a_line_pitch_under_the_header_joins_the_header). The band's
    bottom 0.3 mm under the heading's top is within SNAP of it: the heading still lies under the band."""
    def draw(p, band):
        _grouped(p, body_table(p, COLUMNS, [], pitch=4.5))
        if band:
            _drawn(p, [18, 38, 58, 148, 175], band=(58.5, bottom))
    [table] = _read(draw)
    assert (table.columns, table.rows, table.groups) == (["Rank", "Tag", "Name", "Result"], GROUPED, (0, 3))
    [words] = _read(draw, band=False)
    assert words.columns != table.columns


def test_a_bold_line_set_close_under_a_drawn_header_and_under_its_band_is_a_row():
    """A blank form: a header drawn in a band, then "Morning", bold, alone on its line, set within a line pitch under
    the header row and under the band's bottom, in a grid of empty rows; "Evening" set further down. Rule 2 takes
    "Morning" in under the header and the band's bottom leaves it out: it is a row, its words in column one,
    though no row under it makes it a group's heading. "Evening", taken in by no header, ends the table as a bold line
    of one segment does."""
    pdf = PdfSpec()
    p = page(pdf)
    for x, word in ((20, "Slot"), (60, "Holder"), (130, "Signed")):
        p.text(x, 60.0, word, 9, bold=True)
    p.text(20, 64.5, "Morning", 9, bold=True).text(20, 81.3, "Evening", 9, bold=True)
    p.pieces(58.5, [18, 58, 128, 175])
    for k in range(6):
        p.pieces(64.0 + 4.2 * k, [18, 58, 128, 175])
    [table] = tables(pdf)
    assert (table.columns, table.rows, table.groups) == (["Slot", "Holder", "Signed"], [["Morning", "", ""]], ())


@pytest.mark.parametrize("along", [False, True])
def test_a_header_line_under_a_band_drawn_over_some_columns_only_stays_in_the_header(along):
    """A row of labels, "Home" and "Away", the first line of the header, in a band of its own drawn over the columns
    after the first; under it, within a line pitch, Rank alone on its line, left of that band, then the other
    headings. Rank's line and theirs lie under the labels' band's bottom, but not within its sides: they are lines of
    the header, the labels over them. Rank's cell's top is drawn 58 mm down, or `along` the labels' band's bottom,
    which then lies over Rank too."""
    pdf = PdfSpec()
    p = page(pdf)
    p.text(52, 56.8, "Home", 9, bold=True).text(120, 56.8, "Away", 9, bold=True)
    p.text(20, 60.8, "Rank", 9, bold=True)
    for x, word in ((42, "Tag"), (75, "Pts"), (110, "Tag"), (145, "Pts")):
        p.text(x, 62.6, word, 9, bold=True)
    for x, cell in zip((20, 42, 75, 110, 145), ["1", "11", "3", "12", "2"]):
        p.text(x, 67.0, cell, 9)
    p.pieces(56.0, [40, 108, 175]).pieces(60.5 if along else 58.0, [18, 40]).pieces(60.5, [40, 70, 108, 140, 175])
    p.pieces(66.0, [18, 40, 70, 108, 140, 175])
    [table] = tables(pdf)
    assert table.columns == ["Rank", "Home Tag", "Home Pts", "Away Tag", "Away Pts"]
    assert table.rows == [["1", "11", "3", "12", "2"]]


@pytest.mark.parametrize("along", [False, True])
def test_a_header_line_right_of_a_band_drawn_over_some_columns_only_stays_in_the_header(along):
    """The same, mirrored: the labels' band drawn over the columns before the last, and Total alone on its line, right
    of that band, its cell's top drawn lower. Total's line and the others lie under the labels' band's bottom, but not
    within its right side: they are lines of the header."""
    pdf = PdfSpec()
    p = page(pdf)
    p.text(35, 56.8, "Home", 9, bold=True).text(98, 56.8, "Away", 9, bold=True)
    p.text(150, 60.8, "Total", 9, bold=True)
    for x, word in ((20, "Tag"), (45, "Pts"), (75, "Tag"), (105, "Pts")):
        p.text(x, 62.6, word, 9, bold=True)
    for x, cell in zip((20, 45, 75, 105, 150), ["11", "3", "12", "2", "5"]):
        p.text(x, 67.0, cell, 9)
    p.pieces(56.0, [18, 70, 140]).pieces(60.5 if along else 58.0, [140, 175]).pieces(60.5, [18, 40, 70, 100, 140])
    p.pieces(66.0, [18, 40, 70, 100, 140, 175])
    [table] = tables(pdf)
    assert table.columns == ["Home Tag", "Home Pts", "Away Tag", "Away Pts", "Total"]
    assert table.rows == [["11", "3", "12", "2", "5"]]


def test_a_heading_centred_in_a_cell_drawn_down_the_header_under_no_piece_of_the_bands_bottom_stays_in_it():
    """A row of labels, "Early" and "Late", each over a Time cell, in a band of its own; Rank set in a cell drawn from
    the band's top to the header's bottom, centred in it, its top 0.3 mm above the labels' band's bottom. That border
    is drawn over the labelled columns, and at the table's left side only as a stub where a side meets it: Rank lies
    within SNAP of it, but under no piece of it. Rank is a line of the header."""
    pdf = PdfSpec()
    p = page(pdf)
    p.text(75, 56.8, "Early", 9, bold=True).text(125, 56.8, "Late", 9, bold=True)
    p.text(20, 60.1, "Rank", 9, bold=True)
    p.text(75, 62.2, "Time", 9, bold=True).text(125, 62.2, "Time", 9, bold=True)
    for x, cell in zip((20, 75, 125), ["1", "3:10.12", "3:09.50"]):
        p.text(x, 67.0, cell, 9)
    p.pieces(56.0, [18, 60, 110, 160]).pieces(60.4, [18, 18.2]).pieces(60.4, [60, 110, 160])
    p.pieces(66.0, [18, 60, 110, 160])
    [table] = tables(pdf)
    assert table.columns == ["Rank", "Early Time", "Late Time"]
    assert table.rows == [["1", "3:10.12", "3:09.50"]]


def test_a_drawn_header_ends_at_the_first_band_under_which_the_rest_lies():
    """Two drawn headers set within a line pitch of each other, each in a band of its own, the second's top the
    first's bottom, then the second's first group heading within a line pitch under it. The first header's lines
    drawn in a band, under which every later line lies, are its header row alone: the first such band, not the band
    of both headers. The two are two tables, the heading a row of the second."""
    pdf = PdfSpec()
    p = page(pdf)
    for x, word in ((20, "Rank"), (35, "Name"), (110, "Score"), (150, "Total")):
        p.text(x, 60.0, word, 9, bold=True)
    for x, word in ((20, "Pos"), (35, "Team"), (150, "Points")):
        p.text(x, 64.5, word, 9, bold=True)
    p.text(20, 69.0, "Pool One", 9, bold=True)
    p.text(20, 74.6, "1", 9).text(35, 74.6, "Team One", 9).text(150, 74.6, "12", 9)
    p.pieces(58.5, [18, 33, 108, 140, 175]).pieces(64.0, [18, 33, 108, 140, 175]).pieces(68.5, [18, 33, 140, 175])
    first, second = tables(pdf)
    assert (first.columns, first.rows) == (["Rank", "Name", "Score", "Total"], [])
    assert (second.columns, second.rows, second.groups) == (
        ["Pos", "Team", "Points"], [["Pool One", "", ""], ["1", "Team One", "12"]], (0,))


# A header set in one closed box with no row under it (a diagram's line of stage names) is no table (rule 4).

@pytest.mark.parametrize("box, read", [
    ("closed", False),          # a box: borders above and under, sides left and right
    ("no sides", True),         # borders above and under only
    ("one side", True),         # and a side on the left only
    ("no border under", True),  # the sides, and a border above only
    ("sides apart", True),      # borders above and under, and lines flanking the words, under the box
    ("sides across", True),     # and lines at the borders' ends that cross the box's bottom, not drawn from its top
    ("white sides", True),      # sides drawn in white
    ("frame", True),            # borders above and under, and a page's frame lying far beyond their ends
    ("cells", True),            # a box cut into cells: a drawn band
    ("rows", True),             # rows under it
    ("left out", True),         # a line under it left out, a word of it outside every column
])
def test_a_header_in_one_closed_box_with_no_row_under_it_is_no_table(box, read):
    """Four stage names in bold in a box, then a bold title of one segment set right of the first column, which ends
    the table: in one closed box with no row read under it and no line left out, the header gives no table. Its four
    columns, more than a title's, and the line under it, no header row, leave the box alone to decide."""
    pdf = PdfSpec()
    p = page(pdf)
    for x, word in ((20, "Opening"), (60, "Early"), (100, "Middle"), (140, "Closing")):
        p.text(x, 60.0, word, 9, bold=True)
    y = 66.0
    if box == "rows":
        p.text(20, y, "Alpha", 9).text(80, y, "Bravo", 9)
        y += 5.6
    elif box == "left out":
        p.text(20, y, "Alpha", 9).text(195, y, "Q", 9)
        y += 5.6
    p.text(60, y, "First Bout", 9, bold=True)
    if box in ("closed", "rows", "left out"):
        p.rect(18, 58.5, 175, 64.5)
    elif box == "cells":
        p.pieces(58.5, [18, 58, 98, 138, 175]).pieces(64.5, [18, 58, 98, 138, 175]).vline(18, 58.5, 64.5)
        p.vline(175, 58.5, 64.5)
    else:
        p.line(18, 58.5, 175)
        if box != "no border under":
            p.line(18, 64.5, 175)
        if box == "sides apart":
            p.vline(18, 70.0, 80.0).vline(175, 70.0, 80.0)
        elif box == "sides across":
            p.vline(18, 61.0, 75.0).vline(175, 61.0, 75.0)
        elif box == "white sides":
            p.vline(18, 58.5, 64.5, grey=1).vline(175, 58.5, 64.5, grey=1)
        elif box == "frame":
            p.vline(12, 45.0, 270.0).vline(198, 45.0, 270.0)
        elif box != "no sides":
            p.vline(18, 58.5, 64.5)
        if box == "no border under":
            p.vline(175, 58.5, 64.5)
    found = tables(pdf)
    assert len(found) == (1 if read else 0)
    if read:
        assert found[0].columns == ["Opening", "Early", "Middle", "Closing"]


# A header under which no row is read and no line left out gives no table where it reads as a title or a label
# (rule 4): a word of it ends in a colon, or it is read from its words and has three columns or fewer or the line
# under it is a header row.

TEAMS = [(20, "Rank"), (40, "Team"), (150, "Points")]
TEAM_ENDS = [18, 38, 148, 175]
TEAM_ROWS = [["1", "Team One", "12"], ["2", "Team Two", "9"]]


def _centred(p, top: float, segments: list[str], apart: float = 10.0) -> None:
    """`segments` in bold, set `apart` mm apart, the whole line centred on the page."""
    width = sum(text_width_mm(s, 9) for s in segments) + apart * (len(segments) - 1)
    x = (p.width - width) / 2
    for s in segments:
        p.text(x, top, s, 9, bold=True)
        x += text_width_mm(s, 9) + apart


@pytest.mark.parametrize("title", [["Lindenhall Arena", "Saturday 3 Ember"],
                                   ["Lindenhall", "Court Two", "Saturday", "Session Four"]])
@pytest.mark.parametrize("band", [True, False])
def test_a_bold_title_line_over_a_header_gives_no_table_of_its_own(title, band):
    """A bold line of two segments (or four) centred 12 mm above a header drawn in pieces (or read from its words),
    with rows under the header: the line is read as a header row, under which the header row ends it at once. Read
    from its words, with three columns or fewer or over a header row, it gives no table; the header under it gives
    the one table."""
    pdf = PdfSpec()
    p = page(pdf, updated=None)
    _centred(p, 48.0, title)
    body_table(p, TEAMS, TEAM_ROWS)
    if band:
        _drawn(p, TEAM_ENDS)
    [table] = tables(pdf)
    assert (table.columns, table.rows, table.unplaced) == (["Rank", "Team", "Points"], TEAM_ROWS, 0)


def test_a_page_of_framed_label_blocks_set_in_bold_gives_no_table():
    """Two frames of label lines, every line bold: the first holds three lines of two segments 6.5 mm apart (each a
    header row of its own, the next line a header row), the second two close-set lines of three segments (one header
    of two lines) and room under them. No frame closes a box round a header (no border lies within reach both above
    and under it), and no row is read under any: each header, read from its words with three columns or fewer, gives
    no table."""
    pdf = PdfSpec()
    p = page(pdf)
    for k, pair in enumerate([("Alder Grove", "North Gate"), ("Birch Lane", "East Gate"), ("Cedar Row", "West Gate")]):
        p.text(20, 58.0 + 6.5 * k, pair[0], 9, bold=True).text(110, 58.0 + 6.5 * k, pair[1], 9, bold=True)
    p.rect(18, 56.0, 192, 80.0)
    for k, three in enumerate([("Pine", "Larch", "Rowan"), ("Hazel", "Aspen", "Willow")]):
        for x, word in zip((20, 80, 140), three):
            p.text(x, 88.0 + 4.5 * k, word, 9, bold=True)
    p.rect(18, 86.0, 192, 110.0)
    assert tables(pdf) == []


@pytest.mark.parametrize("under, read", [
    ("nothing", []),
    ("row", [(["Field: 7", "Course: 2"], [["Alpha Partner", "Bravo Partner"]], 0)]),
    ("left out", [(["Field: 7", "Course: 2"], [], 1)]),
])
def test_a_bold_label_box_drawn_as_cells_with_no_row_under_it_gives_no_table(under, read):
    """"Field: 7" and "Course: 2" in bold, each in a cell of a band drawn in pieces: a header drawn as cells, of two
    columns. A word of it ends in a colon, and no row is read under it and no line left out: no table. A row read
    under it, or a line left out (a word outside the band), keeps the table."""
    pdf = PdfSpec()
    p = page(pdf)
    p.text(20, 60.0, "Field: 7", 9, bold=True).text(97, 60.0, "Course: 2", 9, bold=True)
    p.pieces(58.5, [18, 95, 175]).pieces(64.5, [18, 95, 175])
    if under == "row":
        p.text(20, 65.6, "Alpha Partner", 9).text(97, 65.6, "Bravo Partner", 9)
    elif under == "left out":
        p.text(20, 65.6, "Alpha", 9).text(185, 65.6, "Q", 9)
    assert [(t.columns, t.rows, t.unplaced) for t in tables(pdf)] == read


FIVE = [(20, "Rank"), (35, "Tag"), (55, "Name"), (120, "Slot"), (150, "Time")]


@pytest.mark.parametrize("columns, band, read", [
    (5, False, True),           # the case of a page read from its words: five headings, the rows ended at once
    (4, False, True),
    (3, False, False),          # three columns or fewer, read from its words: a title or a label
    (5, True, True),
    (3, True, True),            # drawn as cells, with no colon: a table, whatever its columns
])
def test_a_bold_header_over_a_line_that_ends_it_is_still_a_table(columns, band, read):
    """A bold header, then a bold line of one segment, the body's last, which ends the table: no row is read under
    the header and no line left out, and the line under it is no header row. Read from its words with more than three
    columns, or drawn as cells, it is a table with no rows; read from its words with three or fewer, it gives none."""
    pdf = PdfSpec()
    p = page(pdf)
    head = FIVE[:columns]
    body_table(p, head, [])
    if band:
        _drawn(p, [x - 2 for x, _ in head] + [175])
    p.text(60, 67.0, "Second Lot", 9, bold=True)
    found = tables(pdf)
    assert [(t.columns, t.rows) for t in found] == ([([name for _, name in head], [])] if read else [])



# A title band (rule 4): a bold line drawn in one cell as wide as the header band drawn directly under it, its borders
# running unbroken across that band, no side drawn between the band's outer sides, while the band under it draws sides
# between its cells. It is no header row, names no column, and ends the table above it.

STAGES = [(20, "Stage"), (52, "1"), (72, "2"), (92, "3"), (112, "4"), (132, "Sum")]
STAGE_ENDS = [18, 50, 70, 90, 110, 130, 192]
STAGE_COLUMNS = ["Stage", "1", "2", "3", "4", "Sum"]
STAGE_ROWS = [["Early", "3", "4", "2", "5", "14"], ["Late", "4", "4", "3", "3", "14"]]
# A border drawn along the cells of STAGE_ENDS with a 1 mm gap at 110 mm: two runs, not one.
GAPPED = ([18, 50, 70, 90, 109.5], [110.5, 130, 192])


def _stacked(p, variant: str = "title") -> None:
    """One frame, 18 to 192 mm, holding two grids, at 56 and 76 mm. Each grid: a title band 5 mm high holding a bold
    title at its left end and a bold "Place: n" further right, its top border drawn in two pieces meeting at 110 mm (the
    first grid's, along the frame's top) or along the cells of the rows above (the second's); a header band 5 mm high
    drawn in pieces, one per cell, its cells' sides drawn; two rows, each between borders drawn in pieces. The frame's
    sides run from its top to its bottom. `variant`: "open", the frame's sides drawn along the header bands and the
    rows only; "two cells", a side drawn between the title's segments; "broken", the first title band's top border
    drawn with a 1 mm gap at 110 mm; "gap under", the header bands' top borders drawn so; "plain band", the header
    bands' inner sides not drawn; "apart", each header band and its rows drawn 1 mm under its title band; "plain", the
    titles in plain type."""
    apart = 1.0 if variant == "apart" else 0.0
    bottom = 56.0
    for title, place in (("Tide Count", "Place: 4"), ("Ridge Count", "Place: 9")):
        top = bottom
        bold = variant != "plain"
        p.text(20, top + 1.0, title, 9, bold=bold).text(112, top + 1.0, place, 9, bold=bold)
        if top == 56.0:
            for ends in (([18, 109.5], [110.5, 192]) if variant == "broken" else ([18, 110, 192],)):
                p.pieces(top, ends)
        if variant == "two cells":
            p.vline(110, top, top + 5.0)
        if apart:
            p.pieces(top + 5.0, STAGE_ENDS)
        head = top + 5.0 + apart
        for x, name in STAGES:
            p.text(x, head + 1.0, name, 9, bold=True)
        for k, row in enumerate(STAGE_ROWS):
            for (x, _), cell in zip(STAGES, row):
                p.text(x, head + 6.0 + 5.0 * k, cell, 9)
        for ends in (GAPPED if variant == "gap under" else (STAGE_ENDS,)):
            p.pieces(head, ends)
        for y in (head + 5.0, head + 10.0, head + 15.0):
            p.pieces(y, STAGE_ENDS)
        for x in STAGE_ENDS[1:-1]:
            p.vline(x, head + (5.0 if variant == "plain band" else 0.0), head + 15.0)
        if variant == "open":
            p.vline(18, head, head + 15.0).vline(192, head, head + 15.0)
        bottom = head + 15.0
    if variant != "open":
        p.vline(18, 56.0, bottom).vline(192, 56.0, bottom)


@pytest.mark.parametrize("variant", ["title", "open"])
def test_a_title_band_over_each_grid_of_a_frame_is_no_header_and_ends_the_grid_above(variant):
    """Each grid's title, bold in two segments, alone between borders running across the header band drawn directly
    under it, with no side between them (the frame's sides at their ends, or none), while the header band draws its
    cells' sides: a title band. It is no header row and names no column, though its top border meets at 110 mm the
    way a row of labels' cells would; the second ends the first grid's rows, though it lies in their grid. Two tables,
    each its header's."""
    pdf = PdfSpec()
    _stacked(page(pdf), variant)
    assert [(t.columns, t.rows, t.unplaced) for t in tables(pdf)] == [(STAGE_COLUMNS, STAGE_ROWS, 0)] * 2


@pytest.mark.parametrize("variant", ["two cells", "broken", "gap under", "plain band"])
def test_a_title_in_two_cells_or_over_a_band_drawing_no_sides_is_a_row_of_labels(variant):
    """The first title band of the test above with a side drawn between its segments (two cells), with its top or its
    bottom border not running across the header band under it (a 1 mm gap at 110 mm: two cells, or two tables set
    abreast), or over a header band that draws no side between its cells (whose cells the drawing does not show either):
    no title band. The title is a row of labels over the header (rule 2): its words name the columns its cells lie
    over, as a slot over its tag and name does."""
    pdf = PdfSpec()
    _stacked(page(pdf), variant)
    first = tables(pdf)[0]
    assert first.columns == ["Tide Count Stage", "Tide Count 1", "Tide Count 2", "Tide Count 3", "Place: 4 4",
                             "Place: 4 Sum"]


@pytest.mark.parametrize("variant", ["apart", "plain"])
def test_a_title_apart_from_the_header_band_or_in_plain_type_keeps_its_row(variant):
    pdf = PdfSpec()
    _stacked(page(pdf), variant)
    first, second = tables(pdf)
    assert first.columns == second.columns == STAGE_COLUMNS
    assert first.rows == STAGE_ROWS + [["Ridge Count", "", "", "", "Place: 9", ""]]
    assert second.rows == STAGE_ROWS


def test_a_bold_line_drawn_alone_across_a_ruled_table_over_its_rows_is_a_row():
    """A bold line of two segments drawn alone in one cell as wide as the table, between two rows of its grid, over a
    row and not over a header row: no title band. It is a row of the grid the row above it is drawn in."""
    pdf = PdfSpec()
    p = page(pdf)
    for x, name in STAGES:
        p.text(x, 57.0, name, 9, bold=True)
    rows = [STAGE_ROWS[0], ["Alder Section", "", "", "", "Quota: 3", ""], STAGE_ROWS[1]]
    for k, row in enumerate(rows):
        for (x, _), cell in zip(STAGES, row):
            if cell:
                p.text(x, 62.0 + 5.0 * k, cell, 9, bold=(k == 1))
    for y in (56.0, 61.0, 66.0, 76.0):
        p.pieces(y, STAGE_ENDS)
    p.pieces(71.0, [18, 110, 192])
    for x in STAGE_ENDS[1:-1]:
        p.vline(x, 56.0, 66.0).vline(x, 71.0, 76.0)
    p.vline(18, 56.0, 76.0).vline(192, 56.0, 76.0)
    [table] = tables(pdf)
    assert (table.columns, table.rows) == (STAGE_COLUMNS, rows)


# A header row set over the band the lines under it are drawn in, in no band of its own, is no line of their
# header (rule 2).

@pytest.mark.parametrize("band", ["drawn", "gapped", "none"])
def test_a_bold_title_set_just_above_a_header_band_stays_out_of_the_header(band):
    """A bold title of two segments, its foot 1 mm above the top border of the band a header is drawn in, within a
    line pitch of the header row: rule 2 takes them in together. The band's top border runs across under the title,
    and no border is drawn above it: the title is no line of the header, and, read from its words, of two columns,
    over a header row, it gives no table (rule 4). With a 1 mm gap in the band's top border (two bands side by side,
    which the reader does not read apart), or with no band drawn, the two are one header read from their words, the
    title's words over the columns'."""
    pdf = PdfSpec()
    p = page(pdf)
    p.text(30, 54.33, "Northgate Ladder", 9, bold=True).text(110, 54.33, "Southgate Ladder", 9, bold=True)
    body_table(p, TEAMS, TEAM_ROWS, top=59.0)
    if band == "drawn":
        _drawn(p, TEAM_ENDS)
    elif band == "gapped":
        p.pieces(BAND[0], [18, 38, 100]).pieces(BAND[0], [101, 148, 175]).pieces(BAND[1], TEAM_ENDS)
    [table] = tables(pdf)
    if band == "drawn":
        assert (table.columns, table.rows) == (["Rank", "Team", "Points"], TEAM_ROWS)
    else:
        assert table.columns[:2] == ["Rank", "Northgate Ladder Team"]


def test_a_bold_line_set_beside_a_header_band_rather_than_over_it_stays_in_the_header():
    """A small table drawn as cells from 60 to 120 mm, its rows' labels set left of its band, under no heading; above
    the band and left of it, within a line pitch of the header row, a bold tag and name in two segments. The name lies
    beside the band, not over its top border: rule 2 keeps it in the header, which is then read from its words, and the
    labels are read in the name's columns (cut from the header, they would fit no column of the band, rule 5)."""
    pdf = PdfSpec()
    p = page(pdf)
    p.text(20, 59.5, "4", 9, bold=True).text(30, 59.5, "Ash Walker", 9, bold=True)
    p.text(62, 64.0, "Tries", 9, bold=True).text(92, 64.0, "Rate", 9, bold=True)
    for top, row in ((69.6, ("Field", "4/8", "50")), (75.2, ("Court", "2/3", "67"))):
        for x, cell in zip((20, 62, 92), row):
            p.text(x, top, cell, 9)
    p.pieces(63.0, [60, 90, 120]).pieces(68.5, [60, 90, 120])
    [table] = tables(pdf)
    assert (table.columns, table.unplaced) == (["4", "Ash Walker", "Tries", "Rate"], 0)
    assert [row[0] for row in table.rows] == ["Field", "Court"]


# Tables set side by side (rule 8): a header drawn in a band with a gap, an interval between two of its sides over
# which neither its top border nor its bottom border is drawn and in which nothing else drawn shows, heads tables read
# apart, each on its side of the gap's middle, band by band and left to right.

ABREAST = ["Rank", "Name", "Code", "Score"]
LEFT_CELLS = [18, 32, 66, 82, 100]
RIGHT_CELLS = [106, 120, 154, 170, 188]
LEFT_ROWS = [["1", "Ash Walker", "QQA", "12.5"], ["2", "Birch Stone", "QQB", "11.0"], ["3", "Cedar Lane", "QQC", "9.5"]]
RIGHT_ROWS = [["4", "Dale Moor", "QQD", "9.0"], ["5", "Elm Grove", "QQE", "8.5"], ["6", "Fern Hill", "QQF", "8.0"]]


def _side_table(p, cells, top, rows, names=ABREAST, *, ruled=False, dy=0.0, bottom_from=None, skip=None) -> float:
    """A table framed alone, between `cells`' first and last ends: its header band 5 mm high from `top`, its borders
    drawn in pieces, one per cell (its bottom border from `bottom_from` when given; neither over the cell from
    `skip`'s first end to its second when given), its inner sides drawn, its names set in bold 1 mm under its top
    (`dy` mm lower); its rows 5 mm apart under it, each cell 1.5 mm right of its cell's left side, each between borders
    drawn in pieces when `ruled`; the frame's sides from its top down to the border under its last row. Returns that
    border's level."""
    runs = [[x for x in cells if x <= skip[0]], [x for x in cells if x >= skip[1]]] if skip else [cells]
    for ends in runs:
        p.pieces(top, ends).pieces(top + 5.0, ([bottom_from] if bottom_from is not None else []) + ends)
    for x, name in zip(cells, names):
        if name:
            p.text(x + 1.5, top + 1.0 + dy, name, 9, bold=True)
    for k, row in enumerate(rows):
        for x, cell in zip(cells, row):
            if cell:
                p.text(x + 1.5, top + 6.0 + 5.0 * k, cell, 9)
        if ruled:
            p.pieces(top + 10.0 + 5.0 * k, cells)
    bottom = top + 5.0 + 5.0 * len(rows)
    if not ruled:
        p.line(cells[0], bottom, cells[-1])
    for x in cells[1:-1]:
        p.vline(x, top, top + 5.0)
    p.vline(cells[0], top, bottom).vline(cells[-1], top, bottom)
    return bottom


@pytest.mark.parametrize("ruled", [False, True])
def test_two_tables_framed_side_by_side_are_read_apart(ruled):
    """Two tables framed 6 mm apart, each with its header band drawn in pieces, their rows on shared baselines, ruled or
    not: the band has a gap between them, so two tables, each with its own columns, every line whole. At HEAD: one
    table of eight columns, each row holding a line of each."""
    pdf = PdfSpec()
    p = page(pdf)
    _side_table(p, LEFT_CELLS, 62.0, LEFT_ROWS, ruled=ruled)
    _side_table(p, RIGHT_CELLS, 62.0, RIGHT_ROWS, ruled=ruled)
    assert [(t.columns, t.rows, t.unplaced) for t in tables(pdf)] == [(ABREAST, LEFT_ROWS, 0), (ABREAST, RIGHT_ROWS, 0)]


@pytest.mark.parametrize("left_rows", [[["1", "Ash"], ["2", "Birch"]], []])
def test_a_tightly_spaced_drawn_header_needs_rows_to_start_a_table(left_rows):
    pdf = PdfSpec()
    p = page(pdf)
    _side_table(p, [18, 27, 56], 62, left_rows, ["Mark", "Name"])
    _side_table(p, RIGHT_CELLS, 62, RIGHT_ROWS[:2])
    expected = [(["Mark", "Name"], left_rows)] if left_rows else []
    assert [(t.columns, t.rows) for t in tables(pdf)] == expected + [(ABREAST, RIGHT_ROWS[:2])]


@pytest.mark.parametrize("variant", ["bottom across", "0.4 mm apart", "picture", "side", "heading across",
                                     "narrow side", "narrow image", "fill"])
def test_a_band_with_no_gap_between_two_halves_is_one_table(variant):
    """No gap, so one table of eight columns: the right table's header band drawn with its bottom border running on
    across the 6 mm between the two (bottom across); the two 0.4 mm apart, less than SNAP; a picture, or a side, drawn
    between them over the band's height; or the left table's last heading set within a word space of the right one's
    first, one segment over the whole gap (a header that crosses it)."""
    pdf = PdfSpec()
    p = page(pdf)
    shift = 5.0 if variant.startswith("narrow") else 5.6 if variant == "0.4 mm apart" else 0.0
    right = [x - shift for x in RIGHT_CELLS]
    names = ABREAST[:3] + ["Score Points"] if variant == "heading across" else ABREAST
    _side_table(p, LEFT_CELLS, 62.0, LEFT_ROWS, names)
    _side_table(p, right, 62.0, RIGHT_ROWS, bottom_from=100 if variant == "bottom across" else None)
    if variant == "picture":
        p.image(101, 60.0, 105, 70.0)
    elif variant == "side":
        p.vline(103, 62.0, 67.0)
    elif variant == "narrow side":
        p.vline(100.5, 62.0, 67.0)
    elif variant == "narrow image":
        p.image(100.2, 62.1, 100.8, 66.9)
    elif variant == "fill":
        p.fill(101, 62.5, 105, 66.5)
    [table] = tables(pdf)
    assert table.columns == names + ABREAST


@pytest.mark.parametrize("variant", ["left", "right"])
def test_a_mark_set_in_the_gap_goes_to_the_nearer_tables_outer_column(variant):
    """A mark set in the gap, its centre nearer one table than the gap's middle is (1 mm right of the left table's
    frame, or starting 0.5 mm left of the middle, its centre 0.4 mm right of it): in that table's outer column (its
    last, or its first), whose cell reaches to the gap's middle (rule 8); without the reach it would fit no column, and
    its line would be left out."""
    pdf = PdfSpec()
    p = page(pdf)
    _side_table(p, LEFT_CELLS, 62.0, LEFT_ROWS)
    _side_table(p, RIGHT_CELLS, 62.0, RIGHT_ROWS)
    for k in range(3):
        if variant == "left":
            p.text(101.0, 68.0 + 5.0 * k, "q", 9)
        else:
            p.text(102.5, 68.0 + 5.0 * k, "*", 9)
    left, right = tables(pdf)
    assert (left.unplaced, right.unplaced) == (0, 0)
    if variant == "left":
        assert [row[3] for row in left.rows] == [row[3] + " q" for row in LEFT_ROWS]
    else:
        assert [row[0] for row in right.rows] == ["* " + row[0] for row in RIGHT_ROWS]


def test_tables_set_beside_one_another_are_given_band_by_band_left_to_right():
    """The right table's names set 0.5 mm higher than the left's, on one line: the left table comes first, its
    header's first line starting on the right one's (rule 8). By height alone the right one would."""
    pdf = PdfSpec()
    p = page(pdf)
    _side_table(p, LEFT_CELLS, 62.0, LEFT_ROWS)
    _side_table(p, RIGHT_CELLS, 62.0, RIGHT_ROWS, dy=-0.5)
    assert [t.rows for t in tables(pdf)] == [LEFT_ROWS, RIGHT_ROWS]


THIRDS = ([18, 30, 58, 74], [80, 92, 120, 136], [142, 154, 182, 198])
THIRD_ROWS = [[["1", "Ash Walker", "40"], ["2", "Birch Stone", "38"]],
              [["1", "Cedar Lane", "33"], ["2", "Dale Moor", "31"]],
              [["1", "Elm Grove", "29"], ["2", "Fern Hill", "27"]]]


def test_three_tables_abreast_in_two_bands_are_six_tables_band_by_band():
    """Three ruled tables abreast, each under a bold title of one word set 6 mm above its band, in two bands one under
    the other; the second band's titles 5 mm under the first band's grids, its header on three lines (a two-line
    heading over the third cell, the others centred between, a header row on each of its lines). Six tables, the first
    band's left to right, then the second's, each title in no column and no row: the second band's first header line
    starts the second band (it heads tables set side by side, rule 8), and its titles, a line with words on every side
    over such a header row, do not: read across the page, drawn between the grids above and the band under them, they
    would be a table with no rows."""
    pdf = PdfSpec()
    p = page(pdf)
    for band, top in enumerate((62.0, 88.0)):
        height = 5.0 if band == 0 else 9.0
        for cells, title, rows in zip(THIRDS, ("Alders", "Birches", "Cedars"), THIRD_ROWS):
            p.text(cells[0] + 1.5, top - 6.0, title, 9, bold=True)
            p.pieces(top, cells).pieces(top + height, cells)
            if band == 0:
                for x, name in zip(cells, ("Rank", "Name", "Total")):
                    p.text(x + 1.5, top + 1.0, name, 9, bold=True)
            else:
                p.text(cells[2] + 1.5, top + 0.8, "Team", 9, bold=True).text(cells[2] + 1.5, top + 4.4, "Code", 9,
                                                                                bold=True)
                for x, name in zip(cells, ("Rank", "Name")):
                    p.text(x + 1.5, top + 2.6, name, 9, bold=True)
            for k, row in enumerate(rows):
                for x, cell in zip(cells, row):
                    p.text(x + 1.5, top + height + 1.0 + 5.0 * k, cell, 9)
                p.pieces(top + height + 5.0 * (k + 1), cells)
            for x in cells:
                p.vline(x, top, top + height + 10.0)
    found = tables(pdf)
    assert [t.columns for t in found] == [["Rank", "Name", "Total"]] * 3 + [["Rank", "Name", "Team Code"]] * 3
    assert [t.rows for t in found] == THIRD_ROWS * 2


@pytest.mark.parametrize("title", ["named", "banded"])
def test_small_tables_two_by_two_each_under_its_title_are_four_tables(title):
    """Four small tables, two by two. Over each, its title: a bold name and code in two segments, their foot 1 mm above
    its band, within a line pitch of its header row (named); or a bold name drawn alone in a band of one cell, 7 mm
    high, directly on top of its header band (banded). Four tables, band by band, each title in no column. On its
    side, a named title is set over a band whose top border runs across it, and reads as a title of its own (rule 2);
    over a banded one, the band the tables are read apart by (rule 8) is the whole header's, the title read as a row
    of labels over it (rule 2's last case). At HEAD: two tables, the titles' words in the columns' names."""
    pdf = PdfSpec()
    p = page(pdf)
    rows = [LEFT_ROWS[:2], RIGHT_ROWS[:2], LEFT_ROWS[1:], RIGHT_ROWS[1:]]
    for level, top in enumerate((62.0, 92.0)):
        for side, cells in enumerate((LEFT_CELLS, RIGHT_CELLS)):
            name, code = (("Gale Pike", "QQG"), ("Holm Rae", "QQH"))[side]
            if title == "named":
                p.text(cells[0] + 1.5, top - 4.175, name, 9, bold=True).text(cells[2] + 1.5, top - 4.175, code, 9,
                                                                              bold=True)
            else:
                p.pieces(top - 7.0, [cells[0], cells[-1]]).text(cells[0] + 1.5, top - 5.5, name, 9, bold=True)
                p.vline(cells[0], top - 7.0, top).vline(cells[-1], top - 7.0, top)
            _side_table(p, cells, top, rows[2 * level + side], dy=-0.5)
    assert [(t.columns, t.rows) for t in tables(pdf)] == [(ABREAST, r) for r in rows]


def test_a_tall_table_beside_two_stacked_ones_comes_between_them():
    """On the left, two small tables one under the other, the second's header 10 mm under the first's frame; on the
    right, a table as tall as both, its rows beside theirs. The first band of tables set side by side goes on down to
    the page's end (no line crosses the gap, and the second left table's header row has words on one side only):
    three tables, in reading order the first left one, the tall one, then the second left one (rule 8)."""
    pdf = PdfSpec()
    p = page(pdf)
    tall = RIGHT_ROWS + [[str(k), name, code, "7.0"] for k, name, code in
                         ((7, "Glen Way", "QQG"), (8, "Holt End", "QQH"), (9, "Ivy Bank", "QQI"))]
    _side_table(p, LEFT_CELLS, 62.0, LEFT_ROWS[:2])
    _side_table(p, LEFT_CELLS, 87.0, LEFT_ROWS[1:])
    _side_table(p, RIGHT_CELLS, 62.0, tall)
    assert [t.rows for t in tables(pdf)] == [LEFT_ROWS[:2], tall, LEFT_ROWS[1:]]


def test_a_nested_table_keeps_the_outer_gutter_boundary():
    pdf = PdfSpec()
    p = page(pdf)
    tall = RIGHT_ROWS * 2
    _side_table(p, LEFT_CELLS, 62, LEFT_ROWS[:2])
    _side_table(p, RIGHT_CELLS, 62, tall)
    _side_table(p, [18, 34, 52], 82, [["1", "Ash"]], ["Mark", "Name"])
    _side_table(p, [58, 78, 100], 82, [["2", "Birch"]], ["Mark", "Name"])
    p.text(101, 88, "q", 9)
    assert [t.rows for t in tables(pdf)] == [LEFT_ROWS[:2], tall, [["1", "Ash"]], [["2", "Birch q"]]]


@pytest.mark.parametrize("mark", ["drawn", "gap"])
def test_a_drawn_mark_cell_or_a_gap_before_one_heading_is_no_second_table(mark):
    """A table whose third cell, 6 mm wide, holds no heading, only a mark on each row: its top and bottom borders drawn
    (an empty cell, drawn), or neither (a gap), with one heading beyond it. One table either way: drawn, the band has no
    gap; with the gap, the side beyond it names one column only, and two tables need two or more on each side (rule
    8). The mark is read in the column on the cell's left (rule 3)."""
    pdf = PdfSpec()
    p = page(pdf)
    _side_table(p, [18, 32, 66, 72, 90], 62.0, [["1", "Ash Walker", "q", "12.5"], ["2", "Birch Stone", "q", "11.0"]],
                ["Rank", "Name", "", "Score"], skip=(66, 72) if mark == "gap" else None)
    [table] = tables(pdf)
    assert table.columns == ["Rank", "Name", "Score"]
    assert [row[1] for row in table.rows] == ["Ash Walker q", "Birch Stone q"]


DENSE = [106, 122, 138, 154, 170]
DENSE_ROWS = [["Westholm", "21 to 19", "19 to 21", "20 to 18"], ["Eastvale", "18 to 20", "22 to 20", "19 to 17"],
              ["Northend", "20 to 22", "17 to 19", "21 to 23"]]


@pytest.mark.parametrize("value", ["elm", "orange amber cobalt violet silver yellow teal"])
def test_a_label_inside_its_drawn_table_keeps_the_following_rows(value):
    pdf = PdfSpec()
    p = page(pdf)
    rows = [["1", "Ash", "5"], ["", "", ""], ["2", "Birch", "8"]]
    bottom = _side_table(p, [18, 34, 82, 112], 62, rows, ["Place", "Member", "Units"], ruled=True)
    p.text(20, 73, "Shade:", 9, bold=True).text(20 + text_width_mm("Shade: ", 9), 73, value, 9)
    _note(p, bottom + 3, "Remark:", "willow", "additional ink")
    [table] = tables(pdf)
    assert table.rows == [rows[0], [f"Shade: {value}", "", ""], rows[2]]
    assert table.groups == ()


def test_a_title_above_paired_fields_gives_no_table():
    pdf = PdfSpec()
    p = page(pdf)
    p.text(20, 62, "Morning", 9, bold=True).text(110, 62, "Workshop", 9, bold=True)
    p.text(20, 70, "Hatch:", 9).text(45, 70, "Birch", 9)
    p.text(110, 70, "Wing:", 9).text(135, 70, "Ash", 9)
    p.text(20, 76, "Hatch: Fern", 9).text(110, 76, "Wing: Elm", 9)
    assert tables(pdf) == []


def test_plain_paired_fields_between_rows_are_skipped_outside_a_frame():
    pdf = PdfSpec()
    p = page(pdf)
    rows = [["Ash", "8"], ["", ""], ["Elm", "9"]]
    body_table(p, [(20, "Entry"), (110, "Score")], rows, top=62, pitch=5)
    p.text(20, 72, "Bay: South", 9).text(110, 72, "Rack: Willow", 9)
    [table] = tables(pdf)
    assert table.rows == [rows[0], rows[2]]
    assert table.unplaced == 0


def test_paired_fields_inside_a_drawn_frame_are_a_row():
    pdf = PdfSpec()
    p = page(pdf)
    rows = [["Ash", "8"], ["", ""], ["Elm", "9"]]
    _side_table(p, [18, 98, 187], 62, rows, ["Entry", "Score"], ruled=True)
    p.text(20, 73, "Bay: South", 9).text(110, 73, "Rack: Willow", 9)
    [table] = tables(pdf)
    assert table.rows == [rows[0], ["Bay: South", "Rack: Willow"], rows[2]]


@pytest.mark.parametrize("horizontal_only", [True, False])
def test_paired_fields_with_drawn_row_or_frame_are_kept(horizontal_only):
    pdf = PdfSpec()
    p = page(pdf)
    if horizontal_only:
        for y in (62, 67, 72, 77, 82):
            p.pieces(y, [18, 98, 187])
    else:
        p.rect(18, 62, 187, 82).line(18, 67, 187)
    p.text(20, 63, "Entry", 9, bold=True).text(110, 63, "Score", 9, bold=True)
    rows = [["Ash", "8"], ["Bay: South", "Rack: Willow"], ["Elm", "9"]]
    for y, (left, right) in zip((68, 73, 78), rows):
        p.text(20, y, left, 9).text(110, y, right, 9)
    [table] = tables(pdf)
    assert table.rows == rows
    assert table.unplaced == 0


def test_bold_paired_fields_stay_out_of_the_header_below_them():
    pdf = PdfSpec()
    p = page(pdf)
    p.text(20, 58, "Bay: South", 9, bold=True).text(110, 58, "Rack: Willow", 9, bold=True)
    body_table(p, [(20, "Entry"), (110, "Score")], [["Ash", "8"]], top=61)
    [table] = tables(pdf)
    assert table.columns == ["Entry", "Score"]
    assert table.rows == [["Ash", "8"]]


@pytest.mark.parametrize("ruled", [True, False])
def test_a_large_gap_after_ruled_rows_ends_the_table(ruled):
    pdf = PdfSpec()
    p = page(pdf)
    rows = [["Ash", "8"], ["Elm", "9"]]
    tail = [["Pine", "12"], ["Larch", "11"]]
    bottom = _side_table(p, [18, 98, 187], 62, rows, ["Entry", "Score"], ruled=ruled)
    for top, (entry, score) in zip((bottom + 40, bottom + 45), tail):
        p.text(20, top, entry, 9).text(110, top, score, 9)
    [table] = tables(pdf)
    assert table.rows == (rows if ruled else rows + tail)


def test_a_ruled_grid_can_resume_without_repeating_its_header():
    pdf = PdfSpec()
    p = page(pdf)
    rows = [["Ash", "8"], ["Elm", "9"]]
    cells = [18, 98, 187]
    bottom = _side_table(p, cells, 62, rows, ["Entry", "Score"], ruled=True)
    p.text(20, bottom + 20, "Cedar", 9).text(110, bottom + 20, "10", 9)
    for y in (bottom + 30, bottom + 35, bottom + 40):
        p.pieces(y, cells)
    p.text(20, bottom + 31, "Pine", 9).text(110, bottom + 31, "11", 9)
    p.text(20, bottom + 36, "Larch", 9).text(110, bottom + 36, "12", 9)
    [table] = tables(pdf)
    assert table.rows == rows + [["Cedar", "10"], ["Pine", "11"], ["Larch", "12"]]


@pytest.mark.parametrize("visible", [True, False])
def test_a_rule_in_an_occupied_column_divides_a_wrapped_record(visible):
    pdf = PdfSpec()
    p = page(pdf)
    cells = [18, 42, 112, 165]
    for y in (59, 65, 75, 81, 87):
        p.pieces(y, cells)
    for x in cells:
        p.vline(x, 59, 87)
    for x, title in [(20, "Index"), (45, "Entry"), (115, "Value")]:
        p.text(x, 60, title, 9, bold=True)
    p.text(20, 66, "1", 9).text(60, 66, "First", 9).text(115, 66, "23.4", 9)
    p.text(45, 70, "Entry", 9)
    p.line(42, 69.5, 112, grey=0 if visible else 1)
    p.text(20, 76, "2", 9).text(45, 76, "Next", 9).text(115, 76, "25.7", 9)
    p.text(20, 82, "3", 9).text(45, 82, "Final", 9).text(115, 82, "30.1", 9)
    [table] = tables(pdf)
    first = [["1", "First", "23.4"], ["", "Entry", ""]] if visible else [["1", "First Entry", "23.4"]]
    assert table.rows == first + [["2", "Next", "25.7"], ["3", "Final", "30.1"]]
    assert all(len(row) == len(table.columns) for row in table.boxes)


def test_a_spanning_cell_can_be_beside_shorter_record_rules():
    pdf = PdfSpec()
    p = page(pdf)
    cells = [18, 42, 112, 145, 190]
    for y in (59, 65, 93):
        p.pieces(y, cells)
    for y in (75, 83):
        p.pieces(y, cells[:-1])
    for x in cells:
        p.vline(x, 59, 93)
    for x, title in [(20, "Index"), (45, "Entry"), (115, "Value"), (155, "Dept")]:
        p.text(x, 60, title, 9, bold=True)
    p.text(20, 66, "1", 9).text(45, 66, "First", 9).text(115, 66, "4", 9).text(155, 66, "A", 9)
    p.text(45, 70, "Name", 9).text(155, 70, "B", 9)
    p.text(20, 76, "2", 9).text(45, 76, "Second", 9).text(115, 76, "5", 9)
    p.text(20, 84, "3", 9).text(45, 84, "Third", 9).text(115, 84, "6", 9)
    p.text(45, 88, "Name", 9)
    [table] = tables(pdf)
    assert table.rows == [["1", "First Name", "4", "A B"], ["2", "Second", "5", ""], ["3", "Third Name", "6", ""]]


def test_rule_through_body_cells_separates_records_beside_a_spanning_label():
    pdf = PdfSpec()
    p = page(pdf)
    cells = [18, 42, 112, 165]
    for y in (59, 65, 77, 83):
        p.pieces(y, cells)
    p.pieces(71, cells[1:])
    for x in cells:
        p.vline(x, 59, 83)
    for x, title in [(20, "Group"), (45, "Type"), (115, "Value")]:
        p.text(x, 60, title, 9, bold=True)
    p.text(45, 67, "In", 9).text(115, 67, "40", 9)
    p.text(20, 69.4, "First", 9)
    p.text(45, 72.5, "Out", 9).text(115, 72.5, "72", 9)
    p.text(20, 78, "Next", 9).text(45, 78, "In", 9).text(115, 78, "52", 9)
    [table] = tables(pdf)
    assert table.rows == [["First", "In", "40"], ["", "Out", "72"], ["Next", "In", "52"]]


def test_a_partial_rule_can_overlap_the_lower_rows_text_box():
    pdf = PdfSpec()
    p = page(pdf)
    cells = [18, 42, 112, 165]
    for y in (59, 65, 77, 83):
        p.pieces(y, cells)
    p.pieces(71, cells[1:])
    for x in cells:
        p.vline(x, 59, 83)
    for x, title in [(20, "Group"), (45, "Type"), (115, "Value")]:
        p.text(x, 60, title, 9, bold=True)
    p.text(20, 67, "Pair", 9).text(45, 67, "In", 9).text(115, 67, "40", 9)
    p.text(45, 70.6, "Out", 9).text(115, 70.6, "72", 9)
    [table] = tables(pdf)
    assert table.rows == [["Pair", "In", "40"], ["", "Out", "72"]]


def test_rules_around_tall_sections_keep_the_printed_rows():
    pdf = PdfSpec()
    p = page(pdf)
    cells = [18, 42, 112, 165]
    for y in (59, 65, 99, 133):
        p.pieces(y, cells)
    for x in cells:
        p.vline(x, 59, 133)
    for x, title in [(20, "Index"), (45, "Entry"), (115, "Value")]:
        p.text(x, 60, title, 9, bold=True)
    for y in (66, 72, 78, 84, 90, 101, 107, 113, 119, 125):
        p.text(20, y, "1", 9).text(45, y, "Birch", 9).text(115, y, "3.4", 9)
    [table] = tables(pdf)
    assert table.rows == [["1", "Birch", "3.4"]] * 10


@pytest.mark.parametrize("divided", [True, False])
def test_panel_titles_need_visible_sides_to_span_body_cells(divided):
    pdf = PdfSpec()
    p = page(pdf)
    outer = [18, 66, 126, 180]
    inner = [42, 96, 150]
    for y in (59, 65):
        p.pieces(y, outer)
    for y in (71, 77):
        p.pieces(y, sorted(outer + inner))
    for x in outer:
        p.vline(x, 59, 77)
    if divided:
        for x in inner:
            p.vline(x, 65, 77)
    for x, title in [(20, "Drawer A"), (80, "Drawer B"), (139, "Drawer C")]:
        p.text(x, 60, title, 9, bold=True)
    for y in (66, 72):
        for x, value in [(20, "Open"), (52, "6"), (70, "1"), (100, "Blue"), (129, "Closed"), (160, "8")]:
            p.text(x, y, value, 9)
    read = tables(pdf)
    if divided:
        assert read == []
    else:
        [table] = read
        assert table.columns == ["Drawer A", "Drawer B", "Drawer C"]
        assert table.rows == [["Open 6", "1 Blue", "Closed 8"]] * 2


@pytest.mark.parametrize("fields", [False, True])
def test_field_boxes_flanking_a_subdivided_grid_are_panels(fields):
    pdf = PdfSpec()
    p = page(pdf)
    outer = [18, 66, 126, 180]
    for y in (59, 65):
        p.pieces(y, outer)
    for y in (71, 77, 83):
        p.pieces(y, sorted(outer + [42, 86, 106, 150]))
    for x in outer:
        p.vline(x, 59, 83)
    for x in (86, 106):
        p.vline(x, 65, 83)
    for x, title in ((20, "Input"), (69, "Activity"), (128, "Ledger")):
        p.text(x, 60, title, 9, bold=True)
    rows = []
    for y, name in ((66, "Valve"), (72, "Relay"), (78, "Switch")):
        label = name + (":" if fields else "")
        p.text(20, y, label, 9, bold=fields).text(52, y, "6", 9)
        p.text(69, y, "1", 9).text(89, y, "Fill", 9).text(109, y, "3", 9)
        p.text(128, y, label, 9, bold=fields).text(160, y, "8", 9)
        rows.append([f"{name} 6", "1 Fill 3", f"{name} 8"])
    read = tables(pdf)
    assert [(t.columns, t.rows) for t in read] == ([] if fields else [(["Input", "Activity", "Ledger"], rows)])


@pytest.mark.parametrize("tall_band", [True, False])
def test_a_distant_row_in_the_same_frame_is_kept(tall_band):
    pdf = PdfSpec()
    p = page(pdf)
    cells = [18, 98, 187]
    rows = [["Ash", "8"], ["Elm", "9"]]
    bottom = _side_table(p, cells, 62, rows, ["Entry", "Score"], ruled=True)
    if tall_band:
        end = bottom + 50
        p.pieces(bottom + 15, cells).pieces(end, cells)
        y = bottom + 30
    else:
        end = bottom + 30
        p.line(cells[0], bottom + 23, cells[-1]).line(cells[0], end, cells[-1])
        y = bottom + 25
    for x in cells:
        p.vline(x, bottom, end)
    p.text(20, y, "Pine", 9).text(110, y, "12", 9)
    [table] = tables(pdf)
    assert table.rows == rows + [["Pine", "12"]]
    assert table.unplaced == 0


@pytest.mark.parametrize("new_header", [False, True])
def test_a_bold_line_after_a_gap_resumes_the_grid_only_with_a_shared_border(new_header):
    pdf = PdfSpec()
    p = page(pdf)
    cells = [18, 98, 187]
    rows = [["Ash", "8"], ["Elm", "9"]]
    bottom = _side_table(p, cells, 62, rows, ["Entry", "Score"], ruled=True)
    p.text(20, bottom + 19, "Cedar", 9).text(110, bottom + 19, "10", 9)
    if new_header:
        _side_table(p, cells, bottom + 35, [["Larch", "12"]], ["Species", "Count"], ruled=True)
        first, second = tables(pdf)
        assert first.rows == rows
        assert second.columns == ["Species", "Count"]
        assert second.rows == [["Larch", "12"]]
    else:
        p.line(cells[0], bottom + 18, cells[-1]).line(cells[0], bottom + 25, cells[-1])
        p.pieces(bottom + 30, cells).pieces(bottom + 35, cells)
        p.text(20, bottom + 26, "Pine", 9, bold=True).text(110, bottom + 26, "11", 9, bold=True)
        p.text(20, bottom + 31, "Larch", 9).text(110, bottom + 31, "12", 9)
        [table] = tables(pdf)
        assert table.rows == rows + [["Cedar", "10"], ["Pine", "11"], ["Larch", "12"]]


@pytest.mark.parametrize(("drawn", "x", "offset", "group"), [
    (True, 36, 0, True), (False, 36, 0, True), (False, 30, 0, False), (False, 36, 4, False),
])
def test_a_later_column_group_starts_inside_a_column_on_its_own_line(drawn, x, offset, group):
    pdf = PdfSpec()
    p = page(pdf)
    rows = [["1", "Ash", "5"], ["2", "Birch", "8"], ["", "", ""], ["3", "Elm", "6"], ["4", "Fern", "7"]]
    names = ["Place", "Member", "Units"]
    if drawn:
        _side_table(p, [18, 34, 82, 112], 62, rows, names)
    else:
        body_table(p, list(zip((20, 36, 84), names)), rows, top=63, pitch=5)
    p.text(x, 78 + offset, "Vela", 9, bold=True)
    [table] = tables(pdf)
    if group:
        assert table.groups == (2,)
        assert table.rows == rows[:2] + [["Vela", "", ""]] + rows[3:]
    else:
        assert table.groups == ()
        assert table.rows == rows[:2]


@pytest.mark.parametrize(("first_top", "second_top"), [(83, 115), (103, 128)])
def test_distant_rows_do_not_establish_a_later_column_group(first_top, second_top):
    """"Summary" starts inside the Member column, 4 mm right of where its cells start: set at a cell's start
    directly under the row, it would go on with the table (_continued)."""
    pdf = PdfSpec()
    p = page(pdf)
    positions = (20, 36, 84)
    rows = [["1", "Ash", "5"], ["2", "Birch", "8"]]
    body_table(p, list(zip(positions, ("Place", "Member", "Units"))), rows, top=63, pitch=5)
    p.text(40, 78, "Summary", 9, bold=True)
    for x, word in zip(positions, ("Year", "Winter", "24")):
        p.text(x, first_top, word, 9)
    for x, word in zip(positions, ("Terms", "Open", "2026")):
        p.text(x, second_top, word, 9)
    [table] = tables(pdf)
    assert table.rows == rows
    assert table.groups == ()


@pytest.mark.parametrize(("left_rows", "row_borders"), [(LEFT_ROWS, False), (LEFT_ROWS[:1], False),
                                                       (LEFT_ROWS[:1], True)])
def test_a_row_of_one_segment_in_a_side_table_is_no_running_text(left_rows, row_borders):
    """The right table's cells set 1.9 mm apart, so that each of its rows is one segment wider than NOTE_WIDTH of the
    table, while the left table's rows share its lines: no running text, which runs alone on its line (rules 4 and 8),
    so the right table keeps its three rows, each line read in its first column (rule 5: a line of one segment)."""
    pdf = PdfSpec()
    p = page(pdf)
    _side_table(p, LEFT_CELLS, 62.0, left_rows, ruled=row_borders)
    bottom = _side_table(p, DENSE, 62.0, DENSE_ROWS, ["Team", "North", "South", "West"], ruled=row_borders)
    if row_borders:
        # Draw each outer side in a separate piece per row.
        del p.ops[-2:]
        for x in (DENSE[0], DENSE[-1]):
            for y in range(62, int(bottom), 5):
                p.vline(x, y, y + 5)
    left, right = tables(pdf)
    assert left.rows == left_rows
    assert [row[0] for row in right.rows] == [" ".join(row) for row in DENSE_ROWS]


@pytest.mark.parametrize("under", ["remark", "box", "table"])
def test_what_follows_tables_set_beside_one_another_is_read_across_the_page(under):
    """Under the two tables of the first test: a remark in plain type set over the whole gap (a segment crossing it);
    a box drawn across the page, a line of text inside it set left of the gap (under a border drawn across it); or a
    table read from its words, its headings and rows beside the gap (a header row with words on two sides,
    over no other band of tables set beside one another). The sides end there (rule 8): the remark is in no table, the boxed
    line in none, and the table under them is one table, read across the page."""
    pdf = PdfSpec()
    p = page(pdf)
    bottom = max(_side_table(p, LEFT_CELLS, 62.0, LEFT_ROWS), _side_table(p, RIGHT_CELLS, 62.0, RIGHT_ROWS))
    found = [(ABREAST, LEFT_ROWS, 0), (ABREAST, RIGHT_ROWS, 0)]
    if under == "remark":
        p.text(88.0, bottom + 3.0, "see the notes", 9)
    elif under == "box":
        p.line(18, bottom + 3.0, 188).line(18, bottom + 10.0, 188).vline(18, bottom + 3.0, bottom + 10.0)
        p.vline(188, bottom + 3.0, bottom + 10.0).text(20, bottom + 5.0, "Seeded by last season", 9)
    else:
        heads = [(20, "Place"), (40, "Club"), (120, "Total"), (150, "Remark")]
        body = [["1", "Alder Club", "30", "fine"], ["2", "Birch Club", "28", "late"]]
        body_table(p, heads, body, top=bottom + 8.0)
        found.append(([name for _, name in heads], body, 0))
    assert [(t.columns, t.rows, t.unplaced) for t in tables(pdf)] == found


@pytest.mark.parametrize("offsets", [(0,), (0, 84)])
@pytest.mark.parametrize("subheadings", [True, False])
def test_a_drawn_subheading_band_can_have_plain_text(offsets, subheadings):
    pdf = PdfSpec()
    p = page(pdf)
    for offset in offsets:
        x0, x1, x2, x3 = (offset + x for x in (18, 48, 72, 96))
        p.pieces(60, [x0, x1, x3])
        for y in (65, 70, 75, 80):
            p.pieces(y, [x0, x1, x2, x3])
        p.text(x0 + 2, 61, "Roster", 9, bold=True).text(x1 + 2, 61, "Attempts", 9, bold=True)
        if subheadings:
            p.text(x0 + 2, 66, "Coach", 9).text(x1 + 2, 66, "Made", 9, bold=True).text(x2 + 2, 66, "Missed", 9)
        else:
            p.text(x0 + 2, 66, "Alder", 9).text(x1 + 2, 66, "1", 9).text(x2 + 2, 66, "0", 9)
        p.text(x0 + 2, 71, "Ash", 9).text(x1 + 2, 71, "2", 9).text(x2 + 2, 71, "1", 9)
        p.text(x0 + 2, 76, "Birch", 9).text(x1 + 2, 76, "4", 9).text(x2 + 2, 76, "0", 9)
    if subheadings:
        expected = (["Roster Coach", "Attempts Made", "Attempts Missed"], [["Ash", "2", "1"], ["Birch", "4", "0"]])
    else:
        expected = (["Roster", "Attempts"], [["Alder", "1 0"], ["Ash", "2 1"], ["Birch", "4 0"]])
    assert [(t.columns, t.rows) for t in tables(pdf)] == [expected] * len(offsets)


def test_a_mixed_first_data_row_below_drawn_subheadings_stays_a_row():
    pdf = PdfSpec()
    p = page(pdf)
    _laned(p)
    p.text(82, 68.5, "Reserve", 9, bold=True)
    [table] = tables(pdf)
    assert table.columns == ["Lot", "Side X Tag", "Side X Name", "Side Y Tag", "Side Y Name"]
    assert table.rows[0] == ["1", "11", "Alpha Partner Reserve", "12", "Bravo Partner"]


def test_a_tight_line_of_mixed_drawn_subheadings_is_split_by_cell():
    pdf = PdfSpec()
    p = page(pdf)
    p.pieces(60, [18, 28, 64])
    for y in (65, 70, 75, 80):
        p.pieces(y, [18, 28, 38, 64])
    p.text(20, 61, "No", 9, bold=True).text(30, 61, "Attempts", 9, bold=True)
    p.text(19.5, 66, "Mark", 9).text(29.5, 66, "Made", 9, bold=True).text(39.5, 66, "Missed", 9)
    p.text(20, 71, "1", 9).text(30, 71, "2", 9).text(44, 71, "3", 9)
    p.text(20, 76, "2", 9).text(30, 76, "1", 9).text(44, 76, "4", 9)
    [table] = tables(pdf)
    assert table.columns == ["No Mark", "Attempts Made", "Attempts Missed"]
    assert table.rows == [["1", "2", "3"], ["2", "1", "4"]]


def test_plain_words_share_the_drawn_heading_band():
    pdf = PdfSpec()
    p = page(pdf)
    cells = [18, 42, 90]
    p.pieces(60, cells).pieces(70, cells)
    for x in cells:
        p.vline(x, 60, 70)
    p.text(20, 61, "Team", 9, bold=True).text(44, 61, "Attempt", 9, bold=True)
    p.text(20, 66, "Name", 9).text(44, 66, "Type", 9)
    p.text(20, 71, "Ash", 9).text(44, 71, "Short", 9)
    p.text(20, 76, "Birch", 9).text(44, 76, "Long", 9)
    [table] = tables(pdf)
    assert table.columns == ["Team Name", "Attempt Type"], (table.columns, table.rows)
    assert table.rows == [["Ash", "Short"], ["Birch", "Long"]], table.rows


def test_a_narrow_upper_band_labels_the_columns_beneath_it():
    pdf = PdfSpec()
    p = page(pdf)
    top_cells = [45, 66, 88, 106]
    full_cells = [18, *top_cells, 126]
    p.pieces(60, top_cells).pieces(70, full_cells).pieces(75, full_cells)
    for x in top_cells:
        p.vline(x, 60, 70)
    for x in full_cells:
        p.vline(x, 70, 75)
    for x, name, value in ((47, "East", "Low"), (68, "West", "Mid"), (90, "North", "High")):
        p.text(x, 61, name, 9, bold=True).text(x, 66, value, 9)
    p.text(20, 71, "Team", 9, bold=True).text(108, 71, "Total", 9, bold=True)
    for y, row in ((76, ["Ash", "3", "4", "5", "12"]), (81, ["Birch", "2", "3", "4", "9"])):
        for x, value in zip((20, 47, 68, 90, 108), row):
            p.text(x, y, value, 9)
    read = tables(pdf)
    assert [table.columns for table in read] == [["Team", "East Low", "West Mid", "North High", "Total"]], [
        table.columns for table in tables
    ]
    assert read[0].rows == [["Ash", "3", "4", "5", "12"], ["Birch", "2", "3", "4", "9"]]


def test_three_touching_header_levels_name_their_subdivisions():
    pdf = PdfSpec()
    p = page(pdf)
    upper = [18, 40, 126]
    middle = [18, 40, 84, 126]
    lowest = [18, 40, 62, 84, 105, 126]
    p.pieces(60, upper).pieces(66, middle).pieces(72, lowest).pieces(78, lowest)
    for y, cells in ((60, upper), (66, middle), (72, lowest)):
        for x in cells:
            p.vline(x, y, y + 6)
    for y, columns in (
        (61, [(20, "Team"), (42, "Scores")]),
        (67, [(20, "Name"), (42, "Round A"), (86, "Round B")]),
        (73, [(20, "ID"), (42, "Count"), (64, "Rate"), (86, "Count"), (107, "Rate")]),
    ):
        for x, name in columns:
            p.text(x, y, name, 9, bold=True)
    for y, row in ((79, ["Ash", "3", "4", "5", "12"]), (84, ["Birch", "2", "3", "4", "9"])):
        for x, value in zip((20, 42, 64, 86, 107), row):
            p.text(x, y, value, 9)
    read = tables(pdf)
    columns = ["Team Name ID", "Scores Round A Count", "Scores Round A Rate",
               "Scores Round B Count", "Scores Round B Rate"]
    assert [t.columns for t in read] == [columns], [t.columns for t in read]
    assert read[0].rows == [["Ash", "3", "4", "5", "12"], ["Birch", "2", "3", "4", "9"]]


def test_plain_subheadings_stop_before_the_body_frame_resumes():
    pdf = PdfSpec()
    p = page(pdf)
    cells = [18, 48, 78, 108]
    for y in (60, 65, 70, 75, 80, 85):
        p.pieces(y, cells)
    for x in cells:
        p.vline(x, 60, 65).vline(x, 65, 70).vline(x, 75, 85)
    for x, title, unit in ((33, "First", "High"), (63, "Second", "Low"), (93, "Total", "Points")):
        p.text(x, 61, title, 9, bold=True, align="centre").text(x, 66, unit, 9, align="centre")
    for y, row in ((76, ["1", "4", "5"]), (81, ["2", "6", "8"])):
        for x, value in zip((33, 63, 93), row):
            p.text(x, y, value, 9, align="centre")
    read = tables(pdf)
    assert [t.columns for t in read] == [["First High", "Second Low", "Total Points"]], [
        t.columns for t in tables
    ]
    assert read[0].rows == [["1", "4", "5"], ["2", "6", "8"]]


@pytest.mark.parametrize(("wrapped", "right"), [(False, None), (True, None), (False, "empty"), (False, "status")])
def test_touching_drawn_panels_are_read_separately(wrapped, right):
    pdf = PdfSpec()
    p = page(pdf)
    sides = [18, 96, 174]
    p.pieces(60, sides).pieces(102, sides)
    for y in (67, 79, 85, 91):
        for x in sides:
            p.line(x - 0.1, y, x + 0.1)
    for x in sides:
        p.vline(x, 60, 102)
    groups = [[["Ash", "3"], ["Birch", "4"]], [["Elm", "6"], ["Fir", "2"]]]
    for k, (left, name, rows) in enumerate(zip(sides, ("North", "South"), groups)):
        p.text(left + 20, 61, name, 9, bold=True)
        p.image(left + 2, 63, left + 13, 97)
        p.text(left + 20, 68, "Name", 9, bold=True).text(left + 55, 68, "Rate" if wrapped else "Score", 9, bold=True)
        if wrapped:
            p.text(left + 48, 72, "Per Month", 9, bold=True)
        if k == 1 and right == "status":
            p.text(left + 20, 83, "No records", 9, bold=True)
        elif k == 0 or right is None:
            for y, row in zip((80, 86), rows):
                p.text(left + 20, y, row[0], 9).text(left + 55, y, row[1], 9)
        p.text(left + 20, 94, "Panel totals", 9, bold=True)
    columns = ["Name", "Rate Per Month" if wrapped else "Score"]
    expected = [(columns, groups[0])]
    if right is None:
        expected.append((columns, groups[1]))
    elif right == "status":
        expected.append((columns, [["No records", ""]]))
    read = tables(pdf)
    assert [(t.columns, t.rows) for t in read] == expected, [(t.columns, t.rows) for t in read]


def _outer_column_header(p, left=18, right=170):
    p.pieces(62, [left, 110, right]).pieces(67, [left, 110, right])
    p.text(left + 2, 63, "Item", 9, bold=True).text(115, 63, "Points", 9, bold=True)


def test_a_mark_just_beyond_the_drawn_table_joins_its_outer_column():
    pdf = PdfSpec()
    p = page(pdf)
    _outer_column_header(p)
    p.text(20, 69, "Elm", 9).text(115, 69, "8", 9)
    p.text(20, 74, "Ash", 9).text(115, 74, "9", 9).text(173, 74, "Q", 9)
    [table] = tables(pdf)
    assert table.columns == ["Item", "Points"]
    assert table.rows == [["Elm", "8"], ["Ash", "9 Q"]]
    assert table.unplaced == 0


def test_wider_row_ruling_places_words_far_left_of_the_header():
    pdf = PdfSpec()
    p = page(pdf)
    _outer_column_header(p, left=95)
    p.pieces(67, [18, 95])
    for y in [72, 77]:
        p.pieces(y, [18, 95, 110, 170])
    p.text(20, 68, "Oak branch", 9).text(115, 68, "8", 9)
    p.text(20, 73, "Ash stone", 9).text(115, 73, "9", 9)
    [table] = tables(pdf)
    assert table.columns == ["Item", "Points"]
    assert table.rows == [["Oak branch", "8"], ["Ash stone", "9"]]
    assert table.unplaced == 0


@pytest.mark.parametrize("near", [False, True])
def test_a_mark_in_a_detached_box_stays_outside_the_drawn_table(near):
    pdf = PdfSpec()
    p = page(pdf)
    _outer_column_header(p)
    p.text(20, 68, "Oak", 9).text(115, 68, "8", 9)
    x = 173 if near else 189
    p.rect(x - 1, 72, x + 10, 83)
    p.text(20, 74, "Ash", 9).text(115, 74, "9", 9).text(x, 74, "Q", 9)
    [table] = tables(pdf)
    assert table.rows == [["Oak", "8"]]
    assert table.unplaced == 1


def test_a_far_mark_with_no_wider_row_ruling_stays_outside_the_drawn_table():
    pdf = PdfSpec()
    p = page(pdf)
    _outer_column_header(p)
    p.text(20, 68, "Oak", 9).text(115, 68, "8", 9)
    p.text(20, 74, "Ash", 9).text(115, 74, "9", 9).text(200, 74, "Q", 9)
    [table] = tables(pdf)
    assert table.rows == [["Oak", "8"]]
    assert table.unplaced == 1


def test_wider_ruling_alone_does_not_pull_in_a_wholly_outside_line():
    pdf = PdfSpec()
    p = page(pdf)
    _outer_column_header(p, left=95)
    p.pieces(67, [18, 95])
    for y in [72, 77]:
        p.pieces(y, [18, 95, 110, 170])
    p.text(98, 68, "Oak", 9).text(115, 68, "8", 9)
    p.text(20, 73, "Side panel", 9)
    [table] = tables(pdf)
    assert table.rows == [["Oak", "8"]]
    assert table.unplaced == 1


@pytest.mark.parametrize("two_marks", [False, True])
def test_a_raised_mark_joins_its_base_on_the_table_line(two_marks):
    pdf = PdfSpec()
    p = page(pdf)
    body_table(p, [(20, "Entry"), (110, "Score")], [], top=62)
    p.text(20, 70, "1", 10)
    p.text(20 + text_width_mm("1", 10) - 0.025, 69.75, "st", 6.5)
    p.text(24.6, 70, "Fern", 10).text(110, 70, "9", 10)
    if two_marks:
        p.text(110 + text_width_mm("9", 10) + 0.015, 70.02, "b", 6.5)
    [table] = tables(pdf)
    assert table.rows == [["1 st Fern", "9 b" if two_marks else "9"]]
    assert table.unplaced == 0


def test_a_raised_mark_does_not_create_a_column_in_a_bold_title():
    pdf = PdfSpec()
    p = page(pdf)
    p.text(20, 63, "1", 10, bold=True)
    right = 20 + text_width_mm("1", 10)
    p.text(right - 0.025, 62.75, "st", 6.5, bold=True).text(right + 2, 63, "Round", 10, bold=True)
    p.text(22, 69, "Fern", 9)
    [title, row] = _body_lines(read_pdf(pdf.build()).pages[0], None)[-2:]
    assert title.bold
    assert len(title.segments) == 1
    assert not row.bold
    assert tables(pdf) == []


def test_aligned_bold_total_followed_by_repeated_raised_cells():
    pdf = PdfSpec()
    page = report_page(pdf, body = False)
    columns = [(20, 'Rank'), (45, 'Name'), (93, 'Score'), (119, 'Min.'), (143, 'Max.')]
    cuts = [18, 42, 90, 111, 137, 167]
    page.pieces(58.5, cuts).pieces(64.5, cuts)
    first = [['1', 'Alpha Partner', '42', '20', '27'], ['2', 'Bravo Partner', '40', '19', '28']]
    total = ['', 'Total', '82', '', '']
    body_table(page, columns, first+[[Cell(c, bold=True) if c else '' for c in total]], pitch=5.6)
    later = [['3', 'Charlie Partner', '38', '16', '25'], ['4', 'Delta Partner', '35', '15', '30']]
    for y, row in zip((82.4, 88.0), later):
        for (x, _), value in zip(columns, row):
            page.text(x, y - 1.6 if x >= 119 else y, value, 9)
    assert [(t.columns, t.rows) for t in tables(pdf)] == [([name for _, name in columns], first + [total] + later)], [(t.columns, t.rows) for t in tables(pdf)]


def test_stable_unheaded_stubs_share_the_first_text_column():
    pdf = PdfSpec()
    page = report_page(pdf, body = False)
    for x, word in [(68, 'Mon'), (94, 'Tue'), (120, 'Total')]:
        page.text(x, 60, word, 9, bold=True, align='right')
    rows = [['Below goal', '8', '7', '15'], ['At the goal', '2', '4', '6'], ['Over the goal', '5', '4', '9']]
    for y, row in zip((66, 71, 76), rows):
        page.text(15, y, row[0], 9, bold=True)
        for x, number in zip((68, 94, 120), row[1:]):
            page.text(x, y, number, 9, align='right')
    assert [(t.columns, t.rows) for t in tables(pdf)]== [(['Mon', 'Tue', 'Total'],
            [['Below goal 8', '7', '15'], ['At the goal 2', '4', '6'], ['Over the goal 5', '4', '9']])], [(t.columns, t.rows) for t in tables(pdf)]


def test_option_lists_before_drawn_heading_do_not_leave_an_empty_table():
    pdf = PdfSpec()
    page = report_page(pdf, body = False, updated = None)
    for x, word in [(51, 'Central Hall'), (91, 'Monday'), (138, 'Session 4')]:
        page.text(x, 48, word, 9, bold=True)
    page.text(15, 60, 'Setup:', 9, bold=True).text(31, 60, 'Indoor', 9).text(57, 60, 'Outdoor', 9)
    page.text(15, 68, 'Slot', 9, bold=True).text(24, 68, ':', 9)
    page.text(36, 68, '1', 9).text(51, 68, '2', 9).text(76, 68, '3', 9)
    rows = [['1', 'Alpha Partner', '42'], ['2', 'Bravo Partner', '40']]
    body_table(page, [(20, "Rank"), (45, "Name"), (93, "Score")], rows, top=80, pitch=5)
    page.pieces(78.5, [18, 42, 90, 150]).pieces(84.5, [18, 42, 90, 150])
    assert [(t.columns, t.rows) for t in tables(pdf)]== [(['Rank', 'Name', 'Score'], rows)], [(t.columns, t.rows) for t in tables(pdf)]


def test_a_repeated_drawn_heading_starts_a_table_at_a_shared_border():
    pdf = PdfSpec()
    page = report_page(pdf, body = False)
    cuts = [18, 42, 104, 134, 165]
    rows = [['1', 'Alpha Partner', '42', '80'], ['2', 'Bravo Partner', '40', '76']]
    first = [(20, 'Rank'), (47, 'Name'), (108, 'Score'), (139, 'Total')]
    second = [(20, 'Seed'), *first[1:]]
    body_table(page, first, rows, pitch=5)
    body_table(page, second, rows, top=75, pitch=5)
    for y in (58.5, 64.5, 69.5, 74.5, 79.5, 84.5, 89.5):
        page.pieces(y, cuts)
    for x in cuts:
        page.vline(x, 58.5, 74.5).vline(x, 74.5, 89.5)
    assert [(t.columns, t.rows) for t in tables(pdf)]== [([n for _, n in first], rows), ([n for _, n in second], rows)], [(t.columns, t.rows) for t in tables(pdf)]


def _stub_table(*, stub=True, wrapped=True):
    pdf = PdfSpec()
    p = page(pdf)
    upper = [88, 124, 160]
    lower = [88, 106, 124, 142, 160]
    body = [24] + lower if stub else lower
    p.pieces(80, upper).pieces(90, lower).pieces(95, body)
    for position in (106, 142):
        p.text(position, 81, {106: "Birch", 142: "Maple"}[position], 8, align="centre")
        if wrapped:
            p.text(position, 85, {106: "Vale", 142: "Ridge"}[position], 8, align="centre")
    for i, x in enumerate((97, 115, 133, 151)):
        p.text(x, 91, "Mean" if i % 2 == 0 else "Peak", 8, align="centre")
    for i, (y, label) in enumerate(((96, "Timber"), (101, "Seedlings"), (106, "Cuttings"))):
        if stub:
            p.text(26, y, label, 8)
        for j, x in enumerate((97, 115, 133, 151)):
            p.text(x, y, str(10 * (i + 1) + j), 8, align="centre")
        p.pieces(y + 4, body)
    p.vline(body[0], 95, 110).vline(160, 80, 110)
    p.text(26, 130, "Standalone information", 9)
    return pdf


def _centred_preamble(*, paired=True):
    pdf = PdfSpec()
    p = page(pdf)
    p.text(105, 58, "Spring Meet", 11, bold=True, align="centre")
    p.text(105, 63, "Final Stage", 11, bold=True, align="centre")
    p.text(20, 69, "Cedar Hall", 10, bold=True).text(63, 69, "First Day", 10, bold=True)
    p.text(112, 69, "Open 10:10", 10, bold=True).text(190, 69, "Close 12:10", 10, bold=True, align="right")
    p.text(105, 78, "Fern and Fox", 10, align="centre")
    p.text(105, 83, "10 to 12", 10, bold=True, align="centre")
    p.text(25, 93, "Field: Alder" if paired else "Field Alder", 9)
    p.text(145, 93, "Delivery: North" if paired else "Delivery North", 9)
    _side_table(p, [24, 88, 160], 98, [["Fern", "8"]], ["Entry", "Score"], ruled=True)
    return pdf


def _point_strip(*, shared_slot=False):
    pdf = PdfSpec()
    p = page(pdf)
    cells = [16, 22, 48, 52, 56, 60, 64, 68, 72]
    p.pieces(100, cells).pieces(105, cells[1:]).pieces(110, cells)
    p.line(16, 105, 16.15)
    p.vline(16, 100, 110).vline(72, 100, 110)
    p.text(24, 101, "Fir", 9, bold=True)
    p.text(18, 103.5, "1", 7)
    p.text(24, 106, "Oak", 9)
    for k, x in enumerate((49, 53, 57, 61, 65, 69)):
        high = k % 2 == 0
        p.text(x, 101 if high else 106, str(k), 9, bold=high)
    if shared_slot:
        p.text(49, 106, "8", 9)
    return pdf


def _companion_list(*, aligned=True):
    pdf = PdfSpec()
    p = page(pdf)
    cuts = [18, 40, 105, 140, 165]
    p.pieces(80, cuts).pieces(85, cuts)
    p.vline(18, 80, 85).vline(165, 80, 85)
    for x, heading in zip((20, 42, 107, 142), ("Place", "Entry", "Code", "Score")):
        p.text(x, 81, heading, 9, bold=True)
    for y, names, values, bold in (
        (87, ("Ash", "Birch"), ("1", "AA", "12"), True),
        (95.6, ("Cedar", "Dale"), ("2", "BB", "11"), True),
        (111.4, ("Elm", "Fern"), ("3", "CC", "10"), False),
        (120, ("Grove", "Holt"), ("4", "XX", "9"), False),
    ):
        for x, text in zip((20, 42, 107, 142), (values[0], names[0], values[1], values[2])):
            p.text(x, y, text, 9, bold=bold)
        p.text(42 if aligned else 45, y + 4.3, names[1], 9, bold=bold)
    p.text(44, 107.2, "Earlier entries", 9, bold=True)
    _side_table(p, [18, 70, 165], 145, [["Pear", "4"]], ["Species", "Count"], ruled=True)
    return pdf


def test_the_label_stub_before_a_drawn_heading_joins_its_first_column():
    [table] = tables(_stub_table())
    assert table.columns == ["Birch Vale Mean", "Birch Vale Peak", "Maple Ridge Mean", "Maple Ridge Peak"]
    assert table.rows == [["Timber 10", "11", "12", "13"], ["Seedlings 20", "21", "22", "23"],
                          ["Cuttings 30", "31", "32", "33"]]
    assert table.unplaced == 0
    assert tables(_stub_table(stub=False)) == []


def test_centered_preamble_before_paired_fields_leaves_only_the_drawn_table():
    [table] = tables(_centred_preamble())
    assert table.columns == ["Entry", "Score"]
    assert table.rows == [["Fern", "8"]]


def test_a_point_strip_with_complementary_slots_has_no_table_header():
    assert tables(_point_strip()) == []
    assert tables(_point_strip(shared_slot=True))


def test_aligned_companions_follow_their_bold_records():
    first, last = tables(_companion_list())
    assert first.columns == ["Place", "Entry", "Code", "Score"]
    assert first.rows[:5] == [["1", "Ash", "AA", "12"], ["", "Birch", "", ""],
                               ["2", "Cedar", "BB", "11"], ["", "Dale", "", ""],
                               ["Earlier entries", "", "", ""]]
    assert first.groups == (4,)
    assert len(first.rows) == 9
    assert last.columns == ["Species", "Count"]
    assert last.rows == [["Pear", "4"]]


def _bold_cell_header(p, x=(18, 48, 78, 110), top=62):
    p.pieces(top, list(x)).pieces(top + 5, list(x))
    for start, label in zip(x, ('Item', 'Code', 'Points')):
        p.text(start + 2, top + 1, label, 9, bold=True)


def test_one_bold_cell_with_separate_printed_neighbour_is_a_row():
    pdf = PdfSpec()
    p = report_page(pdf, body=False)
    _bold_cell_header(p)
    p.text(50, 70, 'Fork', 9, bold=True)
    p.text(20, 71.6, 'Oak', 9).text(80, 71.6, '8', 9)
    p.text(50, 73.2, 'Spoon', 9, bold=True)
    [table] = tables(pdf)
    assert table.columns == ['Item', 'Code', 'Points']
    assert table.rows == [['', 'Fork', ''], ['Oak', '', '8'], ['', 'Spoon', '']]


def test_a_single_bold_cell_in_a_matching_ruled_band_is_a_row():
    pdf = PdfSpec()
    p = report_page(pdf, body=False)
    _bold_cell_header(p)
    p.pieces(71, [18, 48, 78, 110]).pieces(75, [18, 48, 78, 110])
    p.text(50, 71.8, 'Fork', 9, bold=True)
    p.text(20, 79, 'Oak', 9).text(80, 79, '8', 9)
    [table] = tables(pdf)
    assert table.rows == [['', 'Fork', ''], ['Oak', '', '8']]


def test_a_detached_bold_title_still_ends_the_drawn_table():
    pdf = PdfSpec()
    p = report_page(pdf, body=False)
    _bold_cell_header(p)
    p.text(20, 70, 'Elm', 9).text(80, 70, '12', 9)
    p.text(50, 95, 'Second Grid', 9, bold=True)
    _bold_cell_header(p, x=(20, 60, 90, 140), top=105)
    p.text(22, 111, 'Oak', 9).text(92, 111, '8', 9)
    a, b = tables(pdf)
    assert a.rows == [['Elm', '', '12']]
    assert b.rows == [['Oak', '', '8']]


def test_overlapping_text_in_the_same_drawn_cell_proves_no_separate_row():
    pdf = PdfSpec()
    p = report_page(pdf, body=False)
    _bold_cell_header(p)
    p.text(50, 70, 'Fork', 9, bold=True)
    p.text(20, 71.6, 'Oak', 9).text(67, 71.6, '2', 9).text(80, 71.6, '8', 9)
    [table] = tables(pdf)
    assert table.rows == []


def test_a_shorter_centred_fragment_wraps_even_with_an_interleaved_row():
    pdf = PdfSpec()
    p = report_page(pdf, body=False)
    _bold_cell_header(p, x=(18, 48, 78, 130))
    above = 'From all the lines'
    below = 'Total points'
    p.text(104 - text_width_mm(above, 9) / 2, 70, above, 9)
    p.text(20, 71.6, 'Oak', 9).text(50, 71.6, '8', 9)
    p.text(104 - text_width_mm(below, 9) / 2, 73.2, below, 9)
    [table] = tables(pdf)
    assert table.rows == [['', '', above], ['Oak', '8', below]]


def _open_group(p, y, title, values):
    p.pieces(y, [18, 48, 78, 110]).pieces(y + 4, [18, 48, 78, 110])
    p.text(20, y + 0.7, title, 9, bold=True)
    for x, value in zip((20, 50, 80), values):
        p.text(x, y + 4.5, value, 10.5, bold=True)


def test_drawn_groups_below_open_headings_keep_the_same_columns():
    pdf = PdfSpec()
    p = report_page(pdf, body=False)
    for x, text in zip((20, 50, 80), ('Box One', 'Box Two', 'Box Three')):
        p.text(x, 62, text, 9, bold=True)
    _open_group(p, 65.5, 'North section starts here', ('Ash', 'Elm', 'Cedar'))
    p.text(15, 74, '5 Oak', 9).text(50, 74, '9', 9).text(80, 74, '12', 9)
    _open_group(p, 103, 'South section starts here', ('Birch', 'Fir', 'Larch'))
    p.text(15, 112, '6 Pine', 9).text(50, 112, '8', 9).text(80, 112, '13', 9)
    [table] = tables(pdf)
    assert table.columns == ['Box One', 'Box Two', 'Box Three']
    assert table.rows == [
        ['North section starts here', '', ''], ['Ash', 'Elm', 'Cedar'], ['5 Oak', '9', '12'],
        ['South section starts here', '', ''], ['Birch', 'Fir', 'Larch'], ['6 Pine', '8', '13'],
    ]
    assert table.groups == (0, 3)


def test_a_differently_aligned_group_starts_its_own_table():
    pdf = PdfSpec()
    p = report_page(pdf, body=False)
    for x, text in zip((20, 50, 80), ('Box One', 'Box Two', 'Box Three')):
        p.text(x, 62, text, 9, bold=True)
    _open_group(p, 65.5, 'North section starts here', ('Ash', 'Elm', 'Cedar'))
    p.text(20, 74, 'Oak', 9).text(50, 74, '9', 9).text(80, 74, '12', 9)
    p.text(20, 103, 'New Display of Points', 9, bold=True)
    for x, text in zip((30, 60, 90), ('Item', 'Desk', 'Score')):
        p.text(x, 107, text, 9, bold=True)
    p.text(30, 112, 'Pine', 9).text(60, 112, 'Cup', 9).text(90, 112, '13', 9)
    first, second = tables(pdf)
    assert first.columns == ['Box One', 'Box Two', 'Box Three']
    assert second.rows == [['Pine', 'Cup', '13']]


# A table drawn as cells, its body read from its drawn grid (rule 4).

GRID_CELLS = [18, 40, 110, 150]
GRID_NAMES = ["Rank", "Entry", "Score"]


def _grid_table(p, records, *, top: float = 60.0, pitch: float = 4.0, rule_after: bool = True,
                partial: dict[tuple[int, int], list[float]] | None = None, sides: bool = True) -> float:
    """A table of GRID_NAMES drawn as cells between GRID_CELLS: its header band 5 mm high from `top`, then `records`,
    each a list of lines of three cells (bold when a cell is a `Cell` with bold), `pitch` mm apart, 1 mm under the
    border above; a border drawn across after each record (`rule_after`), and, from `partial`, a piece of border
    between the k-th and (k+1)-th line of record r between the ends given; the frame's sides drawn from the band's top
    down to the last border when `sides`. Returns the last border's level."""
    p.pieces(top, GRID_CELLS).pieces(top + 5.0, GRID_CELLS)
    for x in GRID_CELLS[1:-1]:
        p.vline(x, top, top + 5.0)
    for x, name in zip(GRID_CELLS, GRID_NAMES):
        p.text(x + 1.5, top + 1.0, name, 9, bold=True)
    y = top + 5.0
    for r, record in enumerate(records):
        for k, line in enumerate(record):
            for x, cell in zip(GRID_CELLS, line):
                if isinstance(cell, Cell):
                    p.text(x + 1.5, y + 1.0 + pitch * k, cell.text, 9, bold=cell.bold)
                elif cell:
                    p.text(x + 1.5, y + 1.0 + pitch * k, cell, 9)
            if partial and (r, k) in partial:
                p.pieces(y + 1.0 + pitch * k + 3.6, partial[r, k])
        y += pitch * len(record) + 0.6
        if rule_after or r == len(records) - 1:
            p.pieces(y, GRID_CELLS)
    if sides:
        p.vline(GRID_CELLS[0], top, y).vline(GRID_CELLS[-1], top, y)
    return y


def test_records_ruled_on_one_three_and_six_lines_are_one_row_each():
    """Records ruled off from each other, of one, three and six printed lines, their later lines in column two:
    the borders part the lines into records of fewer than RECORD_LINES lines on average, so the table rules its
    records, and each record is one row, its lines joined in their columns. At 11686a3 the six-line record,
    taller than four type sizes, was six rows."""
    pdf = PdfSpec()
    _grid_table(page(pdf), [
        [["1", "Amber Fox", "10"]],
        [["2", "Basil Crane", "11"], ["", "Clove Stream", ""], ["", "Dill Harbour", ""]],
        [["3", "Elder Moss", "12"], ["", "Fennel", ""], ["", "Ginger", ""], ["", "Hazel", ""], ["", "Iris", ""],
         ["", "Juniper", ""]],
    ])
    [table] = tables(pdf)
    assert table.columns == GRID_NAMES
    assert table.rows == [["1", "Amber Fox", "10"], ["2", "Basil Crane Clove Stream Dill Harbour", "11"],
                          ["3", "Elder Moss Fennel Ginger Hazel Iris Juniper", "12"]]


def test_a_frame_ruled_in_sections_of_many_lines_keeps_each_line_a_row():
    """A frame whose borders part sections of six full lines each: more than RECORD_LINES lines a part on average, so
    the borders part sections of records, and each line is a row."""
    pdf = PdfSpec()
    section = [[str(k), f"Entry {name}", str(10 + k)] for k, name in enumerate("ABCDEF", 1)]
    _grid_table(page(pdf), [section, section])
    [table] = tables(pdf)
    assert table.rows == section + section


@pytest.mark.parametrize("ends", [(111.0, 116.0), (110.3, 149.5)])
def test_a_closed_box_around_one_value_is_a_mark_and_parts_no_lines(ends):
    """Records of two lines, a value of each second line drawn in a closed box narrower than its cell, by much or by
    less than SNAP on each side (a bogey's square in a narrow cell): the box is a mark, no border, so each record
    stays one row. At 11686a3 its top, drawn over the value between the two lines, parted them."""
    pdf = PdfSpec()
    p = page(pdf)
    _grid_table(p, [[["1", "Amber Fox", "10"], ["", "Bay Cove", "7"]],
                    [["2", "Cedar Wren", "11"], ["", "Dale Moor", "8"]],
                    [["3", "Elm Ridge", "12"], ["", "Fern Gully", "9"]]], pitch=5.0)
    for r in range(3):
        y = 65.0 + 10.6 * r + 1.0 + 5.0
        p.rect(ends[0], y - 0.4, ends[1], y + 3.6)
    [table] = tables(pdf)
    assert table.rows == [["1", "Amber Fox Bay Cove", "10 7"], ["2", "Cedar Wren Dale Moor", "11 8"],
                          ["3", "Elm Ridge Fern Gully", "12 9"]]


def test_text_30_mm_under_a_ruled_grid_is_no_row_of_it():
    """A ruled grid, then 30 mm under its last border a line in a box of two cells of its own, narrower than the grid:
    the grid rules its records and its frame does not resume, so the line ends the table. At 11686a3 a line drawn in
    a band of its own was read as a row."""
    pdf = PdfSpec()
    p = page(pdf)
    bottom = _grid_table(p, [[["1", "Amber Fox", "10"]], [["2", "Basil Crane", "11"]]])
    p.pieces(bottom + 29.0, [19.0, 100.0, 130.0]).pieces(bottom + 35.0, [19.0, 100.0, 130.0])
    for x in (19.0, 100.0, 130.0):
        p.vline(x, bottom + 29.0, bottom + 35.0)
    p.text(20.0, bottom + 30.0, "Cedar Ridge", 9).text(112.0, bottom + 30.0, "14", 9)
    [table] = tables(pdf)
    assert table.rows == [["1", "Amber Fox", "10"], ["2", "Basil Crane", "11"]]


def test_a_bold_label_of_one_segment_inside_a_ruled_record_is_part_of_it():
    """A bold label of one segment set in column one on a record's second line, a name under it: inside the
    grid of a table that rules its records, every line is a row, whatever its weight and segments, and the record's
    lines are one row. At 11686a3 the bold line ended the table."""
    pdf = PdfSpec()
    _grid_table(page(pdf), [[["1", "Amber Fox", "10"], [Cell("Reserve", bold=True), "", ""], ["", "Birch Lane", ""]],
                            [["2", "Cedar Wren", "11"]]])
    [table] = tables(pdf)
    assert table.rows == [["1 Reserve", "Amber Fox Birch Lane", "10"], ["2", "Cedar Wren", "11"]]


def test_a_partial_rule_under_some_cells_parts_the_lines_it_lies_over():
    """Records of four lines, a piece of border drawn under the third column only, between lines two and three and
    between lines three and four, over the values of lines three and four: it parts those lines, lines one and
    two staying one row. At 11686a3 the record, taller than four type sizes, was read line by line."""
    pdf = PdfSpec()
    record = [["1", "Amber Fox", "10"], ["", "Bay Cove", ""], ["", "Cliff Path", "9"], ["", "Dune Walk", "8"]]
    other = [["2", "Elm Ridge", "11"], ["", "Fern Gully", ""], ["", "Glen Brook", "7"], ["", "Heath End", "6"]]
    _grid_table(page(pdf), [record, other],
                partial={(r, k): GRID_CELLS[2:] for r in range(2) for k in (1, 2)})
    [table] = tables(pdf)
    assert table.rows == [["1", "Amber Fox Bay Cove", "10"], ["", "Cliff Path", "9"], ["", "Dune Walk", "8"],
                          ["2", "Elm Ridge Fern Gully", "11"], ["", "Glen Brook", "7"], ["", "Heath End", "6"]]


def test_a_cell_set_across_a_partial_rule_belongs_to_the_line_above_it():
    """Two lines a record, a piece of border drawn between them under the second and third columns, and a name in the
    first column centred across that piece: the name lies on neither side of a border that does not run over it, so
    it joins the top line, and the second line is a row of its own."""
    pdf = PdfSpec()
    p = page(pdf)
    _grid_table(p, [[["", "For", "10"], ["", "Against", "12"]], [["", "For", "9"], ["", "Against", "13"]]],
                partial={(r, 0): GRID_CELLS[1:] for r in range(2)})
    for r, name in enumerate(("Ash", "Elm")):
        p.text(19.5, 65.0 + 8.6 * r + 3.0, name, 9)
    [table] = tables(pdf)
    assert table.rows == [["Ash", "For", "10"], ["", "Against", "12"], ["Elm", "For", "9"], ["", "Against", "13"]]


@pytest.mark.parametrize("fill", ["values", "none", "stripes", "tall", "first value"])
def test_labels_beside_cells_filled_to_show_values_and_ruled_line_by_line_stay_rows(fill):
    """A record whose third column is ruled under each of its lines, its two lower lines holding a label in the second
    column and no word in the third. Where the third column's cells beside the labels are filled to show a value (a
    value drawn, not printed), each rule runs over a value of the lines it parts, so each label is a row. Where they
    are empty, or the lines are shaded in stripes across two columns, or one fill as tall as both lines covers
    the third column beside them, or only the first line's value is set on a filled cell, no rule between the labels
    runs over a value of either, and the two labels are one line (by the rule's letter), parted from the line above by the
    rule under its value."""
    pdf = PdfSpec()
    p = page(pdf)
    _grid_table(p, [[["1", "Amber Fox", "10"], ["", "Upper", ""], ["", "Lower", ""]],
                    [["2", "Basil Crane", "11"], ["", "Upper", ""], ["", "Lower", ""]]],
                partial={(r, k): GRID_CELLS[2:] for r in range(2) for k in (0, 1)})
    for r in range(2):
        y = 65.0 + 12.6 * r
        for k in (1, 2):
            if fill == "values":
                p.fill(110.0, y + 0.6 + 4.0 * k, 150.0, y + 4.6 + 4.0 * k, grey=0.7)
            elif fill == "stripes":
                p.fill(80.0, y + 0.6 + 4.0 * k, 150.0, y + 4.6 + 4.0 * k, grey=0.9)
        if fill == "tall":
            p.fill(110.0, y + 4.6, 150.0, y + 12.6, grey=0.7)
        elif fill == "first value":
            p.fill(110.0, y + 0.2, 150.0, y + 4.6, grey=0.7)
    [table] = tables(pdf)
    if fill == "values":
        assert table.rows == [["1", "Amber Fox", "10"], ["", "Upper", ""], ["", "Lower", ""],
                              ["2", "Basil Crane", "11"], ["", "Upper", ""], ["", "Lower", ""]]
    else:
        assert table.rows == [["1", "Amber Fox", "10"], ["", "Upper Lower", ""],
                              ["2", "Basil Crane", "11"], ["", "Upper Lower", ""]]


def test_a_rule_striking_a_word_out_is_no_border():
    """Records of two lines, the second struck out, a stroke set from its first word across the middle half of its
    height: the stroke is no border, so each record stays one row. At 11686a3 it parted the two lines."""
    pdf = PdfSpec()
    p = page(pdf)
    _grid_table(p, [[["1", "Amber Fox", "10"], ["", "Bay Cove", ""]], [["2", "Cedar Wren", "11"], ["", "Dale Moor", ""]]])
    for r in range(2):
        y = 65.0 + 8.6 * r + 1.0 + 4.0 + 1.2
        p.line(41.5, y, 41.5 + text_width_mm("Bay Cove", 9))
    [table] = tables(pdf)
    assert table.rows == [["1", "Amber Fox Bay Cove", "10"], ["2", "Cedar Wren Dale Moor", "11"]]


ONE_LINE_RECORDS = [[["1", "Amber Fox", "10"]], [["2", "Basil Crane", "11"]], [["3", "Cedar Wren", "12"]]]
ONE_LINE_ROWS = [record[0] for record in ONE_LINE_RECORDS]


def test_a_partial_rule_drawn_through_the_rim_of_a_value_still_parts_the_lines():
    """Records of two lines, a piece of border under the third column drawn through a value's lower half (between the
    upper line's middle and its foot) in one record, through its upper half in the other: it lies under the middle
    of the line it runs over a word of, so it parts the lines either way."""
    pdf = PdfSpec()
    p = page(pdf)
    _grid_table(p, [[["1", "Amber Fox", "10"], ["", "Bay Cove", ""]], [["2", "Cedar Wren", ""], ["", "Dale Moor", "8"]]])
    p.pieces(65.0 + 1.0 + 2.2, GRID_CELLS[2:])                          # through "10", under its middle
    p.pieces(65.0 + 8.6 + 1.0 + 4.0 + 1.0, GRID_CELLS[2:])              # through "8", over its middle
    [table] = tables(pdf)
    assert table.rows == [["1", "Amber Fox", "10"], ["", "Bay Cove", ""], ["2", "Cedar Wren", ""], ["", "Dale Moor", "8"]]


def test_a_rule_beside_a_list_ruled_only_once_parts_none_of_its_lines():
    """A record whose third column holds a list of three lines, a piece of border drawn under the first two columns
    between the list's second and third lines and nowhere a line higher: it runs over no word of either and the
    cells beside the list are not ruled line by line, so the list stays in its record."""
    pdf = PdfSpec()
    p = page(pdf)
    _grid_table(p, [[["1", "Amber Fox", "Ash"], ["", "", "Birch"], ["", "", "Cedar"]], [["2", "Dale Moor", "Elm"]]])
    p.pieces(65.0 + 1.0 + 4.0 + 3.6, GRID_CELLS[:3])
    [table] = tables(pdf)
    assert table.rows == [["1", "Amber Fox", "Ash Birch Cedar"], ["2", "Dale Moor", "Elm"]]


def test_a_note_in_the_frame_under_the_last_border_drawn_across_it_is_no_row():
    """A ruled grid in a frame whose sides run on under its last border drawn across it, over a note ("label: text")
    with only a piece of border under one cell: the body ends at the last border drawn across the frame, so the note
    ends the table."""
    pdf = PdfSpec()
    p = page(pdf)
    bottom = _grid_table(p, ONE_LINE_RECORDS)
    _note(p, bottom + 1.0, "Signed:", "Alder Brook", "")
    p.pieces(bottom + 5.0, GRID_CELLS[1:3])
    p.vline(GRID_CELLS[0], bottom, bottom + 5.0).vline(GRID_CELLS[-1], bottom, bottom + 5.0)
    [table] = tables(pdf)
    assert table.rows == ONE_LINE_ROWS


@pytest.mark.parametrize("bottom_ends", [[18.0, 70.0, 150.0], [18.0, 150.0]])
def test_a_band_of_other_cells_under_a_grid_with_no_sides_is_no_part_of_its_body(bottom_ends):
    """A grid with no sides, its records ruled in pieces at its band's ends, then directly under it a bold legend
    line in a band whose bottom border is drawn with a piece ending elsewhere, or as one line: neither is a border of
    the body, so the legend is outside it and ends the table."""
    pdf = PdfSpec()
    p = page(pdf)
    bottom = _grid_table(p, ONE_LINE_RECORDS, sides=False)
    p.text(20.0, bottom + 1.0, "Legend", 9, bold=True)
    p.pieces(bottom + 5.0, bottom_ends)
    [table] = tables(pdf)
    assert table.rows == ONE_LINE_ROWS


def test_a_border_far_under_a_grid_with_no_sides_is_no_part_of_its_body():
    """A grid with no sides, a plain line just under it, then 12 mm lower a band drawn in pieces at the grid's ends
    holding a bold legend: its top border lies more than BAND_REACH under the plain line, so the body ends before it
    and the legend ends the table."""
    pdf = PdfSpec()
    p = page(pdf)
    bottom = _grid_table(p, ONE_LINE_RECORDS, sides=False)
    p.text(20.0, bottom + 1.0, "4", 9).text(41.5, bottom + 1.0, "Dale Moor", 9).text(111.5, bottom + 1.0, "13", 9)
    p.pieces(bottom + 16.0, GRID_CELLS).pieces(bottom + 21.0, GRID_CELLS)
    p.text(20.0, bottom + 17.0, "Legend", 9, bold=True)
    [table] = tables(pdf)
    assert table.rows == ONE_LINE_ROWS + [["4", "Dale Moor", "13"]]


def test_a_bold_row_drawn_in_the_header_bands_cells_in_a_frame_keeps_its_grid_going():
    """A framed grid holding a record in bold, drawn in a band of the header band's cells, its bold second line in the
    second column: such a line starts no table in the frame, so the body goes on and the record is one row."""
    pdf = PdfSpec()
    _grid_table(page(pdf), ONE_LINE_RECORDS[:2] + [
        [[Cell("3", bold=True), Cell("Fox Glen", bold=True), Cell("12", bold=True)], ["", Cell("(4 Pts)", bold=True), ""]],
        [["4", "Dale Moor", "13"]]])
    [table] = tables(pdf)
    assert table.rows == ONE_LINE_ROWS[:2] + [["3", "Fox Glen (4 Pts)", "12"], ["4", "Dale Moor", "13"]]


@pytest.mark.parametrize("kind", ["beyond", "running"])
def test_a_line_under_a_ruled_grid_beyond_its_sides_or_running_ends_it_though_the_grid_resumes(kind):
    """A ruled grid, 10 mm under it a line running beyond its right side, or a sentence across its columns beside a
    short mark, then 10 mm lower a band of the grid's cells with a row: the line ends the table, though the grid
    resumes."""
    pdf = PdfSpec()
    p = page(pdf)
    bottom = _grid_table(p, ONE_LINE_RECORDS)
    if kind == "beyond":
        p.text(41.5, bottom + 10.0, "Overflow", 9).text(146.0, bottom + 10.0, "Remark", 9)
    else:
        p.text(20.0, bottom + 10.0, "Gusts rose after noon so the grass ran slow on the back stretch", 9)
        p.text(140.0, bottom + 10.0, "Dusk", 9)
    p.pieces(bottom + 20.0, GRID_CELLS).pieces(bottom + 25.0, GRID_CELLS)
    p.text(20.0, bottom + 21.0, "9", 9).text(41.5, bottom + 21.0, "Hazel Way", 9).text(111.5, bottom + 21.0, "19", 9)
    [table] = tables(pdf)[:1]
    assert table.rows == ONE_LINE_ROWS


def test_a_line_set_just_under_a_ruled_grid_is_still_a_row():
    """A plain line set 1 mm under a ruled grid's last border, in no band: it lies within a line pitch of the grid, so
    the grid's end does not end the table."""
    pdf = PdfSpec()
    p = page(pdf)
    bottom = _grid_table(p, ONE_LINE_RECORDS)
    p.text(41.5, bottom + 1.0, "Total", 9).text(111.5, bottom + 1.0, "33", 9)
    [table] = tables(pdf)
    assert table.rows == ONE_LINE_ROWS + [["", "Total", "33"]]


def test_running_text_inside_a_ruled_record_is_part_of_it():
    """A record's second line a remark of one segment running across the table: inside the grid of a table that
    rules its records it is a line of the record, not running text that ends the table."""
    pdf = PdfSpec()
    _grid_table(page(pdf), [[["1", "Amber Fox", "10"], ["", "Crossed the line well ahead of all the others in the late run", ""]],
                            [["2", "Basil Crane", "11"]]])
    [table] = tables(pdf)
    assert table.rows == [["1", "Amber Fox Crossed the line well ahead of all the others in the late run", "10"],
                          ["2", "Basil Crane", "11"]]


@pytest.mark.parametrize("framed", [True, False])
def test_a_bold_line_of_other_cells_under_a_ruled_row_continues_the_grid_only_in_its_frame(framed):
    """A ruled grid, directly under its last row a bold line of two segments in a band of other cells, sharing the
    row's border, then a plain line: in the frame (its sides drawn on), the bold line is a row of the grid; under a
    frame closed at the last row, it heads a table of its own."""
    pdf = PdfSpec()
    p = page(pdf)
    bottom = _grid_table(p, ONE_LINE_RECORDS)
    ends = [18.0, 75.0, 150.0]
    p.pieces(bottom + 5.0, ends).vline(75.0, bottom, bottom + 5.0)
    p.text(20.0, bottom + 1.0, "Alpha Group", 9, bold=True).text(77.0, bottom + 1.0, "Beta Group", 9, bold=True)
    p.text(20.0, bottom + 6.0, "Oak Lane", 9).text(77.0, bottom + 6.0, "Pine Row", 9)
    p.pieces(bottom + 10.0, ends)
    if framed:
        p.vline(GRID_CELLS[0], bottom, bottom + 10.0).vline(GRID_CELLS[-1], bottom, bottom + 10.0)
        [table] = tables(pdf)
        assert table.rows[:3] == ONE_LINE_ROWS and table.rows[3] == ["Alpha Group", "Beta Group", ""]
    else:
        first, second = tables(pdf)
        assert first.rows == ONE_LINE_ROWS
        assert (second.columns, second.rows) == (["Alpha Group", "Beta Group"], [["Oak Lane", "Pine Row"]])


def test_a_bold_cell_in_a_shallow_band_inside_the_frame_of_an_unruled_table_is_a_row():
    """A frame of twelve unruled rows, between the sixth and the seventh a bold word of one segment in the second
    column, drawn in a shallow band of two cells inside the frame: the borders part sections, so the table does not
    rule its records, and the bold cell drawn in the frame is a row."""
    pdf = PdfSpec()
    p = page(pdf)
    rows = [[str(k), f"Entry {k}", str(10 + k)] for k in range(1, 13)]
    p.pieces(60.0, GRID_CELLS).pieces(65.0, GRID_CELLS)
    for x, name in zip(GRID_CELLS, GRID_NAMES):
        p.text(x + 1.5, 61.0, name, 9, bold=True)
    y = 66.0
    for k, row in enumerate(rows):
        if k == 6:
            p.pieces(y - 0.5, [40.0, 75.0, 110.0]).pieces(y + 3.5, [40.0, 75.0, 110.0])
            p.text(41.5, y, "Fork", 9, bold=True)
            y += 4.0
        for x, cell in zip(GRID_CELLS, row):
            p.text(x + 1.5, y, cell, 9)
        y += 4.0
    p.pieces(y, GRID_CELLS).vline(GRID_CELLS[0], 60.0, y).vline(GRID_CELLS[-1], 60.0, y)
    [table] = tables(pdf)
    assert table.rows == rows[:6] + [["", "Fork", ""]] + rows[6:]


TWO_LINE_RECORDS = [[["1", "Amber Fox", "10"], ["", "Bay Cove", "7"]],
                    [["2", "Cedar Wren", "11"], ["", "Dale Moor", "8"]],
                    [["3", "Elm Ridge", "12"], ["", "Fern Gully", "9"]]]
TWO_LINE_ROWS = [line for record in TWO_LINE_RECORDS for line in record]


@pytest.mark.parametrize("sides", [[110.0], [40.0, 110.0]])
def test_a_column_ruled_line_by_line_beside_its_drawn_side_holds_no_mark(sides):
    """Records of two lines, the third column ruled between them, its left side (or every column's side) drawn down
    the body: the piece under the third column and the record's border, joined by the column's sides, enclose two
    lines across the whole cell, which is no mark (a box around one value, no taller than a line, narrower than
    its cell). The piece runs over the values of both lines, so it parts them. At 9c645a0 each record was one row."""
    pdf = PdfSpec()
    p = page(pdf)
    bottom = _grid_table(p, TWO_LINE_RECORDS, partial={(r, 0): GRID_CELLS[2:] for r in range(3)})
    for x in sides:
        p.vline(x, 60.0, bottom)
    [table] = tables(pdf)
    assert table.rows == TWO_LINE_ROWS


def test_a_record_ruled_twice_in_one_column_beside_its_drawn_side_holds_no_mark():
    """A record of three lines whose third column is ruled under its first and second lines, the column's left side
    drawn down the body: the two pieces, the same ends one line apart and joined by the sides, are no mark, and each
    parts the lines whose values it runs over. At 9c645a0 the record was one row."""
    pdf = PdfSpec()
    p = page(pdf)
    bottom = _grid_table(p, [[["1", "Amber Fox", "10"], ["", "Bay Cove", "7"], ["", "Cliff Path", "6"]],
                             [["2", "Cedar Wren", "11"]]],
                         partial={(0, 0): GRID_CELLS[2:], (0, 1): GRID_CELLS[2:]})
    p.vline(110.0, 60.0, bottom)
    [table] = tables(pdf)
    assert table.rows == [["1", "Amber Fox", "10"], ["", "Bay Cove", "7"], ["", "Cliff Path", "6"],
                          ["2", "Cedar Wren", "11"]]


@pytest.mark.parametrize("rules", [1, 2, 3])
def test_a_header_in_a_band_of_one_cell_keeps_its_rows_over_rules_drawn_across_its_frame(rules):
    """A bold header in a band of one cell, its frame's sides drawn down over three lines of labelled pairs, the last
    lines ruled across: no two rules are a mark (neither stands in a cell narrower than the frame, nor holds one
    value), so the frame encloses the pairs and each is a row. At 9c645a0 two rules across made the table vanish."""
    pdf = PdfSpec()
    p = page(pdf)
    p.line(18, 60, 150).line(18, 65, 150)
    p.text(19.5, 61, "Role", 9, bold=True).text(80, 61, "Name", 9, bold=True)
    y = 65.0
    for k in range(3):
        p.text(19.5, y + 1, "Post: Marshal", 9).text(80, y + 1, "Name: Ash Elm", 9)
        y += 4.6
        if k >= 3 - rules:
            p.line(18, y, 150)
    p.vline(18, 60, y).vline(150, 60, y)
    [table] = tables(pdf)
    assert table.rows == [["Post: Marshal", "Name: Ash Elm"]] * 3


@pytest.mark.parametrize("sides", [True, False])
def test_a_bold_line_of_two_segments_inside_a_ruled_record_is_part_of_it(sides):
    """A record's second line in bold and in two segments, set in the grid's cells under its first line, the grid
    framed or with no sides: no piece is drawn between it and the line above, so it starts no table, and in a table
    that rules its records a line inside the grid is a line of its record whatever its weight and segments. At
    9c645a0 it ended the table, the records under it read as another table."""
    pdf = PdfSpec()
    _grid_table(page(pdf), [[["1", "Amber Fox", "10"], [Cell("Reserve", bold=True), Cell("Birch Lane", bold=True), ""],
                             ["", "Cedar Row", ""]],
                            [["2", "Cedar Wren", "11"]], [["3", "Dale Moor", "12"]]], sides=sides)
    [table] = tables(pdf)
    assert table.rows == [["1 Reserve", "Amber Fox Birch Lane Cedar Row", "10"], ["2", "Cedar Wren", "11"],
                          ["3", "Dale Moor", "12"]]


def test_a_line_running_past_the_grids_side_leaves_the_other_records_ruled():
    """Records of two lines, the first line's remark running past the grid's right side: the line is left out (a word
    outside the band fits no column), and the borders still part the other lines into records, the second record
    one row. At 9c645a0 the line beyond the side made the whole table read line by line."""
    pdf = PdfSpec()
    _grid_table(page(pdf), [[["1", "Amber Fox", "10 points and a long remark here"], ["", "Bay Cove", ""]],
                            [["2", "Cedar Wren", "11"], ["", "Dale Moor", ""]]])
    [table] = tables(pdf)
    assert table.rows == [["", "Bay Cove", ""], ["2", "Cedar Wren Dale Moor", "11"]]
    assert table.unplaced == 1


def test_records_ruled_by_single_lines_under_a_grid_with_no_sides_are_one_row_each():
    """A header band drawn in pieces, no sides, its records of two lines each ruled off by a single line drawn across
    the band's width: the rules are drawn alike from the first on, so they are the grid's, and each record is one
    row. At 9c645a0 only rules drawn in pieces were the body's, and each line was a row."""
    pdf = PdfSpec()
    p = page(pdf)
    p.pieces(60.0, GRID_CELLS).pieces(65.0, GRID_CELLS)
    for x in GRID_CELLS[1:-1]:
        p.vline(x, 60.0, 65.0)
    for x, name in zip(GRID_CELLS, GRID_NAMES):
        p.text(x + 1.5, 61.0, name, 9, bold=True)
    y = 65.0
    for record in TWO_LINE_RECORDS:
        for k, line in enumerate(record):
            for x, cell in zip(GRID_CELLS, line):
                if cell:
                    p.text(x + 1.5, y + 1.0 + 4.0 * k, cell, 9)
        y += 8.6
        p.line(GRID_CELLS[0], y, GRID_CELLS[-1], 0.3)
    [table] = tables(pdf)
    assert table.rows == [["1", "Amber Fox Bay Cove", "10 7"], ["2", "Cedar Wren Dale Moor", "11 8"],
                          ["3", "Elm Ridge Fern Gully", "12 9"]]


def test_a_sticky_note_drawn_over_a_ruled_table_joins_no_row():
    """Records of two lines, a sticky note (a pale shape with a folded corner, drawn over the table) holding three
    lines of text set over the Entry column beside the names, across the first record's border: the note's words are
    not the table's, so no row takes them and the records read as without it. At 9c645a0 its lines were joined
    to the records they lie in."""
    pdf = PdfSpec()
    p = page(pdf)
    _grid_table(p, TWO_LINE_RECORDS)
    p.sticky(78.0, 68.0, 107.0, 80.0)
    for k, text in enumerate(["Mind the long", "names in this", "column please"]):
        p.text(79.5, 69.0 + 3.4 * k, text, 7)
    [table] = tables(pdf)
    assert table.rows == [["1", "Amber Fox Bay Cove", "10 7"], ["2", "Cedar Wren Dale Moor", "11 8"],
                          ["3", "Elm Ridge Fern Gully", "12 9"]]


def test_lines_set_close_one_under_the_other_under_a_ruled_grid_stay_rows():
    """A framed ruled grid closed at its last border, then two plain lines in its columns, the first 1 mm under the
    border and the second a line under it, more than a line pitch under the grid: the second is set within a line
    pitch of the line above it, so it does not end the table though no band of the grid follows."""
    pdf = PdfSpec()
    p = page(pdf)
    bottom = _grid_table(p, ONE_LINE_RECORDS)
    p.text(41.5, bottom + 1.0, "Total", 9).text(111.5, bottom + 1.0, "33", 9)
    p.text(41.5, bottom + 5.0, "Mean", 9).text(111.5, bottom + 5.0, "11", 9)
    [table] = tables(pdf)
    assert table.rows == ONE_LINE_ROWS + [["", "Total", "33"], ["", "Mean", "11"]]


def test_a_line_set_apart_under_a_ruled_grid_with_no_sides_is_still_a_row():
    """A ruled grid with no sides, then 12 mm under its last border a plain line in its columns, no band of the grid
    after it: with no frame to end, a line within the grid's sides and running across none of it stays a row."""
    pdf = PdfSpec()
    p = page(pdf)
    bottom = _grid_table(p, TWO_LINE_RECORDS, sides=False)
    p.text(19.5, bottom + 12.0, "4", 9).text(41.5, bottom + 12.0, "Gale Hill", 9).text(111.5, bottom + 12.0, "13", 9)
    [table] = tables(pdf)
    assert table.rows == [["1", "Amber Fox Bay Cove", "10 7"], ["2", "Cedar Wren Dale Moor", "11 8"],
                          ["3", "Elm Ridge Fern Gully", "12 9"], ["4", "Gale Hill", "13"]]


@pytest.mark.parametrize("under", [False, True])
def test_a_line_drawn_from_a_words_start_within_its_height_is_no_border(under):
    """Records of two lines, the third column a list headed by a label underlined at its foot (a line drawn from the
    word's start within its height, as an underline or a stroke is): it is no border, so each record stays one row.
    The same line drawn from the word's start 0.5 mm under its foot is a border under the value, and parts the
    record's lines (rule 4's grid)."""
    pdf = PdfSpec()
    p = page(pdf)
    records = [[["1", "Amber Fox", "Judges"], ["", "Bay Cove", "Ash Elm"]],
               [["2", "Cedar Wren", "Judges"], ["", "Dale Moor", "Birch Oak"]]]
    _grid_table(p, records)
    for r in range(2):
        foot = 65.0 + 8.6 * r + 1.0 + 3.175
        p.line(111.5, foot + (0.5 if under else -0.4), 111.5 + text_width_mm("Judges", 9), 0.3)
    [table] = tables(pdf)
    if under:
        assert table.rows == [line for record in records for line in record]
    else:
        assert table.rows == [["1", "Amber Fox Bay Cove", "Judges Ash Elm"], ["2", "Cedar Wren Dale Moor", "Judges Birch Oak"]]


def test_long_records_ruled_beside_a_cell_they_share_are_one_row_each():
    """Two records of six lines, a group's code in column one on the top line only (a cell the two records
    share), the records ruled off from each other across the second and third columns only: a piece drawn across
    only some of the cells parts the records beside the cell they share, so the drawing rules records, however
    many lines they hold, and each record is one row. At 9c645a0, records of six lines were read line by line."""
    pdf = PdfSpec()
    first = [["A", "Amber Fox", "10"]] + [["", name, ""] for name in ("Ash", "Birch", "Cedar", "Dale", "Elm")]
    second = [["", "Basil Crane", "11"]] + [["", name, ""] for name in ("Fir", "Gorse", "Hazel", "Iris", "Juniper")]
    _grid_table(page(pdf), [first, second], rule_after=False, partial={(0, 5): GRID_CELLS[1:]})
    [table] = tables(pdf)
    assert table.rows == [["A", "Amber Fox Ash Birch Cedar Dale Elm", "10"],
                          ["", "Basil Crane Fir Gorse Hazel Iris Juniper", "11"]]


def test_a_box_taller_than_a_line_is_no_mark():
    """Records of two lines set 5.5 mm apart, the third column's value on line two boxed by pieces narrower
    than its cell, the upper one between the two lines, their ends joined by sides: the box holds one value and stands
    alone, but it is taller than a line (LINE_PITCH times the type size), so it is no mark, and its upper piece parts
    the lines whose values it runs between."""
    pdf = PdfSpec()
    p = page(pdf)
    _grid_table(p, TWO_LINE_RECORDS, pitch=5.5, partial={(r, 0): [112.0, 148.0] for r in range(3)})
    for r in range(3):
        y = 65.0 + 11.6 * r
        p.line(112.0, y + 10.2, 148.0).vline(112.0, y + 4.6, y + 10.2).vline(148.0, y + 4.6, y + 10.2)
    [table] = tables(pdf)
    assert table.rows == TWO_LINE_ROWS


def test_a_table_whose_header_starts_with_a_label_ends_the_grid_above_it():
    """A ruled grid with no sides, a plain line under it, then another table, its header drawn in a band of the same
    cells: a bold label of one segment over the second column, and under it, within a type size, a header row of
    other headings, no border between them. The band's top, drawn between the plain line and the header's first line
    (the label), shows the header starts a table: the grid ends over it, the plain line is its last row, and the
    second table is read on its own."""
    pdf = PdfSpec()
    p = page(pdf)
    bottom = _grid_table(p, ONE_LINE_RECORDS, sides=False)
    p.text(19.5, bottom + 1.0, "4", 9).text(41.5, bottom + 1.0, "Dale Moor", 9).text(111.5, bottom + 1.0, "13", 9)
    top = bottom + 5.0
    p.pieces(top, GRID_CELLS).pieces(top + 8.0, GRID_CELLS)
    for x in GRID_CELLS[1:-1]:
        p.vline(x, top, top + 8.0)
    p.text(41.5, top + 1.0, "Late Lots", 9, bold=True)
    for x, name in zip(GRID_CELLS, ["Slot", "Crew", "Time"]):
        p.text(x + 1.5, top + 3.6, name, 9, bold=True)
    p.text(19.5, top + 9.0, "5", 9).text(41.5, top + 9.0, "Gale Hill", 9).text(111.5, top + 9.0, "14", 9)
    p.pieces(top + 13.6, GRID_CELLS)
    first, second = tables(pdf)
    assert first.rows == ONE_LINE_ROWS + [["4", "Dale Moor", "13"]]
    assert second.rows == [["5", "Gale Hill", "14"]]


@pytest.mark.parametrize("drawing", ["other ends", "empty", "not alone", "no sides"])
def test_a_drawing_that_is_no_closed_box_around_one_value_parts_the_lines(drawing):
    """Records of two lines, under the first line's value a piece narrower than the third column's cell, and a second
    piece under the second line, a line apart: no mark when the two pieces end apart, when they
    enclose no value (an empty box), when one meets the record's border at its level (not alone), or when no sides
    join them. The upper piece then runs over the first line's value and parts the record's lines."""
    pdf = PdfSpec()
    p = page(pdf)
    pitch = 4.0 if drawing == "not alone" else 4.5
    records = [[line[:2] + ([""] if drawing == "empty" and k else line[2:]) for k, line in enumerate(record)]
               for record in TWO_LINE_RECORDS]
    _grid_table(p, records, pitch=pitch)
    for r in range(3):
        y = 65.0 + (2 * pitch + 0.6) * r
        if drawing == "other ends":
            p.line(112.0, y + 4.6, 148.0).line(111.5, y + 8.9, 116.0)
            p.vline(112.0, y, y + 9.6).vline(148.0, y, y + 9.6)
        elif drawing == "empty":
            p.rect(111.0, y + 4.9, 117.0, y + 8.4)
        elif drawing == "not alone":
            p.rect(111.0, y + 4.6, 117.0, y + 8.6)
        else:
            p.line(111.0, y + 4.9, 117.0).line(111.0, y + 8.9, 117.0)
    [table] = tables(pdf)
    assert table.rows == [line for record in records for line in record]


def test_a_value_set_on_a_dark_shape_is_read():
    """A ruled table, the second record's score set on a dark badge drawn as a shape (a path that is not a
    rectangle): only a shape filled in a light colour is a note laid over the table, so the score is read."""
    pdf = PdfSpec()
    p = page(pdf)
    _grid_table(p, [ONE_LINE_RECORDS[0], [["2", "Basil Crane", ""]], ONE_LINE_RECORDS[2]])
    p.sticky(110.5, 69.8, 120.0, 74.4, fold=1.0, rgb=(0.1, 0.1, 0.3))
    p.text(111.5, 70.6, "11", 9)
    [table] = tables(pdf)
    assert table.rows == ONE_LINE_ROWS


def test_a_box_drawn_under_a_table_with_no_sides_is_no_rule_of_its_grid():
    """A header band drawn in pieces, no sides, three plain rows with no border between them, then a box drawn across
    the band's width holding a note: its top, drawn whole with sides down from its ends, is another drawing, not a
    rule of the grid, so the table rules no records and each row stays a row."""
    pdf = PdfSpec()
    p = page(pdf)
    p.pieces(60.0, GRID_CELLS).pieces(65.0, GRID_CELLS)
    for x, name in zip(GRID_CELLS, GRID_NAMES):
        p.text(x + 1.5, 61.0, name, 9, bold=True)
    for k, row in enumerate(ONE_LINE_ROWS):
        for x, cell in zip(GRID_CELLS, row):
            p.text(x + 1.5, 66.0 + 4.6 * k, cell, 9)
    p.rect(GRID_CELLS[0], 81.0, GRID_CELLS[-1], 86.0)
    _note(p, 82.0, "Rule:", "top pair advance", "")
    [table] = tables(pdf)
    assert table.rows == ONE_LINE_ROWS


def test_a_frame_ruled_across_in_sections_of_eight_and_two_lines_keeps_each_line_a_row():
    """A frame whose borders, all drawn across the grid, part sections of eight and of two full lines: the sections
    of several lines hold RECORD_LINES lines or more on average, so they are sections of records, not records, though
    any single one is short, and each line is a row."""
    pdf = PdfSpec()
    long = [[str(k), f"Entry {name}", str(10 + k)] for k, name in enumerate("ABCDEFGH", 1)]
    short = [["9", "Entry I", "19"], ["10", "Entry J", "20"]]
    _grid_table(page(pdf), [long, short])
    [table] = tables(pdf)
    assert table.rows == long + short


def test_a_note_running_past_the_frames_side_ends_the_ruled_table():
    """A framed ruled grid, between its second and third records a note ("label: text") whose text runs past the
    frame's right side: the frame encloses only lines between its sides, so the note ends the table though a
    border drawn across the frame lies under it."""
    pdf = PdfSpec()
    p = page(pdf)
    _grid_table(p, ONE_LINE_RECORDS[:2] + [[["", "", ""]]] + ONE_LINE_RECORDS[2:])
    _note(p, 65.0 + 4.6 * 2 + 1.0, "Note:", "this remark runs on and on, far beyond the frame on its right, and a good way further", "")
    [table] = tables(pdf)
    assert table.rows == ONE_LINE_ROWS[:2]


# In a table that does not rule its records, a bold
# line of one segment that goes on with the rows (_continued), and a bold heading ending in a colon over a block of
# the table's rows (_colon_heading), do not end it.

OFFICES = [(20, "Function"), (70, "Name"), (150, "Body")]


def _office_rows(p, top: float, rows, pitch: float = 4.0) -> float:
    """`rows` at OFFICES from `top`, `pitch` mm apart, a row's first cell in bold (a function), the others in plain
    type; a row of one cell is set in bold alone. Returns the top of the line following the final row."""
    for row in rows:
        for (x, _), cell in zip(OFFICES, row):
            if cell:
                p.text(x, top, cell, 9, bold=x == 20)
        top += pitch
    return top


def test_a_bold_second_line_of_a_wrapped_cell_set_directly_under_its_row_goes_on_with_the_table():
    """A function wrapped round to a second line in bold ("and Timing:"), set 4 mm under its row's first line, where
    the first column's cells start: it does not end the table; it is a row of its own (rule 7), and the rows after
    it are read. Set directly under its row, it heads no group though it ends in a colon."""
    pdf = PdfSpec()
    p = page(pdf)
    y = body_table(p, OFFICES, [])
    rows = [["Chief Clerk:", "QUILL Arbiter", "ZZA"], ["Head of Records", "ZORN Example", "ZZB"],
            ["and Timing:", "", ""], ["Track Steward:", "VALE Arbiter", "ZZC"]]
    _office_rows(p, y, rows[:3])
    _office_rows(p, y + 14, rows[3:])
    [table] = tables(pdf)
    assert table.rows == rows
    assert table.groups == ()


def test_a_bold_label_set_directly_under_a_value_at_its_cells_start_goes_on_with_the_table():
    """A bold word of one segment in a later column ("Reserve"), set directly under the last row where that column's
    cells start, over one row: no group's heading (one row under it), but it goes on with the table, a row of its
    own, and the row under it is read."""
    pdf = PdfSpec()
    p = page(pdf)
    rows = [["1", "Ash", "5"], ["2", "Birch", "8"]]
    body_table(p, list(zip((20, 36, 84), ("Place", "Member", "Units"))), rows, top=63, pitch=5)
    p.text(36, 78, "Reserve", 9, bold=True)
    for x, word in zip((20, 36, 84), ("3", "Elm", "6")):
        p.text(x, 83, word, 9)
    [table] = tables(pdf)
    assert table.rows == rows + [["", "Reserve", ""], ["3", "Elm", "6"]]
    assert table.groups == ()


def test_a_bold_ellipsis_set_directly_under_the_last_row_where_the_group_headings_start_is_a_row():
    """A bold ellipsis set directly under the last row, at the table's left edge where the groups' headings start
    (more rows follow on a later page): a row of the table. The legend 20 mm under it still ends the table."""
    pdf = PdfSpec()
    p = page(pdf)
    y = _grouped(p, body_table(p, COLUMNS, []))
    p.text(20, y - 1.6, "…", 9, bold=True)
    p.text(20, y + 20, "Legend:", 8, bold=True)
    p.text(20, y + 24, "A", 8).text(40, y + 24, "Approved", 8)
    [table] = tables(pdf)
    assert table.rows == GROUPED + [["…", "", "", ""]]
    assert table.groups == (0, 3)


def test_a_bold_heading_ending_in_a_colon_over_rows_in_the_tables_cells_heads_a_group():
    """A bold "Officials:" set a line apart under the rows, at the table's left edge, over rows whose cells start
    where the rows above start theirs (three cells or more): a group's heading, its rows read."""
    pdf = PdfSpec()
    p = page(pdf)
    y = body_table(p, COLUMNS, ROWS[:3])
    p.text(20, y + 3, "Officials:", 9, bold=True)
    officials = [["", "201", "Gulf Coach", "-"], ["", "202", "Hotel Coach", "-"]]
    for k, row in enumerate(officials):
        for (x, _), cell in zip(COLUMNS, row):
            if cell:
                p.text(x, y + 8.6 + 5.6 * k, cell, 9)
    [table] = tables(pdf)
    assert table.rows == ROWS[:3] + [["Officials:", "", "", ""]] + officials
    assert table.groups == (3,)


@pytest.mark.parametrize("second", [["", "", "28.31", "1:02.14"], ["", "", "Born 2001 Example Club", ""]],
                         ids=["values of its own", "details"])
def test_a_plain_line_set_directly_under_a_row_in_its_cells_stays_a_row_of_its_own(second):
    """A lot's second line with values of its own, or a partner's details line under the name, set 4 mm under the
    row where its cells start: a row of its own (rule 7), not joined to the row above."""
    pdf = PdfSpec()
    p = page(pdf)
    y = body_table(p, COLUMNS, ROWS[:1])
    for (x, _), cell in zip(COLUMNS, second):
        if cell:
            p.text(x, y - 1.6, cell, 9)
    for (x, _), cell in zip(COLUMNS, ROWS[1]):
        p.text(x, y + 4, cell, 9)
    [table] = tables(pdf)
    assert table.rows == [ROWS[0], second, ROWS[1]]


@pytest.mark.parametrize("boxed", [True, False])
def test_a_legend_heading_ending_in_a_colon_in_a_box_of_its_own_ends_the_table(boxed):
    """"Legend:" set a line apart under the rows, its lines' marks set in three cells of the table: in a box of its
    own (its top border drawn between the rows and the heading), it ends the table; without the box it reads as a
    group's heading over rows of the table (a stated limit, as for a "Legend" with no colon)."""
    pdf = PdfSpec()
    p = page(pdf)
    y = body_table(p, COLUMNS, ROWS[:3])
    if boxed:
        p.rect(18, y + 1, 190, y + 16)
    p.text(20, y + 3, "Legend:", 9, bold=True)
    p.text(20, y + 8.6, "Q", 9).text(40, y + 8.6, "QF", 9).text(60, y + 8.6, "Quarterfinal", 9)
    [table] = tables(pdf)
    if boxed:
        assert table.rows == ROWS[:3] and table.groups == ()
    else:
        assert table.rows == ROWS[:3] + [["Legend:", "", "", ""], ["Q", "QF", "Quarterfinal", ""]]
        assert table.groups == (3,)


def test_a_bold_key_set_directly_under_the_rows_in_a_box_of_its_own_ends_the_table():
    """A bold "Key" set directly under the last row, at the left edge, but in a box whose top border is drawn
    between them: it does not go on with the table, which ends at it."""
    pdf = PdfSpec()
    p = page(pdf)
    y = body_table(p, COLUMNS, ROWS[:3])
    p.rect(18, y - 2.0, 190, y + 8)
    p.text(20, y - 1.6, "Key", 9, bold=True)
    p.text(20, y + 2.4, "Z zoned by lot", 9)
    [table] = tables(pdf)
    assert table.rows == ROWS[:3]


def test_a_bold_title_set_directly_under_the_rows_over_the_next_tables_header_ends_the_table():
    """A bold title set directly under the last row, at the left edge, over a second table's header: it starts no
    row of the first table, which ends at it, and the next table is read."""
    pdf = PdfSpec()
    p = page(pdf)
    y = body_table(p, COLUMNS, ROWS[:2])
    p.text(20, y - 1.6, "Second Round", 9, bold=True)
    body_table(p, COLUMNS, ROWS[2:], top=y + 3)
    first, second = tables(pdf)
    assert first.rows == ROWS[:2]
    assert second.rows == ROWS[2:]


def test_a_bold_line_set_directly_under_a_bold_line_ends_the_table():
    """Two bold lines of one segment set directly under the rows, one under the other, at the left edge: the first
    goes on with the table as a wrapped cell's line would; the second, under a line all in bold (a heading on two
    lines, not a row's cell), ends it."""
    pdf = PdfSpec()
    p = page(pdf)
    y = body_table(p, COLUMNS, ROWS[:2])
    p.text(20, y - 1.6, "Ninth Place", 9, bold=True)
    p.text(20, y + 2.4, "Tenth Place", 9, bold=True)
    p.text(20, y + 6.4, "Z zoned by lot", 9)
    [table] = tables(pdf)
    assert table.rows == ROWS[:2] + [["Ninth Place", "", "", ""]]


@pytest.mark.parametrize(("x", "dy"), [(25, -1.6), (20, 4.0)], ids=["off the cells' start", "a line apart"])
def test_a_bold_line_off_the_cells_start_or_a_line_apart_from_the_rows_still_ends_the_table(x, dy):
    """A bold line of one segment over a line of one segment: set 5 mm right of where the cells start, or a line
    apart from the last row, it does not go on with the table, which ends at it."""
    pdf = PdfSpec()
    p = page(pdf)
    y = body_table(p, COLUMNS, ROWS[:2])
    p.text(x, y + dy, "Southern Pool", 9, bold=True)
    p.text(20, y + dy + 4, "Z zoned by lot", 9)
    [table] = tables(pdf)
    assert table.rows == ROWS[:2]


def test_a_heading_ending_in_a_colon_in_plain_type_over_rows_is_a_row_not_a_group():
    """"Reserve partners:" in plain type, set a line apart over rows in the table's cells, running on past where the
    second column's heading starts: a row of the table, its words in the columns they lie under (rule 5), no group's
    heading, which is bold."""
    pdf = PdfSpec()
    p = page(pdf)
    y = body_table(p, COLUMNS, ROWS[:2])
    p.text(20, y + 3, "Reserve partners:", 9)
    for (x, _), cell in zip(COLUMNS, ROWS[2]):
        p.text(x, y + 8.6, cell, 9)
    [table] = tables(pdf)
    assert table.rows == ROWS[:2] + [["Reserve", "partners:", "", ""], ROWS[2]]
    assert table.groups == ()


def test_a_heading_ending_in_a_colon_over_a_box_of_its_own_ends_the_table():
    """A bold "Line Judges:" set a line apart under the rows, over rows in the table's cells drawn in a box of their
    own (its top border between the heading and them): the heading of another block, which ends the table."""
    pdf = PdfSpec()
    p = page(pdf)
    y = body_table(p, COLUMNS, ROWS[:2])
    p.text(20, y + 3, "Line Judges:", 9, bold=True)
    p.rect(18, y + 7.6, 190, y + 20)
    for k, row in enumerate(ROWS[2:4]):
        for (x, _), cell in zip(COLUMNS, row):
            p.text(x, y + 8.6 + 5.6 * k, cell, 9)
    [table] = tables(pdf)
    assert table.rows == ROWS[:2] and table.groups == ()


def test_a_bold_line_set_under_a_columns_heading_where_no_cell_starts_still_ends_the_table():
    """A bold line of one segment set directly under the rows where the heading of a column empty in every row
    starts ("Notes"): only the starts of the body's cells count, not the header's, so it ends the table."""
    pdf = PdfSpec()
    p = page(pdf)
    columns = [(20, "Rank"), (40, "Tag"), (60, "Name"), (120, "Notes"), (150, "Result")]
    rows = [row[:3] + [""] + row[3:] for row in ROWS[:2]]
    y = body_table(p, columns, rows)
    p.text(120, y - 1.6, "Protest", 9, bold=True)
    p.text(20, y + 2.4, "Z zoned by lot", 9)
    [table] = tables(pdf)
    assert table.rows == rows


# A header with two levels or three drawn in cells, its sides drawn upright The headings under a label may be set closer than a word space, one segment, each in a drawn cell of its own;
# and a label's top border may be drawn whole over its neighbours', its own extent drawn only by its sides.

def _close_subheadings(p, uprights: bool) -> None:
    """"Batch Times" in a cell drawn over three narrow cells, its sub-headings "T1", "T2" and "T3" set 2.5 mm apart (one
    segment); the band's bottom cut per cell; with `uprights`, the three cells' sides drawn upright under the label."""
    p.text(110, 57.0, "Batch Times", 9, bold=True)
    for x, word in ((20, "Rank"), (35, "Name"), (150, "Total")):
        p.text(x, 59.0, word, 9, bold=True)
    for k in range(3):
        p.text(109 + 7 * k, 61.4, f"T{k + 1}", 9, bold=True)
    for top, cells in ((67.0, ["1", "Alpha Partner", "4", "5", "6", "15"]),
                       (72.6, ["2", "Bravo Partner", "3", "5", "4", "12"])):
        for x, cell in zip((20, 35, 109, 116, 123, 150), cells):
            p.text(x, top, cell, 9)
    _drawn(p, [18, 33, 108, 129, 175], band=(56.0, 65.5), bottom_ends=[18, 33, 108, 115, 122, 129, 175],
           inner=[(60.8, [108, 129])])
    for x in (18, 33, 108, 129, 175):
        p.vline(x, 56.0, 65.5)
    if uprights:
        for x in (115, 122):
            p.vline(x, 60.8, 65.5)


def test_subheadings_set_in_one_segment_each_in_a_cell_drawn_upright_are_columns_named_by_their_label():
    """The three sub-headings are one segment: no gap between segments cuts them. Each is set in a cell of its own,
    its sides drawn upright from the band's bottom across them: each is a column, named by the label, then itself."""
    pdf = PdfSpec()
    _close_subheadings(page(pdf), uprights=True)
    [table] = tables(pdf)
    assert table.columns == ["Rank", "Name", "Batch Times T1", "Batch Times T2", "Batch Times T3", "Total"]
    assert table.rows == [["1", "Alpha Partner", "4", "5", "6", "15"], ["2", "Bravo Partner", "3", "5", "4", "12"]]


def test_subheadings_in_one_segment_with_no_side_drawn_between_them_stay_one_column():
    """The same band with the bottom cut between the sub-headings but no side drawn upright there: a cut along one
    border only is no side (test_a_border_cut_where_the_band_s_other_border_is_not_cuts_no_cell), and they stay one
    column under the label."""
    pdf = PdfSpec()
    _close_subheadings(page(pdf), uprights=False)
    [table] = tables(pdf)
    assert table.columns == ["Rank", "Name", "Batch Times T1 T2 T3", "Total"]


def _three_levels(p, middle_sides: bool) -> None:
    """A header of three levels in 7 pt type, rows 3.2 mm high: "Totals" over every cell right of "Start Order";
    under it "East" and "West", each over two cells, their top border the one drawn whole under "Totals"; under them
    "Hi" and "Lo" twice. "Name" and the two-line "Start Order" each in a cell as high as the header. Every cell's sides
    are drawn upright; with `middle_sides`, the side between "East" and "West" too."""
    ends = [18, 40, 52, 86.5, 121, 155.5, 190]
    p.pieces(56.0, [18, 40, 52, 190]).line(52, 59.2, 190).pieces(62.4, [52, 121, 190])
    for y in (65.6, 68.8, 72.0):
        p.pieces(y, ends)
    for x in (18, 40, 52, 190):
        p.vline(x, 56.0, 65.6)
    if middle_sides:
        p.vline(121, 59.2, 65.6)
    for x in (86.5, 155.5):
        p.vline(x, 62.4, 65.6)
    for x in ends:
        p.vline(x, 65.6, 72.0)
    p.text(121, 56.6, "Totals", 7, bold=True, align="centre")
    p.text(42, 58.4, "Start", 7, bold=True).text(42, 61.4, "Order", 7, bold=True)
    p.text(20, 59.6, "Name", 7, bold=True)
    p.text(86.5, 59.6, "East", 7, bold=True, align="centre").text(155.5, 59.6, "West", 7, bold=True, align="centre")
    for x, word in ((54, "Hi"), (88.5, "Lo"), (123, "Hi"), (157.5, "Lo")):
        p.text(x, 63.0, word, 7, bold=True)
    for top, cells in ((66.2, ["Alpha Partner", "4", "1", "2", "3", "4"]),
                       (69.4, ["Bravo Partner", "7", "5", "6", "7", "8"])):
        for x, cell in zip((20, 42, 54, 88.5, 123, 157.5), cells):
            p.text(x, top, cell, 7)


def test_a_middle_band_label_names_only_the_cells_between_the_sides_drawn_across_it():
    """"East"'s top border is drawn whole, over "West" too: read by its top alone, "East" and "West" each lie over all
    four cells under "Totals" and name each of them. The side drawn upright between them, across their line, bounds
    each label's cell: each names the two cells under it."""
    pdf = PdfSpec()
    _three_levels(page(pdf), middle_sides=True)
    [table] = tables(pdf)
    assert table.columns == ["Name", "Start Order", "Totals East Hi", "Totals East Lo", "Totals West Hi",
                             "Totals West Lo"]
    assert table.rows == [["Alpha Partner", "4", "1", "2", "3", "4"], ["Bravo Partner", "7", "5", "6", "7", "8"]]


def test_a_middle_band_label_with_no_side_drawn_across_it_names_every_cell_its_top_lies_over():
    """With no side drawn between "East" and "West", nothing bounds their cells but their top, drawn whole: each names
    the four cells under "Totals", as before."""
    pdf = PdfSpec()
    _three_levels(page(pdf), middle_sides=False)
    [table] = tables(pdf)
    assert table.columns[2] == "Totals East West Hi"


# A line of a table drawn as cells with only its first cells filled : a
# number and a name set closer than a word space, one segment, in two cells whose side is drawn upright across them.

SHIRTS = [(18, 30), (30, 100), (100, 130), (130, 160)]


def _ruled_shirts(p, merged: bool) -> None:
    """A table drawn as cells, every line between borders, every side drawn upright: "No.", "Partner", "Score" and
    "Time", then three lines. The second holds only its number, right-aligned 1 mm before its cell's side, and its
    name 1 mm after it: one segment. With `merged`, no side is drawn across that line where the two cells meet (a cell
    drawn across them)."""
    ends = [a for a, _ in SHIRTS] + [SHIRTS[-1][1]]
    top = 58.5
    p.pieces(top, ends)
    for k in range(4):
        p.pieces(top + 6 + 5.6 * k, ends)
    for x in ends:
        p.vline(x, top, top + 6)
        for k in range(3):
            if not (merged and k == 1 and x == 30):
                p.vline(x, top + 6 + 5.6 * k, top + 11.6 + 5.6 * k)
    for (x, _), word in zip(SHIRTS, ("No.", "Partner", "Score", "Time")):
        p.text(x + 1, 60.0, word, 9, bold=True)
    rows = [["1", "Alpha Partner", "12", "1:02"], ["27", "Bravo Partner", "", ""],
            ["3", "Charlie Partner", "9", "1:05"]]
    for k, row in enumerate(rows):
        y = 65.6 + 5.6 * k
        p.text(29, y, row[0], 9, align="right").text(31, y, row[1], 9)
        for (x, _), cell in zip(SHIRTS[2:], row[2:]):
            if cell:
                p.text(x + 1, y, cell, 9)


def test_a_line_with_only_its_first_cells_filled_split_by_a_side_drawn_across_it_is_a_row():
    """Number and name are one segment that runs past the first cell, as a group's heading does; but a side
    is drawn across the line between them: they lie in two cells. The line is a row, each in its column."""
    pdf = PdfSpec()
    _ruled_shirts(page(pdf), merged=False)
    [table] = tables(pdf)
    assert table.columns == ["No.", "Partner", "Score", "Time"]
    assert table.rows == [["1", "Alpha Partner", "12", "1:02"], ["27", "Bravo Partner", "", ""],
                          ["3", "Charlie Partner", "9", "1:05"]]
    assert table.groups == ()


def test_a_line_in_a_cell_drawn_across_the_first_two_is_still_a_groups_heading():
    """With no side drawn across the line, it is set in one cell over the first two: a group's heading, its words in
    the first cell."""
    pdf = PdfSpec()
    _ruled_shirts(page(pdf), merged=True)
    [table] = tables(pdf)
    assert table.rows[1] == ["27 Bravo Partner", "", "", ""]
    assert table.groups == (1,)


# Headings drawn in one box whose top and bottom run whole : no end
# along them cuts the box, so it is cut only where something is drawn inside it, a side upright between two headings
# or a label's underline, and where nothing is, between its headings.

def _laps_box(p, uprights: bool, *, outside: bool = False) -> None:
    """"Rank", "Name", "Laps" over "L1", "L2" and "L3" (one segment, 2.5 mm apart, under the label's underline) and
    "Total", in one box drawn from 18 to 175 mm whose top and bottom run whole. With `uprights`, every heading's sides
    are drawn upright between them: down the whole box between the headings, from the underline down between the
    three sub-headings. With `outside`, a "Notes" heading is set right of the box, on no border."""
    p.line(18, 56.0, 175).line(18, 65.5, 175).line(108, 60.8, 129)
    for x in (18, 175):
        p.vline(x, 56.0, 65.5)
    if uprights:
        for x in (33, 108, 129):
            p.vline(x, 56.0, 65.5)
        for x in (115, 122):
            p.vline(x, 60.8, 65.5)
    p.text(118.5, 57.0, "Laps", 9, bold=True, align="centre")
    for x, word in ((20, "Rank"), (35, "Name"), (150, "Total")) + (((180, "Notes"),) if outside else ()):
        p.text(x, 59.0, word, 9, bold=True)
    for k in range(3):
        p.text(109 + 7 * k, 61.4, f"L{k + 1}", 9, bold=True)
    for top, cells in ((67.0, ["1", "Alpha Partner", "4", "5", "6", "15"]),
                       (72.6, ["2", "Bravo Partner", "3", "5", "4", "12"])):
        for x, cell in zip((20, 35, 109, 116, 123, 150), cells):
            p.text(x, top, cell, 9)


def test_headings_in_a_box_with_their_sides_drawn_upright_between_them_are_each_a_column():
    """The box's top and bottom run whole: only the underline's ends cut them, and read so the box has three cells,
    "Rank Name", "Laps L1 L2 L3" and "Total". The sides drawn upright inside the box, from its top or from the
    underline down to its bottom, are sides: each heading is a column, the label named over its three."""
    pdf = PdfSpec()
    _laps_box(page(pdf), uprights=True)
    [table] = tables(pdf)
    assert table.columns == ["Rank", "Name", "Laps L1", "Laps L2", "Laps L3", "Total"]
    assert table.rows == [["1", "Alpha Partner", "4", "5", "6", "15"], ["2", "Bravo Partner", "3", "5", "4", "12"]]


def test_headings_in_a_box_with_no_side_drawn_between_them_are_cut_only_between_segments():
    """The same box with only its outer sides drawn: "Rank" and "Name", two segments, are cut apart between them;
    the sub-headings, one segment under the underline with no side between them, stay one column under the label."""
    pdf = PdfSpec()
    _laps_box(page(pdf), uprights=False)
    [table] = tables(pdf)
    assert table.columns == ["Rank", "Name", "Laps L1 L2 L3", "Total"]


def test_a_side_drawn_upright_in_a_box_is_not_read_when_a_heading_lies_outside_every_box():
    """A heading set beside the box, on no border: the header is not drawn in boxes, and the sides drawn inside the
    box are not read as its cells' sides; the sub-headings stay one column, as with none drawn."""
    pdf = PdfSpec()
    _laps_box(page(pdf), uprights=True, outside=True)
    [table] = tables(pdf)
    assert "Laps L1 L2 L3" in table.columns


def _split_box(p, underline: bool) -> None:
    """Headings in 7 pt type in one box drawn from 18 to 190 mm, its top and bottom whole, no side drawn inside it:
    "Tag", "Name" and "Club" centred on the box's middle line; "Split Time" over "First" and "Second", set apart, with
    `underline` drawn under the label over the two; "Slot" over "No.". Then two lines."""
    p.line(18, 56.0, 190).line(18, 63.0, 190)
    for x in (18, 190):
        p.vline(x, 56.0, 63.0)
    if underline:
        p.line(46, 59.5, 82)
    p.text(64, 56.5, "Split Time", 7, bold=True, align="centre").text(121, 56.5, "Slot", 7, bold=True)
    for x, word in ((20, "Tag"), (85, "Name"), (150, "Club")):
        p.text(x, 58.3, word, 7, bold=True)
    for x, word in ((50, "First"), (68, "Second"), (121, "No.")):
        p.text(x, 60.0, word, 7, bold=True)
    for top, cells in ((64.5, ["101", "1:02.3", "2:04.9", "Alpha Partner", "4", "North Club"]),
                       (68.0, ["102", "1:03.1", "2:06.0", "Bravo Partner", "6", "South Club"])):
        for x, cell in zip((20, 50, 68, 85, 121, 150), cells):
            p.text(x, top, cell, 7)


def test_headings_in_a_box_cut_only_by_a_labels_underline_are_each_a_column():
    """The underline's ends are the only ends inside the box: read so, "Split Time First Second" and "Name Slot No.
    Club" are each one column. Nothing is drawn between the headings, so the box is cut between them; the label's
    cell lies within its underline's ends, over "First" and "Second", and names each."""
    pdf = PdfSpec()
    _split_box(page(pdf), underline=True)
    [table] = tables(pdf)
    assert table.columns == ["Tag", "Split Time First", "Split Time Second", "Name", "Slot No.", "Club"]
    assert table.rows == [["101", "1:02.3", "2:04.9", "Alpha Partner", "4", "North Club"],
                          ["102", "1:03.1", "2:06.0", "Bravo Partner", "6", "South Club"]]


def test_headings_in_a_box_with_nothing_drawn_inside_it_are_read_from_their_words():
    """With no underline nothing is drawn inside the box: one cell, no band. The header is read from its words, as
    before: "Second", which "Split Time" overlaps, joins it; "First" is a column of its own."""
    pdf = PdfSpec()
    _split_box(page(pdf), underline=False)
    [table] = tables(pdf)
    assert table.columns == ["Tag", "First", "Split Time Second", "Name", "Slot No.", "Club"]


# a bold line inside a table that is no new table's header. A day's total in bold, set directly under the day's
# rows with its figure flush with the figures above it, is a row (rule 4); so is a value in bold set on a line of its
# own under a record, flush right under the cells of its column (a time behind under the finish time).

DAY_COLUMNS = [(40, "Day"), (60, "Pairing"), (115, "Slot"), (150, "Crowd")]
DAYS = [[("Mon 4", "Alder vs Birch", "2", "1,250"), ("", "Cedar vs Dune", "5", "2,230")],
        [("Tue 5", "Elm vs Fir", "1", "3,104"), ("", "Gorse vs Hazel", "3", "985")]]
DAY_TOTALS = ["3,480", "4,089"]


def _days(p, *, frame: bool = True, apart: float = 0.0, flush: bool = True, under: str | None = None,
          label_x: float = 17, fill: bool = False, split_label: bool = False) -> list:
    """Two days of pairings under a header read from its words (Day, Pairing, Slot, Crowd at 9 pt), the crowds set flush
    right at 175 mm, the rows 4.6 mm apart; under each day its total in bold: "Day total" at `label_x` and the figure
    flush right at 175 mm (at the Crowd heading's start when not `flush`), `apart` mm lower than the next row's place.
    `frame`: the header drawn between two rules across 15 to 180 mm (a band of one cell). `under`: a bold line set 2 mm
    under the first total (a header's second line). `fill`: the total fills every column. `split_label`: the label in
    two segments in the Day column. Returns the rows printed, a total as the row the reader should give."""
    p.text(40, 60, "Day", 9, bold=True).text(60, 60, "Pairing", 9, bold=True)
    p.text(115, 60, "Slot", 9, bold=True).text(150, 60, "Crowd", 9, bold=True)
    if frame:
        p.line(15, 58.5, 180).line(15, 64.5, 180)
    y, rows = 66.0, []
    for day, total in zip(DAYS, DAY_TOTALS):
        for when, pairing, slot, crowd in day:
            if when:
                p.text(40, y, when, 9)
            p.text(60, y, pairing, 9).text(115, y, slot, 9)
            p.text(175, y, crowd, 9, align="right")
            rows.append([when, pairing, slot, crowd])
            y += 4.6
        y += apart
        if split_label:
            p.text(label_x, y, "Day", 9, bold=True).text(label_x + 12, y, "total", 9, bold=True)
        else:
            p.text(label_x, y, "Day total", 9, bold=True)
        if fill:
            p.text(60, y, "All pairings", 9, bold=True).text(115, y, "4", 9, bold=True)
        if flush:
            p.text(175, y, total, 9, bold=True, align="right")
        else:
            p.text(150, y, total, 9, bold=True)
        rows.append(["Day total", "All pairings" if fill else "", "4" if fill else "", total])
        if under is not None and total == DAY_TOTALS[0]:
            p.text(60, y + 2.0, under, 9, bold=True).text(150, y + 2.0, "Seats", 9, bold=True)
        y += 4.6
    return rows


def test_a_bold_days_total_under_its_rows_is_a_row_of_the_table():
    """Each day's total, in bold, set directly under the day's rows, its label left of the first heading inside the
    header's frame and its figure flush with the crowds above it: rows of the one table. The old reader read
    each total as the header of a new table, of two columns, and the following rows under it."""
    pdf = PdfSpec()
    rows = _days(page(pdf))
    [table] = tables(pdf)
    assert table.columns == ["Day", "Pairing", "Slot", "Crowd"]
    assert table.rows == rows and table.unplaced == 0


def test_a_cell_left_of_the_first_heading_inside_the_headers_frame_is_in_column_one():
    """Rule 5: a header read from its words, drawn between two rules across the table (a band of one cell), reaches
    the band's sides: a word set left of the first heading by more than a column gap, inside them, goes to the
    nearest column. With no frame drawn, it fits no column and its line is left out."""
    for frame, unplaced in ((True, 0), (False, 1)):
        pdf = PdfSpec()
        p = page(pdf)
        body_table(p, DAY_COLUMNS, [["Mon 4", "Alder vs Birch", "2", "1,250"]], pitch=4.6)
        if frame:
            p.line(15, 58.5, 180).line(15, 64.5, 180)
        p.text(17, 69.2, "Rest", 9).text(60, 69.2, "No pairing", 9)
        [table] = tables(pdf)
        assert table.unplaced == unplaced
        if frame:
            assert table.rows[1] == ["Rest", "No pairing", "", ""]


@pytest.mark.parametrize("change", [
    {"apart": 4.6},                     # set a line apart from the rows: not directly under them
    {"flush": False},                   # its figure not flush with the figures above it
    {"under": "Pairings"},              # a bold line set closer under it than rows are: a header's next line
    {"fill": True},                     # it fills every column: a header, or a bold row like any other
    {"split_label": True},              # two of its segments in one column
    {"frame": False},                   # its label fits no column: nothing drawn around the header reaches it
])
def test_a_bold_line_under_the_rows_that_reads_otherwise_is_a_new_header(change):
    """The controls: each change of the page above leaves the bold line a header row, as before: the table ends
    at the first total."""
    pdf = PdfSpec()
    rows = _days(page(pdf), **change)
    first = tables(pdf)[0]
    assert first.columns == ["Day", "Pairing", "Slot", "Crowd"]
    assert first.rows == rows[:2]


RIDER_COLUMNS = [(20, "Rank"), (35, "Rider"), (110, "Team"), (150, "Finish")]
RIDERS = [("1", "Alder Wren", "QQA", "4:02:11", "+0"), ("2", "Birch Tamsin", "QQB", "4:02:11", '"'),
          ("3", "Cedar Joss", "QQC", "4:05:40", "+3:29"), ("", "Dune Pell", "QQD", "", "NCP"),
          ("", "Elm Kerr", "QQE", "", "NCP")]


def _riders(p, *, behind_x: float = 175, size: float = 9) -> list[list[str]]:
    """Five riders under Rank, Rider, Team and Finish (9 pt), the finish times and their heading set flush right at
    175 mm, a rider's line every 8 mm; under each, 4 mm lower, his time behind or status in bold, alone on its line,
    flush right at `behind_x` mm in `size` pt (the two last riders print no finish time, their status under the
    line). Returns the lines printed, each a row of its own."""
    for x, name in RIDER_COLUMNS[:-1]:
        p.text(x, 60, name, 9, bold=True)
    p.text(175, 60, "Finish", 9, bold=True, align="right")
    rows, y = [], 66.0
    for rank, rider, team, finish, behind in RIDERS:
        for x, cell in ((20, rank), (35, rider), (110, team)):
            if cell:
                p.text(x, y, cell, 9)
        if finish:
            p.text(175, y, finish, 9, align="right")
        p.text(behind_x, y + 4.0, behind, size, bold=True, align="right")
        rows += [[rank, rider, team, finish], ["", "", "", behind]]
        y += 8.0
    return rows


def test_a_bold_value_flush_right_under_its_column_on_a_line_of_its_own_is_a_row():
    """Each rider's time behind, in bold, alone on the line under his, flush right under the finish times: a row of
    its own (rule 7), and the table goes on; so does a status set so under a line with no finish time, flush with
    the column's values above it. The old reader ended the table at the first, as a bold line of one segment that
    starts where no cell of the table starts."""
    pdf = PdfSpec()
    rows = _riders(page(pdf))
    [table] = tables(pdf)
    assert table.columns == ["Rank", "Rider", "Team", "Finish"]
    assert table.rows == rows and table.unplaced == 0


@pytest.mark.parametrize("change", [{"behind_x": 168}, {"size": 11}])
def test_a_bold_value_not_flush_with_its_column_or_in_larger_type_ends_the_table(change):
    """The controls: set 7 mm left of the column's right edge, or in larger type than the line above it (a title set
    under the rows), the bold line ends the table, as before: it keeps its first rider."""
    pdf = PdfSpec()
    rows = _riders(page(pdf), **change)
    first = tables(pdf)[0]
    assert first.rows == rows[:1]
