"""The ruled-grid reader for untagged PDFs (ingestion/ruled_pdf.py).

The PDFs are written by tests/ruled_pdfgen.py: borders as thin rectangles,
as Word draws them, and no structure tree.
"""
import pytest

from parseiropdf.docmodel.model import ARTEFACT, DELETED, INSERTED, Table
from parseiropdf.docmodel.render import render_markdown
from parseiropdf.ingestion.ruled_pdf import has_ruled_tables, read_ruled_pdf
from tests.ruled_pdfgen import ruled_pdf
from tests.tagged_pdfgen import Run, tagged_pdf


def _read(tmp_path, pages, **kw):
    path = tmp_path / "doc.pdf"
    path.write_bytes(ruled_pdf(pages, **kw))
    return path, read_ruled_pdf(path)


def _rows(md):
    return [l for l in md.splitlines() if l.startswith("|") and not l.startswith("|---")]


def test_cells_come_from_the_borders(tmp_path):
    _, doc = _read(tmp_path, [[[["Component", "Opt", "Value"], ["Code", "Y", "W(30)"]]]])
    assert doc.reader == "ruled-grid"
    assert _rows(render_markdown(doc)) == ["|Component|Opt|Value|", "|Code|Y|W(30)|"]


def test_text_in_a_cell_keeps_its_words(tmp_path):
    _, doc = _read(tmp_path, [[[["Value", "KT@PRODUCTLINES Id"]]]])
    assert _rows(render_markdown(doc)) == ["|Value|KT@PRODUCTLINES Id|"]


def test_a_merged_cell_spans(tmp_path):
    _, doc = _read(tmp_path, [[[["Type", "Code", "Seq"],
                                [{"text": "Group: Catalogue, Entries (2)", "cols": 3}],
                                [{"text": "AX", "rows": 2}, "CRATE", "N/A"],
                                ["BALE", "N0"]]]])
    table = doc.tables()[0]
    # One cell per drawn cell, as Word's tagged export: the width is padding.
    assert [len(row) for row in table.rows] == [3, 1, 3, 3]
    assert table.rows[2][0].row_span == 2 and table.rows[3][0].continued
    assert _rows(render_markdown(doc)) == [
        "|Type|Code|Seq|", "|Group: Catalogue, Entries (2)|||",
        "|AX|CRATE|N/A|", "||BALE|N0|"]


def test_a_table_over_a_page_boundary_is_one_table(tmp_path):
    _, doc = _read(tmp_path, [[[["Component", "Opt"], ["Code", "Y"]]],
                              [[["Name", "N"], ["Order", "Y"]]]])
    assert len(doc.tables()) == 1
    assert _rows(render_markdown(doc)) == ["|Component|Opt|", "|Code|Y|", "|Name|N|", "|Order|Y|"]


def test_a_repeated_header_row_is_dropped_once(tmp_path):
    path, doc = _read(tmp_path, [[[["Component", "Opt"], ["Code", "Y"]]],
                                 [[["Component", "Opt"], ["Name", "N"]]]])
    assert _rows(render_markdown(doc)) == ["|Component|Opt|", "|Code|Y|", "|Name|N|"]
    # The repeat is page furniture: still in the model, never rendered.
    assert "Component" in "".join(r.text for r in doc.artefacts)


def test_a_heading_between_tables_keeps_them_apart(tmp_path):
    _, doc = _read(tmp_path, [[[["Component", "Opt"], ["Code", "Y"]]],
                              ["2.3.2 List of suppliers", [["Component", "Opt"], ["Name", "N"]]]])
    assert len(doc.tables()) == 2
    assert "### 2.3.2 List of suppliers" in render_markdown(doc).splitlines()


def test_text_outside_tables_is_paragraphs_in_reading_order(tmp_path):
    _, doc = _read(tmp_path, [["Group: Catalogue (1)", [["Code", "Y"]], "Remark"]])
    lines = [l for l in render_markdown(doc).splitlines() if l]
    assert lines == ["Group: Catalogue (1)", "|Code|Y|", "|---|---|", "Remark"]


def test_header_and_footer_are_artefacts(tmp_path):
    _, doc = _read(tmp_path, [[[["Code", "Y"]]], [[["Name", "N"]]], [[["Order", "Y"]]]],
                   header="Stock Report Header", footer="Page {page} of 3")
    md = render_markdown(doc)
    assert "Stock Report" not in md and "Page 2" not in md
    assert {r.status for r in doc.artefacts} == {ARTEFACT}
    assert "Page 2 of 3" in [r.text.strip() for r in doc.artefacts]


def test_red_and_green_characters(tmp_path):
    path, doc = _read(tmp_path, [[[["Code", [Run("W(27)", red=True), Run("W(30)", green=True)]]]]])
    runs = doc.tables()[0].rows[0][1].runs
    assert [(r.text.strip(), r.status) for r in runs if r.text.strip()] == [
        ("W(27)", DELETED), ("W(30)", INSERTED)]
    assert _rows(render_markdown(doc)) == ["|Code|W(30)|"]


def test_a_table_of_contents_is_not_text_laid_out_in_columns(tmp_path):
    """Dot leaders and page numbers, every long document's first pages."""
    toc = [("1.1 This manual ............", "4"), ("2.1 Overview ............", "5"),
           ("2.3.10.1 Notes ............", "9")]
    _, doc = _read(tmp_path, [[[["Code", "Y"]]]], columns=toc)
    assert doc.regions == []


def test_a_numbered_list_is_not_text_laid_out_in_columns(tmp_path):
    items = [("1.", "By day (or filter by day)"), ("2.", "Session Code"), ("3.", "By Order")]
    _, doc = _read(tmp_path, [[[["Code", "Y"]]]], columns=items)
    assert doc.regions == []


def test_text_laid_out_in_columns_without_ruling_is_reported(tmp_path):
    _, doc = _read(tmp_path, [[[["Code", "Y"]]]], columns=("Left side", "Right side"))
    assert [r["kind"] for r in doc.regions] == ["unruled"]
    assert "Left side" in render_markdown(doc)


def test_ruled_tables_are_detected(tmp_path):
    path = tmp_path / "doc.pdf"
    path.write_bytes(ruled_pdf([[[["Code", "Y"]]]]))
    assert has_ruled_tables(path)
    plain = tmp_path / "plain.pdf"
    plain.write_bytes(ruled_pdf([["Just a letter."]]))
    assert not has_ruled_tables(plain)
    tagged = tmp_path / "tagged.pdf"
    tagged.write_bytes(tagged_pdf([[["Code", "Y"]]]))
    assert not has_ruled_tables(tagged)


def test_a_column_with_an_invisible_border_is_found_by_its_alignment(tmp_path):
    """A table draws no border between Opt and Value; every
    row's Value starts at the same x."""
    _, doc = _read(tmp_path, [[[["Component", "Opt", "Value"], ["Language", "Y", "KT@MATERIAL Id"],
                                ["Value", "Y", "W(40)"], ["Code", "N", "W(3)"]]]], hidden=(2,))
    assert _rows(render_markdown(doc)) == [
        "|Component|Opt|Value|", "|Language|Y|KT@MATERIAL Id|", "|Value|Y|W(40)|", "|Code|N|W(3)|"]


def test_words_that_happen_to_align_in_a_bordered_cell_do_not_split_it(tmp_path):
    _, doc = _read(tmp_path, [[[["Name", "Description"], ["A", "one two"], ["B", "one three"],
                                ["C", "one four"]]]])
    assert _rows(render_markdown(doc))[1:] == ["|A|one two|", "|B|one three|", "|C|one four|"]


def test_a_row_split_over_a_page_boundary_is_one_row(tmp_path):
    """Word draws no border at the page break inside a row: the row's two
    halves are one row of one table."""
    path, doc = _read(tmp_path, [[[["Component", "Opt", "Value"], ["ShipStamp", "N", "TimeStamp"]]],
                                 [[["", "", "Ship date and time"], ["Code", "Y", "W(3)"]]]],
                      split_row=True)
    assert len(doc.tables()) == 1
    assert _rows(render_markdown(doc)) == ["|Component|Opt|Value|",
                                           "|ShipStamp|N|TimeStamp Ship date and time|", "|Code|Y|W(3)|"]


def test_an_invisible_border_another_table_draws_is_used(tmp_path):
    """One row is not enough alignment on its own, but the document draws a
    border at that x in another table."""
    _, doc = _read(tmp_path, [[[["Component", "Opt", "Value"], ["Code", "Y", "W(3)"]],
                               "Between",
                               [["Name", "Required", ""], ["Depot", "Y", "KT@DEPOT"]]]],
                   hidden_in=(1, 2))
    assert _rows(render_markdown(doc))[2:] == ["|Name|Required||", "|Depot|Y|KT@DEPOT|"]


def test_a_word_hyphenated_over_two_lines_of_a_cell_is_one_word(tmp_path):
    """Word hyphenates codes too; the hyphen at the line end is layout."""
    path, doc = _read(tmp_path, [[[["Value", {"text": "PARTIAL_SHIP-\nMENT_CURRENT", "rows": 2}],
                                   ["Code"]]]])
    assert _rows(render_markdown(doc))[0] == "|Value|PARTIAL_SHIPMENT_CURRENT|"


def test_a_border_another_table_draws_does_not_split_running_text(tmp_path):
    """A justified line can leave a wide gap at another table's border; a
    second line runs across it with an ordinary space: one description."""
    # The second table's description starts at x 173; the first table draws
    # a border at 290. "x" * 23 ends at 288, three spaces reach past 290.
    text = "x" * 23 + "   word\n" + "y" * 23 + " z"
    _, doc = _read(tmp_path, [[[["Component", "Opt", "Value"], ["Code", "Y", "W(3)"]],
                               "Between",
                               [["Name", {"text": text, "cols": 2, "rows": 2}], ["Other"],
                                ["Third", {"text": "short", "cols": 2}]]]])
    assert _rows(render_markdown(doc))[2] == f"|Name|{'x' * 23} word {'y' * 23} z|"


def test_borders_a_few_points_apart_are_not_columns(tmp_path):
    """A table: the Kind/Code header row's borders sit a
    few points off the code row's, so the grid has slivers between them:
    each row is its own drawn cells, as the tagged export of the table."""
    _, doc = _read(tmp_path, [[[[{"text": "Group: Catalogue, RangeEntry (1)", "cols": 3}],
                                {"cells": ["", "Type", "Code", "Seq"], "edges": [50, 80, 172, 265, 410]},
                                {"cells": ["LABEL", "TRAY", "N/A"], "edges": [50, 170, 268, 410]}]]])
    assert _rows(render_markdown(doc)) == ["|Group: Catalogue, RangeEntry (1)||||",
                                           "||Type|Code|Seq|", "|LABEL|TRAY|N/A||"]


def test_a_border_one_row_leaves_out_is_still_a_border(tmp_path):
    """A table draws no border between Status and M in that row
    only; the rows above and below draw it."""
    _, doc = _read(tmp_path, [[[["Component", "Opt", "Value"], ["Code", "Y", "W(20)"],
                                {"cells": ["Status", "Y", "KT@COLOUR"], "edges": [50, 170, 290, 410],
                                 "hidden": [1]},
                                ["Name", "Y", "W(25)"]]]])
    assert _rows(render_markdown(doc))[2] == "|Status|Y|KT@COLOUR|"


def test_an_invisible_border_splits_only_the_sub_table_that_shows_it(tmp_path):
    """A configuration table: a sub-group table hides a border that
    neither the Opt rows above it nor the code row after it have."""
    sub = {"edges": [50, 70, 170, 250, 290, 410], "hidden": [3]}
    _, doc = _read(tmp_path, [[[{"cells": ["Name", "Value", "Description"], "edges": [50, 170, 250, 410]}],
                               "Between",
                               [{"cells": ["", "Component", "Opt", "Value"], "edges": [50, 70, 170, 290, 410]},
                                {"cells": ["", "Code", "Y", "W(3)"], "edges": [50, 70, 170, 290, 410]},
                                {"cells": ["Sub Group: Item"], "edges": [50, 410]},
                                dict(sub, cells=["", "Code", "DESC", "N1", "x"]),
                                dict(sub, cells=["", "Seq", "N/A", "N2", "y"]),
                                {"cells": ["WAREHOUSES", "BALINGS", "N/A"], "edges": [50, 170, 290, 410]}]]])
    assert _rows(render_markdown(doc))[1:] == ["||Component|Opt|Value||", "||Code|Y|W(3)||",
                                               "|Sub Group: Item|||||", "||Code|DESC|N1|x|",
                                               "||Seq|N/A|N2|y|", "|WAREHOUSES|BALINGS|N/A|||"]


