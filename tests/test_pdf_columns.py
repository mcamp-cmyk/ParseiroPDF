"""The columns engine: a table read on, or found, from the body's own
alignment (its gutters, and the edges runs of its lines share), instead of the reader's where it reads more lines.
Generated reports with invented words (tests/pdfgen.py): every glyph 0.556 em wide, so a word space printed is wider
than a gutter's least width, and cells of several words are set with tight_text's narrower spaces.
"""
from __future__ import annotations

import pytest

from parseiropdf.pdf import body_table, columns, lattice
from parseiropdf.pdf.body_table import read_body_tables
from parseiropdf.pdf.document import read_pdf
from parseiropdf.pdf.reading import Engine, Evidence, Layer
from tests.pdfgen import PdfSpec, report_page

XS = [20, 45, 80, 110]
HEADER = ["Place", "Walker", "Club", "Tally"]
ROWS = [["1", "Amber", "Quill", "12.5"], ["2", "Basil", "Reed", "11.0"]]
ON = Layer.LATTICE | Layer.COLUMNS


def read(pdf: PdfSpec, layers=ON):
    return read_body_tables(read_pdf(pdf.build()), layers=layers)


def put(p, top: float, cells, bold: bool = False, size: float = 9, xs=XS):
    """A printed line: each cell's text at its column's left edge, or at an x given as (x, text)."""
    for k, cell in enumerate(cells):
        x, text = cell if isinstance(cell, tuple) else (xs[k], cell)
        if text:
            p.text(x, top, text, size, bold=bold)


def tight(p, x: float, top: float, words, bold=False, size: float = 9):
    """Words set a narrow word space apart (2.5 pt), as one cell."""
    p.tight_text(x, top, list(words), size, gap_pt=2.5, bold=bold)


def table(*, rows=ROWS, header=HEADER):
    """A header set in bold and its rows, read from their words."""
    pdf = PdfSpec()
    p = report_page(pdf, body=False)
    put(p, 60, header, bold=True)
    for k, row in enumerate(rows):
        put(p, 66 + 4.5 * k, row)
    return pdf, p


def band(p, top: float, bottom: float, xs=(18, 43, 78, 108, 130)):
    """A header's band drawn as cells: a piece of border along its top and its bottom per cell."""
    p.pieces(top, list(xs))
    p.pieces(bottom, list(xs))


def _note_line(p, top: float = 80):
    """A line of one segment: a bold label ending in a colon, then a name and a club set within a word space, each at
    its column's left edge: the reader's note, which ends a table."""
    p.text(20, top, "Board of Six:", 9, bold=True)
    p.text(45, top, "Cedarwood", 9)
    tight(p, 63.5, top, ["Lanemoss"])
    p.text(80, top, "Vale", 9)


NOTE = ["Board of Six:", "Cedarwood Lanemoss", "Vale", ""]


def head(*, rows=ROWS, header=HEADER, size: float = 9, rows_size: float = 9):
    """A header drawn in a band of cells, the note line under it (the reader ends its table there, a header alone with
    no row read) and rows in its columns: the lines the engine reads on, the note line its first row."""
    pdf = PdfSpec()
    p = report_page(pdf, body=False)
    band(p, 52.5, 58.5)
    put(p, 54, header, bold=True, size=size)
    _note_line(p, 60)
    for k, row in enumerate(rows):
        put(p, 66 + 4.5 * k, row, size=rows_size)
    return pdf, p


# -- where a table goes on -----------------------------------------------------------------------------------------

def test_a_table_with_rows_ends_where_the_reader_ends_it():
    """A header drawn in a band over rows the reader reads, its table ended by a note line, then lines set in its
    columns: nothing is read on under a table the reader read rows of."""
    pdf = PdfSpec()
    p = report_page(pdf, body=False)
    _header_only(p)
    for k, row in enumerate(ROWS):
        put(p, 66 + 4.5 * k, row)
    _note_line(p, 80)
    put(p, 85, ["", "Dune", "Fern", "8.5"])
    put(p, 89.5, ["", "Elm", "Gale", "7.5"])
    assert read(pdf, layers=Layer.LATTICE)[0].rows == ROWS
    assert read(pdf) == read(pdf, layers=Layer.LATTICE)


def test_the_same_lines_under_a_header_alone_are_read():
    pdf, p = head(rows=[])
    put(p, 85, ["", "Dune", "Fern", "8.5"])
    put(p, 89.5, ["", "Elm", "Gale", "7.5"])
    assert read(pdf, layers=Layer.LATTICE)[0].rows == []
    [t] = read(pdf)
    assert t.rows == [NOTE, ["", "Dune", "Fern", "8.5"], ["", "Elm", "Gale", "7.5"]]
    assert t.reading.source.engine is Engine.COLUMNS


def test_a_table_with_rows_and_nothing_left_out_is_passed_over_before_any_edge_is_built(monkeypatch):
    pdf = PdfSpec()
    p = report_page(pdf, body=False)
    _header_only(p)
    for k, row in enumerate(ROWS):
        put(p, 66 + 4.5 * k, row)
    _note_line(p, 80)
    put(p, 85, ["", "Dune", "Fern", "8.5"])
    page, lines, readings = _readings(pdf)

    def no(*args, **kwargs):
        raise AssertionError("read on")
    monkeypatch.setattr(columns, "_go_on", no)
    monkeypatch.setattr(columns, "_below", no)
    assert columns.replace(page, lines, readings) == readings


def test_a_bold_line_that_fits_the_columns_is_a_row_not_a_new_tables_header():
    """A group's line set in bold a line apart under the rows, its rank and its name at the columns' edges: the reader
    reads it as a new header over the rows under it; it fits the columns, so the header alone goes on through it."""
    pdf, p = head()
    put(p, 80, ["5", "Northern"], bold=True)
    put(p, 85, ["3", "Cedar", "Vale", "9.5"])
    put(p, 89.5, ["4", "Dune", "Fern", "8.5"])
    before = read(pdf, layers=Layer.LATTICE)
    assert [t.columns for t in before] == [HEADER, ["5", "Northern"]]
    [t] = read(pdf)
    assert t.columns == HEADER
    assert t.rows == [NOTE, *ROWS, ["5", "Northern", "", ""], ["3", "Cedar", "Vale", "9.5"],
                      ["4", "Dune", "Fern", "8.5"]]
    assert t.reading.source == Source_columns(before[0])
    assert all(len(r.parts) == 1 for r in t.reading.rows)


def Source_columns(reader_table):
    from parseiropdf.pdf.reading import Source
    return Source(Engine.COLUMNS, reader_table.reading.source.evidence | Evidence.COLUMNS)


def test_a_line_whose_words_split_at_the_columns_edges_runs_across_no_gutter():
    """The note line: one segment set at the table's left edge, its words at the columns' edges: a row in three cells,
    not a group's heading."""
    pdf, p = head()
    put(p, 75, ["", "Dune", "Fern", "8.5"])
    assert read(pdf, layers=Layer.LATTICE)[0].rows == []
    [t] = read(pdf)
    assert t.rows == [NOTE, *ROWS, ["", "Dune", "Fern", "8.5"]]
    assert t.groups == ()                               # at the left edge, one segment, but over three cells: a row


def gone_on():
    """A header alone read on through its note line, its rows and a row under them; a line set under those is the
    case, and a row in the columns under that line shows whether the table went on past it."""
    pdf, p = head()
    put(p, 85, ["", "Dune", "Fern", "8.5"])
    put(p, 95, ["", "Elm", "Gale", "7.5"])
    return pdf, p


READ_ON = [NOTE, *ROWS, ["", "Dune", "Fern", "8.5"]]


def test_the_table_goes_on_through_a_line_that_fits():
    pdf, p = gone_on()
    put(p, 90, ["", "Fir", "Hale", "6.5"])
    assert read(pdf)[0].rows == READ_ON + [["", "Fir", "Hale", "6.5"], ["", "Elm", "Gale", "7.5"]]


@pytest.mark.parametrize("x", [26, 45])
def test_a_sentence_set_across_the_gutters_ends_the_table(x):
    """A line of running text, its words falling between the columns' edges, crosses the gutters: set anywhere, or
    starting at a column's edge."""
    pdf, p = gone_on()
    tight(p, x, 90, ["Boards", "of", "Sixty", "sat", "within", "Cedarwoods", "and", "Vales", "pasted", "it"])
    assert read(pdf)[0].rows == READ_ON


