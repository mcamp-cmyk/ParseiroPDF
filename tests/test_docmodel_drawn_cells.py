"""Tagged table text put back in the cells the page draws (docmodel.drawn_cells).

Word's tag tree sometimes files a run in the wrong cell: one row's
Description in the cell above, a row's name fused into the next row's, the
next table's header word at the end of a cell. The ruled grid reads the
cells the page draws. Where a tagged cell holds the text of two drawn cells,
the tagged runs are regrouped into the drawn cells; nothing else changes.
"""
from parseiropdf.docmodel.drawn_cells import regroup_by_drawn_cells
from parseiropdf.docmodel.model import Cell, Document, Paragraph, Run, Table
from parseiropdf.docmodel.render import render_markdown

COLUMNS = (50, 120, 190, 300)


def _run(text, col, line, page=0):
    """A run in column `col`, on text line `line` (counted down the page)."""
    x, top = COLUMNS[col], 800 - 12 * line
    return Run(text, page=page, bbox=(x, top - 8, x + 5 * len(text), top))


def _cell(*runs):
    out = []
    for run in runs:
        if out:
            out.append(Run(" "))
        out.append(run)
    return Cell(out)


def _drawn(*tables):
    """A ruled-grid reading: per row, per column, None (an empty cell) or
    (text, line) or (text, line, page)."""
    blocks = []
    for rows in tables:
        out = []
        for row in rows:
            cells = []
            for col, spec in enumerate(row):
                if spec is None:
                    cells.append(Cell())
                else:
                    text, line, *page = spec
                    cells.append(_cell(_run(text, col, line, page[0] if page else 0)))
            out.append(cells)
        blocks.append(Table(out))
    return Document("x.pdf", "", "ruled-grid", blocks)


def _doc(*blocks):
    return Document("x.pdf", "", "tag-tree", list(blocks))


def _lines(doc):
    return [l for l in render_markdown(doc).splitlines() if l.startswith("|") and "---" not in l]


def test_a_description_filed_in_the_row_above_goes_back_to_its_row():
    tagged = _doc(Table([
        [_cell(_run("PartLabel", 0, 1)), _cell(_run("N", 1, 1)), _cell(_run("W(25)", 2, 1)),
         _cell(_run("Part label", 3, 1), _run("Part name", 3, 2))],
        [_cell(_run("PartName", 0, 2)), _cell(_run("Y", 1, 2)), _cell(_run("W(25)", 2, 2))]]))
    drawn = _drawn([[("PartLabel", 1), ("N", 1), ("W(25)", 1), ("Part label", 1)],
                    [("PartName", 2), ("Y", 2), ("W(25)", 2), ("Part name", 2)]])
    regions = regroup_by_drawn_cells(tagged, drawn)
    assert _lines(tagged) == ["|PartLabel|N|W(25)|Part label|",
                              "|PartName|Y|W(25)|Part name|"]
    assert [(r["kind"], r["rows"], r["into"]) for r in regions] == [("regrouped", 2, 2)]


def test_rows_fused_cell_by_cell_are_parted():
    """A header table: each tagged cell holds a column of two rows."""
    tagged = _doc(Table([[_cell(_run("Component", 0, 1), _run("Code", 0, 2)),
                          _cell(_run("Value", 1, 1), _run("KT@X", 1, 2))]]))
    drawn = _drawn([[("Component", 1), ("Value", 1)], [("Code", 2), ("KT@X", 2)]])
    regroup_by_drawn_cells(tagged, drawn)
    assert _lines(tagged) == ["|Component|Value|", "|Code|KT@X|"]


def test_a_cell_that_runs_over_a_page_boundary_is_not_misfiled():
    """The ruled grid may not join a row the page break splits; the tag tree does."""
    tagged = _doc(Table([
        [_cell(_run("Origin", 0, 60)), _cell(_run("N", 1, 60)),
         _cell(_run("Its origin.", 3, 60), _run("May be unknown.", 3, 1, page=1))],
        [_cell(_run("Priority", 0, 2, page=1)), _cell(_run("N", 1, 2, page=1)),
         _cell(_run("Send Y.", 3, 2, page=1))]]))
    drawn = _drawn([[("Origin", 60), ("N", 60), None, ("Its origin.", 60)],
                    [None, None, None, ("May be unknown.", 1, 1)],
                    [("Priority", 2, 1), ("N", 2, 1), None, ("Send Y.", 2, 1)]])
    before = _lines(tagged)
    assert regroup_by_drawn_cells(tagged, drawn) == []
    assert _lines(tagged) == before


