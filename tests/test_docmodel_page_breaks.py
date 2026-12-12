"""A table row Word breaks across a page, joined back into one row
(docmodel/page_breaks.py).

Word draws a border at the page break and the tag tree often tags the part
on the following page as a row of its own: the rest of a Value (`Code`, `W(15)`),
of a Description, or of a list. That part has no text where its row
starts, and text only where the row above has some.
"""
from parseiropdf.docmodel.model import Cell, Run, Table
from parseiropdf.docmodel.page_breaks import join_page_split_rows


def _row(*cells, page=0):
    return [Cell([Run(c, page=page)] if c else []) for c in cells]


def _texts(table):
    return [[c.text() for c in row] for row in table.rows]


def test_the_part_of_a_row_on_the_following_page_joins_it():
    table = Table([_row("Component", "Opt", "Value", "Description"),
                   _row("Value", "N", "SK@Group Code Or", "A group or a number"),
                   _row("", "", "W(12)", "", page=1)])
    assert join_page_split_rows([table]) == 1
    assert _texts(table)[1:] == [["Value", "N", "SK@Group Code Or W(12)", "A group or a number"]]


def test_a_code_list_continued_on_the_following_page_joins_its_cell():
    table = Table([_row("ST", "PK P2 P3", "N/A", "Remark: Always"),
                   _row("", "RBX LABEL", "", "", page=1)])
    join_page_split_rows([table])
    assert _texts(table) == [["ST", "PK P2 P3 RBX LABEL", "N/A", "Remark: Always"]]


def test_a_row_starting_in_its_own_column_is_a_row():
    table = Table([_row("Code", "Y", "W(3)", "Code"), _row("Name", "N", "W(25)", "Name", page=1)])
    assert join_page_split_rows([table]) == 0
    assert len(table.rows) == 2


def test_a_nested_step_into_an_empty_column_is_a_row():
    """A nested tree: the next level sits in a column the row
    above leaves empty."""
    table = Table([_row("", "Supplier (2)", ""), _row("", "", "Code", page=1)])
    assert join_page_split_rows([table]) == 0


def test_rows_with_different_cells_are_not_joined():
    """A code row and the header of its sub-table, which has the
    indent cell the code row's merged Type covers."""
    table = Table([_row("AX", "SLAB", "0", "Remark: Always"),
                   _row("", "Component", "Opt", "Value", "Description", page=1)])
    assert join_page_split_rows([table]) == 0


def test_rows_on_one_page_are_not_joined():
    table = Table([_row("Value", "N", "W(5)", "The value"), _row("", "", "", "more text")])
    assert join_page_split_rows([table]) == 0


def test_a_row_under_a_cell_merged_down_is_a_row():
    """Type AX merged down over SLAB and BALE: BALE's row starts with the
    merged cell's continuation, not with a gap the page break left."""
    rank = [Cell(continued=True)] + _row("BALE", "N/A", "Remark: Always", page=1)
    table = Table([_row("AX", "SLAB", "N/A", "Remark: Always"), rank])
    assert join_page_split_rows([table]) == 0


def test_a_row_split_between_the_tables_of_two_pages_joins_too():
    """The ruled grid starts a table per page: the part of the row on
    the next page is the first row of the next table."""
    first = Table([_row("Component", "Opt", "Value", "Description"),
                   _row("Source", "Y", "SK@Source", "The system")])
    second = Table([_row("", "", "ACGHJ@Source Code", "", page=1),
                    _row("Name", "N", "W(25)", "Its name", page=1)], 1)
    blocks = [first, second]
    assert join_page_split_rows(blocks) == 1
    assert _texts(first)[1] == ["Source", "Y", "SK@Source ACGHJ@Source Code", "The system"]
    assert _texts(second) == [["Name", "N", "W(25)", "Its name"]]


def test_a_table_left_empty_by_the_join_is_dropped():
    first = Table([_row("Unit", "N", "KT@STOCK_UNIT", "The unit")])
    second = Table([_row("", "", "Code", "", page=1)], 1)
    blocks = [first, second]
    join_page_split_rows(blocks)
    assert blocks == [first]


