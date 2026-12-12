"""The tagged-PDF reader (ingestion/tagged_pdf.py).

The PDFs are written by tests/tagged_pdfgen.py, so what the structure tree
holds is known exactly.
"""
import pytest

from parseiropdf.ingestion.convert import ConversionError
from parseiropdf.ingestion.tagged_pdf import has_table_tags, tagged_pdf_to_markdown
from tests.tagged_pdfgen import Run, tagged_pdf


def _write(tmp_path, blocks, **kwargs):
    path = tmp_path / "doc.pdf"
    path.write_bytes(tagged_pdf(blocks, **kwargs))
    return path


def test_table_rows_become_markdown_rows(tmp_path):
    path = _write(tmp_path, [[["Component", "Opt", "Value"], ["Code", "Y", "W(30)"]]])
    lines = tagged_pdf_to_markdown(path).splitlines()
    assert "|Component|Opt|Value|" in lines
    assert "|---|---|---|" in lines
    assert "|Code|Y|W(30)|" in lines


def test_runs_in_one_cell_are_joined_with_a_space(tmp_path):
    path = _write(tmp_path, [[["Value", ["KT@PRODUCTLINES", "Id"]]]])
    assert "|Value|KT@PRODUCTLINES Id|" in tagged_pdf_to_markdown(path)


def test_red_highlighted_run_is_dropped(tmp_path):
    path = _write(tmp_path, [[["Code", "Y", [Run("W(27)", red=True), Run("W(30)", green=True)]]]])
    out = tagged_pdf_to_markdown(path)
    assert "|Code|Y|W(30)|" in out
    assert "W(27)" not in out


def test_actualtext_is_read_when_the_text_is_drawn(tmp_path):
    path = _write(tmp_path, [[[Run("ShelfLevelTotal", drawn=True), Run("Y", drawn=True)]]])
    assert "|ShelfLevelTotal|Y|" in tagged_pdf_to_markdown(path)


def test_actualtext_on_red_is_dropped(tmp_path):
    path = _write(tmp_path, [[["Chapter", [Run("1", red=True, drawn=True),
                                            Run("0", green=True, drawn=True)]]]])
    out = tagged_pdf_to_markdown(path)
    assert "|Chapter|0|" in out
    assert "1" not in out.replace("---", "")


def test_paragraphs_and_tables_keep_reading_order(tmp_path):
    path = _write(tmp_path, ["Group: Catalogue, Entries (2)",
                             [["Component", "Opt"], ["Rank", "N"]],
                             "Remark",
                             [["Type", "Code"], ["AX", "CRATE"]]])
    lines = [l for l in tagged_pdf_to_markdown(path).splitlines() if l]
    assert lines.index("Group: Catalogue, Entries (2)") < lines.index("|Rank|N|")
    assert lines.index("|Rank|N|") < lines.index("Remark") < lines.index("|AX|CRATE|")


def test_short_row_is_padded_to_the_table_width(tmp_path):
    path = _write(tmp_path, [[["Type", "Code", "Seq"], ["AX"]]])
    assert "|AX|||" in tagged_pdf_to_markdown(path)


def test_pipe_in_a_cell_is_escaped(tmp_path):
    path = _write(tmp_path, [[["Value", "A|B"]]])
    assert "|Value|A\\|B|" in tagged_pdf_to_markdown(path)


def test_tagged_pdf_with_tables_has_table_tags(tmp_path):
    assert has_table_tags(_write(tmp_path, [[["Code", "Y"]]]))


def test_untagged_pdf_has_no_table_tags(tmp_path):
    assert not has_table_tags(_write(tmp_path, [[["Code", "Y"]]], tagged=False))


def test_tagged_pdf_without_tables_has_no_table_tags(tmp_path):
    assert not has_table_tags(_write(tmp_path, ["A cover letter."]))


def test_not_a_pdf_has_no_table_tags(tmp_path):
    path = tmp_path / "doc.pdf"
    path.write_bytes(b"not a pdf")
    assert not has_table_tags(path)


def test_untagged_pdf_cannot_be_read(tmp_path):
    with pytest.raises(ConversionError):
        tagged_pdf_to_markdown(_write(tmp_path, [[["Code", "Y"]]], tagged=False))


# Some Word exports leave rows and paragraphs out of the tree: they lie in the
# ParentTree (their text is tagged) but have no /P and no parent lists them.

def test_detached_rows_are_read_in_place(tmp_path):
    path = _write(tmp_path, ["Before", [["Component", "Opt"], ["Code", "Y"], ["Name", "N"]], "After"],
                  detached={(1, 1)})
    lines = [l for l in tagged_pdf_to_markdown(path).splitlines() if l]
    assert lines == ["Before", "|Component|Opt|", "|---|---|", "|Code|Y|", "|Name|N|", "After"]


def test_a_detached_table_is_read_as_a_table(tmp_path):
    path = _write(tmp_path, ["Group: Catalogue, Member (2)",
                             [["Component", "Opt"], ["Code", "Y"]], "Remark"],
                  detached={(1, 0), (1, 1)})
    lines = [l for l in tagged_pdf_to_markdown(path).splitlines() if l]
    assert lines == ["Group: Catalogue, Member (2)",
                     "|Component|Opt|", "|---|---|", "|Code|Y|", "Remark"]


def test_a_detached_paragraph_is_read_in_place(tmp_path):
    path = _write(tmp_path, ["One", [["Code", "Y"]], "Two", "Three"], detached={2})
    lines = [l for l in tagged_pdf_to_markdown(path).splitlines() if l]
    assert lines == ["One", "|Code|Y|", "|---|---|", "Two", "Three"]


