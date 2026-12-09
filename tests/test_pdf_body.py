"""The body placed without its separator (body_table.read_body_tables behind Layer.BODY): on a page where the
header's or the footer's separator line is not found, the body is read between
the places the layout states for the lines not found (the usual places, with no layout) and the line found, and
every table read there carries Mark.BODY. A page whose lines are found is read as before. Generated pages with
invented words (tests/pdfgen.py), each drawing the separator lines a case asks.
"""
from __future__ import annotations

from parseiropdf.pdf import body_table
from parseiropdf.pdf.body_table import read_body_tables
from parseiropdf.pdf.document import read_pdf
from parseiropdf.pdf.reading import Layer, Mark
from tests.pdfgen import PdfSpec, report_page
from tests.test_pdf_regions import CARD, levels, rule, write

XS = [20, 45, 110]
HEADER = ["Place", "Walker", "Tally"]
ROWS = [["1", "Amber Quill", "12.5"], ["2", "Basil Reed", "11.0"]]
DEFAULT = body_table.LAYERS
ON = DEFAULT | Layer.BODY


def page(*, header_rule: bool = False, footer_rule: bool = False, footer_text: bool = True, top: float = 60,
         title: bool = True):
    """A page of the template's furniture, with its separator lines drawn as asked: a title over the header's place
    (35 mm), a table under it, and the footer's texts under the footer's place (20 mm from the bottom), set in the
    table's columns."""
    pdf = PdfSpec()
    p = pdf.page()
    h = p.height
    if title:
        p.text(20, 24, "Morning Session", 10, bold=True)
        p.text(45, 28, "Grey Hollow", 7)
    if header_rule:
        p.line(8, 35, p.width - 8)
    for k, name in enumerate(HEADER):
        p.text(XS[k], top, name, 9, bold=True)
    for j, row in enumerate(ROWS):
        for k, text in enumerate(row):
            p.text(XS[k], top + 6 + 4.5 * j, text, 9)
    if footer_rule:
        p.line(8, h - 20, p.width - 8)
    if footer_text:
        p.text(XS[0], h - 19, "Z01", 6).text(XS[1], h - 19, "Report", 6).text(XS[2], h - 19, "Page 1/1", 6)
    return pdf


def read(pdf: PdfSpec, layers=ON, profile=None):
    return read_body_tables(read_pdf(pdf.build()), profile, layers=layers)


def _rows(tables) -> list[list[list[str]]]:
    return [t.rows for t in tables]


# -- what is placed ------------------------------------------------------------------------------------------------

def test_a_page_with_no_separator_line_is_read_between_the_templates_places_its_tables_marked():
    pdf = page()
    assert read(pdf, DEFAULT) == []                     # the body not placed: nothing read, as before
    [t] = read(pdf)
    assert t.columns == HEADER and t.rows == ROWS
    assert t.marks == {Mark.BODY}


def test_a_page_with_the_header_line_only_is_read_from_it_to_the_footers_place():
    pdf = page(header_rule=True)
    assert read(pdf, DEFAULT) == []
    [t] = read(pdf)
    assert t.rows == ROWS and t.marks == {Mark.BODY}


def test_a_page_with_the_footer_line_only_is_read_from_the_headers_place_to_it():
    """The title over the header's place is no line of the body."""
    pdf = page(footer_rule=True)
    assert read(pdf, DEFAULT) == []
    [t] = read(pdf)
    assert t.rows == ROWS and t.marks == {Mark.BODY}


def test_the_footers_texts_under_its_place_are_not_read_as_rows():
    """The footer's texts set in the table's columns, the footer's line not drawn: under its place, they are no row."""
    with_footer, without = read(page(header_rule=True)), read(page(header_rule=True, footer_text=False))
    assert _rows(with_footer) == _rows(without) == [ROWS]


def test_the_headers_texts_over_its_place_are_not_read():
    with_title, without = read(page(footer_rule=True)), read(page(footer_rule=True, title=False))
    assert _rows(with_title) == _rows(without) == [ROWS]
    assert [t.columns for t in with_title] == [HEADER]