def test_a_name_running_a_little_into_the_next_column_runs_across_no_gutter():
    """A name in one word running on into the white and 0.4 mm past where the next column starts: it reaches no more
    than SNAP into that column, and crosses nothing."""
    pdf, p = gone_on()
    p.text(80.4, 90, "Cedarwoodlanemossyfe", 9, align="right")
    p.text(110, 90, "6.5", 9)
    assert read(pdf)[0].rows[len(READ_ON)] == ["", "Cedarwoodlanemossyfe", "", "6.5"]


def test_an_edge_one_row_has_is_no_columns_edge():
    """A value set flush right with one row's value alone (no heading's edge, no run of lines sharing it)."""
    pdf, p = gone_on()
    p.text(88.83, 90, "Zo", 9, align="right")
    assert read(pdf)[0].rows == READ_ON


def test_a_group_heading_in_bold_goes_whole_to_its_first_words_column():
    """A bold heading at the table's left edge whose last word starts where the second column starts: one cell."""
    pdf, p = head()
    p.text(20, 80, "Northernpools", 9, bold=True)
    p.text(45, 80, "Pool", 9, bold=True)
    put(p, 85, ["", "Dune", "Fern", "8.5"])
    [t] = read(pdf)
    assert t.rows[3] == ["Northernpools Pool", "", "", ""] and 3 in t.groups


def test_a_bold_heading_at_the_tables_left_edge_over_a_row_in_its_columns_is_a_group_heading():
    """A bold line of one segment set apart, starting where the table starts, over rows set in its columns (here
    the note line, then a row): it heads a part of the table."""
    pdf, p = head()
    put(p, 80, ["Second Pool"], bold=True)
    _note_line(p, 85)
    put(p, 89.5, ["", "Dune", "Fern", "8.5"])
    [t] = read(pdf)
    assert t.rows[3] == ["Second Pool", "", "", ""] and 3 in t.groups
    assert len(t.rows) == 6


@pytest.mark.parametrize("where", ["right of the left edge", "larger", "over a line in column one",
                                   "over a row at its left edge", "over a line in no column of the table's"])
def test_a_bold_line_of_one_segment_that_heads_no_group_ends_the_table(where):
    pdf, p = head()
    put(p, 85, ["", "Dune", "Fern", "8.5"])
    x, size = (26 if where == "right of the left edge" else 20), (11 if where == "larger" else 9)
    p.text(x, 90, "Keys", size, bold=True)
    if where == "over a line in column one":
        p.text(20, 95, "-", 9, bold=True)                # at the column's edges, within it
        p.text(28.8, 95, "x", 9, align="right")
    elif where == "over a row at its left edge":
        p.text(20, 95, "Seenagaintodd", 9)               # one segment, set apart at a column's edge
        p.text(45, 95, "Walker", 9)
    elif where == "over a line in no column of the table's":
        for k, (a, b) in enumerate((("Pale", "Sand"), ("Deep", "Rust"), ("Ashen", "Teal"))):
            put(p, 95 + 4.5 * k, [(30, a), (60, b)])     # a run of three lines, aligned with each other alone
    else:
        put(p, 95, ["", "Elm", "Gale", "7.5"])
    assert read(pdf)[0].rows == READ_ON


@pytest.mark.parametrize("edge", ["right", "centre"])
def test_a_segment_aligned_by_its_right_edge_or_its_centre_alone_fits(edge):
    """Two words set flush right with the rows' names (no left edge, centre or first word's right-hand edge of the
    table's), or a value centred under its heading (its edges at none of the table's)."""
    pdf, p = gone_on()
    if edge == "right":
        p.text(53.8, 90, "Cy Ash", 9, align="right")
        put(p, 90, ["", "", "Fern", "8.5"])
    else:
        put(p, 90, ["", "Fir", "Hale"])
        p.text(114.4, 90, "9.25", 9, align="centre")
    row = ["", "Cy Ash", "Fern", "8.5"] if edge == "right" else ["", "Fir", "Hale", "9.25"]
    assert read(pdf)[0].rows == READ_ON + [row, ["", "Elm", "Gale", "7.5"]]


def test_a_box_that_holds_the_table_too_ends_it_nowhere():
    """A frame drawn round the whole table, the lines read on inside it: no box drawn under the table."""
    pdf, p = gone_on()
    p.rect(16, 50, 132, 98)
    assert read(pdf)[0].rows == READ_ON + [["", "Elm", "Gale", "7.5"]]


def test_a_line_one_word_of_which_is_boxed_is_read_on():
    pdf, p = gone_on()
    put(p, 90, ["", "Fir", "Hale", "6.5"])
    p.rect(108, 89, 118, 93)
    assert read(pdf)[0].rows == READ_ON + [["", "Fir", "Hale", "6.5"], ["", "Elm", "Gale", "7.5"]]


def test_a_heading_in_the_headers_type_over_rows_set_smaller_is_a_title():
    """The rows set smaller than the header: a bold line at the left edge in the header's type is larger than the
    rows', a title over what follows, no group's heading."""
    pdf, p = head(size=10, rows_size=8)
    put(p, 85, ["", "Dune", "Fern", "8.5"], size=8)
    p.text(20, 90, "Keys", 10, bold=True)
    put(p, 95, ["", "Elm", "Gale", "7.5"], size=8)
    assert read(pdf)[0].rows == READ_ON


def test_a_heading_a_hair_larger_than_the_rows_is_their_size():
    """Type sizes within SIZE_SLACK are one: a group's heading."""
    pdf, p = gone_on()
    p.text(20, 90, "Keys", 9.05, bold=True)
    t = read(pdf)[0]
    assert t.rows == READ_ON + [["Keys", "", "", ""], ["", "Elm", "Gale", "7.5"]] and 4 in t.groups


def test_a_group_heading_heads_a_row_of_several_segments_set_at_the_tables_left_edge():
    pdf, p = head()
    p.text(20, 80, "Second Pool", 9, bold=True)
    put(p, 85, ["7", "Dune", "Fern", "8.5"])
    t = read(pdf)[0]
    assert t.rows[3:] == [["Second Pool", "", "", ""], ["7", "Dune", "Fern", "8.5"]] and t.groups == (3,)


def test_a_plain_heading_across_the_gutters_goes_whole_to_its_first_words_column():
    pdf, p = head()
    tight(p, 20, 80, ["Westerly", "winds", "swept", "the", "far", "moor", "and", "the", "low", "fens"])
    put(p, 85, ["", "Dune", "Fern", "8.5"])
    t = read(pdf)[0]
    assert t.rows[3:] == [["Westerly winds swept the far moor and the low fens", "", "", ""],
                          ["", "Dune", "Fern", "8.5"]]
    assert t.groups == (3,)


def test_a_segment_aligned_with_nothing_ends_the_table():
    """A form's line, its fields at no edge of the table's or of a run of lines."""
    pdf, p = gone_on()
    put(p, 90, [(23, "Seen:"), (52, "Kept:"), (95, "Sign:")])
    assert read(pdf)[0].rows == READ_ON


def test_edges_a_run_of_three_lines_shares_are_the_bodys_two_are_not():
    """Values in a column no heading names, set flush right on every line: the table goes on through them when three
    lines share their edge, not two."""
    for n, goes_on in ((3, True), (2, False)):
        pdf, p = head()
        for k in range(n):
            put(p, 80 + 4.5 * k, [str(k + 3), "Cedar", "Vale", "9.5"])
            p.text(135, 80 + 4.5 * k, f"{k + 1}.25", 9, align="right")
        assert (len(read(pdf)[0].rows) == 3 + n) is goes_on


def _reading_of(pdf: PdfSpec, head: int = 1, rows=(2, 3)):
    page = read_pdf(pdf.build()).pages[0]
    lines = body_table._body_lines(page, None)
    k = next(j for j, line in enumerate(lines) if any(w.text == "Place" for w in line.words))
    return lines, columns._Reading(lines, range(k, k + head), [k + r - 1 for r in rows], columns._Edges())