def test_a_run_from_an_earlier_page_filed_in_a_cell_goes_back_to_its_page():
    """the tag tree files a line of page 9's body text in a cell on
    page 18, between two of the cell's own lines. A cell reads in page
    order: the run goes back to its page, as a paragraph."""
    from parseiropdf.docmodel.model import Paragraph
    from parseiropdf.docmodel.page_breaks import return_runs_to_their_pages

    early = Table([_row("Code", "Y", page=9)])
    stray = Run("Figure 3: stray caption", page=9)
    cell = Cell([Run("Remark:", page=18), Run(" "), stray, Run(" "),
                 Run("Always when stocked.", page=18)])
    late = Table([[Cell([Run("SHOWCASE", page=18)]), cell]])
    blocks = [early, Paragraph([Run("2.4 Totals", page=17)]), late]
    moved = return_runs_to_their_pages(blocks)
    assert moved == 1
    assert cell.text() == "Remark: Always when stocked."
    assert [b.text() if isinstance(b, Paragraph) else "table" for b in blocks] == [
        "table", "Figure 3: stray caption", "2.4 Totals", "table"]


# -- a part tagged with fewer cells than its row -----------------------------
#
# The tag tree may tag a row's next-page part with only the cells that have
# text (a list going on under Value and Description, a list of terms
# entry under Description). The part is set under the columns of the row
# above where the page draws its text, and then held to the rule above.

def _at(text, x, page=0):
    """A cell whose text the page draws starting at x."""
    return Cell([Run(text, page=page, bbox=(x, 700.0, x + 60.0, 710.0))] if text else [])


_TERM, _MEANING = 60.0, 176.5


def _glossary(part):
    return Table([[_at("Term", _TERM), _at("Description", _MEANING)],
                  [_at("ABC", _TERM), _at("A code made of three letters", _MEANING)], part])


def test_a_part_tagged_with_fewer_cells_joins_its_row_under_the_columns_it_is_drawn_in():
    table = _glossary([_at("and a final digit", _MEANING + 0.4, page=1)])
    assert join_page_split_rows([table]) == 1
    assert _texts(table)[1:] == [["ABC", "A code made of three letters and a final digit"]]


def test_a_part_whose_text_starts_in_no_column_of_the_row_above_is_read_as_tagged():
    """Text drawn between the columns is no cell's."""
    table = _glossary([_at("and a final digit", _MEANING + 15, page=1)])
    assert join_page_split_rows([table]) == 0
    assert _texts(table)[2] == ["and a final digit"]


def test_a_part_with_no_position_is_read_as_tagged():
    """A reading whose runs carry no drawn position (a converter's) places
    nothing."""
    table = _glossary([Cell([Run("and a final digit", page=1)])])
    assert join_page_split_rows([table]) == 0


def test_a_part_with_fewer_cells_within_one_page_is_not_joined():
    """A producer tags a cell's wrapped word as a row of its own: no page break, no
    join."""
    table = _glossary([_at("and a final digit", _MEANING)])
    assert join_page_split_rows([table]) == 0


def _code_row(*texts, page=0):
    xs = (56.8, 109.0, 174.5, 251.0)
    return [_at(t, x, page) for t, x in zip(texts, xs)]


def test_a_part_under_a_cell_the_row_above_leaves_empty_is_a_row():
    table = Table([_code_row("", "Component", "Value", "Description"), _code_row("", "Code", "", "Alpha"),
                   [_at("Gamma", 174.5, page=1)]])
    assert join_page_split_rows([table]) == 0
    assert _texts(table)[2] == ["Gamma"]


def test_a_part_whose_cells_are_drawn_out_of_order_is_read_as_tagged():
    table = Table([_code_row("", "Component", "Value", "Description"), _code_row("", "Code", "AA", "Alpha"),
                   [_at("Gamma", 251.0, page=1), _at("CC", 174.5, page=1)]])
    assert join_page_split_rows([table]) == 0


def test_a_page_top_row_tagged_with_an_empty_cell_is_a_row_though_its_text_lines_up():
    """A Kind/Code row at a page's top tagged with its
    empty Type cell; its Code, Seq and Description start where the Opt,
    Value and Description columns of the property row above start. A row tagged
    with an empty cell is a row of its own."""
    xs = (56.8, 83.7, 145.1, 208.5, 308.1)
    field_row = [_at(t, x) for t, x in zip(("", "Value", "Y", "N0", "A count"), xs)]
    code = [Cell(), _at("DELTA", 145.1, page=1), _at("N/A", 208.9, page=1), _at("Always listed", 308.1, page=1)]
    table = Table([[_at(t, x) for t, x in zip(("", "Component", "Opt", "Value", "Description"), xs)],
                   field_row, code])
    assert join_page_split_rows([table]) == 0
    assert _texts(table)[2] == ["", "DELTA", "N/A", "Always listed"]


