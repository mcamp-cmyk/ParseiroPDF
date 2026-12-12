"""Two readings of one document compared table by table (docmodel/second_reading.py)."""
from parseiropdf.docmodel.model import ARTEFACT, DELETED, Cell, Document, Paragraph, Run, Table
from parseiropdf.docmodel.second_reading import compare_tables, markdown_document, secondary_for
from parseiropdf.ingestion.ruled_pdf import read_ruled_pdf
from parseiropdf.ingestion.tagged_pdf import read_tagged_pdf
from tests.ruled_pdfgen import ruled_pdf
from tests.tagged_pdfgen import PAGE_BREAK, tagged_pdf


def _table(rows, page=0):
    return Table([[Cell([Run(c)] if isinstance(c, str) else c) for c in row] for row in rows], page)


def _doc(*tables, reader="tag-tree"):
    return Document(source="doc.pdf", sha256="0" * 64, reader=reader, blocks=list(tables))


ROWS = [["Field", "Opt", "Value"], ["Code", "M", "W(3)"], ["Name", "O", "W(25)"]]


def test_equal_tables_give_no_flag():
    # Spacing is the readers' own business: only the kept text is compared.
    other = [["Field", "Opt", "Value"], ["Co de", "M", "W( 3)"], ["Name", "O", "W(25)"]]
    assert compare_tables(_doc(_table(ROWS)), _doc(_table(other), reader="ruled-grid")) == []


def test_deleted_text_is_not_compared():
    struck = [[Run("Code")], [Run("M")], [Run("W(2)", DELETED), Run("W(3)")]]
    rows = [ROWS[0], struck, ROWS[2]]
    assert compare_tables(_doc(_table(ROWS)), _doc(_table(rows), reader="ruled-grid")) == []


def test_a_changed_cell_gives_one_flag_with_both_texts():
    other = [ROWS[0], ["Code", "M", "W(30)"], ROWS[2]]
    flags = compare_tables(_doc(_table(ROWS)), _doc(_table(other), reader="ruled-grid"))
    assert [(f.check, f.page, f.anchor) for f in flags] == [
        ("second-reading", 0, {"table": 0, "row": 1, "cell": 2})]
    assert "W(3)" in flags[0].detail and "W(30)" in flags[0].detail
    assert "tag-tree" in flags[0].detail and "ruled-grid" in flags[0].detail


def test_a_missing_row_does_not_shift_the_rows_after_it():
    other = [ROWS[0], ROWS[2]]
    flags = compare_tables(_doc(_table(ROWS)), _doc(_table(other), reader="ruled-grid"))
    assert [(f.check, f.anchor) for f in flags] == [("second-reading-missing", {"table": 0, "row": 1})]
    assert "Code" in flags[0].text and "ruled-grid" in flags[0].detail


def test_a_table_in_one_reading_only_is_one_missing_flag():
    extra = _table([["Type", "Code"], ["ER", "SCORE"]])
    flags = compare_tables(_doc(extra, _table(ROWS)), _doc(_table(ROWS), reader="ruled-grid"))
    assert [(f.check, f.anchor) for f in flags] == [("second-reading-missing", {"table": 0, "row": 0})]
    assert "2 rows" in flags[0].detail and "Type" in flags[0].text


def test_tables_cut_differently_are_the_same_rows():
    """A tag tree splits a Word table where the document's tables meet; the
    drawn borders join tables that touch. The rows are what is compared."""
    a = _doc(_table(ROWS[:2], page=0), _table(ROWS[2:], page=1))
    b = _doc(_table(ROWS, page=0), reader="ruled-grid")
    assert compare_tables(a, b) == []


def test_a_markdown_reading_is_one_page():
    md = "Intro\n\n|Field|Opt|Value|\n|---|---|---|\n|Code|M|W(3)|\n|Name|O|W(25)|\n"
    doc = markdown_document(md, source="doc.pdf", reader="pdf-inspector")
    assert compare_tables(_doc(_table(ROWS, page=4)), doc) == []


def test_the_second_reading_of_a_tagged_pdf_is_its_ruled_grid(tmp_path):
    path = tmp_path / "doc.pdf"
    path.write_bytes(tagged_pdf([[["Code", "M"]]]))
    assert secondary_for(path, _doc(_table(ROWS))) is None      # draws no borders
    ruled = tmp_path / "ruled.pdf"
    ruled.write_bytes(ruled_pdf([[[["Code", "M"]]]]))
    assert secondary_for(ruled, _doc(_table(ROWS))).reader == "ruled-grid"


def test_against_a_markdown_reading_rows_are_compared_on_their_text():
    """pdf-inspector does not keep a table's cells (it merges and splits
    them): a row whose text is the same is no disagreement."""
    md = "|Field|Opt Value|\n|---|---|\n|Code|M|W(3)|\n|Name|O|W(26)|\n"
    doc = markdown_document(md, source="doc.pdf", reader="pdf-inspector")
    flags = compare_tables(_doc(_table(ROWS, page=4)), doc)
    assert [(f.check, f.anchor) for f in flags] == [("second-reading", {"table": 0, "row": 2})]
    assert "W(25)" in flags[0].detail and "W(26)" in flags[0].detail


def test_a_converters_markdown_syntax_is_not_read_as_text():
    """markitdown escapes `_` and bolds a header: `SK@ITEM\\_SIZE`,
    `**Field**`. The document says SK@ITEM_SIZE and Field."""
    from parseiropdf.docmodel.second_reading import markdown_document

    doc = markdown_document("| **Field** | **Opt** |\n|---|---|\n"
                            "| Size | SK@ITEM\\_SIZE Id \\* 2 |\n",
                            source="x.docx", reader="markitdown")
    assert [[c.text() for c in row] for row in doc.tables()[0].rows] == [
        ["Field", "Opt"], ["Size", "SK@ITEM_SIZE Id * 2"]]


def test_a_row_only_the_second_reading_has_is_anchored_in_the_primary_reading():
    """The flag is the primary document's: its anchor must be a row the
    primary has (the one the missing row follows), so an erratum can name it."""
    primary = _doc(_table([["A", "1"]]), _table([["B", "2"]]), _table([["C", "3"]]))
    secondary = _doc(_table([["A", "1"], ["B", "2"], ["X", "9"], ["C", "3"]]), reader="ruled-grid")
    (flag,) = compare_tables(primary, secondary)
    assert flag.check == "second-reading-missing"
    assert flag.anchor == {"table": 1, "row": 0, "secondary": {"table": 0, "row": 2}}


def test_a_converters_row_of_page_furniture_is_not_a_missing_row():
    """pdf-inspector keeps the running header as a table row; the model holds
    it as page furniture, which is not a table's text."""
    primary = _doc(_table(ROWS), reader="ruled-grid")
    primary.artefacts = [Run("Stock Ledger - © Example Co Document Control", page=0),
                         Run("13 Oct 2025", page=0)]
    md = ("| Field | Opt | Value |\n|---|---|---|\n| Stock Ledger - © Example Co | Document Control | |\n"
          "| Code | M | W(3) |\n| 13 Oct 2025 | | |\n| Name | O | W(25) |\n")
    secondary = markdown_document(md, source="doc.pdf", reader="pdf-inspector")
    assert compare_tables(primary, secondary) == []


def test_a_cell_readers_rows_are_never_page_furniture():
    """The drawn borders keep the running header out of the tables: a row
    of the ruled grid whose words the header also holds ('Kind' in 'Stock
    General Messages') is a table's row, and pairs with the tag tree's."""
    rows = [["Level 1", "Level 2"], ["Order (0,1)", ""], ["", "Kind"], ["", "Code"]]
    primary = _doc(_table(rows))
    primary.artefacts = [Run("Stock General Messages Interface Document", page=0),
                         Run("Common Tags", page=0)]
    assert compare_tables(primary, _doc(_table(rows), reader="ruled-grid")) == []


def _paged(rows, page):
    return Table([[Cell([Run(c, page=page)]) for c in row] for row in rows], page)


def test_pages_the_second_reading_has_no_text_on_are_one_flag_not_missing_rows():
    """A page whose text is drawn as outlines has no text layer: the ruled
    grid finds its cells but no characters. Its rows are not missing from
    the other reading, the page is not read: one flag per run of pages."""
    primary = _doc(_paged(ROWS, 0), _paged([["Field", "Opt"], ["Kind", "M"]], 1),
                   _paged([["Field", "Opt"], ["Shop", "M"]], 2))
    secondary = _doc(_paged(ROWS, 0), _paged([["", ""], ["", ""]], 1),
                     _paged([["", ""], ["", ""]], 2), reader="ruled-grid")
    flags = compare_tables(primary, secondary)
    assert [(f.check, f.page, f.anchor) for f in flags] == [("second-reading-unread", 1, {})]
    assert "2 pages" in flags[0].detail and flags[0].text.startswith("Field | Opt")


def test_a_row_the_other_reading_has_as_a_paragraph_is_not_missing():
    """One document draws its section lines as a dark bar above the table, not a
    bordered cell: the ruled grid reads the same text, as a paragraph."""
    from parseiropdf.docmodel.model import Paragraph
    rows = [["Section: Order /Stats (1,1)"], ROWS[0], ROWS[1]]
    secondary = _doc(_table(ROWS[:2]), reader="ruled-grid")
    secondary.blocks.insert(0, Paragraph([Run("Section: Order /Stats (1,1)")]))
    assert compare_tables(_doc(_table(rows)), secondary) == []


def test_a_row_the_other_reading_lacks_altogether_is_still_missing():
    rows = [["Section: Order /Stats (1,1)"], ROWS[0], ROWS[1]]
    flags = compare_tables(_doc(_table(rows)), _doc(_table(ROWS[:2]), reader="ruled-grid"))
    assert [f.check for f in flags] == ["second-reading-missing"]


def test_an_empty_indent_cell_the_drawn_grid_merges_into_the_next_is_no_disagreement():
    """A code table's header: the tag tree has the empty indent cell, then
    Type; the page draws no border between them, so the drawn cell is one."""
    tagged = [["", "Type", "Code", "Pos"], ["ER", "", "STEP", "N/A"]]
    drawn = [["Type", "Code", "Pos"], ["ER", "", "STEP", "N/A"]]
    assert compare_tables(_doc(_table(tagged)), _doc(_table(drawn), reader="ruled-grid")) == []


def test_rows_that_differ_in_the_empty_cells_at_their_start_have_one_key():
    """A tree node under its level has the cells of the levels its indent
    spans; the drawn grid holds that indent as one cell: the same row."""
    from parseiropdf.docmodel.second_reading import _rows

    tagged = _rows(_doc(_table([["", "", "", "Type"], ["", "", "Item", ""], ["", "", "", ""]])))
    drawn = _rows(_doc(_table([["", "Type"], ["", "Item", "", ""]]), reader="ruled-grid"))
    assert [x[3] for x in tagged] == [x[3] for x in drawn] == [("Type",), ("Item",)]


def test_a_row_with_an_empty_cell_inside_keeps_it_in_its_key():
    """Must still detect: only the cells at either end are left out."""
    from parseiropdf.docmodel.second_reading import _rows

    assert [x[3] for x in _rows(_doc(_table([["", "Type", "", "Code", ""]])))] == [("Type", "", "Code")]


def test_a_cell_the_tag_tree_lacks_before_a_row_is_still_a_disagreement():
    """LIST_STATUS under the merged Type EI: the drawn grid has the empty
    cell, the tag tree does not, and LIST_STATUS reads as a Type."""
    tagged = [["LIST_STATUS", "For @Type", "When needed"]]
    drawn = [["", "LIST_STATUS", "For @Type", "When needed"]]
    flags = compare_tables(_doc(_table(tagged)), _doc(_table(drawn), reader="ruled-grid"))
    assert flags and all(f.check == "second-reading" for f in flags)