def test_a_row_tagged_with_every_cell_is_split_where_the_page_breaks_it(tmp_path):
    """Some tagging tools put a whole table's cells in one TR."""
    path = _write(tmp_path, [[["Group: Catalogue, Crate (2)"],
                              ["PartLabel", "N", "W(25)"], ["PartName", "Y", "W(25)"]]],
                  one_row={0})
    rows = [l for l in tagged_pdf_to_markdown(path).splitlines() if l.startswith("|")]
    assert rows == ["|Group: Catalogue, Crate (2)|||", "|---|---|---|",
                    "|PartLabel|N|W(25)|", "|PartName|Y|W(25)|"]


def test_a_row_tagged_inside_the_row_above_is_read_where_the_page_draws_it(tmp_path):
    """Some documents tag Origin, its Description's continuation at the top
    of the next page, and the whole MainShelfId row in one TR, with
    MainShelfId's Description in Origin's Description TD."""
    rows = [["Component", "Opt", "Value", "Description"],
            ["Origin", "N", "KT@HARBORS ID", "Its origin."],
            ["", "", "", "May be unknown."],
            ["MainShelfId", "N", "KT@SHELVING Id", "Main shelf"],
            ["Priority", "N", "Y", "Send Y."]]
    whole = lambda r: [[(r, c)] for c in range(4)]
    path = _write(tmp_path, [rows], tagging={0: [
        whole(0),
        [[(1, 0)], [(1, 1)], [(1, 2)], [(1, 3), (3, 3)], [(2, 3)], [(3, 0)], [(3, 1)], [(3, 2)]],
        whole(4)]})
    lines = [l for l in tagged_pdf_to_markdown(path).splitlines() if l.startswith("|")]
    assert lines == ["|Component|Opt|Value|Description|", "|---|---|---|---|",
                     "|Origin|N|KT@HARBORS ID|Its origin. May be unknown.|",
                     "|MainShelfId|N|KT@SHELVING Id|Main shelf|",
                     "|Priority|N|Y|Send Y.|"]


def test_a_wide_row_that_starts_right_of_the_first_column_is_left_as_tagged(tmp_path):
    path = _write(tmp_path, [[["A", "B"], ["C", "D"], ["E", "F", "G"]]], merged={(0, 2)})
    lines = [l for l in tagged_pdf_to_markdown(path).splitlines() if l.startswith("|")]
    assert lines[-1] == "|E|F|G|"


def test_a_description_tagged_in_the_row_above_is_read_in_the_cell_the_page_draws(
        tmp_path, monkeypatch):
    """Where the page draws its borders, a tagged cell holding two drawn
    cells' text is regrouped into the drawn cells (docmodel.drawn_cells)."""
    from parseiropdf.ingestion import ruled_pdf
    from parseiropdf.docmodel.render import render_markdown

    rows = [["Component", "Opt", "Value", "Description"],
            ["PartLabel", "N", "W(25)", "Part label"],
            ["PartName", "Y", "W(25)", "Part name"]]
    whole = lambda r: [[(r, c)] for c in range(4)]
    misfiled = _write(tmp_path, [rows], tagging={0: [
        whole(0), [[(1, 0)], [(1, 1)], [(1, 2)], [(1, 3), (2, 3)]], [[(2, 0)], [(2, 1)], [(2, 2)]]]})
    (tmp_path / "drawn").mkdir()
    drawn = read_tagged_pdf(_write(tmp_path / "drawn", [rows]))
    monkeypatch.setattr(ruled_pdf, "has_ruled_tables", lambda path: True)
    monkeypatch.setattr(ruled_pdf, "read_ruled_pdf", lambda path, **kw: drawn)
    doc = read_tagged_pdf(misfiled)
    lines = [l for l in render_markdown(doc).splitlines() if l.startswith("|")]
    assert lines[2:] == ["|PartLabel|N|W(25)|Part label|", "|PartName|Y|W(25)|Part name|"]
    assert [r["kind"] for r in doc.regions] == ["regrouped"]


def test_untagged_text_on_red_is_deleted(tmp_path):
    from parseiropdf.docmodel.model import DELETED, Paragraph
    path = _write(tmp_path, [[["Code", "Y"]]], untagged=Run("Struck note", red=True))
    doc = read_tagged_pdf(path)
    runs = [r for b in doc.blocks if isinstance(b, Paragraph) for r in b.runs]
    assert [(r.text, r.status) for r in runs] == [("Struck note", DELETED)]


def test_runs_that_split_a_word_are_joined_without_a_space(tmp_path):
    """Word cuts `KT@STOCK_UNIT` into runs (`KT@`, `STOCK_UNI`, `T`); the
    page has no gap between them, so neither has the text."""
    path = _write(tmp_path, [[["Code", "Y", [Run("KT@"), Run("STOCK_UNI", joined=True),
                                             Run("T", joined=True), Run("Code")]]]])
    assert "|Code|Y|KT@STOCK_UNIT Code|" in tagged_pdf_to_markdown(path)


# Malformed trees must end. A program reads in-process: a reader that
# loops hangs it with no report.

def _objects(pdf: bytes) -> dict[int, bytes]:
    import re
    return {int(m.group(1)): m.group(2)
            for m in re.finditer(rb"(\d+) 0 obj\n(.*?)\nendobj\n", pdf, re.S)}


def _pdf_of(objects: dict[int, bytes]) -> bytes:
    out, offsets = bytearray(b"%PDF-1.7\n"), {}
    for n in sorted(objects):
        offsets[n] = len(out)
        out += b"%d 0 obj\n" % n + objects[n] + b"\nendobj\n"
    size, xref = max(objects) + 1, len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % size
    for n in range(1, size):
        out += (b"%010d 00000 n \n" % offsets[n]) if n in offsets else b"0000000000 65535 f \n"
    out += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (size, xref)
    return bytes(out)