def test_a_next_page_header_word_filed_in_the_cell_above_goes_back_to_its_header():
    """a code row's Value cell ends with the Opt of the header the next
    page starts with."""
    tagged = _doc(Table([
        [_cell(_run("AX", 0, 60)), Cell(), _cell(_run("N0", 2, 60), _run("Opt", 1, 1, page=1))],
        [_cell(_run("Component", 0, 1, page=1)), _cell(_run("Value", 2, 1, page=1))]]))
    drawn = _drawn([[("AX", 60), None, ("N0", 60)],
                    [("Component", 1, 1), ("Opt", 1, 1), ("Value", 1, 1)]])
    regroup_by_drawn_cells(tagged, drawn)
    assert _lines(tagged) == ["|AX||N0|", "|Component|Opt|Value|"]


def test_a_row_split_between_two_tagged_tables_is_joined_into_one():
    """A producer files a row's cells in the upper table and its
    name in the row below."""
    tagged = _doc(
        Table([[_cell(_run("Note", 0, 1)), _cell(_run("N", 1, 3))]]),
        Paragraph([]),
        Table([[_cell(_run("Component", 0, 2)), _cell(_run("Opt", 1, 2))],
               [_cell(_run("TagKind", 0, 4), _run("Result", 0, 3)), _cell(_run("N", 1, 4))]]))
    drawn = _drawn([[("Note", 1), None], [("Component", 2), ("Opt", 2)],
                    [("Result", 3), ("N", 3)], [("TagKind", 4), ("N", 4)]])
    regroup_by_drawn_cells(tagged, drawn)
    assert len(tagged.tables()) == 1
    assert _lines(tagged) == ["|Note||", "|Component|Opt|", "|Result|N|", "|TagKind|N|"]


def test_tables_with_text_between_them_are_not_joined():
    tagged = _doc(
        Table([[_cell(_run("Note", 0, 1)), _cell(_run("N", 1, 3))]]),
        Paragraph([Run("Group: Catalogue, Entries (2)")]),
        Table([[_cell(_run("TagKind", 0, 4), _run("Result", 0, 3))]]))
    drawn = _drawn([[("Note", 1), None], [("Result", 3), ("N", 3)], [("TagKind", 4), None]])
    before = _lines(tagged)
    regions = regroup_by_drawn_cells(tagged, drawn)
    assert _lines(tagged) == before
    assert [(r["kind"], r["reason"]) for r in regions] == [("misfiled", "text between the tables")]


def test_drawn_rows_wider_than_the_tagged_table_are_not_imposed():
    """The ruled grid can infer a border that is not there (an invisible one
    judged wrong); the tag tree's column count stands."""
    tagged = _doc(Table([[_cell(_run("Code", 0, 1)), _cell(_run("Its ID.", 2, 1), _run("Starts N.", 3, 1))]]))
    drawn = _drawn([[("Code", 1), None, ("Its ID.", 1), ("Starts N.", 1)]])
    before = _lines(tagged)
    regions = regroup_by_drawn_cells(tagged, drawn)
    assert _lines(tagged) == before
    assert [r["kind"] for r in regions] == ["misfiled"]


def test_text_in_no_drawn_cell_leaves_the_table_as_tagged():
    tagged = _doc(Table([[_cell(_run("A", 0, 1), _run("B", 0, 2), _run("C", 2, 9))]]))
    drawn = _drawn([[("A", 1)], [("B", 2)]])
    before = _lines(tagged)
    regroup_by_drawn_cells(tagged, drawn)
    assert _lines(tagged) == before


def test_deleted_and_artefact_runs_move_with_their_text():
    struck = _run("W(27)", 1, 1)
    struck.status = "deleted"
    tagged = _doc(Table([
        [_cell(_run("Code", 0, 1)), _cell(struck, _run("W(30)", 1, 2))],
        [_cell(_run("Parent", 0, 2))]]))
    drawn = _drawn([[("Code", 1), ("W(27)", 1)], [("Parent", 2), ("W(30)", 2)]])
    regroup_by_drawn_cells(tagged, drawn)
    rows = tagged.tables()[0].rows
    assert [r.status for r in rows[0][1].runs] == ["deleted"]
    assert rows[1][1].text() == "W(30)"