@pytest.mark.parametrize("line, rows, repeats, heads", [
    (["Rank", "Rider", "Team", "Points"], [["A", "Amber", "Quill", "Fast"], ["B", "Basil", "Reed", "Slow"]], True,
     False),
    ([(23, "Rank"), (48, "Rider"), (83, "Team"), (113, "Pts")], ROWS, False, True),
    ([(48, "Rider"), (113, "Pts")], [ROWS[0], ["2", "Basil", "Reed", "-"]], False, True),
    ([(23, "Rank"), (48, "Rider"), (83, "Team"), (113, "Pts")], [["A", "Amber", "Quill", "Fast"]], False, False),
    ([(23, "9"), (48, "Rider"), (83, "Team"), (113, "8.5")], ROWS, False, False),
])
def test_a_row_of_headings_repeats_the_header_or_sets_words_over_figures(line, rows, repeats, heads):
    """a bold line setting its segments at the edges of the header's (a header repeated), or a word with a
    letter over a column whose words in the rows are figures (marks, a dash, no value of their own), heads a table."""
    pdf, p = table(rows=rows)
    put(p, 80, line, bold=True)
    lines, reading = _reading_of(pdf, rows=range(2, 2 + len(rows)))
    k = len(lines) - 1
    assert (reading.repeats(k), reading.heads(k)) == (repeats, heads)


def test_a_header_repeated_flush_right_is_a_row_of_headings():
    """Its segments sharing the header's right edges in turn, their left edges and centres elsewhere."""
    pdf, p = table(rows=[["A", "Amber", "Quill", "Fast"]])
    for x, text in ((28.8, "Ra"), (55.6, "Rider"), (87.1, "Te"), (118.8, "Points")):
        p.text(x, 80, text, 9, bold=True, align="right")
    lines, reading = _reading_of(pdf, rows=[2])
    assert reading.repeats(len(lines) - 1)


@pytest.mark.parametrize("case", ["repeated", "over figures"])
def test_a_row_of_headings_starts_no_row_of_the_table_above(case):
    """Read on: a header repeated under rows of words, or headings over a column of figures, set under the rows with
    no row of their own: the reader's table with no row, or a title's line; neither a row of the table above."""
    rows = [["A", "Amber", "Quill", "Fast"], ["B", "Basil", "Reed", "Slow"]] if case == "repeated" else ROWS
    pdf, p = head(rows=rows)
    put(p, 80, ["Rank", "Rider", "Team", "Points"] if case == "repeated" else ["", "Rider", "Team", "Pts"], bold=True)
    assert read(pdf)[0].rows == [NOTE, *rows]


def test_a_line_boxed_under_the_table_ends_it():
    """A total drawn in a box of its own under the rows is the region pass's to read."""
    pdf, p = head()
    p.rect(18, 73, 125, 78)
    put(p, 74, ["", "Total", "", "23.5"], bold=True)
    assert read(pdf)[0].rows == [NOTE, *ROWS]
    pdf, p = head()
    put(p, 74, ["", "Total", "", "23.5"], bold=True)
    assert read(pdf)[0].rows == [NOTE, *ROWS, ["", "Total", "", "23.5"]]


def test_a_bold_line_over_a_header_the_reader_reads_rows_under_is_its_title():
    pdf, p = head()
    put(p, 85, ["", "Dune", "Fern", "8.5"])
    put(p, 90, ["", "Second", "", "23.5"], bold=True)
    put(p, 98, ["Seed", "Name", "Town", "Age"], bold=True)
    put(p, 104, ["7", "Holm", "Ivy", "30"])
    tables = read(pdf)
    assert tables[0].rows == READ_ON and tables[-1].columns == ["Seed", "Name", "Town", "Age"]


def test_a_value_beside_the_band_goes_to_its_column_at_that_side():
    """Words set left of the band's first cell or right of its last, in body columns the reader's rows put no word
    in: column one, the last."""
    pdf, p = head()
    for k in range(3):
        put(p, 80 + 4.5 * k, [(10, f"Ax{k}"), (45, "Cedar"), (80, "Vale"), (133, f"Bx{k}")])
    t = read(pdf)[0]
    assert t.rows[3:] == [[f"Ax{k}", "Cedar", "Vale", f"Bx{k}"] for k in range(3)]


def test_a_table_on_a_side_or_in_a_panel_is_not_the_readers_own():
    """Read on a side of tables set side by side, or in a panel: its lines on the page hold the other side's words."""
    from parseiropdf.pdf.reading import Source, table as reading_table
    for evidence in (Evidence.SIDE, Evidence.PANEL):
        t = reading_table(1, [(20, 40)], [], [], [], Source(Engine.READER, Evidence.HEADER_BAND | evidence))
        assert not columns._own(t)
    assert columns._own(reading_table(1, [(20, 40)], [], [], [], Source(Engine.READER, Evidence.HEADER_BAND)))


def test_a_table_set_beside_another_is_not_read_on():
    """Two tables drawn side by side, each read on its side: lines under them in the left one's columns stay out."""
    pdf = PdfSpec()
    p = report_page(pdf, body=False)
    for cells, rows in (([18, 32, 66, 82, 100], [["1", "Ash", "QA", "12.5"], ["2", "Birch", "QB", "11.0"]]),
                        ([106, 120, 154, 170, 188], [["3", "Dale", "QD", "9.0"], ["4", "Elm", "QE", "8.5"]])):
        p.pieces(62, cells).pieces(67, cells)
        for x, name in zip(cells, ["Place", "Walker", "Mark", "Tally"]):
            p.text(x + 1.5, 63, name, 9, bold=True)
        for k, row in enumerate(rows):
            for x, cell in zip(cells, row):
                p.text(x + 1.5, 68 + 5 * k, cell, 9)
        p.line(cells[0], 77, cells[-1])
        for x in cells[1:-1]:
            p.vline(x, 62, 67)
        p.vline(cells[0], 62, 77).vline(cells[-1], 62, 77)
    p.text(19.5, 78.5, "Leader:", 9, bold=True)         # a note line under the left-hand rows ends them
    p.text(33.5, 78.5, "Firwood", 9)
    for k, row in enumerate((["", "Gum", "QG", "6.5"], ["", "Hop", "QH", "5.5"])):
        for x, cell in zip([18, 32, 66, 82], row):
            if cell:
                p.text(x + 1.5, 83 + 5 * k, cell, 9)
    assert Evidence.SIDE in read(pdf, layers=Layer.LATTICE)[0].reading.source.evidence
    assert read(pdf) == read(pdf, layers=Layer.LATTICE)


# -- the header -----------------------------------------------------------------------------------------------------

def _header_only(p, header=HEADER):
    """A header drawn in a band of cells, with no row the reader reads under it."""
    band(p, 58, 64)
    put(p, 59.5, header, bold=True)


def test_a_header_drawn_in_a_band_goes_on_through_its_rows_the_reader_reads_none_of():
    """A name in bold under the header (the reader's table ends at it), then the block's lines in its columns."""
    pdf = PdfSpec()
    p = report_page(pdf, body=False)
    _header_only(p)
    for k, name in enumerate(("Amberley", "Basilton")):
        put(p, 70 + 15 * k, [name], bold=True)
        tight(p, 20, 75 + 15 * k, ["Seen", "today"])
        put(p, 80 + 15 * k, [(80, "Quill")])
    put(p, 104, [(17, "Seen:"), (52, "Kept:"), (95, "Sign:")])
    assert read(pdf, layers=Layer.LATTICE)[0].rows == []
    [t] = read(pdf)
    assert t.rows == [["Amberley", "", "", ""], ["Seen today", "", "", ""], ["", "", "Quill", ""],
                      ["Basilton", "", "", ""], ["Seen today", "", "", ""], ["", "", "Quill", ""]]
    assert t.groups == (0, 1, 3, 4)                     # a line of one segment at the table's left edge, not elsewhere


def test_a_header_read_from_its_words_with_no_row_heads_nothing_further():
    """A header set in bold, drawn in no band, under which the reader reads no row: a title's as often."""
    pdf = PdfSpec()
    p = report_page(pdf, body=False)
    put(p, 60, HEADER, bold=True)
    put(p, 70, ["Amberley"], bold=True)
    tight(p, 20, 75, ["Seen", "today"])
    put(p, 80, [(80, "Quill")])
    assert read(pdf, layers=Layer.LATTICE)[0].rows == []
    assert read(pdf) == read(pdf, layers=Layer.LATTICE)


def test_a_header_naming_a_column_twice_heads_nothing_further():
    """Two tables set side by side under one header read as one (the same headings twice): the region pass's."""
    pdf, p = head(header=["Walker", "Tally", "Walker", "Tally"])
    put(p, 85, ["", "Dune", "Fern", "8.5"])
    assert read(pdf, layers=Layer.LATTICE)[0].rows == []
    assert read(pdf) == read(pdf, layers=Layer.LATTICE)