def test_a_page_top_row_with_fewer_cells_starting_where_its_row_above_starts_is_a_row():
    """A new row at the next page's top, tagged without
    its empty cells, starts in the row above's first column with text."""
    table = Table([_code_row("", "Component", "Value", "Description"), _code_row("", "Code", "AA", "Alpha"),
                   [_at("Seq", 109.0, page=1), _at("N/A", 174.5, page=1)]])
    assert join_page_split_rows([table]) == 0
    assert _texts(table)[2] == ["Seq", "N/A"]


def test_a_part_with_fewer_cells_under_a_cell_merged_down_is_a_row():
    table = Table([_code_row("", "Component", "Value", "Description"), _code_row("", "Code", "AA", "Alpha"),
                   [Cell(continued=True), _at("CC", 174.5, page=1)]])
    assert join_page_split_rows([table]) == 0


# The same, on tagged PDFs the test generator draws.

from parseiropdf.docmodel.model import Document  # noqa: E402
from parseiropdf.ingestion.ruled_pdf import read_ruled_pdf  # noqa: E402
from parseiropdf.ingestion.tagged_pdf import read_tagged_pdf  # noqa: E402
from tests.tagged_pdfgen import PAGE_BREAK, ROW_SPLIT, tagged_pdf  # noqa: E402


def _read(tmp_path, data, name="doc.pdf", reader=read_tagged_pdf) -> Document:
    path = tmp_path / name
    path.write_bytes(data)
    return reader(path)


def _rows(doc):
    return [[cell.text() for cell in row] for t in doc.tables() for row in t.rows]


def _code_list(rest="CC"):
    """a code row whose codes and their descriptions go on at the next
    page's top, under Value and Description, tagged as a TR of those two
    cells; a Seq row after it."""
    return [["", "Component", "Value", "Description"], ["", "Code", "AA BB", "AA- Alpha"], ROW_SPLIT,
            [None, None, rest, f"{rest}- Gamma"], ["", "Seq", "N/A", "N/A"]]


def test_a_row_s_next_page_part_tagged_with_two_cells_joins_its_row(tmp_path):
    """The part was read as a row
    of its own, its cells in the first columns."""
    assert _rows(_read(tmp_path, tagged_pdf([_code_list()]))) == [
        ["", "Component", "Value", "Description"], ["", "Code", "AA BB CC", "AA- Alpha CC- Gamma"],
        ["", "Seq", "N/A", "N/A"]]


def test_a_new_row_at_the_next_page_s_top_tagged_with_fewer_cells_stays_a_row(tmp_path):
    """A row the next page opens with, tagged without its
    empty cells, is a row of its own."""
    rows = [["", "Component", "Value", "Description"], ["", "Code", "AA BB", "AA- Alpha"], PAGE_BREAK,
            [None, "Seq", "N/A", None], ["", "Value", "N0", "A value"]]
    assert _rows(_read(tmp_path, tagged_pdf([rows])))[1:3] == [["", "Code", "AA BB", "AA- Alpha"],
                                                               ["", "Seq", "N/A"]]


def test_a_page_top_row_of_another_shape_tagged_with_its_empty_cell_stays_a_row(tmp_path):
    """A Kind/Code row at a page's top, tagged with its
    empty Type cell (two columns wide), its Code, Seq and Description drawn
    where the property row above has Opt, Value and Description."""
    rows = [["", "Component", "Opt", "Value", "Description"], ["", "Value", "Y", "N0", "A count"],
            PAGE_BREAK, [{"text": "", "cols": 2, "colspan": False}, "DELTA", "N/A", "Always listed"],
            ["", "Component", "Opt", "Value", "Description"]]
    # The empty Type cell is two columns wide: the row has a cell for each
    # (_in_header_column), DELTA under the header's Opt.
    assert _rows(_read(tmp_path, tagged_pdf([rows])))[1:3] == [["", "Value", "Y", "N0", "A count"],
                                                               ["", "", "DELTA", "N/A", "Always listed"]]