def test_a_row_the_tag_tree_splits_at_a_page_boundary_is_one_row():
    """Word tags the part of a row the next page draws as a row of its own,
    its Description in column one; the drawn grid joins it."""
    tagged = _doc(Table([
        [_cell(_run("ST", 0, 60)), _cell(_run("PK P2", 1, 60)), Cell(), _cell(_run("Use PK for crates", 3, 60))],
        [_cell(_run("Remark: Always", 3, 1, page=1))]]))
    drawn = _drawn([[("ST", 60), ("PK P2", 60), None, ("Use PK for crates", 60)],
                    [None, None, None, ("Remark: Always", 1, 1)]])
    drawn.tables()[0].rows = [[c if i < 3 else Cell(c.runs + [Run(" ")] + drawn.tables()[0].rows[1][3].runs)
                              for i, c in enumerate(drawn.tables()[0].rows[0])]]
    regions = regroup_by_drawn_cells(tagged, drawn)
    assert _lines(tagged) == ["|ST|PK P2||Use PK for crates Remark: Always|"]
    assert [r["kind"] for r in regions] == ["regrouped"]


def test_a_header_word_filed_in_the_upper_table_moves_to_its_header():
    """`Supplier | N Opt`, the Opt of the next table's header, with
    the next table's title line between them. The stray word alone moves."""
    tagged = _doc(
        Table([[_cell(_run("Supplier", 0, 1)), _cell(_run("N", 1, 1), _run("Opt", 1, 4))]]),
        Paragraph([Run("Group: Catalogue, Entries, Supplier, Notes (1)")]),
        Table([[_cell(_run("Component", 0, 4)), _cell(_run("Value", 2, 4)), _cell(_run("Description", 3, 4))],
               [_cell(_run("Code", 0, 5)), Cell(), _cell(_run("W(3)", 2, 5))]]))
    drawn = _drawn([[("Supplier", 1), ("N", 1)]],
                   [[("Component", 4), ("Opt", 4), ("Value", 4), ("Description", 4)],
                    [("Code", 5), None, ("W(3)", 5), None]])
    regions = regroup_by_drawn_cells(tagged, drawn)
    assert _lines(tagged) == ["|Supplier|N|", "|Component|Opt|Value|Description|", "|Code||W(3)||"]
    assert [r["kind"] for r in regions] == ["moved"]


def test_two_rows_tagged_as_one_are_two_rows():
    """a row and the next table's title line in one TR,
    each starting a drawn row in column one."""
    tagged = _doc(Table([
        [_cell(_run("Rank", 0, 1)), _cell(_run("N", 1, 1))],
        [_cell(_run("Group: Catalogue, Entries (2)", 0, 3)), _cell(_run("Arrive", 0, 2)),
         _cell(_run("N", 1, 2))]]))
    drawn = _drawn([[("Rank", 1), ("N", 1)], [("Arrive", 2), ("N", 2)],
                    [("Group: Catalogue, Entries (2)", 3), None]])
    regroup_by_drawn_cells(tagged, drawn)
    assert _lines(tagged) == ["|Rank|N|", "|Arrive|N|", "|Group: Catalogue, Entries (2)||"]


def test_text_outside_the_tables_tagged_into_a_cell_becomes_its_own_row():
    """the next page's title line (no drawn cell holds it) fused into
    the last row's first cell."""
    tagged = _doc(Table([
        [_cell(_run("Order", 0, 60), _run("Group: Catalogue, Buyer, Notes (4)", 0, 1, page=1)),
         _cell(_run("Y", 1, 60))]]))
    drawn = _drawn([[("Order", 60), ("Y", 60)]])
    regions = regroup_by_drawn_cells(tagged, drawn)
    assert _lines(tagged) == ["|Order|Y|", "|Group: Catalogue, Buyer, Notes (4)||"]
    assert [r["kind"] for r in regions] == ["moved"]