def test_an_empty_column_word_has_and_the_page_does_not_draw_is_no_disagreement():
    """One document's header-values tables: Word keeps a narrow column with hidden
    borders between Value and Comment, empty in most rows."""
    tagged = [["Field", "Value", "", "Comment"], ["OrderCode", "SK@CODE Id", "", "Order ID"]]
    drawn = [["Field", "Value", "Comment"], ["OrderCode", "SK@CODE Id", "Order ID"]]
    assert compare_tables(_doc(_table(tagged)), _doc(_table(drawn), reader="ruled-grid")) == []


TREE = [["Level 1", "Level 2"], ["Order (0,1)", ""], ["", "Kind"], ["", "Shop"], ["", "Tags"]]


def test_rows_the_other_reading_has_in_one_row_are_one_unchecked_flag():
    """The general document's message trees draw no borders inside: the ruled grid reads the
    tree as one row, holding the rows' text in their order."""
    drawn = [["Level 1", "Level 2"], ["Order (0,1) Kind Shop Tags", ""]]
    flags = compare_tables(_doc(_table(TREE)), _doc(_table(drawn), reader="ruled-grid"))
    assert [(f.check, f.anchor) for f in flags] == [("second-reading-merged", {"table": 0, "row": 1})]
    assert "4 rows" in flags[0].detail


def test_rows_in_another_order_in_one_row_are_still_disagreements():
    drawn = [["Level 1", "Level 2"], ["Order (0,1) Shop Kind Tags", ""]]
    flags = compare_tables(_doc(_table(TREE)), _doc(_table(drawn), reader="ruled-grid"))
    assert "second-reading-merged" not in {f.check for f in flags} and flags


def test_rows_the_other_reading_has_in_one_row_column_by_column_are_one_flag():
    """The general document's biography trees: the ruled grid has the tree in one row, each
    of its cells a level's column read top to bottom."""
    tree = [["Level 1", "Level 2"], ["Choreographer (0,1)", ""], ["", "-"],
            ["Training (0,1)", ""], ["", "-"]]
    drawn = [["Level 1", "Level 2"], ["Choreographer (0,1) Training (0,1)", "- -"]]
    flags = compare_tables(_doc(_table(tree)), _doc(_table(drawn), reader="ruled-grid"))
    assert [(f.check, f.anchor) for f in flags] == [("second-reading-merged", {"table": 0, "row": 1})]


def test_a_converters_links_emphasis_and_split_pipes_are_its_own_syntax():
    primary = _doc(_table([["Field", "Opt", "Value"], ["Code", "M", "SC@WeatherPoint Code"],
                           ["Pos", "M", "1|2"], ["Note", "O", "(result status not applicable)"]]),
                   reader="word-grid")
    md = ("| Field | Opt | Value |\n|---|---|---|\n"
          "| Code | M | [SC@WeatherPoint](http://odf.example/odf_sc_WeatherPoint.htm) Code |\n"
          "| Pos | M | 1 | 2 |\n| Note | O | *(result status not applicable)* |\n")
    secondary = markdown_document(md, source="doc.pdf", reader="markitdown")
    assert compare_tables(primary, secondary) == []


def test_struck_text_a_converter_keeps_is_no_disagreement():
    """markitdown keeps a Word file's deleted text; the Word grid keeps it struck."""
    cell = Cell([Run("1, 2", DELETED), Run(" "), Run("0, 1")])
    primary = _doc(Table([[Cell([Run("Field")]), Cell([Run("Pos")])],
                          [Cell([Run("Pos")]), cell]]), reader="word-grid")
    md = "| Field | Pos |\n|---|---|\n| Pos | 1, 2 0, 1 |\n"
    assert compare_tables(primary, markdown_document(md, source="doc.pdf", reader="markitdown")) == []


def test_a_converters_row_with_the_same_words_in_another_order_is_no_disagreement():
    """pdf-inspector lays out a cell's lines in its own order: against a
    converter only the row's text counts, and the words are the same."""
    primary = _doc(_table([["Field", "Value"],
                           ["Subsection: Order /Extension Expected Always", ""]]), reader="ruled-grid")
    md = "| Field | Value |\n|---|---|\n| Expected Always | Subsection: Order /Extension |\n"
    assert compare_tables(primary, markdown_document(md, source="doc.pdf", reader="pdf-inspector")) == []


def test_a_converters_row_with_a_word_changed_is_still_a_disagreement():
    primary = _doc(_table([["Field", "Value"], ["Code", "W(3)"]]), reader="ruled-grid")
    md = "| Field | Value |\n|---|---|\n| W(30) | Code |\n"
    flags = compare_tables(primary, markdown_document(md, source="doc.pdf", reader="pdf-inspector"))
    assert [f.check for f in flags] == ["second-reading"]


def test_a_converters_line_break_hyphen_is_no_disagreement():
    """pdf-inspector keeps a word broken at a line end (`quali- fying`); the
    readers join it."""
    primary = _doc(_table([["Field", "Value"], ["Value", "the last qualifying place"]]), reader="ruled-grid")
    md = "| Field | Value |\n|---|---|\n| Value | the last quali- fying place |\n"
    assert compare_tables(primary, markdown_document(md, source="doc.pdf", reader="pdf-inspector")) == []


def test_a_row_whose_words_the_other_reading_has_as_lines_on_its_page_is_not_missing():
    """A DD's cover: the tag tree has a table (Version: Date: Status: | the
    values), the ruled grid has the lines of text, one label and value each."""
    from parseiropdf.docmodel.model import Paragraph
    cover = Table([[Cell([Run("Version: Date: Status:", page=0)]),
                    Cell([Run("SL2026-INV-1.0 25 September 2026 APP", page=0)])]], 0)
    secondary = _doc(_paged(ROWS, 1), reader="ruled-grid")
    secondary.blocks[:0] = [Paragraph([Run("Version: SL2026-INV-1.0", page=0)]),
                            Paragraph([Run("Date: 25 September 2026", page=0)]),
                            Paragraph([Run("Status: APP", page=0)])]
    assert compare_tables(_doc(cover, _paged(ROWS, 1)), secondary) == []


def test_a_row_of_a_few_words_found_in_prose_elsewhere_is_still_missing():
    from parseiropdf.docmodel.model import Paragraph
    secondary = _doc(_table(ROWS[:2]), reader="ruled-grid")
    secondary.blocks.insert(0, Paragraph([Run("Name and Code", page=0)]))
    flags = compare_tables(_doc(_table(ROWS)), secondary)
    assert [f.check for f in flags] == ["second-reading-missing"]


def test_a_converter_row_split_at_a_wrapped_line_is_one_row():
    """pdf-inspector cuts a row where a cell's text wraps: the rest of the
    Value (`Id`) is a row of its own. Joined, the two rows hold the row's
    words: one row, the same as the primary's."""
    primary = _doc(_table([["Field", "Opt", "Value", "Description"],
                           ["Organisation", "M", "SK@ORGANISATION Id", "Competitor's organisation"],
                           ["SortOrder", "M", "Positive Integer", "Order used to sort"]]),
                   reader="ruled-grid")
    md = ("| Field | Opt | Value | Description |\n|---|---|---|---|\n"
          "| Organisation | M | SK@ORGANISATION | Competitor's organisation |\n"
          "|  |  | Id |  |\n"
          "| SortOrder | M | Positive Integer | Order used to sort |\n")
    assert compare_tables(primary, markdown_document(md, source="doc.pdf", reader="pdf-inspector")) == []


def test_converter_rows_whose_words_are_no_primary_row_are_not_joined():
    """Joined only where the primary has that row: two rows the primary also
    has as two stay two (and agree)."""
    primary = _doc(_table([["Code", "M", "W(3)"], ["", "", "Id"]]), reader="ruled-grid")
    md = "| Code | M | W(3) |\n|---|---|---|\n| | | Id |\n"
    assert compare_tables(primary, markdown_document(md, source="doc.pdf", reader="pdf-inspector")) == []


def test_a_converters_plain_dashes_and_quotes_are_the_documents_typographic_ones():
    """Docling writes `P - Production` and `Buyer's` for the page's
    `P – Production` and `Buyer’s`: the same text."""
    primary = _doc(_table([["FeedFlag", "P, T", "P – Production / T - Test"],
                           ["EntryStatus", "O", "Buyer’s “Event” status"]]), reader="ruled-grid")
    md = ("| FeedFlag | P, T | P - Production / T - Test |\n|---|---|---|\n"
          "| EntryStatus | O | Buyer's \"Event\" status |\n")
    assert compare_tables(primary, markdown_document(md, source="doc.pdf", reader="pdf-inspector")) == []


def _docling_table(page, rows):
    cells = [{"start_row_offset_idx": r, "start_col_offset_idx": c, "col_span": 1, "text": text}
             for r, row in enumerate(rows) for c, text in enumerate(row)]
    return {"prov": [{"page_no": page}], "content_layer": "body",
            "data": {"num_rows": len(rows), "num_cols": len(rows[0]), "table_cells": cells}}


def test_a_docling_reading_keeps_its_tables_text_and_pages_in_order():
    from parseiropdf.docmodel.second_reading import docling_document

    data = {"body": {"children": [{"$ref": "#/texts/0"}, {"$ref": "#/tables/0"}]},
            "texts": [{"text": "2.3.8.5 Message Values", "prov": [{"page_no": 59}],
                       "content_layer": "body", "children": []}],
            "tables": [_docling_table(59, [["Field", "Opt"], ["Kind", "O"]])]}
    doc = docling_document(data, source="doc.pdf")
    assert doc.reader == "docling"
    assert [type(b).__name__ for b in doc.blocks] == ["Paragraph", "Table"]
    assert doc.blocks[1].page == 58
    assert [[c.text() for c in row] for row in doc.blocks[1].rows] == [["Field", "Opt"], ["Kind", "O"]]


def test_a_docling_row_split_by_a_page_break_is_joined_like_the_primarys():
    """Docling keeps the part of a row on the next page (`Size`, the rest
    of the Value) as a row of its own; the primary readers join it."""
    from parseiropdf.docmodel.second_reading import docling_document

    data = {"body": {"children": [{"$ref": "#/tables/0"}, {"$ref": "#/tables/1"}]}, "texts": [],
            "tables": [_docling_table(59, [["Field", "Opt", "Value"], ["Size", "O", "SK@PART_SIZE"]]),
                       _docling_table(60, [["", "", "Size"]])]}
    doc = docling_document(data, source="doc.pdf")
    assert [[c.text() for c in row] for row in doc.tables()[0].rows][-1] == ["Size", "O", "SK@PART_SIZE Size"]


def test_a_converter_row_continued_in_the_next_table_is_joined():
    """A row the page breaks: the converter's part on the next page is the
    first row of a table of its own, its empty columns dropped."""
    primary = _doc(_table([["Size", "O", "SK@PART_SIZE Size", "Size code"],
                           ["Code", "M", "SC@Statistics Code", "A code"]]), reader="ruled-grid")
    md = ("| Size | O | SK@PART_SIZE | Size code |\n|---|---|---|---|\n\n"
          "Example Data Feed\n\n"
          "| Size |\n|---|\n\n"
          "| Code | M | SC@Statistics Code | A code |\n|---|---|---|---|\n")
    assert compare_tables(primary, markdown_document(md, source="doc.pdf", reader="pdf-inspector")) == []