def test_a_page_top_row_that_is_a_new_tree_level_stays_a_row(tmp_path):
    """A row the page closes at the break, starting in the
    second column at the next page's top, is a row of its own."""
    rows = [["Level 1", "Level 2"], ["Catalogue (1)", ""], PAGE_BREAK, ["", "Entries (2)"],
            ["", "Rank (1)"]]
    for data in (tagged_pdf([rows]), tagged_pdf([rows], ruled=True, artifact="Footer")):
        assert _rows(_read(tmp_path, data))[2:] == [["", "Entries (2)"], ["", "Rank (1)"]]


def test_a_next_page_part_with_text_where_the_row_above_has_none_is_not_joined(tmp_path):
    rows = [["Component", "Value"], ["", "Code"], ROW_SPLIT, ["more", ""], ["Name", "N"]]
    assert _rows(_read(tmp_path, tagged_pdf([rows])))[1:3] == [["", "Code"], ["more", ""]]


def _drawn(tmp_path, rows) -> Document:
    """The ruled grid's reading of `rows` drawn as a producer draws them: both
    parts of the row closed at the page break."""
    rows = [PAGE_BREAK if r is ROW_SPLIT else r for r in rows]
    return _read(tmp_path, tagged_pdf([rows], ruled=True), "drawn.pdf", read_ruled_pdf)




# -- the rows Word repeats at a page's top ---------------------------------------------------------------------------

_BAR = ("Section: Lane", "", "", "")
_HEAD = ("Field", "Opt", "Value", "Description")


def test_a_part_after_the_rows_word_repeats_at_the_page_top_joins_the_row_before_them():
    """Word repeats a table's first rows on each page it goes on to: the part
    of the row the break cut comes after them, and they stay."""
    table = Table([_row(*_BAR), _row(*_HEAD),
                   _row("Colour", "Y", "SK@Lane Shade", "The lane's colour"),
                   _row(*_BAR, page=1), _row(*_HEAD, page=1),
                   _row("", "", "Code", "", page=1),
                   _row("Width", "Y", "W(3)", "In centimetres", page=1)])
    assert join_page_split_rows([table]) == 1
    assert _texts(table)[2:] == [["Colour", "Y", "SK@Lane Shade Code", "The lane's colour"],
                                 list(_BAR), list(_HEAD), ["Width", "Y", "W(3)", "In centimetres"]]


def test_a_header_at_the_page_top_that_repeats_nothing_keeps_the_row_under_it():
    """A sub-table's header that starts a page is not the table's opening
    rows repeated: the row under it is a row of its own."""
    table = Table([_row(*_BAR), _row("Colour", "Y", "SK@Lane Shade", "The lane's colour"),
                   _row("Subsection: Mark", "", "", "", page=1), _row("", "", "Code", "", page=1)])
    assert join_page_split_rows([table]) == 0
    assert len(table.rows) == 4


def test_opening_rows_repeated_on_the_same_page_are_not_a_page_top():
    table = Table([_row(*_HEAD), _row("Colour", "Y", "SK@Lane Shade", "The lane's colour"),
                   _row(*_HEAD), _row("", "", "Code", "")])
    assert join_page_split_rows([table]) == 0


def _without_the_bar():
    return Table([_row(*_BAR), _row(*_HEAD), _row("Colour", "Y", "SK@Lane Shade", "The lane's colour"),
                  _row(*_HEAD, page=1), _row("", "", "Code", "", page=1)])


def test_the_second_reading_counts_a_repeat_without_the_heading_bar():
    """The ruled grid that checks a tag tree reads a table's heading bar on its first page
    only: the page's top repeats the column headings, the table's second row."""
    table = _without_the_bar()
    assert join_page_split_rows([table], second_reading=True) == 1
    assert _texts(table)[2:] == [["Colour", "Y", "SK@Lane Shade Code", "The lane's colour"], list(_HEAD)]


def test_a_primary_reading_counts_only_a_repeat_from_the_first_row():
    assert join_page_split_rows([_without_the_bar()]) == 0


def test_a_row_the_next_row_continues_a_merged_cell_of_is_a_row():
    """Cells merged down over a row's lines, across the page: the first line on the next page
    carries the merged cells the line under it continues, so it starts the group's rows there."""
    merged = Cell(continued=True)
    table = Table([_row("Section: Data", "", "", ""),
                   _row("Kind", "Code", "Description", "Expected"),
                   _row("AB", "TITLE", "Its kind", "Always"),
                   [merged, merged, *_row("Its code"), merged],
                   _row("", "STATE", "Its kind", "When needed"),
                   _row("Kind", "Code", "Description", "Expected", page=1),
                   _row("", "", "Its code", "(when there is one)", page=1),
                   [merged, merged, *_row("Its value", page=1), merged]])
    assert join_page_split_rows([table], second_reading=True) == 0
    assert len(table.rows) == 8