def test_the_next_tables_title_line_tagged_into_the_last_row_goes_back_to_it():
    """the next table's title line, which the page draws as a table
    of its own below, filed into the last row's empty first cell."""
    tagged = _doc(Table([
        [Cell(), _cell(_run("Move", 1, 56)), _cell(_run("N", 2, 56))],
        [_cell(_run("Group: Catalogue, Entries, Supplier (2)", 0, 60)),
         _cell(_run("Arrive", 1, 58)), _cell(_run("N", 2, 58))]]))
    drawn = _drawn([[None, ("Move", 56), ("N", 56)], [None, ("Arrive", 58), ("N", 58)]],
                   [[("Group: Catalogue, Entries, Supplier (2)", 60)]])
    regions = regroup_by_drawn_cells(tagged, drawn)
    assert _lines(tagged) == ["||Move|N|", "||Arrive|N|",
                              "|Group: Catalogue, Entries, Supplier (2)|||"]
    assert [r["kind"] for r in regions] == ["regrouped"]


def test_a_row_over_a_page_break_in_two_drawn_tables_is_not_misfiled():
    """The ruled grid starts a table on each page: a row continued on the
    next page lies in two drawn tables, as drawn."""
    tagged = _doc(Table([
        [_cell(_run("Value", 0, 60)), _cell(_run("SK@Pool", 1, 60), _run("Code", 1, 1, page=1))]]))
    drawn = _drawn([[("Value", 60), ("SK@Pool", 60)]], [[None, ("Code", 1, 1)]])
    assert regroup_by_drawn_cells(tagged, drawn) == []
    assert _lines(tagged) == ["|Value|SK@Pool Code|"]


def test_a_row_under_a_merged_cell_moves_to_the_columns_it_is_drawn_in():
    """Word tags a cell merged down the rows once: the rows under it have
    no cell there, and their text starts in column one. The drawn row
    says which columns it is in (a table of extra details: REPORT_STATUS
    is a Code, under the Type EI)."""
    tagged = _doc(Table([
        [_cell(_run("Type", 0, 1)), _cell(_run("Code", 1, 1)), _cell(_run("Description", 2, 1))],
        [_cell(_run("EI", 0, 2)), _cell(_run("REPORT_TITLE", 1, 2)), _cell(_run("Title", 2, 2))],
        [_cell(_run("REPORT_STATUS", 1, 3)), _cell(_run("Status", 2, 3))]]))
    drawn = _drawn([[("Type", 1), ("Code", 1), ("Description", 1)],
                    [("EI", 2), ("REPORT_TITLE", 2), ("Title", 2)],
                    [None, ("REPORT_STATUS", 3), ("Status", 3)]])
    regions = regroup_by_drawn_cells(tagged, drawn)
    assert _lines(tagged)[2] == "||REPORT_STATUS|Status|"
    assert [(r["kind"], r["rows"], r["into"]) for r in regions] == [("regrouped", 1, 1)]


def test_a_row_the_drawn_grid_reads_with_other_rows_is_not_moved():
    """A drawn cell that holds two tagged rows' text (an element tree the
    ruled grid reads as one cell) says nothing about either row's columns."""
    tagged = _doc(Table([
        [_cell(_run("Level 1", 0, 1)), _cell(_run("Level 2", 1, 1))],
        [_cell(), _cell(_run("Base", 0, 2))],
        [_cell(), _cell(_run("Place", 0, 3))]]))
    drawn = _drawn([[("Level 1", 1), ("Level 2", 1)]])
    drawn.blocks[0].rows.append([_cell(_run("Base", 0, 2), _run("Place", 0, 3)), Cell()])
    regroup_by_drawn_cells(tagged, drawn)
    assert _lines(tagged)[1:] == ["||Base|", "||Place|"]


def test_a_shifted_row_inside_a_misfiling_is_rebuilt_with_it():
    """A misfiling found after a shifted row can reach back over it (a row
    of the upper table filed in the lower table): the row is rebuilt once,
    with the misfiling."""
    tagged = _doc(
        Table([[_cell(_run("Note", 0, 1))]]),
        Paragraph([]),
        Table([[_cell(_run("Sub", 1, 2))],
               [_cell(_run("TagKind", 0, 3)), _cell(_run("X", 1, 3), _run("N", 1, 1))]]))
    drawn = _drawn([[("Note", 1), ("N", 1)], [None, ("Sub", 2)], [("TagKind", 3), ("X", 3)]])
    regroup_by_drawn_cells(tagged, drawn)
    assert _lines(tagged) == ["|Note|N|", "||Sub|", "|TagKind|X|"]