def test_a_code_a_converter_keeps_broken_at_a_line_end_is_the_code():
    """`MS_ITEM_UP- DATE`, `AFTER_LA- ST_COUNT`: a code broken where the
    cell wraps, as converters keep it."""
    primary = _doc(_table([["DocumentType", "MS_ITEM MS_ITEM_UPDATE", "List of items"],
                           ["", "Code", "AFTER_LAST_COUNT"]]), reader="ruled-grid")
    md = ("| DocumentType | MS_ITEM MS_ITEM_UP- DATE | List of items |\n|---|---|---|\n"
          "| Code | AFTER_LA- ST_COUNT | |\n")
    assert compare_tables(primary, markdown_document(md, source="doc.pdf", reader="pdf-inspector")) == []


# A flag names its row's own page, not its table's first: a table drawn
# over several pages has rows on each.

def _by_row_page(rows, pages, table_page=0):
    return Table([[Cell([Run(text, page=page)]) for text in row] for row, page in zip(rows, pages, strict=True)],
                 page=table_page)


def test_a_second_reading_finding_is_on_its_rows_page():
    rows = [["Field", "Opt", "Value"], ["Code", "M", "W(3)"], ["Name", "O", "W(25)"]]
    other = [rows[0], rows[1], ["Name", "O", "W(26)"]]
    primary = _doc(_by_row_page(rows, [0, 0, 1]))
    secondary = _doc(_by_row_page(other, [0, 0, 1]), reader="ruled-grid")
    (flag,) = compare_tables(primary, secondary)
    assert (flag.page, flag.anchor) == (1, {"table": 0, "row": 2, "cell": 2})


def test_a_flag_on_a_one_page_table_keeps_its_page():
    rows = [["Field", "Opt", "Value"], ["Code", "M", "W(3)"], ["Name", "O", "W(25)"]]
    other = [rows[0], rows[1], ["Name", "O", "W(26)"]]
    (flag,) = compare_tables(_doc(_by_row_page(rows, [4, 4, 4], 4)),
                             _doc(_by_row_page(other, [4, 4, 4], 4), reader="ruled-grid"))
    assert flag.page == 4
    # Runs that carry no page (a Word file's): the table's.
    (flag,) = compare_tables(_doc(_table(rows, page=7)), _doc(_table(other, page=7), reader="ruled-grid"))
    assert flag.page == 7


def test_a_missing_row_is_on_its_own_page_in_either_reading():
    rows = [["Field", "Opt", "Value"], ["Code", "M", "W(3)"], ["Name", "O", "W(25)"]]
    short = [rows[0], rows[1]]
    # The other reading holds text on both pages (a page it has no text on is
    # one unread flag, not a missing row).
    note = Paragraph([Run("A note on the second page", page=1)])
    # The primary's row on the table's second page: the other reading lacks it.
    (flag,) = compare_tables(_doc(_by_row_page(rows, [0, 0, 1])),
                             _doc(_by_row_page(short, [0, 0]), note, reader="ruled-grid"))
    assert (flag.check, flag.page) == ("second-reading-missing", 1)
    # The other reading's row on its table's second page: only it has the row.
    (flag,) = compare_tables(_doc(_by_row_page(short, [0, 0]), note),
                             _doc(_by_row_page(rows, [0, 0, 1]), reader="ruled-grid"))
    assert (flag.check, flag.page) == ("second-reading-missing", 1)


def test_a_merged_run_is_on_its_first_rows_own_page():
    """The general document's trees: the run of rows the drawn grid holds as one starts on
    the table's second page."""
    drawn = [["Level 1", "Level 2"], ["Order (0,1) Kind Shop Tags", ""]]
    (flag,) = compare_tables(_doc(_by_row_page(TREE, [0, 1, 1, 1, 1])),
                             _doc(_by_row_page(drawn, [0, 1]), reader="ruled-grid"))
    assert (flag.check, flag.page, flag.anchor) == ("second-reading-merged", 1, {"table": 0, "row": 1})
    # Negative control: a run on its table's own (first) page keeps it.
    (flag,) = compare_tables(_doc(_by_row_page(TREE, [0, 0, 0, 0, 0])), _doc(_by_row_page(drawn, [0, 0]),
                                                                    reader="ruled-grid"))
    assert (flag.check, flag.page) == ("second-reading-merged", 0)


def test_a_run_of_rows_across_a_page_break_names_its_first_rows_page_as_its_record_does():
    """A run's page is its first row's, in the flag and in the unchecked
    record the review reads (not its last row's)."""
    rows = [["Field", "Opt", "Value"], ["Code", "M", "W(3)"], ["Name", "O", "W(25)"]]
    note = Paragraph([Run("A note on the second page", page=1)])
    unchecked: list = []
    (flag,) = compare_tables(_doc(_by_row_page(rows, [0, 0, 1])),
                             _doc(_by_row_page(rows[:1], [0]), note, reader="ruled-grid"), unchecked)
    assert (flag.check, flag.page) == ("second-reading-missing", 0)
    assert flag.anchor == {"table": 0, "row": 1} and "2 rows" in flag.detail
    assert [(u["kind"], u["page"], u["rows"]) for u in unchecked] == [("missing", 0, 2)]

    drawn = [["Level 1", "Level 2"], ["Order (0,1) Kind Shop Tags", ""]]
    unchecked = []
    (flag,) = compare_tables(_doc(_by_row_page(TREE, [0, 0, 1, 1, 1])),
                             _doc(_by_row_page(drawn, [0, 1]), reader="ruled-grid"), unchecked)
    assert (flag.check, flag.page) == ("second-reading-merged", 0)
    assert [(u["kind"], u["page"], u["rows"]) for u in unchecked] == [("merged", 0, 4)]


# Rows the other reading holds as one row are looked for by the rows' own pages, not
# their table's first: a tree drawn over several pages is one drawn row on
# each page. A row the other reading has exactly as it is pairs as it is.

def _on_pages(rows):
    """A table of (texts, page) rows, each cell's run on its row's page; the
    table's page is its first row's."""
    return Table([[Cell([Run(t, page=page)]) for t in texts] for texts, page in rows], rows[0][1])


def test_rows_held_as_one_on_a_tables_third_page_are_one_unchecked_run():
    primary = _on_pages([(["Level 1", "Level 2"], 0), (["Section: X", ""], 0),
                         (["Section: Y", ""], 1),
                         (["Order (0,1)", ""], 2), (["", "Kind"], 2), (["", "Shop"], 2),
                         (["", "Tags"], 2)])
    # The drawn grid's tables stop at each page; the page draws no borders
    # inside the tree, so its rows are one row there.
    secondary = [_on_pages([(["Level 1", "Level 2"], 0), (["Section: X", ""], 0)]),
                 _on_pages([(["Section: Y", ""], 1)]),
                 _on_pages([(["Order (0,1) Kind Shop Tags", ""], 2)])]
    unchecked: list = []
    flags = compare_tables(_doc(primary), _doc(*secondary, reader="ruled-grid"), unchecked)
    assert [(f.check, f.page, f.anchor) for f in flags] == [
        ("second-reading-merged", 2, {"table": 0, "row": 3})]
    # Never compared: the run is the second reading's coverage, whatever settles the flag.
    assert [(u["kind"], u["page"], u["rows"], u["anchor"]) for u in unchecked] == [
        ("merged", 2, 4, {"table": 0, "row": 3})]


def test_a_tree_held_as_one_row_on_each_page_is_one_run_per_page():
    """The general document's trees: the tag tree has a row per node and the header on every
    page; the drawn grid one row per page under the header."""
    header = ["Level 1", "Level 2"]
    primary = _on_pages([(header, 0), (["Order (0,1)", ""], 0), (["", "Kind Shop Tags"], 0),
                         (header, 1), (["", "UnitDateTime (0,1)"], 1), (["", "StartDate EndDate"], 1),
                         (header, 2), (["", "ExtendedInfo (0,N)"], 2), (["", "Type Code Pos Value"], 2),
                         (["", "Extension (0,N)"], 2),
                         (header, 3), (["", "VenueDescription (0,1)"], 3), (["", "Venue VenueName"], 3)])
    secondary = [_on_pages([(header, 0), (["Order (0,1) Kind Shop Tags", ""], 0)]),
                 _on_pages([(header, 1), (["UnitDateTime (0,1) StartDate EndDate", ""], 1)]),
                 _on_pages([(header, 2),
                            (["ExtendedInfo (0,N) Type Code Pos Value Extension (0,N)", ""], 2)]),
                 _on_pages([(header, 3), (["VenueDescription (0,1) Venue VenueName", ""], 3)])]
    unchecked: list = []
    flags = compare_tables(_doc(primary), _doc(*secondary, reader="ruled-grid"), unchecked)
    assert [(f.check, f.page, f.anchor["row"]) for f in flags] == [
        ("second-reading-merged", 0, 1), ("second-reading-merged", 1, 4),
        ("second-reading-merged", 2, 7), ("second-reading-merged", 3, 11)]
    assert [(u["kind"], u["page"], u["rows"]) for u in unchecked] == [
        ("merged", 0, 2), ("merged", 1, 2), ("merged", 2, 3), ("merged", 3, 2)]


def test_rows_held_as_one_in_a_drawn_table_over_several_pages_are_one_run_per_page():
    """The drawn grid continues a table the page breaks: its rows on the
    later pages are looked for on their own pages too."""
    primary = _on_pages([(["Level 1", "Level 2"], 0), (["Order (0,1)", ""], 0),
                         (["", "Kind Shop Tags"], 0),
                         (["", "UnitDateTime (0,1)"], 1), (["", "StartDate EndDate"], 1),
                         (["", "VenueDescription (0,1)"], 2), (["", "Venue VenueName"], 2)])
    secondary = _on_pages([(["Level 1", "Level 2"], 0), (["Order (0,1) Kind Shop Tags", ""], 0),
                           (["UnitDateTime (0,1) StartDate EndDate", ""], 1),
                           (["VenueDescription (0,1) Venue VenueName", ""], 2)])
    flags = compare_tables(_doc(primary), _doc(secondary, reader="ruled-grid"))
    assert [(f.check, f.page, f.anchor["row"]) for f in flags] == [
        ("second-reading-merged", 0, 1), ("second-reading-merged", 1, 3), ("second-reading-merged", 2, 5)]


BAR = "Subsection: Match /Side /Player /Figures /Figure /Detail"
BAR_END = "Sent for the figure TOP when a value is known"


def test_a_bar_printed_whole_does_not_take_the_halves_of_a_copy_the_page_breaks():
    """One document's shape: a bar the page breaks, its second line at the next page's
    top, and the same bar printed whole further down that page. Both readings
    have the two halves as two rows and the whole bar as one: the whole bar is
    no run of the halves held as one."""
    rows = [(["", "Field", "Opt", "Value"], 0), (["", "Rank", "O", "Positive Integer"], 0),
            (["", BAR], 0), (["", BAR_END], 1), (["", "Code", "CODE_A"], 1),
            (["", BAR + " " + BAR_END], 1), (["", "Code", "CODE_B"], 1)]
    unchecked: list = []
    flags = compare_tables(_doc(_on_pages(rows)),
                           _doc(_on_pages(rows[:3]), _on_pages(rows[3:]), reader="ruled-grid"), unchecked)
    assert flags == [] and unchecked == []


def test_a_bar_printed_whole_on_the_page_before_does_not_take_a_copy_broken_on_later_pages():
    """One document's shape: the bar printed whole on two pages of a table, then broken
    over the second and the third."""
    rows = [(["", BAR + " " + BAR_END], 0), (["", "Code", "CODE_A"], 0),
            (["", BAR + " " + BAR_END], 1), (["", "Code", "CODE_B"], 1),
            (["", BAR], 1), (["", BAR_END], 2), (["", "Code", "CODE_C"], 2)]
    secondary = [_on_pages(rows[:2]), _on_pages(rows[2:5]), _on_pages(rows[5:])]
    unchecked: list = []
    flags = compare_tables(_doc(_on_pages(rows)), _doc(*secondary, reader="ruled-grid"), unchecked)
    assert flags == [] and unchecked == []