def test_a_square_open_above_and_to_the_right_belongs_to_its_row(tmp_path):
    """A grey indent cell runs into the grey LABEL row below it with no
    border between them, and LABEL spans the indent: an L the grid cannot
    hold. The indent's right border ends where its cell ends."""
    _, doc = _read(tmp_path, [[[[{"text": "", "rows": 2, "open": ("bottom",)}, "Component", "Opt"],
                                ["Value", "Y"],
                                [{"text": "LABEL", "cols": 2, "open": ("top",)}, "CRATE"]]]])
    assert _rows(render_markdown(doc)) == ["||Component|Opt|", "||Value|Y|", "|LABEL|CRATE||"]


def test_collinear_pieces_either_side_of_a_snap_bucket_are_all_kept():
    """A producer draws a table's right border at x 533.34, another table's at
    532.98 above it: both are one line, and no piece of it is lost."""
    from parseiropdf.ingestion.ruled_pdf import _merge, _Seg
    merged = _merge([_Seg(532.98, 616.0, 785.0), _Seg(533.34, 506.0, 519.5), _Seg(533.34, 519.5, 603.0)])
    assert sorted((round(s.lo), round(s.hi)) for s in merged) == [(506, 603), (616, 785)]


def test_a_heading_number_a_tab_from_its_title_keeps_the_space(tmp_path):
    """Word sets a section number a tab from its title: PDFium reports the
    space it generates there, and the heading reads `2.3.3 List of depots`."""
    _, doc = _read(tmp_path, [[("2.3.3", "List of depots"), [["Component", "Opt"], ["Code", "Y"]]]])
    assert "### 2.3.3 List of depots" in render_markdown(doc).splitlines()


def test_a_raised_small_letter_is_part_of_its_word(tmp_path):
    """A legend prints Fn with a small raised n; PDFium breaks the line
    around it, but it is one word on one line."""
    from tests.ruled_pdfgen import Sup
    path, doc = _read(tmp_path, [[[["Legend", [Run("F"), Sup("n"), Run("- Held back")]],
                                   ["Other", "x"]]]])
    cell = doc.tables()[0].rows[0][1]
    assert "".join(r.text for r in cell.runs) == "Fn - Held back"



def test_lines_starting_with_a_bare_number_are_still_columns(tmp_path):
    """A rank or a number in a borderless table's first column is no list label."""
    rows = [("1 NORTH Ivor", "QQA 131"), ("2 SOUTH Eve", "QQB 133"), ("3 ASH Eli", "QQC 135")]
    _, doc = _read(tmp_path, [[[["Code", "Y"]]]], columns=rows)
    assert [r["kind"] for r in doc.regions] == ["unruled"]


def test_a_paragraph_that_wraps_back_across_an_x_crosses_it():
    """A justified Description line can leave a column-wide gap at a border
    another table draws ("...with the   order of the" / "competitors..."): the
    text running past the x and wrapping back before it is one paragraph."""
    from parseiropdf.ingestion.ruled_pdf import _crossed

    def word(x0, x1, y):            # (x0, x1, centre y, bottom, top)
        return (x0, x1, y, y - 3, y + 4)
    wrapped = [word(305, 330, 120), word(335, 470, 120), word(486, 530, 120), word(305, 420, 110)]
    assert _crossed([wrapped], 481)
    # Word draws one cell's text, then the next one's: two columns never
    # wrap back across the border between them.
    columns = [word(305, 330, 120), word(305, 400, 110), word(486, 530, 120), word(486, 520, 110)]
    assert not _crossed([columns], 481)


def test_a_word_that_overflows_its_cell_stays_in_it(tmp_path):
    """The message-structure tables set names in narrow cells: `ItemName
    (2)` runs past its drawn border. A word belongs to the cell it
    starts in."""
    _, doc = _read(tmp_path, [[[["ShelfCategoryName(2)", "", "W(25)"],
                                ["Code", "", "W(3)"]]]])
    assert _rows(render_markdown(doc)) == ["|ShelfCategoryName(2)||W(25)|", "|Code||W(3)|"]


def test_a_word_that_overflows_its_table_stays_in_its_cell(tmp_path):
    """A word that runs past its table's outer border (a report's
    text across its cell's border) belongs to the cell it starts in, as
    a word overflowing into the next cell does; it was cut, its end read as
    a line outside the table."""
    _, doc = _read(tmp_path, [[[["Code", "ShelfCategoryName"], ["Name", "W(25)"]]]], widths=[60, 40])
    assert [[c.text() for c in row] for row in doc.tables()[0].rows] == [
        ["Code", "ShelfCategoryName"], ["Name", "W(25)"]]
    assert not any("Name" in t for t in _outside(doc))


def test_a_word_with_one_inserted_letter_is_read_whole(tmp_path):
    """A revised report inserts one letter of a word, drawn touching the rest: one
    word, its runs a status each."""
    path = tmp_path / "report.pdf"
    path.write_bytes(ruled_pdf([[[["Term", "Meaning"],
                                  [[Run("f", green=True), Run("ours", joined=True)], "Four"]]]]))
    cell = read_ruled_pdf(path, source="report.pdf", join_split_rows=False, shading=True).tables()[0].rows[1][0]
    assert cell.text() == "fours"
    assert [(r.text, r.status) for r in cell.runs] == [("f", INSERTED), ("ours", "kept")]


def test_two_runs_a_space_apart_stay_two_words(tmp_path):
    """The control: runs the page draws a space apart are two words."""
    path = tmp_path / "report.pdf"
    path.write_bytes(ruled_pdf([[[["Term", "Meaning"], [[Run("f", green=True), Run("ours")], "Four"]]]]))
    cell = read_ruled_pdf(path, source="report.pdf", join_split_rows=False, shading=True).tables()[0].rows[1][0]
    assert cell.text() == "f ours"


def test_a_word_in_a_font_scaled_by_its_matrix_is_still_one_word():
    """PDFium reports size 1 for a font its text matrix scales : the
    glyphs' height measures the gap then. `(1,` and `N)` are one word."""
    from parseiropdf.ingestion.ruled_pdf import _Char, _same_word
    comma = _Char(557, ",", (190.13, 531.77, 191.33, 534.34), "kept", 1.0)
    n = _Char(558, "N", (192.48, 533.16, 197.43, 538.7), "kept", 1.0)
    assert _same_word(comma, n)
    far = _Char(558, "N", (204.0, 533.16, 209.0, 538.7), "kept", 1.0)
    assert not _same_word(comma, far)


def test_a_thick_border_under_a_header_row_parts_it_off_the_first_row(tmp_path, monkeypatch):
    """A producer draws the borders above and under its header rows 2.7 pt thick:
    still a border, not a shaded cell, so the header is a row of its own."""
    import tests.ruled_pdfgen as gen

    monkeypatch.setattr(gen, "THIN", 2.7)
    _, doc = _read(tmp_path, [[[["Component", "Opt", "Value"], ["Code", "Y", "W(20)"]]]])
    assert _rows(render_markdown(doc)) == ["|Component|Opt|Value|", "|Code|Y|W(20)|"]


def test_a_light_highlight_behind_a_digit_is_no_border(tmp_path, monkeypatch):
    """Distribution matrices shade a `1` with a light grey box 2.9 pt
    wide, row after row, so the boxes meet in a line as long as a border:
    as narrow as thick borders, but light, and behind text."""
    import tests.ruled_pdfgen as gen

    draw = gen._text

    def shaded(out, runs, x, y):
        if any(getattr(r, "text", "") == "1" for r in runs):
            for bottom in (y - 5, y + 4):        # short boxes that meet row after row
                out.append(f"0.83 0.83 0.83 rg {x + 1:.2f} {bottom:.2f} 2.9 9 re f")
        draw(out, runs, x, y)

    monkeypatch.setattr(gen, "_text", shaded)
    _, doc = _read(tmp_path, [[[["Delegate", "Office"], ["1", "H"], ["1", "B"], ["1", "H"]]]])
    assert _rows(render_markdown(doc)) == ["|Delegate|Office|", "|1|H|", "|1|B|", "|1|H|"]


def test_a_chapter_title_on_the_footer_line_is_page_furniture(tmp_path):
    """A document's footer names the section each page belongs to: that text
    repeats on fewer than half the pages, but it sits level with the
    footer every page repeats."""
    titles = ["Schedule", "Schedule", "Results", "Results", "Entries"]
    pages = [[[["Component", "Value"], [f"Code{n}", "W(3)"]]] for n in range(5)]
    _, doc = _read(tmp_path, pages, footer="Stock Report - Part A", footer_right=titles)
    body = render_markdown(doc)
    assert not any(t in body for t in set(titles))
    assert {r.text.strip() for r in doc.artefacts} >= set(titles)


def test_a_footer_a_line_higher_on_some_pages_is_still_page_furniture(tmp_path):
    """A document's footer rises a line where the section name it carries wraps:
    the repeated text is furniture wherever it sits in the page's margin."""
    pages = [[[["Component", "Value"], [f"Code{n}", "W(3)"]]] for n in range(5)]
    _, doc = _read(tmp_path, pages, footer="Edition XY2031 QFA", footer_raised=(1, 2, 3))
    assert "Edition" not in render_markdown(doc)


def test_a_line_beside_furniture_a_fraction_lower_is_furniture_too():
    """the section name's second line tops at 68.9, the Edition line
    beside it at 69.03 -- either side of a 2 pt bucket's edge."""
    from types import SimpleNamespace as NS

    from parseiropdf.ingestion.ruled_pdf import _furniture

    def page(index, extra):
        lines = [NS(box=(72.7, 63.25, 231.8, 69.03), text="Edition XY2031-ABC-0.2 QRS")] + extra
        return NS(index=index, lines=lines)

    pages = [page(0, [NS(box=(463.6, 61.7, 522.7, 68.9), text="discipline update")]),
             page(1, []), page(2, [])]
    assert (0, 1) in _furniture(pages)


# -- text the page marks /Artifact is page furniture (a footer between two page tables) ------

def _split_over_a_footer(artifact: bool, split: bool = True):
    """Two page tables with each page's footer between them: a row Word
    split over the break, open there, or (split=False) the table closed at
    the break, as a producer draws it."""
    second = [["", "Ship date and time"], ["Code", "W(3)"]] if split else [["Name", "N"], ["Code", "W(3)"]]
    pages = [[[["Component", "Value"], ["ShipStamp", "TimeStamp"]]], [second]]
    return ruled_pdf(pages, split_row=split, footer=["Footer of section A", "Footer of section B"],
                     footer_artifact=artifact)


def test_an_artifact_footer_between_two_page_tables_lets_the_split_row_join(tmp_path):
    doc = _grid(tmp_path, _split_over_a_footer(True))
    assert _cells(doc) == [["Component", "Value"], ["ShipStamp", "TimeStamp Ship date and time"],
                          ["Code", "W(3)"]]


def test_an_artifact_footer_between_two_page_tables_lets_them_join(tmp_path):
    doc = _grid(tmp_path, _split_over_a_footer(True, split=False))
    assert len(doc.tables()) == 1
    assert _cells(doc) == [["Component", "Value"], ["ShipStamp", "TimeStamp"], ["Name", "N"], ["Code", "W(3)"]]


@pytest.mark.parametrize("split", [True, False])
def test_an_unmarked_line_between_two_page_tables_still_parts_them(tmp_path, split):
    """Body text between two tables separates them."""
    doc = _grid(tmp_path, _split_over_a_footer(False, split=split))
    assert len(doc.tables()) == 2
    assert "Footer of section A" in _outside(doc)


def _outside(doc) -> list[str]:
    return [b.text() for b in doc.blocks if not isinstance(b, Table) and hasattr(b, "text")]


def _cells(doc):
    return [[c.text() for c in row] for t in doc.tables() for row in t.rows]