def test_a_header_word_filed_in_a_tree_node_of_two_runs_moves_to_its_header():
    """`Draught (3) Opt`, the next table's Opt in a tree
    node of one other run: no drawn row holds most of the row's runs, and
    the stray is the run another table's row is at home in."""
    tagged = _doc(
        Table([[Cell(), _cell(_run("Draught (3)", 1, 1), _run("Opt", 1, 4))]]),
        Paragraph([Run("Group: Catalogue, Depot, Stamp, Climate, Draught (3)")]),
        Table([[_cell(_run("Component", 0, 4)), _cell(_run("Value", 2, 4)), _cell(_run("Description", 3, 4))],
               [_cell(_run("Code", 0, 5)), Cell(), _cell(_run("W(3)", 2, 5))]]))
    drawn = _drawn([[None, ("Draught (3)", 1)]],
                   [[("Component", 4), ("Opt", 4), ("Value", 4), ("Description", 4)],
                    [("Code", 5), None, ("W(3)", 5), None]])
    regroup_by_drawn_cells(tagged, drawn)
    assert _lines(tagged) == ["||Draught (3)|", "|Component|Opt|Value|Description|", "|Code||W(3)||"]


def test_a_row_whose_cells_lie_in_two_drawn_rows_is_two_rows():
    """the title line in the first cell, the Kind/Code header in the
    others, tagged as one row; the page draws them as two."""
    tagged = _doc(Table([
        [_cell(_run("Group: Catalogue, Extras, Extra (3)", 0, 1)),
         _cell(_run("Type", 1, 2)), _cell(_run("Code", 2, 2)), _cell(_run("Seq", 3, 2))],
        [Cell(), _cell(_run("UZ", 1, 3)), _cell(_run("PLUG", 2, 3)), _cell(_run("N/A", 3, 3))]]))
    drawn = _drawn([[("Group: Catalogue, Extras, Extra (3)", 1), None, None, None],
                    [None, ("Type", 2), ("Code", 2), ("Seq", 2)],
                    [None, ("UZ", 3), ("PLUG", 3), ("N/A", 3)]])
    regions = regroup_by_drawn_cells(tagged, drawn)
    assert _lines(tagged) == ["|Group: Catalogue, Extras, Extra (3)||||",
                              "||Type|Code|Seq|", "||UZ|PLUG|N/A|"]
    assert [r["kind"] for r in regions] == ["regrouped"]


def test_two_tree_nodes_tagged_as_one_cell_over_a_page_break_are_two_rows():
    """`Lists` at the foot of a page and `Bundle (4)` heading the
    next page, in one tagged cell. The drawn rows start in a common column (a
    node of the same level, which the drawn reading does not join): two rows."""
    tagged = _doc(Table([
        [Cell(), _cell(_run("Place", 1, 59))],
        [Cell(), _cell(_run("Lists", 1, 60), _run("Bundle (4)", 1, 1, page=1))]]))
    drawn = _drawn([[None, ("Place", 59)], [None, ("Lists", 60)]],
                   [[None, ("Bundle (4)", 1, 1)]])
    regroup_by_drawn_cells(tagged, drawn)
    assert _lines(tagged) == ["||Place|", "||Lists|", "||Bundle (4)|"]


def test_a_drawn_row_another_tagged_row_shares_is_not_imposed():
    """the ruled grid reads a header and the row below as one drawn
    row (`Component Code`). The Code row's runs lie in two drawn rows, but
    one is the header's too: the drawn grid cannot vouch for either."""
    tagged = _doc(Table([
        [_cell(_run("Component", 0, 1)), _cell(_run("Opt", 1, 1)), _cell(_run("Value", 2, 1))],
        [_cell(_run("Code", 0, 2)), _cell(_run("Y", 1, 3)), _cell(_run("W(30)", 2, 2))]]))
    drawn = Document("x.pdf", "", "ruled-grid", [Table([
        [_cell(_run("Component", 0, 1), _run("Code", 0, 2)), _cell(_run("Opt", 1, 1)),
         _cell(_run("Value", 2, 1), _run("W(30)", 2, 2))],
        [Cell(), _cell(_run("Y", 1, 3)), Cell()]])])
    before = _lines(tagged)
    regroup_by_drawn_cells(tagged, drawn)
    assert _lines(tagged) == before