def test_rows_held_as_one_are_looked_for_on_their_own_page_before_the_page_before():
    """The same two nodes end one page and start the next; the drawn grid has
    the first page's as they are and the next page's as one row: the run is
    the next page's."""
    rows = [(["", "Type Code Pos Value"], 0), (["", "Extension (0,N)"], 0),
            (["", "Type Code Pos Value"], 1), (["", "Extension (0,N)"], 1)]
    secondary = [_on_pages(rows[:2]), _on_pages([(["Type Code Pos Value Extension (0,N)"], 1)])]
    unchecked: list = []
    flags = compare_tables(_doc(_on_pages(rows)), _doc(*secondary, reader="ruled-grid"), unchecked)
    assert [(f.check, f.page, f.anchor) for f in flags] == [
        ("second-reading-merged", 1, {"table": 0, "row": 2})]
    assert [(u["page"], u["rows"]) for u in unchecked] == [(1, 2)]


def test_a_whole_copy_on_another_page_does_not_stop_a_run_held_as_one():
    """Only an equal row on the drawn row's own page leaves it to the
    alignment."""
    whole = "Order (0,1) Kind Shop Tags"
    primary = _on_pages([([whole, ""], 0), (["Rank", "O"], 1), (["Sort", "O"], 2),
                         (["Order (0,1)", ""], 3), (["", "Kind"], 3), (["", "Shop"], 3),
                         (["", "Tags"], 3)])
    secondary = [_on_pages([([whole, ""], 0)]), _on_pages([(["Rank", "O"], 1)]),
                 _on_pages([(["Sort", "O"], 2)]), _on_pages([([whole, ""], 3)])]
    flags = compare_tables(_doc(primary), _doc(*secondary, reader="ruled-grid"))
    assert [(f.check, f.page, f.anchor) for f in flags] == [
        ("second-reading-merged", 3, {"table": 0, "row": 3})]


def test_a_row_equal_to_one_already_taken_in_a_run_is_still_held_as_one():
    """A row of the first reading already in a run pairs nothing: a row of
    the other reading equal to it can still hold a run of its own."""
    primary = _on_pages([(["Alpha Beta Gamma Delta Theta"], 0), (["Epsilon Zeta"], 0),
                         (["Alpha Beta Gamma"], 0), (["Delta Theta"], 0)])
    secondary = _on_pages([(["Alpha Beta Gamma Delta Theta Epsilon Zeta"], 0),
                           (["Alpha Beta Gamma Delta Theta"], 0)])
    flags = compare_tables(_doc(primary), _doc(secondary, reader="ruled-grid"))
    assert [(f.check, f.anchor["row"]) for f in flags] == [
        ("second-reading-merged", 0), ("second-reading-merged", 2)]


def test_a_whole_row_on_the_page_before_does_not_stop_a_run_held_as_one_on_the_next():
    """The run is looked for on the page before, the equal row is not: a
    whole row both readings have on one page, and a run with the same text
    the next page draws as one row, are a pair and a run."""
    whole = "Order (0,1) Kind Shop Tags"
    primary = _on_pages([(["Level 1", "Level 2"], 0), ([whole, ""], 0),
                         (["Level 1", "Level 2"], 1), (["Order (0,1)", ""], 1), (["", "Kind"], 1),
                         (["", "Shop"], 1), (["", "Tags"], 1)])
    secondary = [_on_pages([(["Level 1", "Level 2"], 0), ([whole, ""], 0)]),
                 _on_pages([(["Level 1", "Level 2"], 1), ([whole, ""], 1)])]
    unchecked: list = []
    flags = compare_tables(_doc(primary), _doc(*secondary, reader="ruled-grid"), unchecked)
    assert [(f.check, f.page, f.anchor) for f in flags] == [
        ("second-reading-merged", 1, {"table": 0, "row": 3})]
    assert [(u["kind"], u["page"], u["rows"]) for u in unchecked] == [("merged", 1, 4)]
    # A bar printed whole on one page, and broken into two rows the next page
    # draws as one.
    rows = [(["", BAR + " " + BAR_END], 0), (["", "Code", "CODE_A"], 0), (["", BAR], 1), (["", BAR_END], 1)]
    secondary = [_on_pages(rows[:2]), _on_pages([(["", BAR + " " + BAR_END], 1)])]
    flags = compare_tables(_doc(_on_pages(rows)), _doc(*secondary, reader="ruled-grid"))
    assert [(f.check, f.page, f.anchor) for f in flags] == [
        ("second-reading-merged", 1, {"table": 0, "row": 2})]


def test_a_whole_row_with_the_same_text_in_other_cells_does_not_stop_a_run_held_as_one():
    """Rows are equal cell for cell, as the alignment pairs them: the same
    text cut into other cells is another row."""
    primary = _on_pages([(["Level 1", "Level 2"], 0), (["Order (0,1)", "Kind Shop Tags"], 0),
                         (["Order (0,1)", ""], 0), (["", "Kind"], 0), (["", "Shop"], 0),
                         (["", "Tags"], 0)])
    secondary = _on_pages([(["Level 1", "Level 2"], 0), (["Order (0,1)", "Kind Shop Tags"], 0),
                           (["Order (0,1) Kind Shop Tags", ""], 0)])
    flags = compare_tables(_doc(primary), _doc(secondary, reader="ruled-grid"))
    assert [(f.check, f.page, f.anchor) for f in flags] == [
        ("second-reading-merged", 0, {"table": 0, "row": 2})]


# What the merged-row search must still leave to be compared, on a table's third page.

THIRD_PAGE = [(["Level 1", "Level 2"], 0), (["Section: X", ""], 0), (["Section: Y", ""], 1),
              (["Order (0,1)", ""], 2), (["", "Kind"], 2), (["", "Shop"], 2), (["", "Tags"], 2)]


def _third_page(fused, *after):
    secondary = [_on_pages(THIRD_PAGE[:2]), _on_pages(THIRD_PAGE[2:3]),
                 _on_pages([([fused, ""], 2), *after])]
    return _doc(*secondary, reader="ruled-grid")


def test_a_fused_row_whose_text_differs_on_a_tables_third_page_is_still_a_disagreement():
    flags = compare_tables(_doc(_on_pages(THIRD_PAGE)), _third_page("Order (0,1) Kind Shop Code"))
    assert flags and "second-reading-merged" not in {f.check for f in flags}
    assert {f.page for f in flags} == {2}


def test_rows_in_another_order_in_one_row_on_a_tables_third_page_are_still_disagreements():
    flags = compare_tables(_doc(_on_pages(THIRD_PAGE)), _third_page("Order (0,1) Shop Kind Tags"))
    assert flags and "second-reading-merged" not in {f.check for f in flags}


def test_a_row_missing_after_a_run_held_as_one_on_a_tables_third_page_is_still_missing():
    primary = _on_pages(THIRD_PAGE + [(["Rank", "O", "Positive Integer"], 2)])
    flags = compare_tables(_doc(primary), _third_page("Order (0,1) Kind Shop Tags"))
    assert [(f.check, f.page, f.anchor) for f in flags] == [
        ("second-reading-merged", 2, {"table": 0, "row": 3}),
        ("second-reading-missing", 2, {"table": 0, "row": 7})]
    assert "Rank" in flags[1].text


def test_two_cells_exchanged_after_a_run_held_as_one_on_a_tables_third_page_are_still_disagreements():
    primary = _on_pages(THIRD_PAGE + [(["Rank", "O", "Positive Integer"], 2)])
    flags = compare_tables(_doc(primary), _third_page("Order (0,1) Kind Shop Tags",
                                                      (["Rank", "Positive Integer", "O"], 2)))
    assert [(f.check, f.page, f.anchor) for f in flags] == [
        ("second-reading-merged", 2, {"table": 0, "row": 3}),
        ("second-reading", 2, {"table": 0, "row": 7, "cell": 1}),
        ("second-reading", 2, {"table": 0, "row": 7, "cell": 2})]


def test_two_columns_exchanged_in_a_row_held_as_one_on_a_tables_third_page_are_still_disagreements():
    """The drawn grid holds the rows column by column, each cell a column of
    them: with two columns exchanged, it holds no run."""
    rows = [(["Level 1", "Level 2"], 0), (["Section: X", ""], 0), (["Section: Y", ""], 1),
            (["Code", "M", "W(3)"], 2), (["Name", "O", "W(25)"], 2), (["Kind", "O", "W(10)"], 2)]

    def drawn(*columns):
        return _doc(_on_pages(rows[:2]), _on_pages(rows[2:3]), _on_pages([(list(columns), 2)]),
                    reader="ruled-grid")

    flags = compare_tables(_doc(_on_pages(rows)), drawn("Code Name Kind", "M O O", "W(3) W(25) W(10)"))
    assert [(f.check, f.page, f.anchor) for f in flags] == [
        ("second-reading-merged", 2, {"table": 0, "row": 3})]
    flags = compare_tables(_doc(_on_pages(rows)), drawn("Code Name Kind", "W(3) W(25) W(10)", "M O O"))
    assert "second-reading-merged" not in {f.check for f in flags}
    assert {(f.check, f.page) for f in flags if "cell" in f.anchor} == {("second-reading", 2)}
    assert {f.anchor["cell"] for f in flags if "cell" in f.anchor} >= {1, 2}


# A header Word repeats at a page top. The tag tree keeps every copy as the
# page prints it; the drawn grid joins the table over the page and keeps the copy of
# its first row as page furniture there (ingestion/ruled_pdf.py, _assemble), or starts
# a table of its own there with the header as its first rows.

FIXTURE = "Section: Fixture /Lane (1,N)"
HEAD = ["Field", "Opt"]
LEVELS = ["Level 1", "Level 2"]
TITLE = ["Results", ""]
TOP, ROW, LEFT, COLUMN = 780.0, 14.0, 60.0, 100.0


def _grid(*tables, held=(), lines=()):
    """A drawn grid's reading of `tables`, each a list of (texts, page) rows,
    whose runs carry their cell's box, as the drawn grid's do: each page's rows
    stacked down from TOP, ROW high, in cells COLUMN wide from LEFT.

    `held`: (texts, page) rows the drawn grid's join moved to its furniture,
    their cells stacked, in order, directly on the page's first row, where
    the join leaves them. `lines`: (text, page, bottom, left) furniture
    lines elsewhere (each page's footer, a running header), a run each."""
    def cells(texts, page, top):
        return [Cell([Run(t, page=page, bbox=(LEFT + COLUMN * c, top - ROW, LEFT + COLUMN * (c + 1), top))])
                if t else Cell([]) for c, t in enumerate(texts)]

    above: dict = {}
    for _, page in held:
        above[page] = above.get(page, 0) + 1
    cursor = {page: TOP - ROW * n for page, n in above.items()}
    out = []
    for rows in tables:
        built = []
        for texts, page in rows:
            top = cursor.get(page, TOP)
            built.append(cells(texts, page, top))
            cursor[page] = top - ROW
        out.append(Table(built, rows[0][1]))
    doc = _doc(*out, reader="ruled-grid")
    stacked: dict = {}
    for texts, page in held:
        top = TOP - ROW * stacked.get(page, 0)
        stacked[page] = stacked.get(page, 0) + 1
        doc.artefacts += [r for c in cells(texts, page, top) for r in c.runs]
    for text, page, bottom, left in lines:
        doc.artefacts.append(Run(text, ARTEFACT, page, (left, bottom, left + 6 * len(text), bottom + 8)))
    return doc