def _ends(path, seconds=20):
    import threading
    result = {}

    def read():
        try:
            result["md"] = tagged_pdf_to_markdown(path)
        except ConversionError as exc:
            result["error"] = exc
    worker = threading.Thread(target=read, daemon=True)
    worker.start()
    worker.join(seconds)
    return not worker.is_alive()


def _detached_rows_pdf():
    return _objects(tagged_pdf(["Before", [["Component", "Opt"], ["Code", "Y"], ["Name", "N"]],
                                "After"], detached={(1, 1)}))


def test_a_parent_tree_that_names_itself_ends(tmp_path):
    objects = _detached_rows_pdf()
    objects[7] = objects[7].replace(b"<< /Nums", b"<< /Kids [7 0 R] /Nums")
    path = tmp_path / "doc.pdf"
    path.write_bytes(_pdf_of(objects))
    assert _ends(path)


def test_a_parent_chain_that_loops_ends(tmp_path):
    objects = _detached_rows_pdf()
    (tr,) = [n for n, b in objects.items() if b"/S /TR" in b and b"/P " not in b.split(b"/Pg")[0]]
    loop = max(objects) + 1
    objects[loop] = b"<< /Type /StructElem /S /Div /P %d 0 R /K [] >>" % tr
    objects[tr] = objects[tr].replace(b"/S /TR ", b"/S /TR /P %d 0 R " % loop)
    path = tmp_path / "doc.pdf"
    path.write_bytes(_pdf_of(objects))
    assert _ends(path)


def test_a_marked_content_part_after_a_block_is_spaced():
    from parseiropdf.ingestion.tagged_pdf import _ACTUAL, _join
    assert _join(["Alpha", _ACTUAL + "Beta"]) == "Alpha Beta"
    assert _join([_ACTUAL + "KT@", _ACTUAL + "STOCK"]) == "KT@STOCK"


# -- the document model ------------------------------------------------------

from parseiropdf.docmodel.model import ARTEFACT, DELETED, INSERTED, Table
from parseiropdf.ingestion.tagged_pdf import read_tagged_pdf


def _cells(doc):
    return [[c for c in row] for t in doc.tables() for row in t.rows]


def test_the_model_keeps_red_text_as_deleted(tmp_path):
    path = _write(tmp_path, [[["Code", [Run("W(27)", red=True), Run("W(30)", green=True)]]]])
    doc = read_tagged_pdf(path)
    runs = _cells(doc)[0][1].runs
    assert [(r.text.strip(), r.status) for r in runs if r.text.strip()] == [
        ("W(27)", DELETED), ("W(30)", INSERTED)]
    assert doc.reader == "tag-tree"
    assert "W(27)" not in tagged_pdf_to_markdown(path)


def test_deleted_actualtext_is_kept_as_deleted(tmp_path):
    path = _write(tmp_path, [[["Chapter", [Run("1", red=True, drawn=True),
                                            Run("0", green=True, drawn=True)]]]])
    runs = _cells(read_tagged_pdf(path))[0][1].runs
    assert [(r.text, r.status) for r in runs] == [("1", DELETED), ("0", INSERTED)]


def test_artifact_text_is_an_artefact(tmp_path):
    path = _write(tmp_path, [[["Code", "Y"]]], artifact="Page 3 of 9")
    doc = read_tagged_pdf(path)
    assert [r.status for r in doc.artefacts] == [ARTEFACT]
    assert "Page 3 of 9" in "".join(r.text for r in doc.artefacts)
    assert "Page 3" not in tagged_pdf_to_markdown(path)


def test_untagged_text_in_a_tagged_pdf_is_read_and_reported(tmp_path):
    """Text a tagged PDF failed to tag (some documents have it) is still
    text of the document: read in place, and reported as a region."""
    path = _write(tmp_path, [[["Code", "Y"]]], untagged="Forgotten row")
    doc = read_tagged_pdf(path)
    assert "Forgotten row" in tagged_pdf_to_markdown(path)
    assert [(r["kind"], r["page"], r["text"]) for r in doc.regions] == [
        ("untagged", 0, "Forgotten row")]


def test_runs_record_page_and_box(tmp_path):
    path = _write(tmp_path, [[["Code", "Y"]]])
    run = _cells(read_tagged_pdf(path))[0][0].runs[0]
    assert run.page == 0 and run.bbox is not None


def test_a_word_hyphenated_over_two_lines_is_one_word(tmp_path):
    path = _write(tmp_path, [[["Value", "PARTIAL_SHIP-\nMENT_CURRENT"]]])
    doc = read_tagged_pdf(path)
    assert "|Value|PARTIAL_SHIPMENT_CURRENT|" in tagged_pdf_to_markdown(path).splitlines()


def test_a_cell_merged_down_the_rows_keeps_its_column(tmp_path):
    """Word tags a cell merged down the rows once, in its first row: the rows
    under it have no cell for it, and their text starts a column right."""
    path = _write(tmp_path, [[["Type", "Code", "Seq"], ["", "Component", "Opt"], ["Value", "Y"],
                              ["Name", "N"], ["AX", "CRATE", "N/A"]]], merged=[(0, 2), (0, 3)])
    lines = tagged_pdf_to_markdown(path).splitlines()
    assert lines[3:7] == ["||Component|Opt|", "||Value|Y|", "||Name|N|", "|AX|CRATE|N/A|"]
    rows = read_tagged_pdf(path).tables()[0].rows
    assert rows[2][0].continued and not rows[1][0].continued