def test_a_page_whose_lines_are_found_is_read_as_before_and_carries_no_body_mark():
    pdf = PdfSpec()
    p = report_page(pdf, body=False)
    for k, name in enumerate(HEADER):
        p.text(XS[k], 60, name, 9, bold=True)
    for j, row in enumerate(ROWS):
        for k, text in enumerate(row):
            p.text(XS[k], 66 + 4.5 * j, text, 9)
    on, off = read(pdf), read(pdf, DEFAULT)
    assert on == off and [t.reading for t in on] == [t.reading for t in off]
    assert not any(t.marks for t in on)


def test_every_table_read_on_the_page_carries_the_mark_beside_its_others():
    """Two ruled cards abreast, read across by the reader as one table the witness marks, on a page with no
    separator line: the mark of the body beside the witness's."""
    pdf = PdfSpec()
    p = pdf.page()
    ys = levels(3)
    for xs in ([15, 50, 72, 94], [115, 150, 172, 194]):
        rule(p, xs, ys)
        write(p, xs, ys, CARD)
    p.image(99, 58, 110, 78)
    p.text(96, ys[1] + 1, "Q", 9)
    [t] = read(pdf)
    assert t.marks == {Mark.BODY, Mark.PARTS}
    lattice = PdfSpec()
    p = lattice.page()
    for xs in ([15, 50, 72, 94], [115, 150, 172, 194]):
        rule(p, xs, ys)
        write(p, xs, ys, CARD)
    tables = read(lattice)
    assert len(tables) == 2 and all(t.marks == {Mark.BODY} and t.grid for t in tables)


def test_a_note_drawn_over_the_placed_body_is_left_out():
    pdf = page()
    p = pdf.pages[0]
    p.sticky(130, 75, 190, 95)
    p.text(135, 80, "Noted", 9)
    pg = read_pdf(pdf.build()).pages[0]
    assert "Noted" in [w.text for w in pg.words]
    assert "Noted" not in [w.text for w in body_table._placed_words(pg, None)]
    [t] = read(pdf)
    assert "Noted" not in " ".join(cell for row in t.rows for cell in row)


# -- the switch ----------------------------------------------------------------------------------------------------

def test_off_by_default_and_with_the_layer_off_nothing_is_placed(monkeypatch):
    def refuse(*args):
        raise AssertionError("placed")
    assert not body_table.LAYERS & Layer.BODY
    monkeypatch.setattr(body_table, "_placed_words", refuse)
    assert read_body_tables(read_pdf(page().build())) == []
    assert read(page(), DEFAULT) == [] and read(page(), Layer.SEAM) == []


def test_with_the_layer_on_a_page_whose_lines_are_found_is_never_placed(monkeypatch):
    def refuse(*args):
        raise AssertionError("placed")
    monkeypatch.setattr(body_table, "_placed_words", refuse)
    pdf = PdfSpec()
    p = report_page(pdf, body=False)
    p.text(20, 60, "Walker", 9, bold=True).text(20, 66, "Amber", 9)
    read(pdf)


# -- the placed body's words ---------------------------------------------------------------------------------------

def _texts(words) -> list[str]:
    return [w.text for w in words]


def test_the_line_found_is_kept_and_the_line_not_found_is_placed():
    """A header's line drawn at 40 mm (found near the template's 35 mm) bounds the body: a word at 37 mm is over it.
    The footer's, not drawn, stands at the template's 20 mm from the bottom: the footer's texts are under it."""
    pdf = page(footer_text=True)
    p = pdf.pages[0]
    p.line(8, 40, p.width - 8)
    p.text(150, 37, "Over", 9)
    pg = read_pdf(pdf.build()).pages[0]
    assert body_table._separator_y(pg, None, "header_line", body_table.HEADER_LINE_TOP) is not None
    words = _texts(body_table._placed_words(pg, None))
    assert "Over" not in words and "Place" in words and "Z01" not in words