def test_a_header_with_a_figure_heads_nothing_further():
    """A box of totals read as a header (a label and its figures): no table goes on under it."""
    pdf = PdfSpec()
    p = report_page(pdf, body=False)
    _header_only(p, ["Sum", "Six", "12", "34"])
    put(p, 70, ["Amberley"], bold=True)
    tight(p, 20, 75, ["Seen", "today"])
    put(p, 80, [(80, "Quill")])
    assert read(pdf) == read(pdf, layers=Layer.LATTICE)


def test_a_bold_line_over_columns_of_figures_under_a_header_with_no_row_is_its_last_line():
    """Headings set a line under the header the reader read, over values: they join the header, no row."""
    pdf = PdfSpec()
    p = report_page(pdf, body=False)
    _header_only(p, ["Place", "Walker", "", ""])
    put(p, 66, ["", "", "Sa", "Sb"], bold=True)
    p.text(24, 72, "1", 9, bold=True, align="right")
    p.text(45, 72, "Northern", 9, bold=True)
    for k in range(3):
        p.text(24, 77 + 4.5 * k, str(k + 1), 9, align="right")
        put(p, 77 + 4.5 * k, ["", "Cedar", f"{k}.5", f"{k}.25"])
    assert len(read(pdf, layers=Layer.LATTICE)) == 2
    [t] = read(pdf)
    assert all("Sa" not in " ".join(r) for r in t.rows)
    assert t.columns == ["Place", "Walker", "Sa", "Sb"]             # and they name the columns under them
    assert t.rows[0] == ["1", "Northern", "", ""] and len(t.rows) == 4


def _lap_header(p, top: float = 59.5, words=(("Lap", 60), ("Split", 85), ("Gap", 110)), lines=1):
    """A header drawn in a band of two cells: "Walker", and one cell holding headings set a word space apart (on one
    printed line, or each on a line of its own a little lower)."""
    p.pieces(58, [18, 43, 130]).pieces(64 + 4 * (lines - 1), [18, 43, 130])
    for x in (18, 43, 130):
        p.vline(x, 58, 64 + 4 * (lines - 1))
    put(p, top, [(20, "Walker")], bold=True)
    for k, (word, x) in enumerate(words):
        p.text(x, top + 4 * (k % lines), word, 9, bold=True)


def _laps(p, top: float = 66):
    for k, (name, a, b, c) in enumerate((("Amber", "1", "12.5", "0.4"), ("Basil", "2", "11.0", "0.9"),
                                         ("Cedar", "3", "10.5", "1.2"))):
        put(p, top + 4.5 * k, [(20, name), (60, a), (85, b), (110, c)])


def test_headings_a_word_space_apart_in_one_cell_each_over_a_column_of_its_own_name_each():
    """Words in one drawn heading cell set a word space apart, each over a column of values of its own, are headings
    of those columns ()."""
    pdf = PdfSpec()
    p = report_page(pdf, body=False)
    _lap_header(p)
    _laps(p)
    assert [t.columns for t in read(pdf, layers=Layer.LATTICE)] == [["Walker", "Lap Split Gap"]]
    [t] = read(pdf)
    assert t.columns == ["Walker", "Lap", "Split", "Gap"]
    assert t.rows == [["Amber", "1", "12.5", "0.4"], ["Basil", "2", "11.0", "0.9"], ["Cedar", "3", "10.5", "1.2"]]
    assert t.reading.source.engine is Engine.COLUMNS


def test_words_of_one_cell_set_on_lines_of_their_own_are_one_heading():
    """The cell's words each on a printed line of its own (a label over a heading), over two columns of values: one
    heading, as the reader reads it."""
    pdf = PdfSpec()
    p = report_page(pdf, body=False)
    _lap_header(p, words=(("Lap", 60), ("Split", 85)), lines=2)
    for k, (name, a, b) in enumerate((("Amber", "1", "12.5"), ("Basil", "2", "11.0"), ("Cedar", "3", "10.5"))):
        put(p, 70 + 4.5 * k, [(20, name), (60, a), (85, b)])
    assert read(pdf) == read(pdf, layers=Layer.LATTICE)


def test_words_of_one_cell_over_one_column_are_one_heading():
    """Two words set a word space apart over one column of values wider than both: one heading."""
    pdf = PdfSpec()
    p = report_page(pdf, body=False)
    _lap_header(p, words=(("Lap", 60), ("Split", 70)))
    for k, name in enumerate(("Amber", "Basil", "Cedar")):
        put(p, 66 + 4.5 * k, [(20, name), (60, "Northernmostwood")])
    [t] = read(pdf)
    assert [t] == read(pdf, layers=Layer.LATTICE) and t.reading.source.engine is Engine.READER


def test_a_heading_in_a_header_read_from_its_words_is_the_readers():
    """No band of cells: a heading of two words a printed space apart, each over a column of values of its own (the
    space wider than a gutter's least), stays the reader's one heading: a header read from its words is a title's as
    often."""
    pdf = PdfSpec()
    p = report_page(pdf, body=False)
    put(p, 59.5, [(20, "Walker"), (60, "Lap Split")], bold=True)
    for k, (name, a, b) in enumerate((("Amber", "1", "12.5"), ("Basil", "2", "11.0"), ("Cedar", "3", "10.5"))):
        put(p, 66 + 4.5 * k, [(20, name), (60, a), (67.1, b)])
    [t] = read(pdf)
    assert t.columns == ["Walker", "Lap Split"]
    assert [t] == read(pdf, layers=Layer.LATTICE) and t.reading.source.engine is Engine.READER


def _depth(p, under=(("Sa", 82), ("Sb", 105)), stacked=False):
    """A header drawn in a band, "Place" and "Walker" (or "Walker" over "Name", stacked), a bold line of headings set
    under it, and its rows: a group's line in bold, then three, their values in two columns the band names none of."""
    p.pieces(58, [18, 43, 78, 130]).pieces(64 + 2 * stacked, [18, 43, 78, 130])
    put(p, 59.5, ["Place", "Walker"], bold=True)
    if stacked:
        p.text(45, 62.5, "Name", 9, bold=True)
    for word, x in under:
        p.text(x, 66, word, 9, bold=True)
    p.text(24, 72 + 2 * stacked, "1", 9, bold=True, align="right")
    p.text(45, 72 + 2 * stacked, "Northern", 9, bold=True)
    for k in range(3):
        p.text(24, 77 + 2 * stacked + 4.5 * k, str(k + 1), 9, align="right")
        put(p, 77 + 2 * stacked + 4.5 * k, [(45, "Cedar"), (82, f"{k}.5"), (105, f"{k}.25")])


@pytest.mark.parametrize("stacked", [False, True])
def test_a_header_line_set_under_the_band_names_the_columns_it_reaches(stacked):
    """The header's depth from the edges: headings in bold set under the header the reader read, each over a column
    of values the header names none of, name those columns; under a heading stacked on two lines too."""
    pdf = PdfSpec()
    p = report_page(pdf, body=False)
    _depth(p, stacked=stacked)
    [t] = read(pdf)
    assert t.columns == ["Place", "Walker Name" if stacked else "Walker", "Sa", "Sb"]
    assert t.rows[0] == ["1", "Northern", "", ""]
    assert t.rows[1] == ["1", "Cedar", "0.5", "0.25"]


@pytest.mark.parametrize("under", [(("Walker", 45), ("Sb", 105)), (("Sa", 82), ("6", 105))])
def test_a_line_under_the_band_over_a_named_column_or_with_a_figure_names_none(under):
    """A word of the line over a column the header names (its heading again), or a figure: no line of headings."""
    pdf = PdfSpec()
    p = report_page(pdf, body=False)
    _depth(p, under)
    assert all(t.columns[:2] == ["Place", "Walker"] and len(t.columns) == 2 for t in read(pdf)
               if t.columns[0] == "Place")


def _cells_of_one(p, words):
    """A header drawn in a band of three cells, "Walker", one holding `words` (each at an x), and "Gap"."""
    p.pieces(58, [18, 43, 108, 130]).pieces(64, [18, 43, 108, 130])
    for x in (18, 43, 108, 130):
        p.vline(x, 58, 64)
    put(p, 59.5, [(20, "Walker"), (110, "Gap")], bold=True)
    for text, x in words:
        p.text(x, 59.5, text, 9, bold=True)