def test_struck_text_is_not_an_empty_cell_to_merge_into(tmp_path):
    """A row of struck text is still drawn: a row under it whose text starts
    in its second column does not continue its first cell."""
    path = _write(tmp_path, [[["Type", "Code", "Seq"],
                              [Run("old", red=True), Run("gone", red=True), Run("x", red=True)],
                              ["CRATE", "N/A"]]], merged=[(0, 2)])
    assert "|CRATE|N/A||" in tagged_pdf_to_markdown(path).splitlines()


def test_only_a_rows_first_cell_continues_a_merged_cell():
    """A producer tags the wrapped word of a cell as a row of its own, in the wrong
    cell (`||||Code||`, drawn under Value): the row after it is not shifted."""
    from parseiropdf.docmodel.model import Cell, Run as ModelRun
    from parseiropdf.ingestion.tagged_pdf import _restore_merged

    def cell(text, x):
        return Cell([ModelRun(text, bbox=(x, 0, x + 20, 10))] if text else [])

    rows = [[cell("Language", 60), cell("Y", 160), cell("KT@MATERIAL", 250), cell("Code language", 360)],
            [cell("", None), cell("", None), cell("", None), cell("Code", 250)],
            [cell("Value", 60), cell("Y", 160), cell("W(20)", 250), cell("Text", 360)]]
    assert [c.text() for c in _restore_merged(rows)[2]] == ["Value", "Y", "W(20)", "Text"]


def test_a_drawn_grid_that_cannot_be_read_leaves_the_tagged_reading_whole(tmp_path, monkeypatch):
    """The regroup examines a few cells; its failure must not cost the
    document its tag-tree reading (the build would fall back to the layout)."""
    from parseiropdf.ingestion import ruled_pdf

    def broken(*args, **kwargs):
        raise IndexError("list index out of range")
    monkeypatch.setattr(ruled_pdf, "has_ruled_tables", lambda path: True)
    monkeypatch.setattr(ruled_pdf, "read_ruled_pdf", broken)
    doc = read_tagged_pdf(_write(tmp_path, [[["Code", "Y"]]]))
    assert doc.reader == "tag-tree" and doc.tables()[0].rows[0][0].text() == "Code"
    assert [(r["kind"], "list index out of range" in r["reason"]) for r in doc.regions] == [
        ("misfiled", True)]


# -- rows in page order ----------------------------------------------
#
# Word's tag tree lists some rows out of the order the page draws them: within
# a table, and as the last row of the table before. The reader reads each row
# where the page draws it (tagged_pdf._Writer._order_rows), and only there.

from parseiropdf.ingestion.ruled_pdf import read_ruled_pdf
from tests.tagged_pdfgen import PAGE_BREAK


def _rows(doc, table=None):
    tables = doc.tables() if table is None else [doc.tables()[table]]
    return [[cell.text() for cell in row] for t in tables for row in t.rows]


def _whole(row, cells=2):
    """A TR tagging every cell of drawn row `row` (tagged_pdf's `tagging`)."""
    return [[(row, c)] for c in range(cells)]


def _reordered(doc):
    return [(r["page"], r["rows"], r["text"], r["after"], r.get("tagged"))
            for r in doc.regions if r["kind"] == "reordered"]


def test_rows_tagged_out_of_page_order_are_read_in_page_order(tmp_path):
    """Rows listed out of the order the page draws them."""
    rows = [["Component", "Opt", "Value"], ["Code", "Y", "W(3)"], ["Name", "N", "W(25)"]]
    path = _write(tmp_path, [rows], tagging={0: [_whole(0, 3), _whole(2, 3), _whole(1, 3)]})
    lines = [line for line in tagged_pdf_to_markdown(path).splitlines() if line.startswith("|")]
    assert lines == ["|Component|Opt|Value|", "|---|---|---|", "|Code|Y|W(3)|", "|Name|N|W(25)|"]
    assert _reordered(read_tagged_pdf(path)) == [(0, 1, "Code | Y | W(3)", "Component | Opt | Value",
                                                  None)]


def test_a_table_tagged_with_its_second_page_first_is_read_in_page_order(tmp_path):
    rows = [["Component", "Opt"], ["Code", "Y"], PAGE_BREAK, ["Name", "N"], ["Order", "Y"]]
    path = _write(tmp_path, [rows], ruled=True,
                  tagging={0: [_whole(0), _whole(2), _whole(3), _whole(1)]})
    assert _rows(read_tagged_pdf(path)) == [["Component", "Opt"], ["Code", "Y"], ["Name", "N"],
                                            ["Order", "Y"]]


def test_a_table_whose_later_page_is_tagged_first_starts_on_its_first_page(tmp_path):
    """Some producers tag a table's rows page by page, the later page's first:
    read in page order, the table starts where its first row is drawn."""
    rows = [["Message", "Provider"], ["KT_ALPHA", "Central"], PAGE_BREAK,
            ["Message", "Provider"], ["KT_OMEGA", "Depot"]]
    path = _write(tmp_path, [rows], ruled=True,
                  tagging={0: [_whole(2), _whole(3), _whole(0), _whole(1)]})
    doc = read_tagged_pdf(path)
    assert _rows(doc) == [["Message", "Provider"], ["KT_ALPHA", "Central"],
                          ["Message", "Provider"], ["KT_OMEGA", "Depot"]]
    assert doc.tables()[0].page == 0


def test_a_row_tagged_in_the_table_before_is_read_where_the_page_draws_it(tmp_path):
    """A producer tags a row drawn among the next table's rows as the table before's
    last row; here it is drawn as that table's last row."""
    blocks = [[["Type", "Code"], ["AX", "CRATE"]], [["Type", "Code"], ["KIT", "BOX"], ["Value", "Y"]]]
    doc = read_tagged_pdf(_write(tmp_path, blocks, ruled=True, filed_in={(1, 2): 0}))
    assert _rows(doc, 0) == [["Type", "Code"], ["AX", "CRATE"]]
    assert _rows(doc, 1) == [["Type", "Code"], ["KIT", "BOX"], ["Value", "Y"]]
    assert _reordered(doc) == [(0, 1, "Value | Y", "KIT | BOX", "in an earlier table")]