def test_a_part_that_opens_the_next_table_after_the_repeat_joins_the_row_before_it():
    """The tag tree may end a table with the rows the page's top repeats and tag the part
    as the first row of a table of its own."""
    first = Table([_row(*_BAR), _row(*_HEAD), _row("Order", "N", "Whole number", "Sorts the lanes"),
                   _row(*_BAR, page=1), _row(*_HEAD, page=1)])
    second = Table([_row("", "", "", "from the left", page=1),
                    _row("Width", "Y", "W(3)", "In centimetres", page=1)], 1)
    assert join_page_split_rows([first, second]) == 1
    assert _texts(first)[2] == ["Order", "N", "Whole number", "Sorts the lanes from the left"]
    assert _texts(second) == [["Width", "Y", "W(3)", "In centimetres"]]


def test_a_repeat_from_the_second_row_needs_a_heading_bar_first():
    """A ruled table that starts at a page's top within a table opens on a data row: a
    subsection heading as its second row, met again at the next page's top, repeats
    nothing, and the sub-table's rows under it are rows."""
    def subsection(page):
        return [Cell(), Cell([Run("Subsection: Mark", page=page)], col_span=3)]

    table = Table([_row("", "Value", "#0", "The count"), subsection(0), _row("", "Code", "LEFT", ""),
                   _row("EC", "LANE", "Whole number", "The lane"),
                   subsection(1), _row("", "Code", "RIGHT", "", page=1)])
    assert join_page_split_rows([table], second_reading=True) == 0


def test_the_second_reading_joins_a_part_under_a_repeat_that_starts_a_table():
    """The ruled grid may start a table at the rows a page's top repeats: the part under them
    joins the last row of the table before."""
    def tables():
        first = Table([_row(*_BAR), _row(*_HEAD), _row("Colour", "Y", "SK@Lane Shade", "The lane's colour")])
        second = Table([_row(*_BAR, page=1), _row(*_HEAD, page=1), _row("", "", "Code", "", page=1),
                        _row("Width", "Y", "W(3)", "In centimetres", page=1)], 1)
        return first, second

    first, second = tables()
    assert join_page_split_rows([first, second], second_reading=True) == 1
    assert _texts(first)[2] == ["Colour", "Y", "SK@Lane Shade Code", "The lane's colour"]
    assert _texts(second) == [list(_BAR), list(_HEAD), ["Width", "Y", "W(3)", "In centimetres"]]
    assert join_page_split_rows(list(tables())) == 0


def test_the_second_reading_keeps_a_tree_under_repeated_level_headings():
    """A structure tree has no borders between its rows: the ruled grid reads it as one row
    on each page, under the "Level" headings each page repeats. The tree on the next page is
    not a piece of the row before."""
    levels = ("Level 1", "Level 2", "Level 3")
    first = Table([_row(*levels), _row("Root (0,1)", "Kind", "Group")])
    second = Table([_row(*levels, page=1), _row("", "Extra (0,N)", "Code", page=1)], 1)
    assert join_page_split_rows([first, second], second_reading=True) == 0
    assert len(second.rows) == 2


def test_a_row_over_three_pages_takes_each_page_s_part_past_each_repeat():
    """A row that runs over three pages: each page's top repeats the opening rows, and both
    parts join the row, not the repeat before them."""
    heading, columns = ("Change Log", "", ""), ("Version", "Status", "Changes")
    table = Table([_row(*heading), _row(*columns), _row("V0.1", "Draft", "First issue"),
                   _row(*heading, page=1), _row(*columns, page=1), _row("", "", "and its timeline", page=1),
                   _row(*heading, page=2), _row(*columns, page=2), _row("", "", "and its samples", page=2),
                   _row("V0.2", "Final", "Editorial", page=2)])
    assert join_page_split_rows([table]) == 2
    assert _texts(table)[2] == ["V0.1", "Draft", "First issue and its timeline and its samples"]
    assert _texts(table)[3:] == [list(heading), list(columns), list(heading), list(columns),
                                 ["V0.2", "Final", "Editorial"]]