def test_a_heading_word_over_a_column_no_row_fills_names_an_empty_column():
    """Words of one cell set a word space apart, one over a column of values, the other over none: each names its
    own, the second an empty column."""
    pdf = PdfSpec()
    p = report_page(pdf, body=False)
    _cells_of_one(p, (("Lap", 45), ("Note", 80)))
    for k, (name, a, g) in enumerate((("Amber", "1", "0.4"), ("Basil", "2", "0.9"), ("Cedar", "3", "1.2"))):
        put(p, 66 + 4.5 * k, [(20, name), (45, a), (110, g)])
    [t] = read(pdf)
    assert t.columns == ["Walker", "Lap", "Note", "Gap"] and t.rows[0] == ["Amber", "1", "", "0.4"]


def test_a_heading_word_over_a_column_of_another_columns_values_names_none():
    """A cell's second word set over values the reader puts in the next column (their middles in its cell): no
    heading of its own; the cell stays one heading."""
    pdf = PdfSpec()
    p = report_page(pdf, body=False)
    p.pieces(58, [18, 43, 78, 108]).pieces(64, [18, 43, 78, 108])
    for x in (18, 43, 78, 108):
        p.vline(x, 58, 64)
    put(p, 59.5, [(20, "Walker"), (45, "Lap"), (70, "Split"), (95, "Gap")], bold=True)
    for k, (name, a, g) in enumerate((("Amber", "1", "0:01:12.45"), ("Basil", "2", "0:01:13.05"),
                                      ("Cedar", "3", "0:01:14.25"))):
        put(p, 66 + 4.5 * k, [(20, name), (45, a), (71, g)])
    assert [t.columns for t in read(pdf)] == [["Walker", "Lap Split", "Gap"]]
    assert read(pdf) == read(pdf, layers=Layer.LATTICE)


def test_a_header_with_no_row_names_no_column_of_its_words():
    """Words of one cell set a word space apart, no row under them: nothing shows they head columns of their own."""
    pdf = PdfSpec()
    p = report_page(pdf, body=False)
    _lap_header(p)
    assert [t.columns for t in read(pdf)] == [["Walker", "Lap Split Gap"]]


def test_a_label_over_two_columns_names_neither_alone():
    """A label drawn over two cells of the band, one over values and one over none: no column's own heading."""
    pdf = PdfSpec()
    p = report_page(pdf, body=False)
    p.pieces(58, [18, 43, 108]).pieces(62.5, [43, 108]).pieces(67, [18, 43, 78, 108])
    for x in (18, 43, 108):
        p.vline(x, 58, 67)
    p.vline(78, 62.5, 67)
    p.text(20, 61, "Walker", 9, bold=True)
    for x, top, text in ((45, 59, "Lap"), (80, 59, "Times"), (45, 63.5, "Split"), (80, 63.5, "Gap")):
        p.text(x, top, text, 9, bold=True)
    for k, (name, a) in enumerate((("Amber", "1.5"), ("Basil", "2.5"), ("Cedar", "3.5"))):
        put(p, 70 + 4.5 * k, [(20, name), (45, a)])
    assert [t.columns for t in read(pdf)] == [["Walker", "Lap Times Split", "Lap Times Gap"]]


def _no_row(pdf: PdfSpec):
    """The page's tables as the engine is given them, the first as if the reader had read no row under its header."""
    import dataclasses
    page, lines, readings = _readings(pdf)
    return page, lines, [dataclasses.replace(readings[0], rows=(), left_out=())]


@pytest.mark.parametrize("first", ["plain", "of one segment"])
def test_a_first_line_plain_or_of_one_segment_is_a_row_though_over_figures(first):
    """Under a header the reader read no row under, the first line read on is its header's last line only when bold
    and of two segments or more: a plain row with a word over figures (a mark of no value), or a group's heading
    over a column of ranks, is a row."""
    from parseiropdf.pdf.reading import as_body_table
    pdf = PdfSpec()
    p = report_page(pdf, body=False)
    _header_only(p)
    if first == "plain":
        put(p, 66, ["1", "Cedar", "Vale", "NCP"])
    else:
        p.text(20, 66, "Northern", 9, bold=True)
    for k in range(3):
        put(p, 70.5 + 4.5 * k, [str(k + 2), "Cedar", "Vale", f"{k}.5"])
    [t] = [as_body_table(r) for r in columns.replace(*_no_row(pdf))]
    assert t.columns == HEADER and len(t.rows) == 4
    assert t.rows[0] == (["1", "Cedar", "Vale", "NCP"] if first == "plain" else ["Northern", "", "", ""])


# -- a header alone --------------------------------------------------------------------------------

TITLES = ["Ember", "Frost", "Grove"]
LISTS = [["Dale", "Eden", "Fife"], ["Gill", "Hart", "Iles"], ["Jory", "Kemp", "Lowe"]]


def three(p, top: float, cells, bold: bool = False):
    put(p, top, cells, bold=bold, xs=(20, 62, 102))


def alone(p, top: float = 58):
    """A header of three titles drawn in a band of cells, under which the reader reads no row."""
    band(p, top, top + 6, xs=(18, 60, 100, 140))
    three(p, top + 1.5, TITLES, bold=True)


def test_a_header_alone_heads_the_table_under_it_its_bold_line_the_first_row():
    """Three titles in a band, then a bold line of three names set at the titles' edges and lists under them: the
    reader reads the names as a new header over the lists; a header alone heads the lines set in its columns under it
, and while it has no row, the bold line is its first row, not a header repeated."""
    pdf = PdfSpec()
    p = report_page(pdf, body=False)
    alone(p)
    three(p, 70, ["Ashby", "Birch", "Coyle"], bold=True)
    for k, row in enumerate(LISTS):
        three(p, 75 + 4.5 * k, row)
    assert [t.columns for t in read(pdf, layers=Layer.LATTICE)] == [TITLES, ["Ashby", "Birch", "Coyle"]]
    [t] = read(pdf)
    assert t.columns == TITLES
    assert t.rows == [["Ashby", "Birch", "Coyle"], *LISTS]
    assert t.reading.source.engine is Engine.COLUMNS


def test_a_table_taken_in_keeps_its_group_headings():
    pdf = PdfSpec()
    p = report_page(pdf, body=False)
    alone(p)
    three(p, 70, ["Ashby", "Birch", "Coyle"], bold=True)
    three(p, 75, LISTS[0])
    p.text(20, 79.5, "Reserves", 9, bold=True)
    three(p, 84, LISTS[1])
    three(p, 88.5, LISTS[2])
    assert read(pdf, layers=Layer.LATTICE)[1].groups == (1,)
    [t] = read(pdf)
    assert t.rows == [["Ashby", "Birch", "Coyle"], LISTS[0], ["Reserves", "", ""], *LISTS[1:]] and t.groups == (2,)


def test_a_header_alone_over_a_table_headed_over_figures_takes_its_header_as_its_depth():
    """The table under a header alone heads columns of figures the band names none of: its header is the header's
    last line, naming the columns it reaches."""
    pdf = PdfSpec()
    p = report_page(pdf, body=False)
    p.pieces(58, [18, 43, 78, 130]).pieces(64, [18, 43, 78, 130])
    put(p, 59.5, ["Place", "Walker"], bold=True)
    put(p, 70, [(82, "Sa"), (105, "Sb")], bold=True)
    for k in range(3):
        p.text(24, 75 + 4.5 * k, str(k + 1), 9, align="right")
        put(p, 75 + 4.5 * k, [(45, "Cedar"), (82, f"{k}.5"), (105, f"{k}.25")])
    assert [t.columns for t in read(pdf, layers=Layer.LATTICE)] == [["Place", "Walker"], ["Sa", "Sb"]]
    [t] = read(pdf)
    assert t.columns == ["Place", "Walker", "Sa", "Sb"] and t.rows[0] == ["1", "Cedar", "0.5", "0.25"]