def test_a_row_tagged_in_the_table_before_goes_between_the_rows_it_is_drawn_between(tmp_path):
    blocks = [[["Type", "Code"], ["AX", "CRATE"]],
              [["Type", "Code"], ["KIT", "BOX"], ["Value", "Y"], ["Seq", "N"]]]
    doc = read_tagged_pdf(_write(tmp_path, blocks, ruled=True, filed_in={(1, 2): 0}))
    assert _rows(doc, 0) == [["Type", "Code"], ["AX", "CRATE"]]
    assert _rows(doc, 1) == [["Type", "Code"], ["KIT", "BOX"], ["Value", "Y"], ["Seq", "N"]]


def test_rows_tagged_under_a_title_line_follow_the_header_drawn_above_them(tmp_path):
    """A producer tags a group's field rows with its title line
    and the header row drawn between them as a table of its own: the rows
    are read beneath the header, so that the Markdown reads as the page does."""
    blocks = [[["Group: Remark (1)"]], [["Component", "Opt"], ["Code", "Y"], ["Name", "N"]]]
    path = _write(tmp_path, blocks, ruled=True, filed_in={(1, 1): 0, (1, 2): 0})
    doc = read_tagged_pdf(path)
    assert _rows(doc, 0) == [["Group: Remark (1)"]]
    assert _rows(doc, 1) == [["Component", "Opt"], ["Code", "Y"], ["Name", "N"]]
    lines = [line for line in tagged_pdf_to_markdown(path).splitlines()
             if line.startswith("|") and "---" not in line]
    assert lines == ["|Group: Remark (1)|", "|Component|Opt|", "|Code|Y|", "|Name|N|"]


def test_rows_tagged_in_page_order_over_a_page_break_stay_in_their_tables(tmp_path):
    """Nothing moves where the tag tree's order is the page's."""
    blocks = [[["Type", "Code"], ["AX", "CRATE"], PAGE_BREAK, ["Value", "Y"]], "Between",
              [["Type", "Code"], ["KIT", "BOX"]]]
    doc = read_tagged_pdf(_write(tmp_path, blocks, ruled=True))
    assert _rows(doc, 0) == [["Type", "Code"], ["AX", "CRATE"], ["Value", "Y"]]
    assert _rows(doc, 1) == [["Type", "Code"], ["KIT", "BOX"]]
    assert _reordered(doc) == []


def test_rows_drawn_on_one_line_keep_their_tag_order(tmp_path):
    """Two TRs drawn on one line (a row the tag tree splits) lie neither above
    nor below each other: they are left in tag order, as a sort by position
    would not leave them."""
    rows = [["Component", "Opt"], ["Code", "Y"], ["Name", "N"]]
    path = _write(tmp_path, [rows], tagging={0: [_whole(0), [[(1, 1)]], [[(1, 0)]], _whole(2)]})
    doc = read_tagged_pdf(path)
    assert [[c.text() for c in row if c.text()] for row in doc.tables()[0].rows] == [
        ["Component", "Opt"], ["Y"], ["Code"], ["Name", "N"]]
    assert _reordered(doc) == []


def test_a_row_whose_cell_holds_text_of_a_later_page_keeps_its_place(tmp_path):
    """Some documents tag a page's bullet lists in a cell of
    an earlier page's table, outnumbering the cell's own text: the row is not
    read as drawn on the later page, and the rows under it on its own page
    are not moved above it."""
    rows = [["Format", "Meaning"], ["Stamp", "Day and hour"], ["Other", "Elsewhere"], PAGE_BREAK,
            ["x", "first note"], ["y", "second note"], ["z", "third note"]]
    tagging = {0: [_whole(0), [[(1, 0)]], [[(1, 1), (3, 1), (4, 1), (5, 1)]], _whole(2),
                   [[(3, 0)]], [[(4, 0)]], [[(5, 0)]]]}
    doc = read_tagged_pdf(_write(tmp_path, [rows], tagging=tagging))
    assert [row[0].text() for row in doc.tables()[0].rows] == [
        "Format", "Stamp", "Day and hour first note second note third note", "Other", "x", "y", "z"]
    assert _reordered(doc) == []


def test_a_row_with_no_text_keeps_its_tag_place(tmp_path):
    """A row whose marked content holds no text (some trees) gives no place
    to read it at: it stays after the row it is tagged after."""
    rows = [["Component", "Opt"], [" ", " "], ["Code", "Y"], ["Name", "N"]]
    path = _write(tmp_path, [rows], tagging={0: [_whole(0), _whole(2), _whole(3), _whole(1)]})
    doc = read_tagged_pdf(path)
    assert [row[0].text() for row in doc.tables()[0].rows] == ["Component", "Code", "Name", ""]
    assert _reordered(doc) == []


# Layouts the reading must not reorder: text placed freely
# (tests/free_pdfgen.py), read as the tag tree tags it.

from tests.free_pdfgen import free_pdf


def _free(tmp_path, texts, blocks, pages=1):
    path = tmp_path / "free.pdf"
    path.write_bytes(free_pdf(texts, blocks, pages))
    return read_tagged_pdf(path)


def _pairs(prefix, x, ys, label, first=0):
    """Two-cell rows at heights `ys`, the first cell at `x`."""
    out = {}
    for i, y in enumerate(ys, start=first):
        out[f"{prefix}{i}a"] = (0, x, y, f"{label}{i}")
        out[f"{prefix}{i}b"] = (0, x + 100, y, f"{label.lower()}{i}")
    return out