def _grid(tmp_path, data):
    path = tmp_path / "doc.pdf"
    path.write_bytes(data)
    return read_ruled_pdf(path)


def test_an_artifact_footer_is_kept_as_page_furniture_and_accounted_for(tmp_path):
    """The footer leaves the body but stays in the model's artefacts, so no
    character of the page goes unaccounted."""
    data = _split_over_a_footer(True)
    doc = _grid(tmp_path, data)
    assert "Footer of section A" in "".join(r.text for r in doc.artefacts)
    assert "Footer of section A" not in _outside(doc)


def test_the_furniture_reads_as_separate_lines_and_words(tmp_path):
    """Two artifact lines per page, each of several words: the spaces and
    breaks PDFium generates keep them apart in the furniture, as in the body."""
    pages = [[[["Component", "Value"], ["ShipStamp", "TimeStamp"]]], [[["Name", "N"], ["Code", "W(3)"]]]]
    path = tmp_path / "doc.pdf"
    path.write_bytes(ruled_pdf(pages, footer="Edition 9 Draft\nPage {page} of 2", footer_artifact=True))
    doc = read_ruled_pdf(path)
    texts = [r.text.strip() for r in doc.artefacts if r.text.strip()]
    assert texts == ["Edition 9 Draft", "Page 1 of 2", "Edition 9 Draft", "Page 2 of 2"]
    assert _outside(doc) == []


def test_artifact_text_inside_marked_content_stays_in_the_body(tmp_path):
    """The tag tree claims text with a marked-content id as content, whatever
    else marks it: the grid reads it where it is."""
    data = ruled_pdf([[[["Component", "Value"], ["ShipStamp", "TimeStamp"]]]],
                     footer="Text outside any cell", footer_artifact=True)
    marked = data.replace(b"/Artifact BMC", b"/Artifact <</MCID 0>> BDC")
    assert marked != data
    path = tmp_path / "doc.pdf"
    path.write_bytes(marked)
    doc = read_ruled_pdf(path)
    assert "Text outside any cell" in _outside(doc)


def _lines_of_furniture(doc):
    return [r.text.strip() for r in doc.artefacts if r.text.strip()]


@pytest.mark.parametrize("kind", [{}, {"join_split_rows": False, "shading": True}], ids=["plain", "shaded"])
def test_words_drawn_apart_in_the_furniture_keep_their_space(tmp_path, kind):
    """A word set apart on a line is its own text object: PDFium generates
    the space before it, which belongs to the furniture too."""
    pages = [[[["Component", "Value"], ["ShipStamp", "TimeStamp"]]], [[["Name", "N"], ["Code", "W(3)"]]]]
    path = tmp_path / "x.pdf"
    path.write_bytes(ruled_pdf(pages, footer="Draft\tcopy of Zeta\nBatch\tZ99", footer_artifact=True))
    doc = read_ruled_pdf(path, **kind)
    assert _lines_of_furniture(doc) == ["Draft copy of Zeta", "Batch Z99"] * 2
    assert _outside(doc) == []


@pytest.mark.parametrize("kind", [{}, {"join_split_rows": False, "shading": True}], ids=["plain", "shaded"])
def test_an_artifact_running_header_between_page_tables_lets_them_join_in_either_reading(tmp_path, kind):
    """A report reads its page's output from a furniture line 'Batch Z99':
    the line stays whole, and the tables over and under the footer join."""
    path = tmp_path / "x.pdf"
    path.write_bytes(ruled_pdf([[[["Level", "Item"], ["1", "Alpha"]]], [[["2", "Beta"], ["3", "Gamma"]]]],
                               footer=["Zeta alpha\nBatch\tZ99", "Eta beta\nBatch\tZ99"], footer_artifact=True))
    doc = read_ruled_pdf(path, **kind)
    assert len(doc.tables()) == 1
    assert [[c.text() for c in row] for row in doc.tables()[0].rows] == [
        ["Level", "Item"], ["1", "Alpha"], ["2", "Beta"], ["3", "Gamma"]]
    assert "Batch Z99" in _lines_of_furniture(doc)


# -- the grid's geometry ----------------------------------------------------------------

BLACK = (0, 0, 0)


def _grid_rows(tmp_path, pages, **kw):
    return [[cell.text() for cell in row] for t in _read(tmp_path, pages, **kw)[1].tables() for row in t.rows]


def _shaded_as_word(monkeypatch, paragraph: bool = False, cell: bool = True):
    """Cells shaded as Word shades them: between their borders, not under
    them. `paragraph` also shades each cell's text a padding in from its
    borders, as Word draws a paragraph's shading inside the cell's; with
    `cell` False, the paragraph alone is shaded, the cell left white."""
    import tests.ruled_pdfgen as gen

    fill = gen._fill

    def between(out, spec, x0, y0, x1, y1, row_fill=None):
        half = gen.THIN / 2
        if cell:
            fill(out, spec, x0 + half, y0 + half, x1 - half, y1 - half, row_fill)
        if paragraph:
            fill(out, spec, x0 + 1.2, y0 + 3, x1 - 1.2, y1 - 3, row_fill)

    monkeypatch.setattr(gen, "_fill", between)


def test_a_border_drawn_a_little_off_its_column_still_parts_the_cells(tmp_path):
    """Some producers draw one column's border 171.4 pt in some rows and 173.6
    in others: one line at their mean, 1.5 pt or more from each. Each row's
    border is the line's border all the same: it parts that row's cells."""
    edges, off = [50, 170, 290], [50, 172.3, 290]
    rows = _grid_rows(tmp_path, [[[
        {"cells": ["Component", "Value"], "edges": edges}, {"cells": ["Code", "W(3)"], "edges": edges},
        {"cells": ["Sub Group: X"], "edges": [50, 290]}, {"cells": ["Seq", "N/A"], "edges": off},
        {"cells": ["Sub Group: Y"], "edges": [50, 290]}, {"cells": ["Value", "N0"], "edges": off}]]])
    assert rows == [["Component", "Value"], ["Code", "W(3)"], ["Sub Group: X"], ["Seq", "N/A"],
                    ["Sub Group: Y"], ["Value", "N0"]]


def test_double_borders_2_pt_apart_are_one_line(tmp_path):
    """Two borders a double line draws are one column edge."""
    double = [50, 170, 172, 290]
    assert _grid_rows(tmp_path, [[[{"cells": ["Component", "", "Value"], "edges": double},
                                   {"cells": ["Code", "", "W(3)"], "edges": double}]]]) == [
        ["Component", "Value"], ["Code", "W(3)"]]


def test_borders_3_pt_apart_are_two_columns_each_row_keeps_its_own(tmp_path):
    """Borders further apart than a double line are two
    lines; each row's cells end at its own border, not the other's."""
    _, doc = _read(tmp_path, [[[{"cells": ["Component", "Value"], "edges": [50, 170, 290]},
                                {"cells": ["Sub Group: X"], "edges": [50, 290]},
                                {"cells": ["Code", "W(3)"], "edges": [50, 173.5, 290]}]]])
    rows = doc.tables()[0].rows
    assert [[c.text() for c in row] for row in rows] == [["Component", "Value"], ["Sub Group: X"],
                                                         ["Code", "W(3)"]]
    assert round(rows[0][1].runs[0].bbox[0], 1) == 170.0 and round(rows[2][1].runs[0].bbox[0], 1) == 173.5


def _low(table):
    """`table` drawn low on its page, below y 256. a producer draws its header's
    border 3.0 pt thick, its edges either side of y 256, and PDFium's
    single-precision bounds read it as 3.0000153. The generator's
    coordinates are exact in single precision, so it draws 3.0000153 below
    y 256, where PDFium reads that same height."""
    return [["Line"] * 36 + [table]]


def _under_header(width: float):
    thick = {"width": width}
    head = [{"text": "Component", "borders": {"bottom": thick}}, {"text": "Value", "borders": {"bottom": thick}}]
    below = [{"text": "Code", "open": ("top",)}, {"text": "W(30)", "open": ("top",)}]
    return _low([head, below])


def test_a_border_a_hair_over_three_points_still_parts_the_header(tmp_path):
    """A black header border 3 pt thick, which PDFium reads as
    3.0000153: within its single precision of THICK."""
    assert _grid_rows(tmp_path, _under_header(3.0000153)) == [["Component", "Value"], ["Code", "W(30)"]]


def test_a_border_under_three_points_parts_the_header(tmp_path):
    assert _grid_rows(tmp_path, _under_header(2.7)) == [["Component", "Value"], ["Code", "W(30)"]]


def test_a_black_rule_thicker_than_a_border_is_no_row_of_its_own(tmp_path, monkeypatch):
    """A black bar 4 pt high along a row's top border is
    a thick rule, too low for a cell's shading (a line of text): its lower
    edge is no row's edge."""
    import tests.ruled_pdfgen as gen

    def rule(out, cell, x0, y0, x1, y1, row_fill=None):
        if isinstance(cell, dict) and cell.get("fill"):
            out.append(f"0 0 0 rg {x0:.2f} {y1 - 4:.2f} {x1 - x0:.2f} 4 re f")

    monkeypatch.setattr(gen, "_fill", rule)
    rows = [["Component", "Value"], [{"text": "Code", "fill": BLACK}, {"text": "W(3)", "fill": BLACK}]]
    assert _grid_rows(tmp_path, [[rows]]) == [["Component", "Value"], ["Code", "W(3)"]]


def test_black_shading_standing_off_the_row_s_sides_parts_nothing(tmp_path, monkeypatch):
    """Shading behind a row's text, 5 pt in from its
    first and last borders, is no cell's, though it reaches the border over
    it and runs over the border between the cells: its lower edge is no
    row's edge."""
    import tests.ruled_pdfgen as gen

    def behind_text(out, cell, x0, y0, x1, y1, row_fill=None):
        if isinstance(cell, dict) and cell.get("fill"):
            out.append(f"0 0 0 rg {x0 + 5:.2f} {y1 - 12:.2f} {x1 - x0 + 110:.2f} 12 re f")

    monkeypatch.setattr(gen, "_fill", behind_text)
    rows = [["Component", "Value"], [{"text": "Code", "fill": BLACK}, "W(3)"]]
    assert _grid_rows(tmp_path, [[rows]]) == [["Component", "Value"], ["Code", "W(3)"]]


def test_the_lower_rim_of_a_black_header_fill_parts_it_from_the_row_below(tmp_path):
    """A producer draws its header cells black and the border under some of them
    only: the rim of the black shows where the row ends."""
    rows = [[{"text": "Message", "fill": BLACK, "open": ("bottom",)}, {"text": "D", "fill": BLACK}],
            [{"text": "KT_CODES", "open": ("top",)}, "X"]]
    assert _grid_rows(tmp_path, [[rows]]) == [["Message", "D"], ["KT_CODES", "X"]]


def test_a_black_header_with_no_border_under_it_is_parted_by_its_edge(tmp_path, monkeypatch):
    """A second table draws no border under its black header
    at all, its cells shaded between their borders."""
    _shaded_as_word(monkeypatch)
    rows = [[{"text": t, "fill": BLACK, "open": ("bottom",)} for t in ("Trigger", "Message", "D")],
            [{"text": t, "open": ("top",)} for t in ("Opening", "KT_CODES", "x")], ["Later", "KT_PARCEL", ""]]
    assert _grid_rows(tmp_path, [[rows]]) == [["Trigger", "Message", "D"], ["Opening", "KT_CODES", "x"],
                                              ["Later", "KT_PARCEL", ""]]


def test_with_no_border_and_no_fill_edge_the_cells_are_one(tmp_path):
    """A border the page omits merges the cells."""
    rows = [[{"text": "Message", "open": ("bottom",)}, "D"], [{"text": "KT_CODES", "open": ("top",)}, "X"]]
    assert _grid_rows(tmp_path, [[rows]])[0][0] == "Message KT_CODES"


def test_black_shading_that_goes_on_across_a_row_s_edge_does_not_part_it(tmp_path, monkeypatch):
    """Two rows shaded black with no border between them
    show one black block: no edge between them."""
    _shaded_as_word(monkeypatch)
    rows = [[{"text": "Group: X", "fill": BLACK, "open": ("bottom",)},
             {"text": "", "fill": BLACK, "open": ("bottom",)}],
            [{"text": "Component", "fill": BLACK, "open": ("top",)},
             {"text": "Value", "fill": BLACK, "open": ("top",)}],
            ["Code", "W(3)"]]
    assert _grid_rows(tmp_path, [[rows]]) == [["Group: X Component", "Value"], ["Code", "W(3)"]]