FOOTERS = [("Synthetic Data Dictionary", 0, 40.0, LEFT), ("Synthetic Data Dictionary", 1, 40.0, LEFT)]


def _repeated(*page_one):
    """A table whose element bar and Field header Word repeats at page 1's top,
    with `page_one`'s rows after them."""
    return _on_pages([([FIXTURE, ""], 0), (HEAD, 0), (["Code", "M"], 0), ([FIXTURE, ""], 1), (HEAD, 1),
                      *[(row, 1) for row in page_one]])


def _drawn(*page_one, held=(([FIXTURE], 1),)):
    """The drawn grid's reading of `_repeated`: the bar's copy held as its join
    leaves it (`held`), the Field header's copy a row."""
    return _grid([([FIXTURE, ""], 0), (HEAD, 0), (["Code", "M"], 0), (HEAD, 1), *[(row, 1) for row in page_one]],
                 held=held, lines=FOOTERS)


def test_a_header_repeated_at_a_page_top_raises_no_second_reading_flag(tmp_path):
    """The first case found: a two-row header Word repeats at the next page's top,
    of which the drawn grid keeps the first row as page furniture."""
    rows = [[{"text": "Section: Order /Unit (1,N)", "cols": 2}], ["Field", "Opt"], ["Code", "M"],
            PAGE_BREAK, ["Name", "O"], ["Order", "M"]]
    path = tmp_path / "doc.pdf"
    path.write_bytes(tagged_pdf([rows], ruled=True, repeat_header=2, artifact="Synthetic Data Dictionary"))
    tagged, ruled = read_tagged_pdf(path), read_ruled_pdf(path)
    as_text: dict = {}
    assert compare_tables(tagged, ruled, [], as_text) == []
    assert as_text == {"furniture": 1}


def test_a_repeated_header_row_held_as_furniture_is_counted_compared_as_furniture():
    unchecked, as_text = [], {}
    assert compare_tables(_doc(_repeated(["Name", "O"])), _drawn(["Name", "O"]), unchecked, as_text) == []
    # Compared with the furniture's text, not cell by cell, and counted so.
    assert unchecked == [] and as_text == {"furniture": 1}


def _tree(*held, last_drawn=True):
    """The general document's trees (637, 684, 872): the tag tree has the header on each of four
    pages; the drawn grid holds the tree as one row per page, the header's copies
    on the pages `held` as furniture, and (`last_drawn`) starts a table of its own
    on the last page, with the header."""
    primary = _on_pages([(LEVELS, 0), (["Order (0,1)", ""], 0), (["", "Kind Shop Tags"], 0),
                         (LEVELS, 1), (["", "UnitDateTime (0,1)"], 1), (["", "StartDate EndDate"], 1),
                         (LEVELS, 2), (["", "ExtendedInfo (0,N)"], 2), (["", "Type Code Pos Value"], 2),
                         (LEVELS, 3), (["", "VenueDescription (0,1)"], 3), (["", "Venue VenueName"], 3)])
    last = [(LEVELS, 3)] if last_drawn else []
    drawn = _grid([(LEVELS, 0), (["Order (0,1) Kind Shop Tags", ""], 0),
                   (["UnitDateTime (0,1) StartDate EndDate", ""], 1),
                   (["ExtendedInfo (0,N) Type Code Pos Value", ""], 2)],
                  last + [(["VenueDescription (0,1) Venue VenueName", ""], 3)],
                  held=[(LEVELS, page) for page in held])
    return _doc(primary), drawn


def test_with_its_copies_held_as_furniture_a_tree_header_pairs_its_own_copies():
    """Without the copies held as furniture, the alignment paired the drawn
    headers with the first copies, and flagged the last one, which the page
    draws and the drawn grid reads."""
    unchecked, as_text = [], {}
    flags = compare_tables(*_tree(1, 2), unchecked, as_text)
    assert [(f.check, f.page, f.anchor["row"]) for f in flags] == [
        ("second-reading-merged", 0, 1), ("second-reading-merged", 1, 4),
        ("second-reading-merged", 2, 7), ("second-reading-merged", 3, 10)]
    assert [u["kind"] for u in unchecked] == ["merged"] * 4 and as_text == {"furniture": 2}


def test_a_header_copy_the_other_reading_lacks_is_still_missing_on_its_own_page():
    """Must still detect: the drawn grid holds page 2's copy neither as
    furniture nor as a row. The copy reported is page 2's, not one the page
    draws on page 3."""
    flags = compare_tables(*_tree(1))
    assert [(f.check, f.page, f.anchor) for f in flags if f.check == "second-reading-missing"] == [
        ("second-reading-missing", 2, {"table": 0, "row": 6})]
    # Nor a copy the drawn grid lacks where it starts a table of its own.
    flags = compare_tables(*_tree(1, 2, last_drawn=False))
    assert [(f.check, f.page, f.anchor) for f in flags if f.check == "second-reading-missing"] == [
        ("second-reading-missing", 3, {"table": 0, "row": 9})]


def test_the_second_row_of_a_two_row_header_pairs_on_its_own_page():
    """A two-row header (bar, Field header) on four pages: the drawn grid
    holds each bar's copy as furniture, draws the Field header's copy on
    pages 1 and 3 only, and holds each page's data rows as one. Page 2's
    Field copy is the one missing, not page 3's, which the page draws."""
    primary = _on_pages([([FIXTURE, ""], 0), (HEAD, 0), (["Code", "M Description"], 0), (["Name", "O one"], 0),
                         ([FIXTURE, ""], 1), (HEAD, 1), (["Kind", "O Sort"], 1), (["M", "Description two"], 1),
                         ([FIXTURE, ""], 2), (HEAD, 2), (["Rank", "O Diff"], 2), (["O", "Description three"], 2),
                         ([FIXTURE, ""], 3), (HEAD, 3), (["Pos", "O Gap"], 3), (["O", "Description four"], 3)])
    drawn = _grid([([FIXTURE, ""], 0), (HEAD, 0), (["Code M Description Name O one", ""], 0),
                   (HEAD, 1), (["Kind O Sort M Description two", ""], 1),
                   (["Rank O Diff O Description three", ""], 2),
                   (HEAD, 3), (["Pos O Gap O Description four", ""], 3)],
                  held=[([FIXTURE], 1), ([FIXTURE], 2), ([FIXTURE], 3)])
    flags = compare_tables(_doc(primary), drawn)
    assert [(f.page, f.anchor) for f in flags if f.check == "second-reading-missing"] == [
        (2, {"table": 0, "row": 9})]


def test_a_two_row_copy_held_wholly_as_furniture_is_held_row_on_row():
    """Each row the join leaves as furniture sits on the next, the last on
    the page's first drawn row: a bar and header both held so are two rows
    compared as furniture."""
    as_text: dict = {}
    drawn = _grid([([FIXTURE, ""], 0), (HEAD, 0), (["Code", "M"], 0), (["Name", "O"], 1)],
                  held=[([FIXTURE], 1), (HEAD, 1)])
    assert compare_tables(_doc(_repeated(["Name", "O"])), drawn, [], as_text) == []
    assert as_text == {"furniture": 2}


def test_a_copy_drawn_as_a_row_is_that_row_before_any_furniture():
    """Where the drawn grid has the copy as the page's first row, the copy is
    that row, compared cell by cell, though furniture with its text sits on
    it too: nothing is counted as furniture, and no drawn row is left over."""
    rows = [(TITLE, 0), (["Code", "M"], 0), (TITLE, 1), (["Name", "O"], 1)]
    as_text: dict = {}
    flags = compare_tables(_doc(_on_pages(rows)), _grid(rows, held=[(["Results"], 1)]), [], as_text)
    assert flags == [] and as_text == {}


def test_furniture_on_another_page_holds_no_copy():
    flags = compare_tables(_doc(_repeated(["Name", "O"])), _drawn(["Name", "O"], held=[([FIXTURE], 0)]))
    assert [(f.check, f.page, f.anchor) for f in flags] == [
        ("second-reading-missing", 1, {"table": 0, "row": 3})]


def test_a_furniture_line_elsewhere_on_the_page_holds_no_copy():
    """Must still detect: the drawn grid lacks the title's copy, and a line
    of page furniture with the title's text (a running header, an /Artifact
    line) is on the page, but not where the join leaves a copy: above the
    table, level with its top beside it, or on it with a gap."""
    rows = [(TITLE, 0), (HEAD, 0), (["Code", "M"], 0), (TITLE, 1), (HEAD, 1), (["Name", "O"], 1)]
    drawn_rows = [(TITLE, 0), (HEAD, 0), (["Code", "M"], 0), (HEAD, 1), (["Name", "O"], 1)]
    for line in [("Results", 1, TOP + 20, LEFT), ("Results", 1, TOP, LEFT + 3 * COLUMN),
                 ("Results", 1, TOP + 5, LEFT)]:
        flags = compare_tables(_doc(_on_pages(rows)), _grid(drawn_rows, lines=[line]))
        assert [(f.check, f.page, f.anchor) for f in flags] == [
            ("second-reading-missing", 1, {"table": 0, "row": 3})], line
    # Split into a run per word, the first run alone the title's text.
    drawn = _grid(drawn_rows, lines=[("Results", 1, TOP + 20, LEFT), (" and Rankings", 1, TOP + 20, LEFT + 50)])
    assert [f.anchor for f in compare_tables(_doc(_on_pages(rows)), drawn)] == [{"table": 0, "row": 3}]


def test_furniture_holding_part_of_a_header_row_holds_no_copy():
    header = ["Level 1", "Level 2", "Level 3"]
    primary = _on_pages([(header, 0), (["Order (0,1)", "", ""], 0), (header, 1), (["", "Kind", ""], 1)])
    drawn = _grid([(header, 0), (["Order (0,1)", "", ""], 0), (["", "Kind", ""], 1)], held=[(header[:2], 1)])
    flags = compare_tables(_doc(primary), drawn)
    assert [(f.check, f.page, f.anchor) for f in flags] == [
        ("second-reading-missing", 1, {"table": 0, "row": 2})]


def test_furniture_whose_text_only_contains_a_header_row_holds_no_copy():
    """Furniture on the page's first row whose text contains the title's is
    no copy of it: the artefact runs must be the row's text, run after run."""
    primary = _on_pages([(TITLE, 0), (HEAD, 0), (["Code", "M"], 0), (TITLE, 1), (HEAD, 1), (["Name", "O"], 1)])
    drawn = _grid([(TITLE, 0), (HEAD, 0), (["Code", "M"], 0), (HEAD, 1), (["Name", "O"], 1)],
                  held=[(["Results and Rankings"], 1)])
    flags = compare_tables(_doc(primary), drawn)
    assert [(f.check, f.page, f.anchor) for f in flags] == [
        ("second-reading-missing", 1, {"table": 0, "row": 3})]


def test_a_tables_own_first_rows_are_no_repeated_header():
    """Must still detect: a table that starts on the page has its header there
    once; furniture with the same text does not hold it."""
    primary = _doc(_on_pages([(["Type", "Code"], 0), (["ER", "SCORE"], 0)]),
                   _on_pages([(HEAD, 1), (["Code", "M"], 1)]))
    drawn = _grid([(["Type", "Code"], 0), (["ER", "SCORE"], 0)], [(["Code", "M"], 1)], held=[(HEAD, 1)])
    flags = compare_tables(primary, drawn)
    assert [(f.check, f.page, f.anchor) for f in flags] == [
        ("second-reading-missing", 1, {"table": 1, "row": 0})]