def _table(prefix, rows):
    return ("Table", [[[f"{prefix}{i}a"], [f"{prefix}{i}b"]] for i in range(rows)])


@pytest.mark.parametrize("after", [True, False], ids=["paragraph after", "document ends"])
def test_tables_set_beside_each_other_keep_their_rows(tmp_path, after):
    """A table drawn beside the table before, at the same heights, takes none
    of its rows: they lie below its first row but share no width with it."""
    texts = {**_pairs("L", 50, [700, 680, 660, 640], "Left"), **_pairs("R", 320, [700, 680], "Right"),
             "P": (0, 50, 500, "After both tables")}
    blocks = [_table("L", 4), _table("R", 2)] + ([("P", ["P"])] if after else [])
    doc = _free(tmp_path, texts, blocks)
    assert _rows(doc, 0) == [["Left0", "left0"], ["Left1", "left1"], ["Left2", "left2"], ["Left3", "left3"]]
    assert _rows(doc, 1) == [["Right0", "right0"], ["Right1", "right1"]]
    assert _reordered(doc) == []


def test_a_table_floated_beside_the_rows_of_the_table_before_takes_none_of_them(tmp_path):
    texts = {**{f"L{i}": (0, 50, y, f"First{i}") for i, y in enumerate([700, 680, 660, 640, 620, 600])},
             **{f"R{i}": (0, 320, y, f"Second{i}") for i, y in enumerate([660, 640])},
             "P": (0, 50, 500, "After")}
    doc = _free(tmp_path, texts, [("Table", [[[f"L{i}"]] for i in range(6)]),
                                  ("Table", [[[f"R{i}"]] for i in range(2)]), ("P", ["P"])])
    assert _rows(doc, 0) == [[f"First{i}"] for i in range(6)]
    assert _rows(doc, 1) == [["Second0"], ["Second1"]]
    assert _reordered(doc) == []


def test_a_table_in_two_columns_is_read_column_after_column(tmp_path):
    """A table whose rows run on in a second column beside the first: the
    second column's rows are not read in between the first's."""
    texts = {**_pairs("C", 50, [700, 680, 660, 640, 620], "Row"),
             **_pairs("C", 320, [700, 680, 660], "Row", first=5)}
    doc = _free(tmp_path, texts, [_table("C", 8)])
    assert [row[0] for row in _rows(doc)] == [f"Row{i}" for i in range(8)]
    assert _reordered(doc) == []


def test_a_row_under_a_cell_merged_down_and_centred_low_is_not_passed(tmp_path):
    """The row a merged cell starts in holds only the merged text, centred
    over five rows, below the next row's text: the next row, whose text lies
    in another column, is not read above it."""
    texts = {"h1": (0, 50, 720, "Group"), "h2": (0, 150, 720, "Item"), "X": (0, 50, 660, "Merged"),
             "i2": (0, 150, 680, "two"), "i3": (0, 150, 660, "three"), "i4": (0, 150, 640, "four"),
             "i5": (0, 150, 620, "five")}
    doc = _free(tmp_path, texts, [("Table", [[["h1"], ["h2"]], [["X"], []], [["i2"]], [["i3"]],
                                             [["i4"]], [["i5"]]])])
    assert [row[0] for row in _rows(doc)] == ["Group", "Merged", "two", "three", "four", "five"]
    assert _reordered(doc) == []


def test_a_row_passing_several_rows_passes_only_those_it_needs_to_share_width_with_them(tmp_path):
    """The merged cell's row, tagged between the two rows beside it, is not
    passed: only the row that shares the mover's width is."""
    texts = {"h1": (0, 50, 720, "Group"), "h2": (0, 150, 720, "Item"), "X": (0, 50, 650, "Merged"),
             "i2": (0, 150, 680, "second"), "i3": (0, 150, 660, "third")}
    doc = _free(tmp_path, texts, [("Table", [[["h1"], ["h2"]], [["X"], []], [["i3"]], [["i2"]]])])
    assert [row[0] for row in _rows(doc)] == ["Group", "Merged", "second", "third"]


def test_a_one_sided_row_drawn_above_the_row_beside_the_mover_is_passed(tmp_path):
    """The head row shares no width with the mover but is
    drawn above the row beside it, so it is no merged cell's row (the geometry
    of the case above with the two rows the other way up): the mover, drawn
    above both, goes before both."""
    texts = {"h": (0, 50, 720, "Header"), "l": (0, 50, 660, "Left"), "b": (0, 150, 640, "BRow"),
             "m": (0, 150, 680, "Mover")}
    doc = _free(tmp_path, texts, [("Table", [[["h"]], [["l"]], [["b"]], [["m"]]])])
    assert [row[0] for row in _rows(doc)] == ["Header", "Mover", "Left", "BRow"]


def test_a_tree_row_drawn_above_the_level_beside_the_mover_is_passed(tmp_path):
    """The same near-miss with a tree's levels."""
    texts = {"t": (0, 50, 740, "Tree"), "a": (0, 50, 700, "Top"), "l": (0, 50, 660, "Left deep"),
             "r": (0, 150, 640, "Right deep"), "m": (0, 150, 680, "Middle")}
    doc = _free(tmp_path, texts, [("Table", [[["t"]], [["a"]], [["l"]], [["r"]], [["m"]]])])
    assert [row[0] for row in _rows(doc)] == ["Tree", "Top", "Middle", "Left deep", "Right deep"]


def test_a_row_between_two_levels_of_a_tree_passes_both(tmp_path):
    """The rows the mover passes share its width only
    together (a row left and one right around a middle one,
    as some documents draw trees): it goes before both."""
    texts = {"h": (0, 50, 740, "Tree"), "a": (0, 50, 700, "Top"), "c": (0, 50, 660, "Left deep"),
             "d": (0, 250, 640, "Right deep"), "b": (0, 150, 680, "Middle")}
    doc = _free(tmp_path, texts, [("Table", [[["h"]], [["a"]], [["c"]], [["d"]], [["b"]]])])
    assert [row[0] for row in _rows(doc)] == ["Tree", "Top", "Middle", "Left deep", "Right deep"]