def test_a_paragraph_s_shading_inside_a_black_cell_parts_nothing(tmp_path, monkeypatch):
    """Word shades a header cell's paragraph too, a
    padding inside the cell: its edges lie in the black, not on the page."""
    _shaded_as_word(monkeypatch, paragraph=True)
    rows = [[{"text": "Component", "fill": BLACK}, {"text": "Value", "fill": BLACK}], ["Code", "W(3)"]]
    assert _grid_rows(tmp_path, [[rows]]) == [["Component", "Value"], ["Code", "W(3)"]]


def test_a_black_paragraph_in_a_white_cell_parts_nothing(tmp_path, monkeypatch):
    """A tree header shades each label's paragraph
    black in a white cell, 3 pt in from the borders over and under it: a
    black bar inside the cell, whose edges are no row's."""
    _shaded_as_word(monkeypatch, paragraph=True, cell=False)
    rows = [[{"text": "Level 1", "fill": BLACK}, {"text": "Level 2", "fill": BLACK}],
            [{"text": "Catalogue (1)", "cols": 2}]]
    assert _grid_rows(tmp_path, [[rows]]) == [["Level 1", "Level 2"], ["Catalogue (1)"]]


def test_a_black_header_keeps_every_column_its_text_shows(tmp_path, monkeypatch):
    """A tree header draws Level 1 to Level 4 in
    black cells, columns no other row draws, the borders between them black
    on black: each cell holds text and stays a cell, and the header's edges
    add no row."""
    _shaded_as_word(monkeypatch)
    rows = [{"cells": ["Level 1", "Level 2", "Level 3", "Level 4"], "edges": [50, 130, 210, 290, 370],
             "fill": BLACK},
            {"cells": ["Catalogue (1)"], "edges": [50, 370]},
            {"cells": ["", "Gen"], "edges": [50, 130, 370]}]
    assert _grid_rows(tmp_path, [[rows]]) == [["Level 1", "Level 2", "Level 3", "Level 4"],
                                              ["Catalogue (1)"], ["", "Gen"]]


_INDENT_EDGES = [50, 81.2, 170, 290, 410]


@pytest.mark.parametrize("word", [False, True], ids=["fill under the borders", "fill between them"])
def test_a_border_drawn_in_its_fill_s_colour_before_a_header_s_text_is_no_border(
        tmp_path, monkeypatch, word):
    """A black header over a code table: an empty cell, a black border,
    then the header's labels, the rows below drawn across both: the page
    shows one cell, so the grid reads one."""
    if word:
        _shaded_as_word(monkeypatch)
    rows = [{"cells": ["", "Type", "Code", "Seq"], "edges": _INDENT_EDGES, "fill": BLACK},
            ["AX", "CRATE", "N/A"], ["UZ", "BOX", "N"]]
    assert _grid_rows(tmp_path, [[rows]]) == [["Type", "Code", "Seq"], ["AX", "CRATE", "N/A"],
                                              ["UZ", "BOX", "N"]]


def test_a_corner_of_the_border_under_the_header_does_not_make_the_hidden_border_a_shown_one(
        tmp_path, monkeypatch):
    """A producer draws a grey piece, as long as a border is thick, at the foot of
    the black header's border: the corner of that grey border under it."""
    import tests.ruled_pdfgen as gen

    vline = gen._vline

    def with_corner(out, x, y0, y1, **kw):
        vline(out, x, y0, y1, **kw)
        if abs(x - _INDENT_EDGES[1]) < 0.1:
            vline(out, x, y0 - 2.8, y0, colour=(0.71, 0.71, 0.71))

    monkeypatch.setattr(gen, "_vline", with_corner)
    rows = [{"cells": ["", "Type", "Code", "Seq"], "edges": _INDENT_EDGES, "fill": BLACK},
            ["AX", "CRATE", "N/A"]]
    assert _grid_rows(tmp_path, [[rows]])[0] == ["Type", "Code", "Seq"]


def test_a_visible_piece_of_the_border_longer_than_a_corner_keeps_it(tmp_path, monkeypatch):
    """The border goes on below the header, drawn grey a
    cell tall: it is the row's border too."""
    import tests.ruled_pdfgen as gen

    vline = gen._vline

    def going_on(out, x, y0, y1, **kw):
        vline(out, x, y0, y1, **kw)
        if abs(x - _INDENT_EDGES[1]) < 0.1:
            vline(out, x, y0 - 9, y0, colour=(0.71, 0.71, 0.71))

    monkeypatch.setattr(gen, "_vline", going_on)
    rows = [{"cells": ["", "Type", "Code", "Seq"], "edges": _INDENT_EDGES, "fill": BLACK},
            ["AX", "CRATE", "N/A"]]
    assert _grid_rows(tmp_path, [[rows]])[0] == ["", "Type", "Code", "Seq"]


def test_a_table_goes_on_over_a_page_whose_hidden_border_the_next_page_draws(tmp_path):
    """The table's first page has the hidden border in its header only, its
    next page draws that column's border in a sub-table's rows: one table
    still, as before the hidden border was left out."""
    first = [{"cells": ["", "Type", "Code", "Seq"], "edges": _INDENT_EDGES, "fill": BLACK},
             ["AX", "CRATE", "N/A"]]
    second = [{"cells": ["", "Component", "Opt", "Value"], "edges": _INDENT_EDGES},
              {"cells": ["", "Value", "Y", "N0"], "edges": _INDENT_EDGES}]
    _, doc = _read(tmp_path, [[first], [second]])
    assert [[c.text() for c in row] for t in doc.tables() for row in t.rows] == [
        ["Type", "Code", "Seq"], ["AX", "CRATE", "N/A"], ["", "Component", "Opt", "Value"],
        ["", "Value", "Y", "N0"]]
    assert len(doc.tables()) == 1


def test_a_border_black_on_black_that_the_rows_below_draw_too_stays(tmp_path):
    """An indent column every row draws, its border going
    on through the black header, is a column of the table."""
    rows = [{"cells": ["", "Type", "Code", "Seq"], "edges": _INDENT_EDGES, "fill": BLACK},
            {"cells": ["", "AX", "CRATE", "N/A"], "edges": _INDENT_EDGES}]
    assert _grid_rows(tmp_path, [[rows]]) == [["", "Type", "Code", "Seq"], ["", "AX", "CRATE", "N/A"]]


def test_a_black_border_between_two_labelled_cells_stays(tmp_path):
    """The cell before the border holds text."""
    rows = [{"cells": ["Group", "Type", "Code", "Seq"], "edges": _INDENT_EDGES, "fill": BLACK},
            ["AX", "CRATE", "N/A"]]
    assert _grid_rows(tmp_path, [[rows]])[0] == ["Group", "Type", "Code", "Seq"]


def test_a_black_border_between_two_empty_cells_stays(tmp_path):
    """Nothing at its right to join the empty cell to."""
    rows = [{"cells": ["", "", "Code", "Seq"], "edges": _INDENT_EDGES, "fill": BLACK},
            ["AX", "CRATE", "N/A"]]
    assert _grid_rows(tmp_path, [[rows]])[0] == ["", "", "Code", "Seq"]


def test_a_black_border_beside_a_white_cell_stays(tmp_path):
    """The empty cell is black, the cell after it white:
    the black border is the rim of the black, and the page shows two cells."""
    rows = [{"cells": [{"text": "", "fill": BLACK}, "Type", "Code", "Seq"], "edges": _INDENT_EDGES},
            ["AX", "CRATE", "N/A"]]
    assert _grid_rows(tmp_path, [[rows]])[0] == ["", "Type", "Code", "Seq"]


def test_a_border_visible_on_a_lighter_fill_stays(tmp_path):
    """A border in a colour other than its fill's shows."""
    rows = [{"cells": ["", "Type", "Code", "Seq"], "edges": _INDENT_EDGES, "fill": (0.4, 0.4, 0.4)},
            ["AX", "CRATE", "N/A"]]
    assert _grid_rows(tmp_path, [[rows]])[0] == ["", "Type", "Code", "Seq"]


def _beside_a_border(text: str, other: str = "rev 3"):
    """A Notes cell whose word space after `text` lies over x 290, where
    the table above draws a border, and a second filled row (the column
    needs two rows with text for a border another table draws to be
    tried)."""
    from tests import ruled_pdfgen
    from tests.tagged_pdfgen import _width

    left = 290 - ruled_pdfgen.PAD - _width(text) - 1.0
    edges = [50, left, 410]
    return [[[["Version", "Date", "Comments"], ["R1", "06 Aug", "x"]], "Between",
             [{"cells": ["R1", f"{text} {other}"], "edges": edges},
              {"cells": ["R2", "Second"], "edges": edges}]]]


def test_a_line_with_a_period_runs_across_another_table_s_border(tmp_path):
    """a revision number and a comma in a revision list, a
    sentence's full stop: a word beginning with a period sits at the
    line's foot, its first glyph's middle 2-3 pt below the letters': the
    line's ordinary space over another table's border still runs across
    it."""
    rows = _grid_rows(tmp_path, _beside_a_border("Widget draft from manual v2.0,"))
    assert rows[2] == ["R1", "Widget draft from manual v2.0, rev 3"]


def test_the_same_line_without_punctuation_runs_across_the_border(tmp_path):
    """The control of the mechanism: the line crosses x 290 with an
    ordinary space; only the period's low middle hid it."""
    rows = _grid_rows(tmp_path, _beside_a_border("Widget draft from manual v200"))
    assert rows[2] == ["R1", "Widget draft from manual v200 rev 3"]


def test_a_comma_s_glyph_is_level_with_the_word_beside_it():
    """A comma after a revision number as PDFium boxes it on one page: the
    comma's box hangs below the letters', a word of its own (side bearings
    part it), on their line. Two lines of a cell are not one line."""
    from parseiropdf.ingestion.ruled_pdf import _one_line

    comma, word = (266.19, 267.09, 175.85, 174.75, 176.96), (269.28, 284.86, 178.82, 175.93, 181.71)
    assert _one_line(comma, word)
    below = (269.28, 284.86, 167.32, 164.43, 170.21)            # the next line, 11.5 pt lower
    assert not _one_line(comma, below) and not _one_line(word, below)


def _interrupted(text_run, edge: float):
    edges = [50, edge, 290, 410]
    return [[[{"cells": ["Component", "Opt", "Value"], "edges": edges},
              {"cells": ["Code", "Y", "W(20)"], "edges": edges},
              {"cells": [text_run, "", "x"], "edges": edges, "hidden": [1]},
              {"cells": ["Name", "Y", "W(25)"], "edges": edges}]]]


def test_a_wide_gap_over_a_border_other_rows_draw_does_not_split_a_cell(tmp_path):
    """A tree of nodes: a node and its count printed with a
    7.4 pt gap, the border the rows above and below draw 6.1 pt after the
    element: `(` stands 1.3 pt past it, less than any cell's text stands
    off its border (3 pt here): not a cell's text."""
    from tests import ruled_pdfgen
    from tests.tagged_pdfgen import _width

    run = Run("WidgetEntries (1)", gap=(13, 7.4 - _width(" ")))
    rows = _grid_rows(tmp_path, _interrupted(run, 50 + ruled_pdfgen.PAD + _width("SampleElement") + 6.1))
    assert rows[2] == ["WidgetEntries (1)", "x"]


def test_a_label_close_past_a_border_over_an_empty_column_is_split(tmp_path):
    """The same shape (a label 1.3 pt past the border the
    rows above and below draw, less than the table's 3 pt padding), but
    the column holds no text above or below: it says nothing of where a
    cell's text starts, and the border is drawn through (brackets:
    a code 2.3-2.8 pt past the time box's edge)."""
    from tests import ruled_pdfgen
    from tests.tagged_pdfgen import _width

    edge = 50 + ruled_pdfgen.PAD + _width("Status") + 6.8      # the M's glyph 1.3 pt past it
    edges = [50, edge, 290, 410]
    rows = [{"cells": ["Field", "Opt", "Value"], "edges": edges},
            {"cells": ["Code", "", "W(20)"], "edges": edges},
            {"cells": [Run("Status Y", gap=(6, 7.4 - _width(" "))), "", "x"], "edges": edges, "hidden": [1]},
            {"cells": ["Name", "", "W(25)"], "edges": edges}]
    assert _grid_rows(tmp_path, [[rows]])[2] == ["Status", "Y", "x"]