def test_a_data_row_equal_to_the_header_mid_page_is_still_compared():
    """Must still detect: on the page whose top repeats the header, a row
    further down with the bar's text is data; the one furniture copy holds
    the copy at the top only."""
    flags = compare_tables(_doc(_repeated(["Name", "O"], [FIXTURE, ""], ["Order", "M"])),
                           _drawn(["Name", "O"], ["Order", "M"]))
    assert [(f.check, f.page, f.anchor) for f in flags] == [
        ("second-reading-missing", 1, {"table": 0, "row": 6})]
    # With no copy at the page's top, furniture with the bar's text there
    # holds no row further down.
    primary = _on_pages([([FIXTURE, ""], 0), (HEAD, 0), (["Code", "M"], 0), (["Name", "O"], 1),
                         ([FIXTURE, ""], 1), (["Order", "M"], 1)])
    drawn = _grid([([FIXTURE, ""], 0), (HEAD, 0), (["Code", "M"], 0), (["Name", "O"], 1), (["Order", "M"], 1)],
                  held=[([FIXTURE], 1)])
    flags = compare_tables(_doc(primary), drawn)
    assert [(f.check, f.page, f.anchor) for f in flags] == [
        ("second-reading-missing", 1, {"table": 0, "row": 4})]


def test_a_row_further_down_the_page_is_no_copy_of_the_header_at_its_top():
    """Must still detect: the drawn grid lacks the copy at page 1's top and
    has, further down, a data row with the header's text. That row is the
    tag tree's own row there, and the copy at the top is the one missing."""
    primary = _on_pages([(HEAD, 0), (["Code", "M"], 0), (HEAD, 1), (["Name", "O"], 1), (HEAD, 1),
                         (["Order", "M"], 1)])
    drawn = _grid([(HEAD, 0), (["Code", "M"], 0), (["Name", "O"], 1), (HEAD, 1), (["Order", "M"], 1)])
    flags = compare_tables(_doc(primary), drawn)
    assert [(f.check, f.page, f.anchor) for f in flags] == [
        ("second-reading-missing", 1, {"table": 0, "row": 2})]


def test_a_copy_the_other_reading_holds_holds_one_row_only():
    """Two tables the tag tree lists over the same page break, with the same
    header: the drawn grid holds one copy of it on page 1, as furniture or as
    the page's first row, and the other copy is missing."""
    primary = [_on_pages([(HEAD, 0), (["Code", "M"], 0), (HEAD, 1), (["Name", "O"], 1)]),
               _on_pages([(HEAD, 0), (["Kind", "O"], 0), (HEAD, 1), (["Order", "M"], 1)])]
    second = [(HEAD, 0), (["Kind", "O"], 0), (["Order", "M"], 1)]
    as_furniture = _grid([(HEAD, 0), (["Code", "M"], 0), (["Name", "O"], 1)], second, held=[(HEAD, 1)])
    as_row = _grid([(HEAD, 0), (["Code", "M"], 0), (HEAD, 1), (["Name", "O"], 1)], second)
    for drawn in (as_furniture, as_row):
        flags = compare_tables(_doc(*primary), drawn)
        assert [(f.check, f.page, f.anchor) for f in flags] == [
            ("second-reading-missing", 1, {"table": 1, "row": 2})]


def test_a_row_after_a_row_of_its_own_page_is_no_copy():
    """Rows the tag tree holds out of page order (SYOG26's The general document): a row after
    another row of its page is not at the page's top, whatever the row just
    before it, and furniture on the page's first row does not hold it."""
    rows = [(HEAD, 0), (["D0", "x"], 0), (["D1", "x"], 1), (["D2", "x"], 0), (HEAD, 1), (["D3", "x"], 1)]
    drawn = _grid([(HEAD, 0), (["D0", "x"], 0), (["D1", "x"], 1), (["D2", "x"], 0), (["D3", "x"], 1)],
                  held=[(HEAD, 1)])
    flags = compare_tables(_doc(_on_pages(rows)), drawn)
    assert [(f.check, f.page, f.anchor) for f in flags] == [
        ("second-reading-missing", 1, {"table": 0, "row": 4})]


def test_a_row_before_the_opening_rows_on_the_page_is_no_copy_of_them():
    """Rows the tag tree holds out of page order: a row on an earlier page
    than the table's opening rows is no copy of rows printed after it,
    whatever furniture its page holds."""
    primary = _on_pages([(HEAD, 2), (["Code", "M"], 2), (["Kind", "O"], 0), (HEAD, 1), (["Name", "O"], 1)])
    drawn = _grid([(HEAD, 2), (["Code", "M"], 2), (["Kind", "O"], 0), (["Name", "O"], 1)], held=[(HEAD, 1)])
    flags = compare_tables(_doc(primary), drawn)
    assert [(f.check, f.page, f.anchor) for f in flags] == [
        ("second-reading-missing", 1, {"table": 0, "row": 3})]


def test_a_data_row_missing_at_a_page_top_is_still_missing():
    # After a repeated header: the first row under it.
    flags = compare_tables(_doc(_repeated(["Name", "O"], ["Order", "M"])), _drawn(["Order", "M"]))
    assert [(f.check, f.page, f.anchor) for f in flags] == [
        ("second-reading-missing", 1, {"table": 0, "row": 5})]
    # With no header repeated: the page's first row.
    primary = _on_pages([(HEAD, 0), (["Code", "M"], 0), (["Name", "O"], 1), (["Order", "M"], 1)])
    drawn = _grid([(HEAD, 0), (["Code", "M"], 0), (["Order", "M"], 1)], held=[(HEAD, 1)])
    flags = compare_tables(_doc(primary), drawn)
    assert [(f.check, f.page, f.anchor) for f in flags] == [
        ("second-reading-missing", 1, {"table": 0, "row": 2})]


def test_a_changed_data_row_among_rows_equal_to_the_opening_ones_is_still_compared():
    """Must still detect: the page top repeats the bar, the header and the
    first data row, which the drawn grid reads with another Opt. The header's
    copy stops at the row the readings disagree on."""
    primary = _repeated(["Code", "M"], ["Name", "O"])
    flags = compare_tables(_doc(primary), _drawn(["Code", "O"], ["Name", "O"]))
    assert [(f.check, f.page, f.anchor) for f in flags] == [
        ("second-reading", 1, {"table": 0, "row": 5, "cell": 1})]


def test_a_page_top_row_equal_to_a_header_row_but_not_the_opening_rows_is_still_compared():
    """Must still detect: the page-top row repeats the table's second row
    only (not its opening rows): it is data, and the other reading lacks it,
    though its text is furniture there."""
    bar, head = [FIXTURE, ""], HEAD
    primary = _on_pages([(bar, 0), (head, 0), (["Code", "M"], 0), (head, 1), (["Name", "O"], 1)])
    drawn_rows = [(bar, 0), (head, 0), (["Code", "M"], 0), (["Name", "O"], 1)]
    for drawn in (_grid(drawn_rows), _grid(drawn_rows, held=[(head, 1)])):
        flags = compare_tables(_doc(primary), drawn)
        assert [(f.check, f.anchor) for f in flags] == [("second-reading-missing", {"table": 0, "row": 3})]


def test_a_data_row_missing_after_a_repeated_header_is_still_missing():
    primary = _repeated(["Name", "O"], ["Order", "M"])
    # With the bar's copy held as furniture, or (the control) held nowhere.
    flags = compare_tables(_doc(primary), _drawn(["Name", "O"]))
    assert [(f.check, f.anchor) for f in flags] == [("second-reading-missing", {"table": 0, "row": 6})]
    flags = compare_tables(_doc(primary), _drawn(["Name", "O"], held=()))
    assert ("second-reading-missing", {"table": 0, "row": 6}) in [(f.check, f.anchor) for f in flags]


# Rows paired by their place on the page. The tag tree's runs carry their
# glyphs' boxes; the drawn grid's carry their cell's, its paragraphs their lines'.

def _tagged(*cells, page=0, top=700.0):
    """A tag tree's row: each cell (text, left, right) a run on the line under
    `top`, or "" for an empty cell."""
    return [Cell([Run(c[0], page=page, bbox=(c[1], top - 7, c[2], top - 1))]) if c else Cell([])
            for c in cells]


def _cells(*cells, page=0, top=700.0, bottom=686.0):
    """A drawn grid's row: each cell (text, left, right) a run carrying the
    cell's box, or "" for an empty cell."""
    return [Cell([Run(c[0], page=page, bbox=(c[1], bottom, c[2], top))]) if c else Cell([])
            for c in cells]


def _line(text, page, box):
    return Paragraph([Run(text, page=page, bbox=box)])


BAR_LINE = "Section: Order /Periods (0,1)"


def _bar_and_header():
    """One document's shape: a section bar the tag tree holds as a one-cell table, then
    a code table whose header has the indent cell the drawn grid does not
    draw."""
    return _doc(Table([_tagged((BAR_LINE, 67, 195), top=700)], 0),
                Table([_tagged("", ("Type", 74, 91), ("Code", 168, 187), ("Pos", 233, 246),
                               ("Description", 369, 411), top=680),
                       _tagged(("Home", 67, 90), ("M", 164, 172), ("W(30)", 212, 240), ("Home ID", 358, 420),
                               top=660)], 0))


def _drawn_code_table(*before):
    return _doc(*before,
                Table([_cells(("Type", 71, 163), ("Code", 163, 229), ("Pos", 229, 366), ("Description", 366, 539),
                              top=684, bottom=672),
                       _cells(("Home", 64, 160), ("M", 160, 209), ("W(30)", 209, 354), ("Home ID", 354, 539),
                              top=672, bottom=650)], 0), reader="ruled-grid")


def test_an_element_bar_held_as_a_paragraph_over_it_is_never_paired_with_the_header():
    """The drawn borders do not enclose the bar: the drawn grid holds it as a
    paragraph, at the bar's place. It is compared with that paragraph before
    any row is paired, so the header pairs with the header."""
    as_text: dict = {}
    secondary = _drawn_code_table(_line(BAR_LINE, 0, (67, 693, 193, 700)))
    assert compare_tables(_bar_and_header(), secondary, [], as_text) == []
    assert as_text == {"text": 1}


def test_a_changed_header_under_a_bar_held_as_a_paragraph_is_compared_with_the_header():
    """Must still detect: the drawn grid reads the header with a word changed.
    The bar is its paragraph; the header is compared with the header, cell by
    cell, and nothing else is flagged."""
    secondary = _drawn_code_table(_line(BAR_LINE, 0, (67, 693, 193, 700)))
    secondary.blocks[1].rows[0][1] = Cell([Run("Kode", page=0, bbox=(163, 672, 229, 684))])
    flags = compare_tables(_bar_and_header(), secondary)
    assert flags and {(f.check, f.anchor["table"], f.anchor["row"]) for f in flags} == {("second-reading", 1, 0)}


def test_a_header_without_its_indent_cell_pairs_with_the_header_not_the_row_before_it():
    """A row the drawn grid does not have before a header it reads without the
    empty indent cell: the header pairs with the header (same text, other
    cells), the row is missing. In order, the row was paired with the header."""
    primary = _bar_and_header()
    primary.blocks[0].rows[0] = _tagged(("Sent when the bar applies", 67, 195), top=700)
    flags = compare_tables(primary, _drawn_code_table())
    assert [(f.check, f.anchor) for f in flags] == [("second-reading-missing", {"table": 0, "row": 0})]