def test_no_table_is_found_over_the_lines_a_table_read_on_holds():
    """A header alone, its first two columns set close, read on through two bold headings stacked at its left edge
    (the second one segment, a word over each of those columns) and the lists under them: those headings head the
    lists in the table read on, and are no header of a table found over the same lines."""
    pdf = PdfSpec()
    p = report_page(pdf, body=False)
    band(p, 58, 64, xs=(18, 31, 60, 90))
    put(p, 59.5, [(20, "Ember"), (32, "Frost"), (62, "Grove")], bold=True)
    p.text(20, 68, "Nord", 9, bold=True)
    put(p, 70.5, [(20, "Ashwoo"), (32.4, "Elm")], bold=True)              # one segment, a gutter wide
    for k, (a, b) in enumerate((("Dale", "Eden"), ("Gill", "Hart"), ("Jory", "Kemp"), ("Moss", "Nash"))):
        put(p, 75 + 4.5 * k, [(20, a), (32.5, b), (62, "x")])
    [t] = read(pdf)
    assert t.columns == ["Ember", "Frost", "Grove"] and len(t.rows) == 6 and t.groups == (0, 1)


def test_two_tables_each_with_rows_the_second_under_the_firsts_header_again_stay_two():
    """a header repeated over rows of its own heads a table of its own, under a table with rows."""
    pdf = PdfSpec()
    p = report_page(pdf, body=False)
    alone(p)
    for k, row in enumerate(LISTS[:2]):
        three(p, 66 + 4.5 * k, row)
    alone(p, 80)
    three(p, 88, LISTS[2])
    three(p, 92.5, ["Moss", "Nash", "Orme"])
    assert read(pdf) == read(pdf, layers=Layer.LATTICE)
    assert len(read(pdf)) == 2


def test_a_header_alone_over_its_own_words_again_heads_no_table_of_them():
    """The header's words again over rows, under a header alone: a table of its own, not the first row."""
    pdf = PdfSpec()
    p = report_page(pdf, body=False)
    alone(p)
    three(p, 70, TITLES, bold=True)
    for k, row in enumerate(LISTS):
        three(p, 75 + 4.5 * k, row)
    assert read(pdf) == read(pdf, layers=Layer.LATTICE)


def test_a_header_alone_over_a_table_a_line_of_which_runs_across_its_gutters_stands():
    pdf = PdfSpec()
    p = report_page(pdf, body=False)
    alone(p)
    three(p, 70, ["Ashby", "Birch", "Coyle"], bold=True)
    three(p, 75, LISTS[0])
    tight(p, 20, 79.5, ["Gillmoor", "Hartwell", "Ilesbury", "Westmarch"])
    p.text(102, 79.5, "Iles", 9)
    three(p, 84, LISTS[2])
    assert read(pdf) == read(pdf, layers=Layer.LATTICE)
    assert len(read(pdf)) == 2


def test_a_header_read_from_its_words_with_no_row_takes_no_table_in():
    """A header set in bold, drawn in no band, the reader reading no row under it (a title's as often): the lines
    under it and the table under them stay as read."""
    pdf = PdfSpec()
    p = report_page(pdf, body=False)
    put(p, 60, HEADER, bold=True)
    put(p, 70, ["Amberley"], bold=True)
    tight(p, 20, 75, ["Seen", "today"])
    put(p, 80, [(80, "Quill")])
    put(p, 88, ["Seed", "Name", "Town", "Age"], bold=True)
    for k, row in enumerate(ROWS):
        put(p, 93 + 4.5 * k, row)
    assert [t.columns for t in read(pdf, layers=Layer.LATTICE)] == [HEADER, ["Seed", "Name", "Town", "Age"]]
    assert read(pdf) == read(pdf, layers=Layer.LATTICE)


def test_a_header_alone_over_the_lattices_table_stands():
    pdf = PdfSpec()
    p = report_page(pdf, body=False)
    alone(p)
    for top in (68, 73, 78, 83):
        p.line(18, top, 140)
    for x in (18, 60, 100, 140):
        p.vline(x, 68, 83)
    three(p, 69.5, ["Ashby", "Birch", "Coyle"], bold=True)
    three(p, 74.5, LISTS[0])
    three(p, 79.5, LISTS[1])
    tables = read(pdf)
    assert tables[1].reading.source.engine is Engine.LATTICE
    assert tables == read(pdf, layers=Layer.LATTICE)


# -- words to columns -----------------------------------------------------------------------------------------------

def test_a_body_column_across_the_readers_columns_that_no_row_votes_for_is_no_column():
    """A header drawn in a band of four cells, the last wide, a label set left of them (the reader names the first
    column with it), and lines the reader leaves out: a rank and a remark left of the cells, a name in each cell; one
    line sets a cell of two words across the last two cells, a word at each cell's edge and no gutter between them.
    Read on, that line leaves one body column across two of the reader's columns, which no row of the reader's votes
    for: no column. Each segment in it goes to the reader's column holding its first word, whole; the lines' words
    left of the first cell go to the first (then named by the label, a heading of its own)."""
    pdf = PdfSpec()
    p = report_page(pdf, body=False)
    cells = [100, 116, 132, 148, 190]
    band(p, 58, 64, xs=cells)
    p.text(15, 59.5, "Lots", 9, bold=True)
    for x, name in zip(cells, ["Aa", "Bb", "Cc", "Ee"]):
        p.text(x + 1, 59.5, name, 9, bold=True)
    rows = [("1", ["Pale", "beats", "Teal"], ["Ash", "Elm", "Oak", "Yew"]),
            ("2", ["Teal", "beats", "Pale"], ["Elm", "Ash", "Yew", "Oak"])]
    for k, (rank, remark, names) in enumerate(rows):
        p.text(16, 67 + 4.5 * k, rank, 9)
        tight(p, 22, 67 + 4.5 * k, remark)
        for x, name in zip(cells, names):
            p.text(x + 1, 67 + 4.5 * k, name, 9)
    p.text(16, 76, "3", 9)
    tight(p, 22, 76, ["Sand", "beats", "Rust"])
    put(p, 76, [(101, "Ash"), (117, "Elm"), (133, "Oakwood,"), (148.5, "Yew")])     # the last two: one segment
    assert read(pdf, layers=Layer.LATTICE)[0].unplaced == 3
    [t] = read(pdf)
    assert t.columns == ["Lots", "Aa", "Bb", "Cc", "Ee"]
    assert t.rows == [["1 Pale beats Teal", "Ash", "Elm", "Oak", "Yew"],
                      ["2 Teal beats Pale", "Elm", "Ash", "Yew", "Oak"],
                      ["3 Sand beats Rust", "Ash", "Elm", "Oakwood, Yew", ""]]


# -- lines left out ---------------------------------------------------------------------------------------------

def _heats(p, right: bool = False, words: bool = False, last: str = "Tally"):
    """Lots under a header drawn in a band (read from its words with `words`): a label set left of the first cell on
    each lot's first line, which the reader leaves out (it fits no heading); with `right`, a word set right of the
    last column too."""
    if not words:
        band(p, 58.5, 64.5, xs=(38, 58, 93, 110))
    put(p, 60, [(40, "Slot"), (60, "Walker"), (95, last)], bold=True)
    for k in range(3):
        top = 67 + 9 * k
        put(p, top, [(14, f"S{k + 1}:"), (41, "A"), (60, f"Walk{k}a"), (95, f"{k}.5")])
        put(p, top + 4.5, [(41, "B"), (60, f"Walk{k}b"), (95, f"{k}.0")])
        if right:
            p.text(150, top, f"Side{k}", 9)


def _under_heats(p):
    """Under the lots, a note's line (a bold label, then words within a word space each at a column's edge: one
    segment, where the reader ends its table) and a lot's line in their columns."""
    p.text(40, 97, "Reservess:", 9, bold=True)
    p.text(60, 97, "Walk9z", 9)
    p.text(72.9, 97, "Fenwickmoor", 9)
    p.text(95, 97, "9.0", 9)
    put(p, 102, [(41, "D"), (60, "Walk9d"), (95, "9.5")])


def test_a_line_left_out_with_a_label_left_of_the_first_heading_is_a_row():
    pdf = PdfSpec()
    p = report_page(pdf, body=False)
    _heats(p)
    assert read(pdf, layers=Layer.LATTICE)[0].unplaced == 3
    [t] = read(pdf)
    assert t.unplaced == 0 and len(t.rows) == 6
    assert t.rows[0] == ["S1: A", "Walk0a", "0.5"]