def test_a_header_the_tag_tree_splits_on_one_line_is_one_row():
    """The next title line and the header's `Component` in one
    tagged row, `Opt | Value | Description` in the next, all on one line of
    one drawn row. The title line, in no drawn cell above the row, is a
    row of its own; the header is one row."""
    tagged = _doc(Table([
        [_cell(_run("Group: Catalogue, Totals, Supplier, Notes (4)", 0, 1), _run("Component", 0, 3)),
         Cell(), Cell()],
        [_cell(_run("Opt", 1, 3)), _cell(_run("Value", 2, 3)), Cell()],
        [_cell(_run("Name", 0, 4)), _cell(_run("Y", 1, 4)), _cell(_run("W(25)", 2, 4))]]))
    drawn = _drawn([[("Component", 3), ("Opt", 3), ("Value", 3)],
                    [("Name", 4), ("Y", 4), ("W(25)", 4)]])
    regroup_by_drawn_cells(tagged, drawn)
    assert _lines(tagged) == ["|Group: Catalogue, Totals, Supplier, Notes (4)|||",
                              "|Component|Opt|Value|", "|Name|Y|W(25)|"]


def test_two_rows_the_page_draws_no_border_between_stay_two():
    """A drawn row holding two tagged rows on two lines (no border between
    them on the page) says nothing about either: they stay as tagged."""
    tagged = _doc(Table([
        [_cell(_run("Code", 0, 3)), _cell(_run("Y", 1, 3)), _cell(_run("W(3)", 2, 3))],
        [_cell(_run("Name", 0, 4)), _cell(_run("N", 1, 4)), _cell(_run("W(25)", 2, 4))]]))
    drawn = Document("x.pdf", "", "ruled-grid", [Table([
        [_cell(_run("Code", 0, 3), _run("Name", 0, 4)), _cell(_run("Y", 1, 3), _run("N", 1, 4)),
         _cell(_run("W(3)", 2, 3), _run("W(25)", 2, 4))]])])
    before = _lines(tagged)
    regroup_by_drawn_cells(tagged, drawn)
    assert _lines(tagged) == before


def test_a_header_split_into_two_narrower_tagged_tables_is_one_row():
    """A producer tags the two parts as tables of their own, of one and of three
    cells: the drawn row is wider than either, but the tagged text fills
    every one of its cells, so the drawn grid is not an inferred border."""
    tagged = _doc(
        Table([[_cell(_run("Group: Catalogue, Totals, Supplier, Notes (4)", 0, 1),
                      _run("Component", 0, 3))]]),
        Table([[_cell(_run("Opt", 1, 3)), _cell(_run("Value", 2, 3))]]),
        Table([[_cell(_run("Name", 0, 4)), _cell(_run("Y", 1, 4)), _cell(_run("W(25)", 2, 4))]]))
    drawn = _drawn([[("Component", 3), ("Opt", 3), ("Value", 3)],
                    [("Name", 4), ("Y", 4), ("W(25)", 4)]])
    regroup_by_drawn_cells(tagged, drawn)
    assert _lines(tagged)[:2] == ["|Group: Catalogue, Totals, Supplier, Notes (4)|||",
                                  "|Component|Opt|Value|"]


def test_a_border_the_ruled_grid_infers_inside_a_cell_is_not_imposed():
    """One tagged cell's text across two drawn cells of a row wider than the
    tagged table: a border the ruled grid inferred, not two cells."""
    tagged = _doc(Table([
        [_cell(_run("Code", 0, 3)), _cell(_run("Send the code", 1, 3), _run("when known", 2, 3))],
        [_cell(_run("Name", 0, 4)), _cell(_run("The name", 1, 4))]]))
    drawn = _drawn([[("Code", 3), ("Send the code", 3), ("when known", 3)],
                    [("Name", 4), ("The name", 4), None]])
    before = _lines(tagged)
    regroup_by_drawn_cells(tagged, drawn)
    assert _lines(tagged) == before


def test_a_row_with_empty_drawn_cells_is_vouched_by_its_text_cells():
    """A table of personal details: `- | N | | | N | Free Text | Memorable`, the
    tag tree's cells out of order; the drawn row's empty cells need no text."""
    tagged = _doc(Table([
        [_cell(_run("N", 1, 3)), _cell(_run("-", 0, 3)), _cell(_run("Free", 3, 3))],
        [_cell(_run("Memo", 2, 3))]]))
    drawn = _drawn([[("-", 3), ("N", 3), ("Memo", 3), ("Free", 3), None]])
    regroup_by_drawn_cells(tagged, drawn)
    assert _lines(tagged) == ["|-|N|Memo|Free||"]