@pytest.mark.parametrize("next_page", [True, False], ids=["paragraph on the following page", "document ends"])
def test_a_row_drawn_at_the_page_foot_is_not_pulled_into_the_table_above_it(tmp_path, next_page):
    """A row of the first table drawn at the page foot, far
    under the second table, stays where it is tagged."""
    texts = {"a0": (0, 50, 700, "Type"), "a1": (0, 50, 680, "AX"), "n": (0, 50, 60, "Note on table one"),
             "b0": (0, 50, 600, "Type"), "b1": (0, 50, 580, "KIT"), "P": (1, 50, 780, "Next page")}
    blocks = [("Table", [[["a0"]], [["a1"]], [["n"]]]), ("Table", [[["b0"]], [["b1"]]])]
    doc = _free(tmp_path, texts, blocks + ([("P", ["P"])] if next_page else []), pages=2)
    assert _rows(doc, 0) == [["Type"], ["AX"], ["Note on table one"]]
    assert _rows(doc, 1) == [["Type"], ["KIT"]]
    assert _reordered(doc) == []


def test_a_row_drawn_right_under_the_next_table_is_read_as_its_last_row(tmp_path):
    """The real moves' shape: the row lies one row gap under the next
    table's last row."""
    texts = {"a0": (0, 50, 700, "Type"), "a1": (0, 50, 680, "AX"), "b0": (0, 50, 650, "Type"),
             "b1": (0, 50, 630, "KIT"), "v": (0, 50, 610, "Value"), "P": (0, 50, 500, "After")}
    doc = _free(tmp_path, texts, [("Table", [[["a0"]], [["a1"]], [["v"]]]),
                                  ("Table", [[["b0"]], [["b1"]]]), ("P", ["P"])])
    assert _rows(doc, 0) == [["Type"], ["AX"]]
    assert _rows(doc, 1) == [["Type"], ["KIT"], ["Value"]]


def test_a_row_is_read_in_the_last_table_whose_first_row_is_drawn_above_it(tmp_path):
    """Three tables read one after another: a row of the first drawn among
    the third's rows goes into the third, not the second."""
    blocks = [[["Type", "Code"], ["AX", "CRATE"]], [["Type", "Code"], ["UZ", "BOX"]],
              [["Type", "Code"], ["KIT", "BOX"], ["Value", "Y"], ["Seq", "N"]]]
    doc = read_tagged_pdf(_write(tmp_path, blocks, ruled=True, filed_in={(2, 2): 0}))
    assert _rows(doc, 0) == [["Type", "Code"], ["AX", "CRATE"]]
    assert _rows(doc, 1) == [["Type", "Code"], ["UZ", "BOX"]]
    assert _rows(doc, 2) == [["Type", "Code"], ["KIT", "BOX"], ["Value", "Y"], ["Seq", "N"]]


def test_tables_whose_first_rows_are_tagged_out_of_page_order_are_left_alone(tmp_path):
    """The second table's first row is drawn above the first's: the tables
    are not one run in page order, and no row moves between them."""
    texts = {"a0": (0, 50, 600, "Type"), "a1": (0, 50, 580, "AX"),
             "b0": (0, 50, 700, "Code"), "b1": (0, 50, 550, "KIT")}
    doc = _free(tmp_path, texts, [("Table", [[["a0"]], [["a1"]]]), ("Table", [[["b0"]], [["b1"]]])])
    assert _rows(doc, 0) == [["Type"], ["AX"]]
    assert _rows(doc, 1) == [["Code"], ["KIT"]]
    assert _reordered(doc) == []


def test_a_row_is_not_read_past_a_tables_last_row_when_what_follows_has_no_place(tmp_path):
    """The block after the tables draws nothing (its text only in
    /ActualText): the row could lie after it, so it is not read as the next
    table's last row."""
    texts = {"a0": (0, 50, 700, "Type"), "a1": (0, 50, 680, "AX"), "b0": (0, 50, 650, "Type"),
             "b1": (0, 50, 630, "KIT"), "v": (0, 50, 610, "Value")}
    doc = _free(tmp_path, texts, [("Table", [[["a0"]], [["a1"]], [["v"]]]),
                                  ("Table", [[["b0"]], [["b1"]]]), ("P", [], "A note drawn nowhere")])
    assert _rows(doc, 0) == [["Type"], ["AX"], ["Value"]]
    assert _rows(doc, 1) == [["Type"], ["KIT"]]


def test_a_row_with_no_text_moves_with_the_row_it_is_tagged_after(tmp_path):
    rows = [["Component", "Opt"], ["Code", "Y"], ["Name", "N"], [" ", " "]]
    path = _write(tmp_path, [rows], tagging={0: [_whole(0), _whole(2), _whole(3), _whole(1)]})
    doc = read_tagged_pdf(path)
    assert [row[0].text() for row in doc.tables()[0].rows] == ["Component", "Code", "Name", ""]


def test_an_empty_table_between_two_tables_does_not_part_them(tmp_path):
    """A table element with no rows draws nothing between the two tables: a
    row tagged in the former and drawn among the second's rows still goes
    into the second."""
    blocks = [[["Type", "Code"], ["AX", "CRATE"]], [],
              [["Type", "Code"], ["KIT", "BOX"], ["Value", "Y"], ["Seq", "N"]]]
    doc = read_tagged_pdf(_write(tmp_path, blocks, ruled=True, filed_in={(2, 2): 0}))
    assert _rows(doc, 0) == [["Type", "Code"], ["AX", "CRATE"]]
    assert _rows(doc, 1) == [["Type", "Code"], ["KIT", "BOX"], ["Value", "Y"], ["Seq", "N"]]