def test_a_table_with_rows_reads_its_lines_left_out_whatever_its_header_holds():
    """A header in a band holding a figure heads no line it has no row over (a box of totals); over rows of its own
    its lines left out are read."""
    pdf = PdfSpec()
    p = report_page(pdf, body=False)
    _heats(p, last="2026")
    [t] = read(pdf)
    assert t.unplaced == 0 and len(t.rows) == 6


def test_a_table_with_rows_reads_its_lines_left_out_and_nothing_under_it():
    """Its lines left out that fit are rows; the lines under its last line, though they fit, are not read."""
    pdf = PdfSpec()
    p = report_page(pdf, body=False)
    _heats(p)
    _under_heats(p)
    [t] = read(pdf)
    assert t.unplaced == 0 and len(t.rows) == 6 and t.rows[-1] == ["B", "Walk2b", "2.0"]


def test_a_header_read_from_its_words_with_rows_and_lines_left_out_is_not_read_on():
    pdf = PdfSpec()
    p = report_page(pdf, body=False)
    _heats(p, words=True)
    _under_heats(p)
    assert read(pdf, layers=Layer.LATTICE)[0].unplaced == 3
    assert read(pdf) == read(pdf, layers=Layer.LATTICE)


def test_a_line_left_out_that_runs_across_the_gutters_stays_out():
    pdf = PdfSpec()
    p = report_page(pdf, body=False)
    band(p, 58.5, 64.5, xs=(38, 58, 93, 110))
    put(p, 60, [(40, "Slot"), (60, "Walker"), (95, "Tally")], bold=True)
    for k in range(3):
        top = 67 + 9 * k
        if k == 1:
            p.text(14, top, "S2:", 9)
            tight(p, 41, top, ["Westerly", "winds", "swept", "the", "far", "moor", "and", "fens"])
        else:
            put(p, top, [(14, f"S{k + 1}:"), (41, "A"), (60, f"Walk{k}a"), (95, f"{k}.5")])
        put(p, top + 4.5, [(41, "B"), (60, f"Walk{k}b"), (95, f"{k}.0")])
    [t] = read(pdf)
    assert t.unplaced == 1 and len(t.rows) == 5


def test_a_line_left_out_whose_last_word_runs_past_the_last_column_is_a_row():
    """A word that starts in the column furthest right and ends past it is that column's, not a table's set beside."""
    pdf = PdfSpec()
    p = report_page(pdf, body=False)
    band(p, 58.5, 64.5, xs=(38, 58, 93, 110))
    put(p, 60, [(40, "Slot"), (60, "Walker"), (95, "Tally")], bold=True)
    for k in range(3):
        top = 67 + 9 * k
        put(p, top, [(14, f"S{k + 1}:"), (41, "A"), (60, f"Walk{k}a"), (95, "1.50000005" if k == 1 else f"{k}.5")])
        put(p, top + 4.5, [(41, "B"), (60, f"Walk{k}b"), (95, f"{k}.0")])
    [t] = read(pdf)
    assert t.unplaced == 0 and t.rows[2] == ["S2: A", "Walk1a", "1.50000005"]


def test_a_line_left_out_with_a_word_right_of_the_last_column_stays_out():
    pdf = PdfSpec()
    p = report_page(pdf, body=False)
    _heats(p, right=True)
    assert read(pdf) == read(pdf, layers=Layer.LATTICE)


def test_a_value_of_a_line_left_out_goes_to_the_column_the_readers_rows_put_its_body_column_in():
    """Tallies set flush right with the rows', one of them so long that its middle lies in the cell left of theirs:
    the column the reader's rows put that body column's words in, not the cell holding its middle."""
    pdf = PdfSpec()
    p = report_page(pdf, body=False)
    band(p, 58.5, 64.5, xs=(38, 58, 93, 110))
    put(p, 60, [(40, "Slot"), (60, "Walker"), (95, "Tally")], bold=True)
    for k in range(3):
        top = 67 + 9 * k
        put(p, top, [(14, f"S{k + 1}:"), (41, "A"), (60, f"Walk{k}a")])
        p.text(100.3, top, "1234567.5" if k == 1 else f"{k}.5", 9, align="right")
        put(p, top + 4.5, [(41, "B"), (60, f"Walk{k}b"), (95, f"{k}.0")])
    [t] = read(pdf)
    assert t.rows[2] == ["S2: A", "Walk1a", "1234567.5"]


# -- a table found from its body -----------------------------------------------------------------------------------

def _stacked(p, run: int = 4, heading_lines=("Grp", "Seed Name", "Code")):
    """A header of headings stacked on three printed lines, one segment each (the reader starts no table at it), over
    a run of lines: a rank set flush right before the name it goes on with, and a code."""
    tops = (60, 61.6, 63.2)
    for top, text in zip(tops, heading_lines):
        if text == "Seed Name":
            p.tight_text(31, top, ["Seed", "Name"], 9, gap_pt=5, bold=True)
        elif text:
            p.text(100, top, text, 9, bold=True)
    for k, (rank, name) in enumerate((("1", "Walker"), ("12", "Ashwood"), ("7", "Birchleaf"), ("103", "Cy"))[:run]):
        top = 70 + 4.5 * k
        p.text(37.8, top, rank, 9, align="right")    # a rank set flush right before the name, within a word space
        tight(p, 40.6, top, [name])
        p.text(100, top, f"C{k}", 9)


def test_a_table_is_found_under_headings_stacked_on_their_own_lines():
    pdf = PdfSpec()
    p = report_page(pdf, body=False)
    _stacked(p)
    assert read(pdf, layers=Layer.LATTICE) == []
    [t] = read(pdf)
    assert t.reading.source.engine is Engine.COLUMNS and t.reading.source.evidence == Evidence.COLUMNS
    assert t.columns == ["Seed", "Name", "Grp Code"]
    assert t.rows[1] == ["12", "Ashwood", "C1"] and len(t.rows) == 4


def test_a_bold_line_far_above_the_stacked_headings_is_no_heading_of_theirs():
    pdf = PdfSpec()
    p = report_page(pdf, body=False)
    p.text(100, 54, "Lot", 9, bold=True)
    _stacked(p)
    [t] = read(pdf)
    assert t.columns == ["Seed", "Name", "Grp Code"]


@pytest.mark.parametrize("case", ["a header row", "a bold first row"])
def test_no_table_is_found_under_a_header_row_or_over_a_bold_line(case):
    """Where the lines are in no table (whatever the reader reads of them): a header line of two segments (a header
    row, which the reader reads or declines), or a bold first line under the headings, finds none."""
    pdf = PdfSpec()
    p = report_page(pdf, body=False)
    _stacked(p)
    if case == "a header row":
        p.text(100, 61.6, "Age", 9, bold=True)          # the line of "Seed Name" now has two segments
    else:
        p.text(37.8, 66.5, "0", 9, bold=True, align="right")
        p.text(40.6, 66.5, "Lead", 9, bold=True)
        p.text(100, 66.5, "CL", 9, bold=True)
    page = read_pdf(pdf.build()).pages[0]
    lines = body_table._body_lines(page, None)
    start = next(k for k, line in enumerate(lines) if any(w.text == "1" for w in line.words))
    if case == "a bold first row":
        start -= 1
    assert columns._found(page, lines, lambda k: True, start) is None
    ok = PdfSpec()
    _stacked(report_page(ok, body=False))
    page = read_pdf(ok.build()).pages[0]
    lines = body_table._body_lines(page, None)
    start = next(k for k, line in enumerate(lines) if any(w.text == "1" for w in line.words))
    assert columns._found(page, lines, lambda k: True, start) is not None


def _found_at(pdf: PdfSpec, free=lambda k: True, at: str = "1"):
    page = read_pdf(pdf.build()).pages[0]
    lines = body_table._body_lines(page, None)
    start = next(k for k, line in enumerate(lines) if any(w.text == at for w in line.words))
    return lines, start, columns._found(page, lines, free, start)


def test_a_table_is_found_through_lines_in_no_table_only_and_under_headings_in_none():
    """Its run stops at a line a table holds; a header line a table holds is none of its headings, and a table holds
    no header of one found."""
    pdf = PdfSpec()
    p = report_page(pdf, body=False)
    _stacked(p)
    p.text(100, 58.4, "Lot", 9, bold=True)              # a bold line directly over the stacked headings
    lines, start, (t, held) = _found_at(pdf)
    assert len(t.rows) == 4 and t.header[-1].text == "Lot Grp Code"
    lot = start - 4
    _, _, (t, held) = _found_at(pdf, lambda k: k not in (lot, start + 3))
    assert len(t.rows) == 3 and t.header[-1].text == "Grp Code"
    assert _found_at(pdf, lambda k: k != start - 1)[2] is None