def test_text_that_lines_up_with_the_column_a_row_leaves_unruled_is_still_split(tmp_path):
    """A `Status Y`, the Opt border left out in that
    row only, its M where the column's text starts."""
    edges = [50, 170, 290, 410]
    rows = [{"cells": ["Component", "Opt", "Value"], "edges": edges},
            {"cells": ["Code", "Y", "W(20)"], "edges": edges},
            {"cells": ["Status", "Y", "KT@COLOUR"], "edges": edges, "hidden": [1]},
            {"cells": ["Name", "Y", "W(25)"], "edges": edges}]
    assert _grid_rows(tmp_path, [[rows]])[2] == ["Status", "Y", "KT@COLOUR"]


def test_text_at_the_padding_is_split_though_the_column_s_text_stands_further_in(tmp_path):
    """The rows around set their column's text well in
    from its border (a centred header): the split row's own text shows the
    padding, and its `M` stands that far past the border."""
    edges = [50, 170, 290, 410]
    rows = [{"cells": ["Component", "        Opt", "Value"], "edges": edges},
            {"cells": ["Status", "Y", "KT@COLOUR"], "edges": edges, "hidden": [1]},
            {"cells": ["Name", "        Y", "W(25)"], "edges": edges}]
    assert _grid_rows(tmp_path, [[rows]])[1] == ["Status", "Y", "KT@COLOUR"]


def test_the_edge_of_light_shading_is_left_as_the_borders_say(tmp_path):
    """Today's behaviour kept: only a dark shading's edge is taken for a
    border; a light grey header whose border under it is left out is still
    one cell with the row below (the grey bars and indents of the Data
    Such reports are drawn with their borders)."""
    grey = (0.7, 0.7, 0.7)
    rows = [[{"text": "Message", "fill": grey, "open": ("bottom",)}, {"text": "D", "fill": grey}],
            [{"text": "KT_CODES", "open": ("top",)}, "X"]]
    assert _grid_rows(tmp_path, [[rows]])[0][0] == "Message KT_CODES"


def test_a_row_s_text_set_in_from_its_border_does_not_hide_the_padding(tmp_path):
    """The row's first cell sets its text well in (an
    indented or centred label), the column after the omitted border holds
    no text above or below: `M` at the padding is a cell's text (a
    judges' header: a centred `M B F` before `Coef.`)."""
    edges = [50, 170, 290, 410]
    rows = [{"cells": ["Component", "", "Value"], "edges": edges},
            {"cells": ["Code", "", "W(20)"], "edges": edges},
            {"cells": ["            Status", "Y", "CC"], "edges": edges, "hidden": [1]},
            {"cells": ["Name", "", "W(25)"], "edges": edges}]
    assert _grid_rows(tmp_path, [[rows]])[2] == ["Status", "Y", "CC"]


def test_a_centred_header_over_left_aligned_data_is_split_where_the_data_s_border_runs(tmp_path):
    """A header of centred labels, its border left out
    in the header only, over data set at the padding."""
    edges = [50, 170, 290]
    rows = [{"cells": ["          Code", "        Description"], "edges": edges, "hidden": [1]},
            {"cells": ["A1", "Alpha"], "edges": edges}, {"cells": ["A2", "Beta"], "edges": edges}]
    assert _grid_rows(tmp_path, [[rows]])[0] == ["Code", "Description"]


def test_a_label_close_past_a_border_over_a_centred_column_is_split(tmp_path):
    """A header sets a centred label filling its
    cell 1.9 pt past the border, over centred data: a centred column says
    nothing of where a cell's text starts, and the border runs through."""
    head, data = [50, 170, 290], [50, 171.5, 290]
    rows = [{"cells": ["Team", "Combined"], "edges": head, "hidden": [1]},
            {"cells": ["A1", "      12"], "edges": data}, {"cells": ["A2", "      14"], "edges": data}]
    assert _grid_rows(tmp_path, [[rows]])[0] == ["Team", "Combined"]


def test_a_label_close_past_a_border_over_a_left_aligned_column_is_not_a_cell(tmp_path):
    """The same shape again, the omitted border 1.5 pt before the text: the
    column below sets its text at the padding, so this is no cell's text."""
    head, data = [50, 170, 290], [50, 171.5, 290]
    rows = [{"cells": ["Chapter", "Combined"], "edges": head, "hidden": [1]},
            {"cells": ["A1", "12"], "edges": data}, {"cells": ["A2", "14"], "edges": data}]
    assert _grid_rows(tmp_path, [[rows]])[0] == ["Chapter Combined"]


def test_a_label_past_a_border_over_right_aligned_numbers_is_split(tmp_path):
    """An analysis table, every cell's text right-aligned:
    the partner's line draws no border before its `HLD` (8.6 pt past it),
    the numbers under it stand 16.9 pt past it and 2.5 pt short of their
    right border. That 2.5 pt is the padding; the numbers' left offset only
    their width: they say nothing of where a cell's text starts."""
    from tests import ruled_pdfgen
    from tests.tagged_pdfgen import _width

    sp = " "
    right = 130 + ruled_pdfgen.PAD + _width(5 * sp + "7.2") + 2.5
    edges = [50, 130, right]
    rows = [{"cells": [10 * sp + "Batch 1", 2 * sp + "HLD"], "edges": edges, "hidden": [1]},
            {"cells": [25 * sp + "1", 5 * sp + "7.2"], "edges": edges},
            {"cells": [25 * sp + "2", 5 * sp + "6.8"], "edges": edges}]
    assert _grid_rows(tmp_path, [[rows]])[0] == ["Batch 1", "HLD"]


def test_a_border_at_the_far_end_of_a_chain_of_positions_is_not_the_line_s(tmp_path):
    """Positions chaining 2.4 pt apart, the weight at the
    far end: the line falls over 6 pt from the first row's border, which
    is not taken for it (the value would go into the property's cell)."""
    rows = [{"cells": ["Code", "W(3)abc"], "edges": [50, 170, 290]},
            {"cells": ["Beta", "Two"], "edges": [50, 172.4, 290]},
            {"cells": ["Gamma", "Three"], "edges": [50, 174.8, 290]}]
    for k in range(12):
        rows += [{"cells": [f"Sub {k}"], "edges": [50, 290]}, {"cells": [f"R{k}", f"V{k}"], "edges": [50, 177.2, 290]}]
    assert _grid_rows(tmp_path, [[rows]])[0] == ["Code W(3)abc"]


def test_a_border_more_than_min_gap_off_its_cluster_s_line_is_not_snapped_onto_it(tmp_path):
    """Snapping is bounded by MIN_GAP: a border 3.8 pt off its cluster's
    line (chained to it through a border 2.4 pt nearer) is not the line;
    taken for it, the row's value, which starts before the line, would go
    into the property's cell beside an empty one. The row reads as one
    cell, as it did before snapping."""
    rows = [{"cells": ["Code", "W(3)abc"], "edges": [50, 170, 290]},
            {"cells": ["Beta", "Two"], "edges": [50, 172.4, 290]},
            {"cells": ["Gamma", "Three"], "edges": [50, 174.8, 290]}]
    for k in range(12):
        rows += [{"cells": [f"Sub {k}"], "edges": [50, 290]}, {"cells": [f"R{k}", f"V{k}"], "edges": [50, 177.2, 290]}]
    read = _grid_rows(tmp_path, [[rows]])
    assert read[1] == ["Beta Two"]
    assert read[2] == ["Gamma", "Three"]                         # 1.4 pt off: on the line


def _drawn(tmp_path, ops: list[str]):
    """The text of each cell, per row, of each table of a page drawn from raw content operators (rectangles and
    Helvetica text)."""
    return [[[c.text() for c in row] for row in t.rows] for t in _drawn_doc(tmp_path, ops).tables()]