def test_a_row_whose_text_a_paragraph_holds_elsewhere_on_the_page_is_paired_as_a_row():
    """Must still detect: the paragraph with the bar's text lies elsewhere on
    the page, and the drawn grid has the bar as a row too. The row pairs with
    that row, cell by cell: nothing is left over, nothing counted as text."""
    as_text: dict = {}
    bar = Table([_cells((BAR_LINE, 60, 540), top=702, bottom=690)], 0)
    secondary = _drawn_code_table(_line(BAR_LINE, 0, (67, 300, 193, 307)), bar)
    assert compare_tables(_bar_and_header(), secondary, [], as_text) == []
    assert as_text == {}
    # Changed in the drawn row, the bar is a disagreement, not text.
    bar = Table([_cells(("Section: Order /Periods (1,1)", 60, 540), top=702, bottom=690)], 0)
    secondary = _drawn_code_table(_line(BAR_LINE, 0, (67, 300, 193, 307)), bar)
    assert [(f.check, f.anchor) for f in compare_tables(_bar_and_header(), secondary)] == [
        ("second-reading", {"table": 0, "row": 0, "cell": 0})]


HIDDEN = [("Field", 66, 100), ("Value", 167, 188), "", ("Comment", 304, 340)]
DRAWN_HEAD = [("Field", 63, 159), ("Value", 159, 292), ("Comment", 292, 546)]


def _hidden_column(slash=(286, 291), value="MS_A MS_A_UPDATE", order=("value", "slash")):
    """One document's header values: Word's narrow column with hidden borders, empty
    but for the `/` printed after the Value's first line."""
    parts = {"value": (value, 160, 238), "slash": ("/", *slash)}
    row = _tagged(("DocumentType", 64, 119), *(parts[p] for p in order), ("List of A message", 293, 438),
                  top=660)
    return _doc(Table([_tagged(*HIDDEN, top=680), row], 0))


def _drawn_values(value="MS_A MS_A_UPDATE /", comment="List of A message"):
    return _doc(Table([_cells(*DRAWN_HEAD, top=684, bottom=670),
                       _cells(("DocumentType", 63, 159), (value, 159, 292), (comment, 292, 546),
                              top=670, bottom=640)], 0), reader="ruled-grid")


def test_cells_the_page_draws_as_one_are_compared_by_their_joined_text():
    as_text: dict = {}
    assert compare_tables(_hidden_column(), _drawn_values(), [], as_text) == []
    assert as_text == {"cells": 1}


def test_cells_drawn_as_one_with_a_changed_value_are_still_a_disagreement():
    flags = compare_tables(_hidden_column(value="MS_A MS_B_UPDATE"), _drawn_values())
    assert flags and 1 in {f.anchor["cell"] for f in flags} and {f.anchor["row"] for f in flags} == {1}


def test_cells_drawn_as_one_in_another_order_are_still_a_disagreement():
    flags = compare_tables(_hidden_column(order=("slash", "value")), _drawn_values())
    assert flags and {f.anchor["row"] for f in flags} == {1}


def test_text_in_the_other_of_two_drawn_cells_is_still_a_disagreement():
    """The tag tree's `/` lies in the drawn Value cell; the drawn grid holds it
    in the Comment cell: the readings disagree on which cell holds it."""
    flags = compare_tables(_hidden_column(), _drawn_values(value="MS_A MS_A_UPDATE",
                                                            comment="/ List of A message"))
    assert flags and {f.anchor["row"] for f in flags} == {1}


def test_cells_exchanged_in_a_row_with_cells_drawn_as_one_are_still_a_disagreement():
    """Must still detect: the tag tree's first cell holds the Comment, whose
    glyphs lie in the drawn Comment cell; each cell's text is a drawn cell's,
    but not in the drawn cells' order."""
    row = _tagged(("List of A message", 293, 438), ("DocumentType", 64, 119), ("MS_A MS_A_UPDATE", 160, 238),
                  ("/", 286, 291), top=660)
    flags = compare_tables(_doc(Table([_tagged(*HIDDEN, top=680), row], 0)), _drawn_values())
    assert flags and {f.anchor["row"] for f in flags} == {1} and 0 in {f.anchor["cell"] for f in flags}
    # The Comment read before the Value, after an empty cell: no cell falls
    # behind its drawn column, but the drawn cells' order is not kept.
    row = _tagged(("DocumentType", 64, 119), "", ("List of A message", 293, 438), ("MS_A MS_A_UPDATE", 160, 238),
                  ("/", 286, 291), top=660)
    flags = compare_tables(_doc(Table([_tagged(*HIDDEN, top=680), row], 0)), _drawn_values())
    assert flags and {f.anchor["row"] for f in flags} == {1}


def test_another_cell_of_a_row_with_cells_drawn_as_one_is_still_compared():
    flags = compare_tables(_hidden_column(), _drawn_values(comment="List of B message"))
    assert flags and {f.anchor["row"] for f in flags} == {1}


def test_a_cell_over_a_drawn_border_is_still_a_disagreement():
    """One document's shape: the tag tree's one cell `Type Code Pos` lies over three drawn
    cells. Its text is the drawn cells' joined, but no drawn cell holds it."""
    primary = _doc(Table([_tagged(("Type Code Pos", 57, 327), ("Description", 407, 459))], 0))
    drawn = _doc(Table([_cells(("Type", 57, 176), ("Code", 176, 271), ("Pos", 271, 367),
                               ("Description", 367, 534))], 0), reader="ruled-grid")
    flags = compare_tables(primary, drawn)
    assert [f.anchor["cell"] for f in flags] == [0, 1, 2, 3]


def test_a_row_lacking_an_empty_cell_the_drawn_grid_has_stays_a_disagreement_though_cells_are_joined():
    """Must still detect: the tag tree's row lacks the empty
    first cell, so its values sit one column off; another drawn cell holds
    two of its cells. One document's shape (the Value and Description of a row's
    part on the next page, the drawn grid missing their border), and the
    LIST_STATUS shape with a Code and Description drawn as one."""
    header = _tagged(("Field", 62, 90), ("Value", 132, 150), ("Description", 222, 270), top=718)
    drawn_header = _cells(("Field", 60, 130), ("Value", 130, 220), ("Description", 220, 540),
                          top=720, bottom=706)
    shifted = _doc(Table([header, _tagged(("WP WHIP", 132, 170), ("WP-Wild Pitches", 222, 300))], 0))
    merged = _doc(Table([drawn_header, _cells("", ("WP WHIP WP-Wild Pitches", 130, 540))], 0), reader="ruled-grid")
    flags = compare_tables(shifted, merged)
    assert [f.anchor for f in flags] == [{"table": 0, "row": 1, "cell": 0}, {"table": 0, "row": 1, "cell": 1}]
    # The same row with its empty cell is joined: the drawn grid holds its two cells as one.
    right = _doc(Table([header, _tagged("", ("WP WHIP", 132, 170), ("WP-Wild Pitches", 222, 300))], 0))
    as_text: dict = {}
    assert compare_tables(right, merged, [], as_text) == [] and as_text == {"cells": 1}
    # LIST_STATUS read as a Type, its Code and Description in one drawn cell.
    status = _doc(Table([_tagged(("LIST_STATUS", 82, 160), ("X", 202, 210), ("Some text", 300, 360))], 0))
    drawn = _doc(Table([_cells("", ("LIST_STATUS", 80, 200), ("X Some text", 200, 540))], 0), reader="ruled-grid")
    assert [f.anchor["cell"] for f in compare_tables(status, drawn)] == [0, 1, 2]


def test_a_row_lacking_an_empty_cell_mid_row_stays_a_disagreement_though_cells_are_joined():
    """Must still detect: the empty cell the tag tree lacks
    lies after cells with text, so a later value skips a drawn cell its row
    has no cell for. With the empty cell in place, the same row is joined."""
    cases = [
        # drawn 'A B' | 'C' | '' | 'D', tag A | B | C | D
        ([("A", 62, 70), ("B", 100, 110), ("C", 160, 170)], ("D", 360, 370),
         [("A B", 60, 150), ("C", 150, 250), "", ("D", 350, 450)]),
        # drawn Name | 'x y z' | '' | D, tag Name | x | y | z | D
        ([("Name", 62, 90), ("x", 160, 170), ("y", 190, 200), ("z", 220, 230)], ("D", 360, 370),
         [("Name", 60, 150), ("x y z", 150, 250), "", ("D", 350, 450)]),
    ]
    for before, last, drawn_cells in cases:
        drawn = _doc(Table([_cells(*drawn_cells)], 0), reader="ruled-grid")
        as_text: dict = {}
        flags = compare_tables(_doc(Table([_tagged(*before, last)], 0)), drawn, [], as_text)
        assert flags and {f.check for f in flags} == {"second-reading"} and as_text == {}, before
        as_text = {}
        assert compare_tables(_doc(Table([_tagged(*before, "", last)], 0)), drawn, [], as_text) == []
        assert as_text == {"cells": 1}


def test_a_header_bar_drawn_as_one_cell_is_compared_by_its_joined_text():
    """The general document's glossary and documentation tables: two headings over a bar the
    page draws as one cell."""
    as_text: dict = {}
    primary = _doc(Table([_tagged(("Term", 60, 81), ("Description", 177, 224))], 0))
    drawn = _doc(Table([_cells(("Term Description", 57, 534))], 0), reader="ruled-grid")
    assert compare_tables(primary, drawn, [], as_text) == [] and as_text == {"cells": 1}


SAMPLE_END = "</Results> …"


def _sample(*lines):
    """One document's sample box: the tag tree's one-cell table, its last row at the next
    page's top two lines of a few words; the drawn grid holds `lines`."""
    primary = _doc(Table([[Cell([Run("<Results> <Result/>", page=0, bbox=(70, 90, 300, 170))])],
                          [Cell([Run(SAMPLE_END, page=1, bbox=(74, 759, 155, 779))])]], 0),
                   Table([_tagged(("Code", 62, 90), ("M", 202, 210), page=1)], 1))
    secondary = _doc(_line("<Results> <Result/>", 0, (70, 90, 300, 170)), *lines,
                     Table([_cells(("Code", 60, 200), ("M", 200, 300), page=1)], 1), reader="ruled-grid")
    return primary, secondary


def test_a_row_of_two_words_held_as_two_paragraphs_over_it_is_compared_with_them():
    as_text: dict = {}
    primary, secondary = _sample(_line("</Results>", 1, (75, 772, 155, 779)), _line("…", 1, (75, 759, 81, 760)))
    assert compare_tables(primary, secondary, [], as_text) == [] and as_text == {"text": 2}


def test_a_row_of_two_words_held_elsewhere_or_in_another_order_is_still_missing():
    for lines in ([_line("</Results>", 1, (75, 300, 155, 307)), _line("…", 1, (75, 290, 81, 291))],
                  [_line("…", 1, (75, 759, 81, 760)), _line("</Results>", 1, (75, 772, 155, 779))]):
        primary, secondary = _sample(*lines)
        assert [(f.check, f.page, f.anchor) for f in compare_tables(primary, secondary)] == [
            ("second-reading-missing", 1, {"table": 0, "row": 1})]


def test_a_paragraph_over_two_rows_holds_one_of_them():
    """A paragraph holds one row: where the tag tree tags the line twice, the
    other copy is compared with the row the drawn grid has for it, and none
    is left over."""
    primary = _doc(Table([_tagged(("Note on the codes", 60, 200), top=700),
                          _tagged(("Note on the codes", 60, 200), top=700)], 0))
    secondary = _doc(_line("Note on the codes", 0, (60, 693, 198, 700)),
                     Table([_cells(("Note on the codes", 60, 540), top=600, bottom=590)], 0), reader="ruled-grid")
    as_text: dict = {}
    assert compare_tables(primary, secondary, [], as_text) == [] and as_text == {"text": 1}