@pytest.mark.parametrize("where", ["under the headings", "over them"])
def test_a_plain_line_is_no_heading_of_a_table_found(where):
    """A line in plain type between the stacked headings and the run, or directly over the headings."""
    pdf = PdfSpec()
    p = report_page(pdf, body=False)
    _stacked(p)
    if where == "over them":
        p.text(100, 58.4, "Lot", 9)
        assert _found_at(pdf)[2][0].header[-1].text == "Grp Code"
    else:
        p.text(100, 66, "Lot", 9)
        assert _found_at(pdf)[2] is None


@pytest.mark.parametrize("case", ["a run of two", "one heading line", "one column"])
def test_no_table_is_found_without_a_run_under_each_heading_or_stacked_headings(case):
    pdf = PdfSpec()
    p = report_page(pdf, body=False)
    if case == "a run of two":
        _stacked(p, run=2)
    elif case == "one column":
        _stacked(p, heading_lines=("Grp", "", "Code"))
        p.text(100, 61.6, "Cd", 9, bold=True)           # every heading over the code column
    else:
        p.tight_text(31, 63.2, ["Seed", "Name"], 9, gap_pt=5, bold=True)
        for k in range(4):
            p.text(37.8, 70 + 4.5 * k, str(k + 1), 9, align="right")
            tight(p, 40.6, 70 + 4.5 * k, [f"Walker{k}"])
    assert read(pdf) == []


def test_a_column_found_under_no_heading_joins_the_one_on_its_left():
    pdf = PdfSpec()
    p = report_page(pdf, body=False)
    _stacked(p)
    for k in range(4):
        p.text(75, 70 + 4.5 * k, f"x{k}", 9)
    [t] = read(pdf)
    assert t.columns == ["Seed", "Name", "Grp Code"] and t.rows[1] == ["12", "Ashwood x1", "C1"]


def test_a_line_found_across_the_columns_at_their_left_edge_heads_a_group_whole():
    """A sentence of one segment set at the table's left edge, running across its gutters, over rows in its columns:
    a group's heading, in the column of its first word."""
    pdf = PdfSpec()
    p = report_page(pdf, body=False)
    _stacked(p, run=2)
    tight(p, 31, 79, ["Boards", "of", "Sixty", "sat", "within", "Cedarwoods", "and", "Vales", "past", "it"])
    for k, (rank, name) in enumerate((("4", "Dunmore"), ("5", "Elmwood"), ("6", "Firth"))):
        p.text(37.8, 83.5 + 4.5 * k, rank, 9, align="right")
        tight(p, 40.6, 83.5 + 4.5 * k, [name])
        p.text(100, 83.5 + 4.5 * k, f"D{k}", 9)
    [t] = read(pdf)
    assert t.rows[2] == ["Boards of Sixty sat within Cedarwoods and Vales past it", "", ""] and len(t.rows) == 6


def test_a_table_found_is_given_in_reading_order():
    pdf = PdfSpec()
    p = report_page(pdf, body=False)
    _stacked(p)
    put(p, 100, HEADER, bold=True)
    for k, row in enumerate(ROWS):
        put(p, 106 + 4.5 * k, row)
    assert [t.columns for t in read(pdf)] == [["Seed", "Name", "Grp Code"], HEADER]


def test_a_table_of_the_readers_with_no_line_of_its_own_stands():
    """A header read from no words (no box), with no row and no line left out: nothing to read on from."""
    from parseiropdf.pdf.reading import HeaderCell, Source, table as reading_table
    pdf, p = table()
    page = read_pdf(pdf.build()).pages[0]
    lines = body_table._body_lines(page, None)
    bare = reading_table(page.number, [(20, 40), (45, 70)], [HeaderCell("Place", None, 0, 0, 0)], [], [],
                         Source(Engine.READER, Evidence.HEADER_BAND))
    assert columns.replace(page, lines, [bare], frames=()) == [bare]


def _readings(pdf: PdfSpec):
    """The page, its body lines, and its tables as the columns engine is given them (the reader's, the lattice's)."""
    page = read_pdf(pdf.build()).pages[0]
    lines = body_table._body_lines(page, None)
    return page, lines, lattice.replace(page, lines, body_table.reader_engine(page, lines))


def test_the_boxes_that_end_a_table_are_every_grids_unless_given():
    """By default a box drawn under the table is every grid's the page draws; a caller reading a part of the page
    gives its own (the region pass, its stack's boxes less its own), and with none the boxed line is read on."""
    pdf, p = head()
    p.rect(18, 73, 125, 78)
    put(p, 74, ["", "Total", "", "23.5"], bold=True)
    page, lines, readings = _readings(pdf)
    default = columns.replace(page, lines, readings)
    assert [len(t.rows) for t in default] == [3]
    assert default == columns.replace(page, lines, readings, frames=[g.box for g in lattice.grids(page)])
    assert [len(t.rows) for t in columns.replace(page, lines, readings, frames=())] == [4]


def test_a_header_alone_takes_in_no_table_of_the_lattices_though_no_box_ends_it():
    pdf = PdfSpec()
    p = report_page(pdf, body=False)
    alone(p)
    for top in (68, 73, 78, 83):
        p.line(18, top, 140)
    for x in (18, 60, 100, 140):
        p.vline(x, 68, 83)
    three(p, 69.5, ["Ashby", "Birch", "Coyle"], bold=True)
    three(p, 74.5, LISTS[0])
    three(p, 79.5, LISTS[1])
    page, lines, readings = _readings(pdf)
    assert columns.replace(page, lines, readings, frames=()) == readings


# -- the switch and the constants -----------------------------------------------------------------------------------

def test_off_the_tables_are_the_readers(monkeypatch):
    """The columns layer is on by default, over the lattice: the
    default reading is theirs. Switched off, the reading is the lattice's, the reader's where no grid is drawn, and
    the seam alone reads as the reader. (The records pass joins no line of this table; the
    witness changes no table.)"""
    pdf, p = table()
    put(p, 80, ["5", "Northern"], bold=True)
    put(p, 85, ["3", "Cedar", "Vale", "9.5"])
    assert body_table.LAYERS == Layer.LATTICE | Layer.COLUMNS | Layer.RECORDS | Layer.WITNESS
    assert read_body_tables(read_pdf(pdf.build())) == read(pdf)
    monkeypatch.setattr(body_table, "LAYERS", Layer.LATTICE)
    assert read_body_tables(read_pdf(pdf.build())) == read(pdf, layers=Layer.LATTICE) == read(pdf, layers=Layer(0))
    assert read(pdf, layers=Layer.SEAM) == read(pdf, layers=Layer(0))
    assert len(read(pdf, layers=Layer.SEAM)) == 2


def test_the_engines_tolerances_are_the_readers():
    assert columns.SNAP == body_table.SNAP
    assert columns.GUTTER_EM == body_table.HEADING_GAP_EM
    assert columns.SIZE_SLACK == body_table.SIZE_SLACK


def word(x0, x1, size=9.0, text="w"):
    from parseiropdf.pdf.document import Box, Word
    return Word(text, Box(x0, 0, x1, 3), "Arial", size, False)


def test_a_word_space_is_no_gutter():
    """Words set a word space apart on every line of a table (two words of one cell): no gutter between them; a
    gutter is measured in the larger type of the words either side."""
    assert columns._gutters([[word(20, 30), word(31.2, 40)]]) == []          # 1.2 mm: under 0.48 em of 9 pt
    assert columns._gutters([[word(20, 30), word(32, 40)]]) == [(30, 32)]
    assert columns._gutters([[word(20, 30), word(32, 40, size=18)]]) == []   # 2 mm: under 0.48 em of 18 pt


def test_a_word_set_in_a_gutter_goes_with_its_segment_or_to_the_nearest_column():
    """A word whose middle lies in no body column: with the word before it of its segment held by one (a name run on
    past its column's edge), else to the nearest column."""
    body = [(0, 10), (20, 30)]
    a, b = word(2, 8), word(12, 19.5)                   # b's middle, 15.75, nearer the second column
    assert columns._cells_of(body, [a, b], lambda w: 0) == [0, 0]
    assert columns._cells_of(body, [a, b], id) == [0, 1]