def _drawn_doc(tmp_path, ops: list[str]):
    """The ruled reading of a page drawn from raw content operators."""
    from tests.tagged_pdfgen import write_pdf

    stream = "\n".join(ops).encode("latin-1")
    objs = {1: b"<< /Type /Catalog /Pages 2 0 R >>", 2: b"<< /Type /Pages /Kids [4 0 R] /Count 1 >>",
            3: b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream",
            4: b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 5 0 R >> >> "
               b"/Contents 3 0 R >>",
            5: b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"}
    path = tmp_path / "drawn.pdf"
    path.write_bytes(write_pdf(objs, header=b"%PDF-1.7\n"))
    return read_ruled_pdf(path)


def _rect(x0, y0, x1, y1, grey=0.0):
    return f"{grey:g} {grey:g} {grey:g} rg {x0:.2f} {y0:.2f} {x1 - x0:.2f} {y1 - y0:.2f} re f"


def _hl(x0, x1, y):
    return _rect(x0, y - 0.25, x1, y + 0.25)


def _vl(x, y0, y1):
    return _rect(x - 0.25, y0, x + 0.25, y1)


def _txt(x, y, s, grey=0.0):
    return f"{grey:g} {grey:g} {grey:g} rg BT /F1 10 Tf {x:.2f} {y:.2f} Td ({s}) Tj ET"


def _three_column_borders(top, bottom, xs=(50, 170, 290, 410)):
    return [_vl(x, bottom, top) for x in xs] + [_hl(xs[0], xs[-1], top), _hl(xs[0], xs[-1], bottom)]


def test_a_dark_cell_among_white_ones_does_not_part_a_table_without_inner_borders(tmp_path):
    """A dark status cell in the uppermost row of a table
    that draws no row borders is the cell's content; its edge closes no
    row across the table. The records it sets one per line are parted by the
    records rule, not by that edge."""
    ops = _three_column_borders(700, 628) + [_rect(170.25, 682, 289.75, 699.75, 0.3)]
    for k, (a, b, c) in enumerate((("A1", "LATE", "Alpha"), ("A2", "ok", "Beta"), ("A3", "ok", "Gamma"))):
        y = 700 - 18 * k - 13
        ops += [_txt(53, y, a), _txt(173, y, b), _txt(293, y, c)]
    [first, *_] = _drawn_doc(tmp_path, ops).tables()[0].rows
    assert [(c.text(), c.added_borders) for c in first] == [(t, {"bottom": "records"}) for t in ("A1", "LATE", "Alpha")]


def test_a_paragraph_s_shading_flush_with_its_cell_parts_nothing(tmp_path):
    """A two-line cell whose first paragraph is shaded
    black from the cell's top border and sides: one cell."""
    ops = _three_column_borders(700, 682, (50, 170, 290)) + [_txt(53, 687, "Component"), _txt(173, 687, "Value")]
    ops += _three_column_borders(682, 646, (50, 170, 290)) + [_rect(170.25, 668, 289.75, 681.75)]
    ops += [_txt(53, 669, "Code"), _txt(173, 671, "First", 1.0), _txt(173, 658, "second")]
    assert _drawn(tmp_path, ops)[0] == [["Component", "Value"], ["Code", "First second"]]


def test_a_dark_header_stopping_short_of_the_border_under_it_adds_no_sliver_row(tmp_path):
    """Shading that stops 3 pt short of the next border
    closes no row of its own (no empty row between it and the border)."""
    ops = _three_column_borders(700, 682, (50, 170, 290)) + [_rect(50.25, 685, 289.75, 699.75)]
    ops += [_txt(53, 687, "Component", 1.0), _txt(173, 687, "Value", 1.0)]
    ops += _three_column_borders(682, 664, (50, 170, 290)) + [_txt(53, 669, "Code"), _txt(173, 669, "W(3)")]
    assert _drawn(tmp_path, ops)[0] == [["Component", "Value"], ["Code", "W(3)"]]


def test_a_black_header_whose_table_border_is_not_drawn_beside_it_is_parted_at_its_corner(tmp_path):
    """A second table: no border under the black header, and
    the table's right border not drawn beside it: the last cell's shading
    ends at the table's corner, the end of the border over it."""
    ops = [_hl(50, 290, 700), _vl(50, 664, 700), _vl(170, 664, 700), _vl(290, 664, 682), _hl(50, 290, 664)]
    ops += [_rect(50.25, 682, 169.75, 699.75), _rect(170.25, 682, 290, 699.75)]
    ops += [_txt(53, 687, "Component", 1.0), _txt(173, 687, "Value", 1.0), _txt(53, 669, "Code"), _txt(173, 669, "W(3)")]
    assert _drawn(tmp_path, ops)[0] == [["Component", "Value"], ["Code", "W(3)"]]


def test_a_black_square_behind_a_number_is_no_cell_s_shading(tmp_path):
    """A report sets line-up numbers white on 9 pt
    black squares, flush with a narrow box's top and sides: a mark behind
    a character, lower than a line of text and its padding, whose edge is
    no row's edge."""
    ops = [_hl(150, 160.1, 700), _hl(150, 160.1, 680), _vl(150, 680, 700), _vl(160.1, 680, 700)]
    ops += [_rect(150.25, 690.9, 159.85, 699.75), _txt(152.5, 692.5, "1", 1.0), _txt(152, 682, "L")]
    assert len(_drawn(tmp_path, ops)[0]) == 1


def test_a_paragraph_s_shading_flush_with_a_cell_s_sides_in_its_middle_parts_nothing(tmp_path):
    """A cell's middle paragraph shaded black from side
    border to side border meets no border over or under it: one cell of
    three lines."""
    ops = [_hl(50, 290, 700), _hl(50, 290, 640)] + [_vl(x, 640, 700) for x in (50, 170, 290)]
    ops += [_rect(170.25, 663, 289.75, 677)]
    ops += [_txt(53, 686, "Code"), _txt(173, 686, "first"), _txt(173, 667, "second", 1.0), _txt(173, 646, "third")]
    assert _drawn(tmp_path, ops)[0] == [["Code", "first second third"]]


def test_a_curved_dark_shape_is_no_cell_s_shading(tmp_path):
    """A header drawn as a dark rounded shape (curves),
    no border under it, is a drawing, not a cell's shading: its edge is no
    row's edge."""
    shape = ("0 0 0 rg 56 682 m 284 682 l 287.3 682 290 684.7 290 688 c 290 694 l 290 697.3 287.3 700 284 700 c "
             "56 700 l 52.7 700 50 697.3 50 694 c 50 688 l 50 684.7 52.7 682 56 682 c h f")
    ops = [shape, _hl(50, 290, 700), _vl(50, 664, 700), _vl(170, 664, 700), _vl(290, 664, 700), _hl(50, 290, 664)]
    ops += [_txt(53, 687, "Component", 1.0), _txt(173, 687, "Value", 1.0), _txt(53, 669, "Code"), _txt(173, 669, "W(3)")]
    assert _drawn(tmp_path, ops)[0] == [["Component Code", "Value W(3)"]]


def test_dark_cells_whose_inner_ends_meet_only_a_border_stub_are_no_cells_shading(tmp_path):
    """A cell's shading reaches a vertical border along
    most of its height. Two black blocks whose inner ends meet only the
    2 pt the data row's border rises into them are not the header's cells:
    their edge parts no row."""
    ops = [_rect(50.25, 682, 169.75, 700), _rect(170.25, 682, 289.75, 700), _hl(50, 290, 700)]
    ops += [_vl(50, 664, 700), _vl(170, 664, 684), _vl(290, 664, 700), _hl(50, 290, 664)]
    ops += [_txt(53, 687, "Component", 1.0), _txt(173, 687, "Value", 1.0), _txt(53, 669, "Code"), _txt(173, 669, "W(3)")]
    assert len(_drawn(tmp_path, ops)[0]) == 1


def test_a_border_under_a_dark_header_stays_the_line_its_edge_would_shift(tmp_path):
    """Where a border is drawn under the header, the border is the line:
    the shading's edge 1.5 pt above it (Word stops the shading at a 3 pt
    border's top) adds nothing, and the cell ends at the border's middle."""
    ops = [_rect(50.25, 683.5, 289.75, 699.75), _rect(50, 680.5, 290, 683.5), _hl(50, 290, 700)]
    ops += [_vl(50, 664, 700), _vl(170, 664, 700), _vl(290, 664, 700), _hl(50, 290, 664)]
    ops += [_txt(53, 687, "Component", 1.0), _txt(173, 687, "Value", 1.0), _txt(53, 669, "Code"), _txt(173, 669, "W(3)")]
    path = tmp_path / "x"
    path.mkdir()
    assert _drawn(path, ops)[0] == [["Component", "Value"], ["Code", "W(3)"]]
    doc = read_ruled_pdf(path / "drawn.pdf")
    assert round(doc.tables()[0].rows[0][0].runs[0].bbox[1], 2) == 682.0


def test_a_row_border_drawn_2_pt_off_its_line_in_one_column_parts_that_column(tmp_path):
    """Rows' borders cluster as columns' do: each cell's piece of a row
    border, drawn 2 pt off in one column, is the line's all the same."""
    xs = [50, 130, 210, 290, 370, 450]
    ops = [_hl(50, 450, 700), _hl(50, 450, 664)] + [_vl(x, 664, 700) for x in xs]
    for a, z in zip(xs, xs[1:]):
        y = 680 if a == 210 else 682
        ops.append(_rect(a + 1.6, y - 0.25, z - 1.6, y + 0.25))
    for k, x in enumerate(xs[:-1]):
        ops += [_txt(x + 3, 687, f"H{k}"), _txt(x + 3, 669, f"V{k}")]
    assert _drawn(tmp_path, ops)[0] == [[f"H{k}" for k in range(5)], [f"V{k}" for k in range(5)]]


def test_words_whose_boxes_barely_overlap_are_on_two_lines():
    """Two lines' glyph boxes touching by a fraction of a point (a
    descender over an ascender) are not one line."""
    from parseiropdf.ingestion.ruled_pdf import _one_line

    upper, lower = (100, 140, 105.5, 102.0, 109.0), (100, 140, 96.0, 92.0, 102.5)
    assert not _one_line(upper, lower)


# -- coloured cells and cells of two lines ------------------------------------------

def _shaded(tmp_path, data):
    path = tmp_path / "report.pdf"
    path.write_bytes(data)
    return read_ruled_pdf(path, join_split_rows=False, shading=True)


def _drawn_pdf(tmp_path, ops: list[str]):
    """The path of a page drawn from raw content operators (rectangles and
    Helvetica text)."""
    from tests.tagged_pdfgen import write_pdf

    stream = "\n".join(ops).encode("latin-1")
    objs = {1: b"<< /Type /Catalog /Pages 2 0 R >>", 2: b"<< /Type /Pages /Kids [4 0 R] /Count 1 >>",
            3: b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream",
            4: b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 5 0 R >> >> "
               b"/Contents 3 0 R >>",
            5: b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"}
    path = tmp_path / "drawn.pdf"
    path.write_bytes(write_pdf(objs, header=b"%PDF-1.7\n"))
    return path


def _red(x0, y0, x1, y1):
    return _rect(x0, y0, x1, y1).replace("0 0 0 rg", "1 0 0 rg")


@pytest.mark.parametrize("colour", [(1, 0, 0), (0, 1, 0)])
def test_text_on_a_cell_sized_red_or_green_fill_is_kept(tmp_path, colour):
    """A fill spanning its cell from border to border is the cell's shading
    (a red corner, a status row), not a
    mark for deleted or inserted text, which is drawn behind the text inside
    the cell's margins ."""
    doc = _shaded(tmp_path, ruled_pdf([[[["Slot", {"text": "Widget", "fill": colour}]]]]))
    assert [(r.text, r.status) for r in doc.tables()[0].rows[0][1].runs] == [("Widget", "kept")]


@pytest.mark.parametrize("colour, status", [((1, 0, 0), DELETED), ((0, 1, 0), INSERTED)])
def test_the_default_reading_s_cell_sized_red_or_green_fill_stays_a_mark(tmp_path, colour, status):
    """The plain reading takes every red or green fill for
    a mark, whatever it spans. A revised text does not shade a cell so; one that
    marked a deleted row with its cells' shading must not read it as kept."""
    _, doc = _read(tmp_path, [[[["Slot", {"text": "Widget", "fill": colour}]]]])
    assert [(r.text, r.status) for r in doc.tables()[0].rows[0][1].runs] == [("Widget", status)]


def test_text_on_a_line_high_red_highlight_is_still_struck(tmp_path):
    """A deletion mark, a highlight a line high."""
    cell = [Run("W(27)", red=True), Run("W(30)")]
    doc = _shaded(tmp_path, ruled_pdf([[[["Code", cell]]]]))
    runs = [(r.text.strip(), r.status) for r in doc.tables()[0].rows[0][1].runs if r.text.strip()]
    assert runs == [("W(27)", DELETED), ("W(30)", "kept")]


@pytest.mark.parametrize("colour", ["red", "green"])
def test_light_text_on_a_line_high_fill_is_kept(tmp_path, colour):
    """A label set white on a coloured cell is the cell's own
    design: a deletion mark is a highlight behind dark text. The fill here is
    a line high, inside its cell's margins, as a mark is, and its text is
    white: kept."""
    cell = [Run("Widget", light=True, **{colour: True}), Run("After")]
    doc = _shaded(tmp_path, ruled_pdf([[[["Slot", cell]]]]))
    runs = [(r.text.strip(), r.status) for r in doc.tables()[0].rows[0][1].runs if r.text.strip()]
    assert runs == [("Widget After", "kept")]


@pytest.mark.parametrize("colour, status", [("red", DELETED), ("green", INSERTED)])
def test_dark_text_on_the_same_fill_is_still_a_mark(tmp_path, colour, status):
    """The same fill behind dark text is a mark, in
    the `shading` reading (the limit that remains is the dark text of a red cell)."""
    cell = [Run("Widget", **{colour: True}), Run("After")]
    doc = _shaded(tmp_path, ruled_pdf([[[["Slot", cell]]]]))
    runs = [(r.text.strip(), r.status) for r in doc.tables()[0].rows[0][1].runs if r.text.strip()]
    assert runs == [("Widget", status), ("After", "kept")]


@pytest.mark.parametrize("colour, status", [("red", DELETED), ("green", INSERTED)])
def test_light_text_on_a_fill_in_the_default_reading_is_still_a_mark(tmp_path, colour, status):
    """Only the `shading` reading keeps light text on such a fill (the
    rule is for reports); the default reading reads every red or
    green fill as a mark, as it did."""
    _, doc = _read(tmp_path, [[[["Slot", [Run("Widget", light=True, **{colour: True})]]]]])
    runs = [(r.text.strip(), r.status) for r in doc.tables()[0].rows[0][1].runs if r.text.strip()]
    assert runs == [("Widget", status)]


def test_a_highlight_reaching_one_border_of_its_cell_still_strikes(tmp_path):
    """A mark over a cell's whole text, which ends at the
    cell's right border, stands the cell's margin off its left one: a mark,
    not the cell's shading."""
    from tests.ruled_pdfgen import PAD, fit

    width = fit("Widget", -PAD)                   # the text runs to the right border
    doc = _shaded(tmp_path, ruled_pdf([[[["Code", Run("Widget", green=True)]]]], widths=[120, width]))
    assert [(r.text.strip(), r.status) for r in doc.tables()[0].rows[0][1].runs] == [("Widget", INSERTED)]


def test_a_mark_over_several_lines_inside_its_cell_s_margins_still_strikes(tmp_path):
    """One red fill behind three lines of a deleted
    paragraph (a producer strikes a deleted paragraph so), inside its cell's margins,
    is a mark, however tall."""
    ops = _three_column_borders(700, 640) + [_red(175, 645, 285, 695)]
    ops += [_txt(53, 685, "Remark")] + [_txt(178, 685 - 12 * k, f"Line {k}") for k in range(3)]
    cell = read_ruled_pdf(_drawn_pdf(tmp_path, ops), join_split_rows=False, shading=True).tables()[0].rows[0][1]
    assert {r.status for r in cell.runs if r.text.strip()} == {DELETED}
    assert cell.text(include_deleted=True) == "Line 0 Line 1 Line 2"


def test_a_highlight_starting_at_its_cell_s_left_border_still_strikes(tmp_path):
    """A mark drawn from its cell's left border (a cell
    padded less than a border's reach) to the end of its text, inside the
    cell, touches one border only: a mark, not the cell's shading."""
    ops = _three_column_borders(700, 682) + [_red(170, 685, 230, 697), _txt(53, 688, "Code"),
                                              _txt(171, 688, "Widget")]
    cell = read_ruled_pdf(_drawn_pdf(tmp_path, ops), join_split_rows=False, shading=True).tables()[0].rows[0][1]
    assert [(r.text.strip(), r.status) for r in cell.runs if r.text.strip()] == [("Widget", DELETED)]


def test_the_tag_tree_takes_every_red_fill_for_a_mark(tmp_path):
    """The tag-tree reader, which reads revised text,
    takes a cell's red shading for a mark, as it takes a run's highlight."""
    import pypdfium2 as pdfium

    from parseiropdf.ingestion.tagged_pdf import _fill_rects

    path = tmp_path / "doc.pdf"
    path.write_bytes(ruled_pdf([[[["Slot", {"text": "Widget", "fill": (1, 0, 0)}],
                                  ["Code", Run("W(27)", red=True)]]]]))
    pdf = pdfium.PdfDocument(str(path))
    try:
        page = pdf[0]
        rects = _fill_rects(page, (255, 0, 0))
        page.close()
    finally:
        pdf.close()
    assert sorted(round(t - b) for _, b, _, t in rects) == [10, 18]


def _note_over_a_frame(*lines):
    from tests import tagged_pdfgen as gen

    frame_left = 50 + gen._width("Note: the monthly tot") + 0.5
    return ruled_pdf([[*(lines or ("Note: the monthly totals appear here",)), "Second line"]],
                     frames={1: [(frame_left, 700, 400, 795)]})


def test_a_note_line_crossing_a_frame_keeps_its_words(tmp_path):
    """A note drawn over a table's frame: its line runs
    on over the frame's border, and stays a line, whole, with the words
    that start past the border (it was cut at the border: 'tot' / 'als')."""
    doc = _shaded(tmp_path, _note_over_a_frame())
    assert "Note: the monthly totals appear here" in _outside(doc)
    assert all("als" not in c for row in _cells(doc) for c in row)


def test_a_line_wholly_outside_a_frame_stays_a_line(tmp_path):
    """What lies outside the frame is not its cell's."""
    doc = _shaded(tmp_path, _note_over_a_frame())
    assert "Second line" in _outside(doc)
    assert all("Second" not in c for row in _cells(doc) for c in row)


def test_a_word_drawn_inside_a_table_after_a_line_that_ends_before_it_is_the_table_s(tmp_path):
    """A line that ends before a table's border, the next
    word drawn wholly inside, a space apart (a chart's label and the value in
    its bar), crosses no border: the word is the table's."""
    from tests import tagged_pdfgen as gen

    frame_left = 50 + gen._width("Note: the monthly ") - 0.5
    doc = _shaded(tmp_path, ruled_pdf([["Note: the monthly totals appear here", "Second line"]],
                                    frames={1: [(frame_left, 700, 400, 795)]}))
    assert "Note: the monthly" in _outside(doc)
    assert ["totals appear here"] in _cells(doc)


def test_text_a_tab_past_a_line_inside_a_frame_stays_the_frame_s(tmp_path):
    """Text drawn inside the frame, a tab's width past a
    line that ends before its border, is the frame's own, not the line's."""
    doc = _shaded(tmp_path, _note_over_a_frame(("Note: the monthly", "Inside")))
    assert "Note: the monthly" in _outside(doc)
    assert ["Inside"] in _cells(doc)


def _merged_over_two(cell):
    return [[{"text": "Z51", "rows": 2}, {**cell, "rows": 2}, "2HBC"], ["IAFA"]]


def test_a_merged_cell_keeps_the_text_set_on_each_row_s_line_apart(tmp_path):
    """A cell merged down two rows its neighbours draw, a text set on each
    row's line (two lines): its runs
    for each row carry that row's box, so a reader of the model can tell the
    lines apart. Its text is the same."""
    table = _shaded(tmp_path, ruled_pdf([[_merged_over_two({"lines": ["Draft one", "Draft two"]})]])).tables()[0]
    cell, first, second = table.rows[0][1], table.rows[0][2], table.rows[1][2]
    assert cell.text() == "Draft one Draft two" and table.rows[1][1].continued
    assert [r.text.strip() for r in cell.runs] == ["Draft one", "Draft two"]
    assert [r.bbox[1::2] for r in cell.runs] == [first.runs[0].bbox[1::2], second.runs[0].bbox[1::2]]


def _merged_with_second_line_at(tmp_path, base: float):
    """A cell merged over two rows 13 pt tall, its first line on row 1's
    line (690), its second at `base`; the next column holds each row's own
    text on its line (690, 677), and the last row 2's own text set lower
    (675), so that row's line is its highest own text. 10 pt Helvetica at an
    11 pt pitch: a wrapped second line stands at 679, 2 pt off row 2's line,
    as some producers draw theirs (2.16-2.4 pt)."""
    xs = (50, 170, 290, 410)
    ops = [_vl(x, 674, 700) for x in xs] + [_hl(50, 410, 700), _hl(50, 410, 674), _hl(170, 410, 687)]
    ops += [_txt(53, 690, "Draft one"), _txt(53, base, "Draft two"), _txt(173, 690, "2HBC"),
            _txt(173, 677, "IAFA"), _txt(293, 675, "B")]
    return read_ruled_pdf(_drawn_pdf(tmp_path, ops), join_split_rows=False, shading=True).tables()[0]


def _merged_with_only_text_at(tmp_path, y: float, options: dict = {"join_split_rows": False, "shading": True}):
    """A cell merged over two rows 13 pt tall (lines at 690 and 677, set by
    the next column's own text) with one text drawn at `y`: none on row 1."""
    xs = (50, 170, 290)
    ops = [_vl(x, 674, 700) for x in xs] + [_hl(50, 290, 700), _hl(50, 290, 674), _hl(170, 290, 687)]
    ops += [_txt(53, y, "Draft two"), _txt(173, 690, "2HBC"), _txt(173, 677, "IAFA")]
    return read_ruled_pdf(_drawn_pdf(tmp_path, ops), **options).tables()[0]


def test_a_merged_cell_whose_only_text_stands_on_its_second_row_s_line_is_that_row_s(tmp_path):
    """A cell merged over two rows whose only text is drawn on the second
    row's line has no text above it for a wrap to run on from: it is the
    second row's, and its box starts there. It kept
    the whole cell's box, the first row's top."""
    table = _merged_with_only_text_at(tmp_path, 677)
    assert [(r.text.strip(), r.bbox[1::2]) for r in table.rows[0][0].runs] == [
        ("Draft two", table.rows[1][1].runs[0].bbox[1::2])]


def test_a_merged_cell_whose_only_text_is_off_the_second_row_s_line_keeps_its_box(tmp_path):
    """The same text 4 pt off the second row's line (set
    between the rows, say) does not say it is that row's: the cell's box."""
    table = _merged_with_only_text_at(tmp_path, 681)
    assert [(r.text.strip(), r.bbox[1::2]) for r in table.rows[0][0].runs] == [
        ("Draft two", (table.rows[1][1].runs[0].bbox[1], table.rows[0][1].runs[0].bbox[3]))]


def test_the_default_reading_s_merged_cell_keeps_its_box_whatever_its_text(tmp_path):
    """Only the `shading` reading reads a cell's parts, so the
    plain reading's cell keeps its box as it did."""
    table = _merged_with_only_text_at(tmp_path, 677, {})
    assert [(r.text.strip(), r.bbox[1::2]) for r in table.rows[0][0].runs] == [
        ("Draft two", (table.rows[1][1].runs[0].bbox[1], table.rows[0][1].runs[0].bbox[3]))]


def test_per_line_text_a_fraction_of_a_point_off_its_row_s_line_is_kept_apart(tmp_path):
    """A merged cell's text for row 2 set 0.3 pt off that row's line (0.0-0.24 pt) starts a part of its own, in row 2's box."""
    table = _merged_with_second_line_at(tmp_path, 677.3)
    assert [(r.text.strip(), r.bbox[1::2]) for r in table.rows[0][0].runs] == [
        ("Draft one", table.rows[0][1].runs[0].bbox[1::2]), ("Draft two", table.rows[1][1].runs[0].bbox[1::2])]


def test_a_wrapped_line_two_points_off_the_row_s_line_stays_one_text(tmp_path):
    """A merged cell's text wrapped at the line pitch into
    row 2, 2 pt off that row's line, is one text in the cell's box."""
    table = _merged_with_second_line_at(tmp_path, 679)
    assert [(r.text, r.bbox[1::2]) for r in table.rows[0][0].runs] == [
        ("Draft one\nDraft two", (table.rows[1][1].runs[0].bbox[1], table.rows[0][1].runs[0].bbox[3]))]


def _cell_box(table):
    return table.rows[1][2].runs[0].bbox[1], table.rows[0][2].runs[0].bbox[3]


def test_a_merged_cell_with_its_text_in_one_row_keeps_its_box(tmp_path):
    """A merged cell's text drawn in its first row only
    is the cell's, in the cell's box."""
    table = _shaded(tmp_path, ruled_pdf([[_merged_over_two({"text": "Draft one"})]])).tables()[0]
    assert [(r.text, r.bbox[1::2]) for r in table.rows[0][1].runs] == [("Draft one", _cell_box(table))]


def test_a_text_wrapped_into_a_merged_cell_s_second_row_keeps_its_box(tmp_path):
    """A text that runs on into the second row at the
    line pitch (a name too long for one line) stands off the line
    the second row's own text is set on. It is one text, in the cell's box."""
    table = _shaded(tmp_path, ruled_pdf([[_merged_over_two({"text": "Draft one\nDraft two"})]])).tables()[0]
    assert [(r.text, r.bbox[1::2]) for r in table.rows[0][1].runs] == [("Draft one\nDraft two", _cell_box(table))]


# -- the borders the text rules add are recorded ---------------------------------

def _added(tmp_path, pages, **kw):
    """(text, added_borders) of every cell, per row, of the first table."""
    doc = _read(tmp_path, pages, **kw)[1]
    return [[(c.text(), c.added_borders) for c in row] for row in doc.tables()[0].rows]


def test_a_border_one_row_leaves_out_is_recorded_on_the_cells_it_parts(tmp_path):
    """The border the rows around draw, added in the row that leaves it out
    : the cell on its left records it as its right edge, the cell on
    its right as its left edge; the other rows' cells, which draw it, record
    nothing."""
    edges = [50, 170, 290, 410]
    rows = _added(tmp_path, [[[["Component", "Opt", "Value"], ["Code", "Y", "W(20)"],
                               {"cells": ["Status", "Y", "KT@COLOUR"], "edges": edges, "hidden": [1]},
                               ["Name", "Y", "W(25)"]]]])
    assert rows[2] == [("Status", {"right": "interrupted"}), ("Y", {"left": "interrupted"}),
                       ("KT@COLOUR", {})]
    assert all(not added for row in rows[:2] + rows[3:] for _, added in row)


def test_a_column_split_where_the_rows_text_aligns_is_recorded_in_every_row(tmp_path):
    """The border no row draws, found by the rows' alignment : both
    cells it parts record it, in each row it runs through."""
    rows = _added(tmp_path, [[[["Component", "Opt", "Value"], ["Language", "Y", "KT@MATERIAL Id"],
                               ["Value", "Y", "W(40)"], ["Code", "N", "W(3)"]]]], hidden=(2,))
    assert [[text for text, _ in row] for row in rows] == [
        ["Component", "Opt", "Value"], ["Language", "Y", "KT@MATERIAL Id"], ["Value", "Y", "W(40)"],
        ["Code", "N", "W(3)"]]
    for row in rows:
        assert row[0][1] == {}
        assert row[1][1] == {"right": "invisible"}
        assert row[2][1] == {"left": "invisible"}


def test_a_drawn_border_is_recorded_as_none(tmp_path):
    """Control: every border drawn, nothing added, nothing recorded."""
    rows = _added(tmp_path, [[[["Component", "Opt", "Value"], ["Code", "Y", "W(30)"]]]])
    assert all(not added for row in rows for _, added in row)


@pytest.mark.parametrize("rule", ["_find_interrupted_borders", "_find_invisible_borders"])
def test_with_a_rule_off_its_border_is_neither_added_nor_recorded(tmp_path, monkeypatch, rule):
    """Control: the border is the rule's; without it the cells stay joined
    and no cell records an added border."""
    from parseiropdf.ingestion import ruled_pdf

    monkeypatch.setattr(ruled_pdf, rule, lambda *a, **k: None)
    if rule == "_find_interrupted_borders":
        edges = [50, 170, 290, 410]
        rows = _added(tmp_path, [[[["Component", "Opt", "Value"], ["Code", "Y", "W(20)"],
                                   {"cells": ["Status", "Y", "KT@COLOUR"], "edges": edges, "hidden": [1]},
                                   ["Name", "Y", "W(25)"]]]])
        assert rows[2][0][0] == "Status Y"
    else:
        rows = _added(tmp_path, [[[["Component", "Opt", "Value"], ["Language", "Y", "KT@MATERIAL Id"],
                                   ["Value", "Y", "W(40)"], ["Code", "N", "W(3)"]]]], hidden=(2,))
        assert rows[1][1][0] == "Y KT@MATERIAL Id"
    assert all(not added for row in rows for _, added in row)


def test_the_record_of_an_added_border_is_in_the_model_file(tmp_path):
    """The cell's record is serialised and read back; a cell with none writes
    no key."""
    from parseiropdf.docmodel.model import Cell, Document

    doc = _read(tmp_path, [[[["Component", "Opt", "Value"], ["Language", "Y", "KT@MATERIAL Id"],
                             ["Value", "Y", "W(40)"], ["Code", "N", "W(3)"]]]], hidden=(2,))[1]
    again = Document.from_json(doc.to_json())
    assert [[c.added_borders for c in row] for row in again.tables()[0].rows] == \
           [[c.added_borders for c in row] for row in doc.tables()[0].rows]
    assert again.tables()[0].rows[1][1].added_borders == {"right": "invisible"}
    assert "added_borders" not in Cell([]).to_json()
    assert "added_borders" not in doc.to_json()["blocks"][0]["rows"][1][0]


# -- a table that draws its column lines and no line between its records ------------------------------------------

_RECORDS = [["Alder", "12", "3.5"], ["Birch", "", "2.25"], ["Cedar", "31", "8.0"], ["Dogwood", "4", "1.75"]]


def _unruled_body(records):
    """Body rows whose cells leave out their top and bottom borders: the table's column lines run down the body with
    no line between records."""
    last = len(records) - 1
    return [[{"text": t, "open": ("top", "bottom") if i < last else ("top",)} for t in row]
            for i, row in enumerate(records)]


def test_records_with_no_line_between_them_are_rows_of_their_own(tmp_path):
    _, doc = _read(tmp_path, [[[["Tree", "Count", "Height"]] + _unruled_body(_RECORDS)]])
    assert _rows(render_markdown(doc)) == ["|Tree|Count|Height|"] + [f"|{'|'.join(r)}|" for r in _RECORDS]


def test_a_border_put_between_records_is_recorded_on_their_cells(tmp_path):
    rows = _added(tmp_path, [[[["Tree", "Count", "Height"]] + _unruled_body(_RECORDS)]])
    assert rows[1][0] == ("Alder", {"bottom": "records"})
    assert rows[2][0] == ("Birch", {"top": "records", "bottom": "records"})
    assert rows[4][0] == ("Dogwood", {"top": "records"})
    assert rows[0][0] == ("Tree", {})


def test_a_value_wrapped_onto_a_second_line_stays_in_its_record(tmp_path):
    records = [["Alder", "12", "3.5"], ["Birch", "7", "2.25"], [Run("Cedar\nred"), "31", "8.0"], ["Dogwood", "4", "1.75"]]
    _, doc = _read(tmp_path, [[[["Tree", "Count", "Height"]] + _unruled_body(records)]])
    assert [[c.text() for c in row] for row in doc.tables()[0].rows][3] == ["Cedar red", "31", "8.0"]


def test_two_lists_set_side_by_side_stay_one_row(tmp_path):
    # Two cells of lines, one item per line, read the same as two columns of records: left whole.
    lists = _unruled_body([["Kettle", "Spoon"], ["Teapot", "Ladle"], ["Jug", "Whisk"]])
    _, doc = _read(tmp_path, [[[["Pots", "Tools"]] + lists]])
    assert [[c.text() for c in row] for row in doc.tables()[0].rows] == [["Pots", "Tools"],
                                                                         ["Kettle Teapot Jug", "Spoon Ladle Whisk"]]


def test_cells_whose_text_wraps_onto_the_same_lines_stay_one_row(tmp_path):
    # Two cells wrap their text over two lines; the third holds one: wrapped text leaves its neighbours on one line.
    notes = "boils water quickly and keeps its heat for an hour"
    remarks = "ships with a spare lid and two extra filters in the box"
    row = ["Kettle", Run(notes, wrap_at=len("boils water quickly and keeps ")),
           Run(remarks, wrap_at=len("ships with a spare lid and two "))]
    _, doc = _read(tmp_path, [[[["Item", "Notes", "Remarks"], row]]], widths=[60, 140, 140])
    assert len(doc.tables()[0].rows) == 2
    assert doc.tables()[0].rows[1][1].text() == notes


def test_a_page_set_in_two_columns_is_read_column_by_column(tmp_path):
    """A page set in two columns with a ruled table at the head of its left column: the title across both columns,
    then the left column (its table, then its lines), then the right column, as the page reader reads such a page."""
    import re

    ops = [_txt(150, 790, "Paired Columns and a Table")]
    ops += _three_column_borders(770, 734, (50, 130, 210)) + [_hl(50, 210, 752)]
    ops += [_txt(53, 757, "Key"), _txt(133, 757, "Value"), _txt(53, 739, "k1"), _txt(133, 739, "v1")]
    for i in range(12):
        ops += [_txt(50, 715 - 14 * i, f"left text {i:02d} runs on to the edge"),
                _txt(315, 775 - 14 * i, f"right text {i:02d} runs on to the edge")]
    blocks = _drawn_doc(tmp_path, ops).blocks
    flat = " ".join("TABLE" if hasattr(b, "rows") else b.text() for b in blocks)
    assert re.findall(r"Paired|TABLE|(?:left|right) text \d\d", flat) == (
        ["Paired", "TABLE"] + [f"left text {i:02d}" for i in range(12)] + [f"right text {i:02d}" for i in range(12)])


def test_a_column_holding_a_figure_s_short_labels_is_still_a_column(tmp_path):
    """The right column holds a few lines of text and a figure whose tick labels, each a line of its own, outnumber
    them: the labels are no measure of how full the column's lines are, and the page is still read column by
    column."""
    import re

    ops = [_txt(150, 790, "Paired Columns and a Table")]
    ops += _three_column_borders(770, 734, (50, 130, 210)) + [_hl(50, 210, 752)]
    ops += [_txt(53, 757, "Key"), _txt(133, 757, "Value"), _txt(53, 739, "k1"), _txt(133, 739, "v1")]
    for i in range(12):
        ops.append(_txt(50, 715 - 14 * i, f"left text {i:02d} runs on to the edge"))
    for i in range(6):
        ops.append(_txt(315, 775 - 14 * i, f"right text {i:02d} runs on to the edge"))
    for i in range(14):
        ops.append(_txt(320, 680 - 9 * i, str(2 * (14 - i))))
    blocks = _drawn_doc(tmp_path, ops).blocks
    flat = " ".join("TABLE" if hasattr(b, "rows") else b.text() for b in blocks)
    assert re.findall(r"Paired|TABLE|(?:left|right) text \d\d", flat) == (
        ["Paired", "TABLE"] + [f"left text {i:02d}" for i in range(12)] + [f"right text {i:02d}" for i in range(6)])


def test_text_scaled_by_its_text_matrix_has_its_drawn_size(tmp_path):
    """A PDF that sets every font at size 1 and scales its text with the text matrix (as some typesetters do): the
    heading drawn at 14 points over a body drawn at 10 is still a heading, as it is when the font size says so."""
    from parseiropdf.docmodel.model import Heading

    def scaled(size, x, y, s):
        return f"0 0 0 rg BT /F1 1 Tf {size} 0 0 {size} {x} {y} Tm ({s}) Tj ET"

    ops = [scaled(14, 50, 790, "Where Things Stand Today")]
    ops += [scaled(10, 50, 770 - 13 * i, f"body line {i} of the paragraph that follows the heading") for i in range(6)]
    ops += _three_column_borders(680, 644) + [_hl(50, 410, 662)]
    ops += [scaled(10, 53, 667, "Key"), scaled(10, 173, 667, "Value"), scaled(10, 53, 649, "k1"), scaled(10, 173, 649, "v1")]
    headings = [b.text() for b in _drawn_doc(tmp_path, ops).blocks if isinstance(b, Heading)]
    assert headings == ["Where Things Stand Today"]


def test_a_figure_s_many_small_labels_do_not_set_the_body_size(tmp_path):
    """A page whose figure sets many short labels in small type, outnumbering the body's lines: the body is the size
    most of the text is set in, so its lines stay a paragraph, and only the larger line over them is a heading."""
    from parseiropdf.docmodel.model import Heading

    def at(size, x, y, s):
        return f"0 0 0 rg BT /F1 {size} Tf {x} {y} Td ({s}) Tj ET"

    ops = [at(12, 50, 790, "Plans for the Coming Year")]
    ops += [at(10, 50, 770 - 13 * i, f"body line {i} says what the plans are and why they matter") for i in range(5)]
    ops += [at(7, 300, 600 - 9 * i, str(10 * i)) for i in range(24)]       # a chart's axis, a label a line
    ops += _three_column_borders(680, 644) + [_hl(50, 410, 662)]
    ops += [at(10, 53, 667, "Key"), at(10, 173, 667, "Value"), at(10, 53, 649, "k1"), at(10, 173, 649, "v1")]
    headings = [b.text() for b in _drawn_doc(tmp_path, ops).blocks if isinstance(b, Heading)]
    assert headings == ["Plans for the Coming Year"]


def test_a_heading_set_on_two_lines_is_one_heading(tmp_path):
    """A large heading too long for one line goes on over a second: one heading, not two."""
    from parseiropdf.docmodel.model import Heading

    def at(size, x, y, s):
        return f"0 0 0 rg BT /F1 {size} Tf {x} {y} Td ({s}) Tj ET"

    ops = [at(22, 50, 790, "Three ways the new service helps"), at(22, 50, 763, "the people who run it every day")]
    ops += [at(11, 50, 735 - 14 * i, f"body line {i} tells how the service helps them") for i in range(4)]
    ops += _three_column_borders(660, 624) + [_hl(50, 410, 642)]
    ops += [at(11, 53, 647, "Key"), at(11, 173, 647, "Value"), at(11, 53, 629, "k1"), at(11, 173, 629, "v1")]
    headings = [b.text() for b in _drawn_doc(tmp_path, ops).blocks if isinstance(b, Heading)]
    assert headings == ["Three ways the new service helps the people who run it every day"]


def test_headings_take_their_level_from_their_size(tmp_path):
    """Headings found by their size are ranked by it: the largest is level 1, the next level 2."""
    from parseiropdf.docmodel.model import Heading

    def at(size, x, y, s):
        return f"0 0 0 rg BT /F1 {size} Tf {x} {y} Td ({s}) Tj ET"

    ops = [at(20, 50, 790, "Annual Review"), at(14, 50, 760, "What We Did")]
    ops += [at(10, 50, 740 - 13 * i, f"body line {i} tells what was done over the year") for i in range(4)]
    ops += _three_column_borders(660, 624) + [_hl(50, 410, 642)]
    ops += [at(10, 53, 647, "Key"), at(10, 173, 647, "Value"), at(10, 53, 629, "k1"), at(10, 173, 629, "v1")]
    headings = [(b.level, b.text()) for b in _drawn_doc(tmp_path, ops).blocks if isinstance(b, Heading)]
    assert headings == [(1, "Annual Review"), (2, "What We Did")]