def test_a_row_drawn_under_the_paragraph_following_the_next_table_stays(tmp_path):
    """The row lies close under the next table's last row, but the paragraph
    after that table is drawn between them: it is not pulled into the
    table."""
    texts = {"a0": (0, 50, 700, "Type"), "a1": (0, 50, 680, "AX"), "b0": (0, 50, 650, "Type"),
             "b1": (0, 50, 630, "KIT"), "P": (0, 50, 618, "Between"), "v": (0, 50, 605, "Value")}
    doc = _free(tmp_path, texts, [("Table", [[["a0"]], [["a1"]], [["v"]]]),
                                  ("Table", [[["b0"]], [["b1"]]]), ("P", ["P"])])
    assert _rows(doc, 0) == [["Type"], ["AX"], ["Value"]]
    assert _rows(doc, 1) == [["Type"], ["KIT"]]


def test_a_row_drawn_beside_the_next_tables_rows_is_not_read_in_among_them(tmp_path):
    """The next table's header spans the width, its rows only the left: a row
    drawn to the right of them, below the header, is not read in between
    them."""
    texts = {"t0": (0, 50, 740, "Chapter"), "u0a": (0, 50, 700, "Name"), "u0b": (0, 320, 700, "Remark"),
             "u1": (0, 50, 680, "first"), "r": (0, 320, 670, "aside"), "u2": (0, 50, 660, "second"),
             "u3": (0, 50, 640, "third"), "P": (0, 50, 500, "After")}
    doc = _free(tmp_path, texts, [("Table", [[["t0"]], [["r"]]]),
                                  ("Table", [[["u0a"], ["u0b"]], [["u1"]], [["u2"]], [["u3"]]]), ("P", ["P"])])
    assert _rows(doc, 0) == [["Chapter"], ["aside"]]
    assert [row[0] for row in _rows(doc, 1)] == ["Name", "first", "second", "third"]


def test_a_row_drawn_a_few_row_gaps_under_the_next_table_stays(tmp_path):
    """Five row gaps under the next table's last row is no longer right
    under it."""
    texts = {"a0": (0, 50, 700, "Type"), "a1": (0, 50, 680, "AX"), "n": (0, 50, 570, "Note on table one"),
             "b0": (0, 50, 650, "Type"), "b1": (0, 50, 630, "KIT"), "P": (1, 50, 780, "Next page")}
    doc = _free(tmp_path, texts, [("Table", [[["a0"]], [["a1"]], [["n"]]]),
                                  ("Table", [[["b0"]], [["b1"]]]), ("P", ["P"])], pages=2)
    assert _rows(doc, 0) == [["Type"], ["AX"], ["Note on table one"]]
    assert _rows(doc, 1) == [["Type"], ["KIT"]]


# -- a tree node's level -------------------------------------------------------------------
#
# Some trees of nodes draw a node in the column of its level, after an indent drawn as one cell
# over the levels above it and tagged as one cell (no ColSpan).

def _tree(header=("Level 1", "Level 2", "Level 3")):
    return [list(header), ["Catalogue (1)", "", ""],
            [{"text": "", "cols": 1}, {"text": "Entries (2)", "cols": 2, "colspan": False}],
            [{"text": "", "cols": 2, "colspan": False}, "Banner (1)"]]


def _tree_rows(tmp_path, rows, **kwargs):
    path = tmp_path / "tree.pdf"
    path.write_bytes(tagged_pdf([rows], ruled=True, **kwargs))
    return _rows(read_tagged_pdf(path))


def test_a_tree_node_is_read_under_the_level_its_drawn_cell_starts_at(tmp_path):
    assert _tree_rows(tmp_path, _tree())[3] == ["", "", "Banner (1)"]


def test_a_tree_node_under_level_2_keeps_the_second_column(tmp_path):
    """The node's text and its column as the page draws it."""
    assert _tree_rows(tmp_path, _tree())[2][:2] == ["", "Entries (2)"]


def test_a_node_tagged_in_its_own_column_is_not_moved(tmp_path):
    rows = _tree()[:2] + [["", "", "Banner (1)"]]
    assert _tree_rows(tmp_path, rows)[2] == ["", "", "Banner (1)"]


def test_a_node_after_an_indent_is_not_moved_when_the_header_has_no_label_over_it(tmp_path):
    """The header says nothing of where its third column starts: the row
    stays as it is tagged."""
    assert _tree_rows(tmp_path, _tree(("Level 1", "Level 2", "")))[3] == ["", "Banner (1)"]


def test_a_row_with_text_before_its_node_is_not_moved(tmp_path):
    """A row that has text in an earlier cell is no indent."""
    rows = _tree()[:3] + [["Flag", "Banner (1)"]]
    assert _tree_rows(tmp_path, rows)[3] == ["Flag", "Banner (1)"]


def test_actual_texts_lists_each_drawn_word_with_its_page(tmp_path):
    from parseiropdf.ingestion.tagged_pdf import actual_texts

    path = _write(tmp_path, [[["Plain", Run("ShelfLevelTotal", drawn=True)]]])
    assert actual_texts(path) == [(0, "ShelfLevelTotal")]


def test_actual_texts_of_a_pdf_with_none_is_empty(tmp_path):
    from parseiropdf.ingestion.tagged_pdf import actual_texts

    assert actual_texts(_write(tmp_path, [[["Plain", "text"]]])) == []
    assert actual_texts(_write(tmp_path, [[["Plain", "text"]]], tagged=False)) == []