def test_a_row_whose_text_is_a_paragraph_pages_away_is_still_missing():
    """The whole-text allowance, like pairing, holds on the row's page or a
    page next to it only: text pages away does not hold the row."""
    primary = _doc(_by_row_page([["Note on the codes"]], [0], 0))
    for page, checks in ((3, ["second-reading-missing"]), (2, ["second-reading-missing"]), (1, [])):
        secondary = _doc(Paragraph([Run("A heading", page=0)]), Paragraph([Run("Note on the codes", page=page)]),
                         reader="ruled-grid")
        assert [f.check for f in compare_tables(primary, secondary)] == checks


def test_rows_with_the_same_text_pages_apart_are_no_pair():
    """Must still detect: a header with its indent cell and the drawn grid's
    without it pair only where near; three pages apart, each is a row the
    other reading lacks, though _merged_indent would forgive the indent."""
    primary = _doc(_by_row_page([["", "Type", "Code"]], [0], 0))
    secondary = _doc(Paragraph([Run("A heading", page=0)]), _by_row_page([["Type", "Code"]], [3], 3),
                     reader="ruled-grid")
    assert [(f.check, f.page) for f in compare_tables(primary, secondary)] == [
        ("second-reading-missing", 0), ("second-reading-missing", 3)]


def test_rows_two_pages_apart_are_no_pair():
    """The next page is near, the one after it is not."""
    primary = _doc(_by_row_page([["Code", "M", "W(3)"]], [0], 0))
    for page, checks in ((2, [("second-reading-missing", 0), ("second-reading-missing", 2)]),
                         (1, [("second-reading", 0)])):
        secondary = _doc(Paragraph([Run("A heading", page=0)]), _by_row_page([["Code", "M", "W(30)"]], [page], page),
                         reader="ruled-grid")
        assert [(f.check, f.page) for f in compare_tables(primary, secondary)] == checks


def test_rows_pages_apart_are_never_paired():
    """The general document's cover, a layout table the drawn grid has no row for, and the
    documentation table six pages on, whose header the drawn grid reads
    otherwise: the header is paired with the header on its page, the cover
    is a row the drawn grid does not have."""
    cover = Table([[Cell([Run("DOC-1.0 1 March 2030 DRAFT", page=0)])]], 0)
    rows = [["Document Title", "Document Description"], ["Principles", "The principles"]]
    primary = _doc(cover, _by_row_page(rows, [6, 6], 6))
    secondary = _doc(Paragraph([Run("Synthetic Data Dictionary", page=0)]),
                     _by_row_page([["Title", "Description"], rows[1]], [6, 6], 6), reader="ruled-grid")
    assert [(f.check, f.page, f.anchor) for f in compare_tables(primary, secondary)] == [
        ("second-reading-missing", 0, {"table": 0, "row": 0}),
        ("second-reading", 6, {"table": 1, "row": 0, "cell": 0}),
        ("second-reading", 6, {"table": 1, "row": 0, "cell": 1})]


def test_a_row_present_only_on_another_page_is_missing_not_paired():
    """Must still detect: the same row, pages apart, is no pair, even where it is
    all the two readings have."""
    primary = _doc(_by_row_page([["Code", "M", "W(3)"]], [0], 0))
    secondary = _doc(Paragraph([Run("A note", page=0)]), _by_row_page([["Code", "M", "W(3)"]], [3], 3),
                     reader="ruled-grid")
    assert [(f.check, f.page) for f in compare_tables(primary, secondary)] == [
        ("second-reading-missing", 0), ("second-reading-missing", 3)]


def test_rows_on_the_same_page_or_the_next_are_still_compared_cell_by_cell():
    """Must still detect: a changed value and two exchanged cells, on a row the
    readings start on the same page or the next (a row the page breaks)."""
    head = ["Field", "Opt", "Value"]
    primary = _doc(_by_row_page([head, ["Name", "O", "W(25)"], ["Code", "M", "W(3)"]], [0, 1, 1]))
    secondary = _doc(_by_row_page([head, ["Name", "O", "W(26)"], ["M", "Code", "W(3)"]], [0, 0, 1]),
                     reader="ruled-grid")
    assert [(f.check, f.page, f.anchor) for f in compare_tables(primary, secondary)] == [
        ("second-reading", 1, {"table": 0, "row": 1, "cell": 2}),
        ("second-reading", 1, {"table": 0, "row": 2, "cell": 0}),
        ("second-reading", 1, {"table": 0, "row": 2, "cell": 1})]


def _placed(*rows):
    """A table of (texts, page, top) rows, each cell's run at its column under
    `top` on its page: the same row at the same place in either reading."""
    return Table([[Cell([Run(t, page=page, bbox=(60 + 100 * c, top - 7, 110 + 100 * c, top - 1))])
                   for c, t in enumerate(texts)] for texts, page, top in rows], rows[0][1])


def test_a_row_out_of_page_order_is_paired_and_flagged_as_such():
    """SYOG26 The general document's MS_ESL tree: the tag tree holds a row of an earlier page
    after a row of a later one. The drawn grid has it, the same, at the same
    place, in page order: one flag says the readings hold it in another
    order, and where the drawn grid has it; it is compared (no row left
    unchecked)."""
    rows = [(["Level 1", "Level 2"], 0, 700), (["A", "x"], 0, 680), (["B", "x"], 1, 700), (["C", "x"], 0, 660),
            (["D", "x"], 1, 680)]
    in_order = [rows[0], rows[1], rows[3], rows[2], rows[4]]
    unchecked: list = []
    flags = compare_tables(_doc(_placed(*rows)), _doc(_placed(*in_order), reader="ruled-grid"), unchecked)
    # C, of page 0, read after B, of page 1: the drawn grid has it before B.
    assert [(f.check, f.anchor) for f in flags] == [("second-reading", {"table": 0, "row": 3})]
    assert flags[0].detail.endswith("another order among the rows (ruled-grid table 0 row 2)")
    assert unchecked == []


def test_a_row_moved_to_another_table_is_still_flagged():
    """Must still detect: on the same page, at the same place, the row is in
    another order (one flag, naming the drawn grid's place for it); on
    another page, it is missing from both readings' places."""
    primary = _doc(_placed((["Head", "x"], 0, 700), (["A", "x"], 0, 680), (["X", "x"], 0, 600)),
                   _placed((["Head 2", "x"], 0, 640), (["B", "x"], 0, 620)))
    drawn = _doc(_placed((["Head", "x"], 0, 700), (["A", "x"], 0, 680)),
                 _placed((["Head 2", "x"], 0, 640), (["B", "x"], 0, 620), (["X", "x"], 0, 600)), reader="ruled-grid")
    flags = compare_tables(primary, drawn)
    assert [(f.check, f.anchor) for f in flags] == [("second-reading", {"table": 0, "row": 2})]
    assert flags[0].detail.endswith("another order among the rows (ruled-grid table 1 row 2)")
    primary = _doc(_on_pages([(["Head", "x"], 0), (["A", "x"], 0), (["X", "x"], 0)]),
                   _on_pages([(["Head 2", "x"], 2), (["B", "x"], 2)]))
    drawn = _doc(_on_pages([(["Head", "x"], 0), (["A", "x"], 0)]),
                 _on_pages([(["Head 2", "x"], 2), (["B", "x"], 2), (["X", "x"], 2)]), reader="ruled-grid")
    flags = compare_tables(primary, drawn)
    assert [(f.check, f.page) for f in flags] == [("second-reading-missing", 0), ("second-reading-missing", 2)]


def test_two_rows_with_the_same_text_at_two_places_stay_two_missing_rows():
    """Must still detect: the tag tree lacks the row at one place and the drawn
    grid at another, on one page: two defects, each a missing row with its
    own place, not one row read in another order. So too where the rows
    carry no boxes to place them by."""
    primary = _doc(_placed((["Head", "x"], 0, 700), (["A", "x"], 0, 680), (["X", "x"], 0, 660)),
                   _placed((["Head 2", "x"], 0, 640), (["B", "x"], 0, 620)))
    drawn = _doc(_placed((["Head", "x"], 0, 700), (["A", "x"], 0, 680)),
                 _placed((["Head 2", "x"], 0, 640), (["B", "x"], 0, 620), (["X", "x"], 0, 600)), reader="ruled-grid")
    for pair in ((primary, drawn), (_doc(*[_on_pages([(r, 0) for r in rows]) for rows in (
            [["Head", "x"], ["A", "x"], ["X", "x"]], [["Head 2", "x"], ["B", "x"]])]),
                                    _doc(*[_on_pages([(r, 0) for r in rows]) for rows in (
                                        [["Head", "x"], ["A", "x"]], [["Head 2", "x"], ["B", "x"], ["X", "x"]])],
                                         reader="ruled-grid"))):
        flags = compare_tables(*pair)
        assert [(f.check, f.anchor) for f in flags] == [
            ("second-reading-missing", {"table": 0, "row": 2}),
            ("second-reading-missing", {"table": 1, "row": 1, "secondary": {"table": 1, "row": 2}})]


def test_a_row_out_of_order_whose_twin_is_on_the_next_page_is_two_missing_rows():
    """Must still detect: rows read in another order are paired on one page
    only; the same text on the next page is another row."""
    primary = _doc(_placed((["H", "x"], 0, 700), (["X", "x"], 0, 680), (["B", "x"], 0, 660), (["C", "x"], 0, 640)))
    drawn = _doc(_placed((["H", "x"], 0, 700), (["B", "x"], 0, 660), (["C", "x"], 0, 640)),
                 _placed((["X", "x"], 1, 680)), reader="ruled-grid")
    flags = compare_tables(primary, drawn)
    assert [(f.check, f.page) for f in flags] == [("second-reading-missing", 0), ("second-reading-missing", 1)]


def _change_log(rest="and its end on the next page",
                held="Version Status Changes V1.0 SFR N/A V1.1 APP First part of the change"):
    """SYOG26 CCDEFN's change log: the page draws no inner borders, so the
    drawn grid holds each page's part as one cell (`held`, then `rest`). The
    tag tree's last row goes on over the page (joined at the break)."""
    last = [Cell([Run("V1.1", page=0)]), Cell([Run("APP", page=0)]),
            Cell([Run("First part of the change", page=0), Run(" "), Run("and its end on the next page", page=1)])]
    primary = _doc(Table([[Cell([Run(t, page=0)]) for t in ("Version", "Status", "Changes")],
                          [Cell([Run(t, page=0)]) for t in ("V1.0", "SFR", "N/A")], last], 0))
    drawn = _doc(_on_pages([([held], 0)]), _on_pages([([rest], 1)]), reader="ruled-grid")
    return primary, drawn


def test_rows_held_as_one_whose_last_row_goes_on_over_the_page_are_one_run():
    unchecked: list = []
    flags = compare_tables(*_change_log(), unchecked)
    assert [(f.check, f.page, f.anchor) for f in flags] == [
        ("second-reading-merged", 0, {"table": 0, "row": 0})]
    assert "3 rows" in flags[0].detail and [(u["kind"], u["rows"]) for u in unchecked] == [("merged", 3)]


def test_rows_held_as_one_whose_last_row_s_rest_differs_are_no_run():
    flags = compare_tables(*_change_log("and its end on another page"))
    assert flags and "second-reading-merged" not in {f.check for f in flags}


def test_drawn_rows_holding_more_than_the_run_and_its_rest_are_no_run():
    """Must still detect: the next page's drawn row holds the rest and more,
    or the page's drawn row the run and more. Taken as the run, the more
    would never be compared."""
    for log in (_change_log("and its end on the next page V1.2 APP More"),
                _change_log(held="Version Status Changes V1.0 SFR N/A V1.1 APP First part of the change V1.2")):
        flags = compare_tables(*log)
        assert flags and "second-reading-merged" not in {f.check for f in flags}
