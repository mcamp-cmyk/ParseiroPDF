"""parseiropdf.convert and parse: the document reader, the page reader and the rule of `auto`, on generated files."""
import json
import zipfile

import pytest

import parseiropdf
from parseiropdf import ConversionError, FORMAT_VERSION, convert, parse
from parseiropdf.api import parse_pages
from parseiropdf.docmodel.render import render_markdown
from parseiropdf.pdf.bands import PageLayout
from parseiropdf.ingestion.convert import read_structured
from tests.pdfgen import PdfSpec, body_table, report_page
from tests.ruled_pdfgen import ruled_pdf
from tests.tagged_pdfgen import PAGE_BREAK, tagged_pdf

COLUMNS = [(20, "Rank"), (47, "Name"), (120, "Score")]
ROWS = [["1", "Alpha One", "10.5"], ["2", "Beta Two", "9.8"], ["3", "Gamma Three", "9.1"]]


def _write(tmp_path, data: bytes, name: str = "in.pdf"):
    path = tmp_path / name
    path.write_bytes(data)
    return path


def tagged(tmp_path):
    return _write(tmp_path, tagged_pdf(["Intro text", [["Name", "Qty"], ["Bolt", "4"]], "More text",
                                        [["A", "B"], ["1", "2"]]]))


def two_pages(tmp_path):
    return _write(tmp_path, tagged_pdf(["First page text", [["Name", "Qty"], ["Bolt", "4"]], PAGE_BREAK,
                                        "Second page text", [["A", "B"], ["1", "2"]]]))


def report(tmp_path, pages: int = 2):
    pdf = PdfSpec()
    for number in range(1, pages + 1):
        page = report_page(pdf, number=number, of=pages, body=False)
        body_table(page, COLUMNS, ROWS)
    return _write(tmp_path, pdf.build(), "report.pdf")


def bare(tmp_path, top: float = 60):
    """A page that draws no header or footer rule, with one table in its body."""
    pdf = PdfSpec()
    body_table(pdf.page(), COLUMNS, ROWS, top=top)
    return _write(tmp_path, pdf.build(), "bare.pdf")


def docx(tmp_path):
    path = tmp_path / "in.docx"
    w = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
    cell = lambda t: f"<w:tc><w:p><w:r><w:t>{t}</w:t></w:r></w:p></w:tc>"  # noqa: E731
    table = "<w:tbl>" + "".join("<w:tr>" + "".join(cell(t) for t in row) + "</w:tr>"
                                for row in (["Name", "Qty"], ["Bolt", "4"])) + "</w:tbl>"
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("[Content_Types].xml", '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                   '<Default Extension="xml" ContentType="application/xml"/></Types>')
        z.writestr("word/document.xml", f"<w:document {w}><w:body>{table}</w:body></w:document>")
    return path


def blocks(result, kind=None):
    found = [b for page in result["pages"] for b in page["blocks"]]
    return [b for b in found if kind is None or b["type"] == kind]


def texts(block):
    return [[cell["text"] for cell in row] for row in block["rows"]]


# -- the document reader ------------------------------------------------------------------------------------------

def test_document_mode_gives_the_markdown_of_the_document_reader(tmp_path):
    path = tagged(tmp_path)
    expected = render_markdown(read_structured(path))
    assert convert(path, mode="document") == expected
    assert "|Name|Qty|" in expected.splitlines() and "|Bolt|4|" in expected.splitlines()


def test_document_mode_json_has_pages_and_blocks_in_reading_order(tmp_path):
    result = parse(tagged(tmp_path), mode="document")
    assert result["version"] == FORMAT_VERSION == 1
    assert result["mode"] == "document" and result["reader"] == "tag-tree" and result["source"] == "in.pdf"
    assert len(result["sha256"]) == 64
    assert [b["type"] for b in blocks(result)] == ["paragraph", "table", "paragraph", "table"]
    table = blocks(result, "table")[0]
    assert table["page"] == 1
    assert table["header"] == [{"text": "Name", "first": 0, "last": 0, "tier": 0},
                               {"text": "Qty", "first": 1, "last": 1, "tier": 0}]
    assert texts(table) == [["Bolt", "4"]]


def test_a_ruled_table_is_read_by_the_ruled_grid_and_a_merged_row_is_a_short_row(tmp_path):
    path = _write(tmp_path, ruled_pdf([[[["Type", "Code", "Seq"], [{"text": "Wide title", "cols": 3}],
                                        ["AX", "CRATE", "N/A"]]]]))
    result = parse(path)
    assert result["mode"] == "document" and result["reader"] == "ruled-grid"
    table = blocks(result, "table")[0]
    assert [c["text"] for c in table["header"]] == ["Type", "Code", "Seq"]
    assert table["rows"][0] == [{"text": "Wide title"}]               # fewer cells than the header: one merged cell
    assert texts(table)[1] == ["AX", "CRATE", "N/A"]
    assert "|Wide title|||" in convert(path).splitlines()              # the Markdown pads it to the table's width


def _red_cell(tmp_path):
    """A ruled table whose second cell is filled red from border to border (its own colour, not a deletion mark)."""
    return _write(tmp_path, ruled_pdf([[[["Slot", {"text": "Widget", "fill": (1, 0, 0)}]]]]))


def test_a_cell_filled_red_marks_its_text_deleted_unless_shading_is_asked_for(tmp_path):
    path = _red_cell(tmp_path)
    assert "Widget" not in convert(path)
    assert "Widget" in convert(path, shading=True)
    [table] = blocks(parse(path, shading=True), "table")
    assert table["header"][1]["text"] == "Widget" and table["header"][0]["text"] == "Slot"
    assert "Widget" not in json.dumps(parse(path))


def test_a_cell_the_tag_tree_spans_over_columns_gives_its_span(tmp_path):
    path = _write(tmp_path, tagged_pdf([[[{"text": "Group", "cols": 2}, "Total"], ["a", "b", "c"]]]))
    table = blocks(parse(path), "table")[0]
    assert table["header"] == [{"text": "Group", "first": 0, "last": 1, "tier": 0},
                               {"text": "Total", "first": 2, "last": 2, "tier": 0}]
    assert texts(table) == [["a", "b", "c"]]


def test_document_mode_refuses_a_page_with_no_table_to_read(tmp_path):
    with pytest.raises(ConversionError, match="tagged tables and no ruled tables"):
        convert(report(tmp_path), mode="document")


def test_a_word_file_is_read_as_a_document(tmp_path):
    path = docx(tmp_path)
    result = parse(path)
    assert result["mode"] == "document" and result["reader"] == "word-grid"
    assert [c["text"] for c in blocks(result, "table")[0]["header"]] == ["Name", "Qty"]
    assert "|Bolt|4|" in convert(path).splitlines()
    with pytest.raises(ConversionError, match="no pages"):
        parse(path, pages="1")
    with pytest.raises(ConversionError, match="reads PDFs"):
        parse(path, mode="tables")


# -- the page reader ------------------------------------------------------------------------------------------------

def test_tables_mode_gives_each_pages_text_lines_and_its_body_tables(tmp_path):
    result = parse(report(tmp_path), mode="tables")
    assert result["mode"] == "tables" and result["reader"] == "tables"
    assert [page["number"] for page in result["pages"]] == [1, 2]
    first = result["pages"][0]["blocks"]
    assert {b["type"] for b in first} == {"paragraph", "table"}
    table = [b for b in first if b["type"] == "table"][0]
    assert table["page"] == 1 and table["columns"] == ["Rank", "Name", "Score"]
    assert texts(table) == ROWS
    assert [c["text"] for c in table["header"]] == ["Rank", "Name", "Score"]
    lines = [b["text"] for b in first if b["type"] == "paragraph"]
    assert "Page 1/2" in " ".join(lines)
    assert not any(row[1] in lines for row in ROWS)            # the table's words are not repeated as lines


def test_tables_mode_markdown_marks_pages_and_writes_cell_tables(tmp_path):
    text = convert(report(tmp_path), mode="tables")
    lines = text.splitlines()
    assert lines.count("<!-- page 1 -->") == 1 and lines.count("<!-- page 2 -->") == 1
    assert "|Rank|Name|Score|" in lines and "|---|---|---|" in lines and "|2|Beta Two|9.8|" in lines
    assert lines.index("<!-- page 1 -->") < lines.index("|Rank|Name|Score|") < lines.index("<!-- page 2 -->")


def test_auto_reads_a_tagged_pdf_as_a_document_and_a_report_with_a_converter(tmp_path):
    pytest.importorskip("pdf_inspector")
    assert parse(tagged(tmp_path))["mode"] == "document"
    assert parse(report(tmp_path))["mode"] == "convert"
    assert convert(report(tmp_path)) == convert(report(tmp_path), mode="convert")


def test_auto_reads_a_report_page_by_page_when_pages_or_bands_are_asked_for(tmp_path):
    # The converters cannot choose pages or bands: the page reader can.
    assert parse(report(tmp_path), pages="2")["mode"] == "tables"
    assert parse(report(tmp_path), header_mm=10)["mode"] == "tables"


def test_auto_reads_a_report_page_by_page_when_no_converter_can(tmp_path, monkeypatch):
    import parseiropdf.api as api

    def fails(path):
        raise ConversionError(f"{path.name}: no converter")
    monkeypatch.setattr(api, "to_markdown", fails)
    assert parse(report(tmp_path))["mode"] == "tables"


def _lines(result) -> list[str]:
    return [b["text"] for page in result["pages"] for b in page["blocks"] if b["type"] == "paragraph"]


def test_the_page_reader_reads_two_columns_one_after_the_other(tmp_path):
    pdf = PdfSpec()
    page = pdf.page()
    page.text(60, 30, "A Study of Paired Columns", size=14)
    for i in range(12):
        page.text(20, 50 + i * 5, f"left text {i:02d} runs on to the edge")
        page.text(110, 50 + i * 5, f"right text {i:02d} runs on to the edge")
    page.text(100, 280, "7")
    lines = _lines(parse(_write(tmp_path, pdf.build()), mode="tables"))
    assert lines == (["A Study of Paired Columns"] + [f"left text {i:02d} runs on to the edge" for i in range(12)]
                     + [f"right text {i:02d} runs on to the edge" for i in range(12)] + ["7"])


def test_a_table_printed_as_text_leaves_no_gutter_between_its_columns():
    """A page in one column: a table printed as aligned text, its columns parted by a wide channel no row crosses,
    and a paragraph across the page. The table's halves are cells, not lines of text filling two columns: each row is
    read whole."""
    from parseiropdf.pdf.document import Box, Word, baseline_rows, reading_rows

    def word(text, x0, top, width):
        return Word(text, Box(x0, top, x0 + width, top + 3.5), "Helvetica", 10.0, False)

    words = []
    for i in range(8):
        top = 20 + 5 * i
        words += [word(f"Region{i}", 20, top, 18)] + [word(f"{i}.{k}%", x, top, 8) for k, x in
                                                       enumerate((45, 65, 85, 120, 140, 160))]
    for i in range(5):
        words += [word(f"w{i}{k}", 20 + 13.5 * k, 70 + 5 * i, 12) for k in range(11)]
    assert reading_rows(words) == baseline_rows(words)


def test_short_labels_with_their_values_far_right_stay_on_their_lines(tmp_path):
    pdf = PdfSpec()
    page = pdf.page()
    for i, (label, value) in enumerate([("Size", "a large frame of pine"), ("Colour", "a pale blue wash"),
                                        ("Weight", "four kilos when dry"), ("Finish", "oiled on every face")]):
        page.text(20, 50 + i * 5, label)
        page.text(110, 50 + i * 5, value)
    lines = _lines(parse(_write(tmp_path, pdf.build()), mode="tables"))
    assert "Size a large frame of pine" in lines and "Finish oiled on every face" in lines


def test_a_page_with_no_separator_lines_is_read_between_the_usual_places(tmp_path):
    result = parse(bare(tmp_path), mode="tables")
    [table] = blocks(result, "table")
    assert table["marks"] == ["body"] and texts(table) == ROWS


def test_where_the_body_starts_can_be_given(tmp_path):
    path = bare(tmp_path, top=22)
    assert blocks(parse(path, mode="tables"), "table") == []          # above the usual 35 mm: lines of text
    [table] = blocks(parse(path, mode="tables", header_mm=10), "table")
    assert texts(table) == ROWS
    text = convert(path, mode="tables", header_mm=10)
    assert "|Rank|Name|Score|" in text.splitlines()
    assert PageLayout(header_line_top=10).header_line_top == 10


def test_where_the_body_ends_can_be_given(tmp_path):
    path = bare(tmp_path, top=268)
    [cut] = blocks(parse(path, mode="tables"), "table")                # the usual body ends 20 mm above the bottom
    assert len(cut["rows"]) < len(ROWS)
    [whole] = blocks(parse(path, mode="tables", footer_mm=0), "table")
    assert texts(whole) == ROWS


def test_a_page_layout_states_where_separator_lines_lie():
    class Page:
        height = 297.0

    layout = PageLayout(header_line_top=30.0, footer_line_bottom=25.0)
    assert layout.expected(Page, "header_line") == 30.0 and layout.expected(Page, "footer_line") == 272.0
    assert PageLayout().expected(Page, "header_line") is None and PageLayout().expected(Page, "footer_line") is None
    assert PageLayout(footer_line_bottom=0).expected(Page, "footer_line") == 297.0


def test_a_page_with_no_text_layer_is_refused(tmp_path):
    pdf = PdfSpec()
    pdf.page().line(20, 100, 190)
    with pytest.raises(ConversionError, match="no text layer"):
        convert(_write(tmp_path, pdf.build()), mode="tables")


# -- pages, formats, errors --------------------------------------------------------------------------------------

def test_pages_choose_what_is_read_in_both_modes(tmp_path):
    path = two_pages(tmp_path)
    assert [p["number"] for p in parse(path)["pages"]] == [1, 2]
    second = parse(path, pages="2")
    assert [p["number"] for p in second["pages"]] == [2]
    assert [b["text"] for b in blocks(second, "paragraph")] == ["Second page text"]
    text = convert(path, pages=[2])
    assert "Second page text" in text and "First page text" not in text
    rep = report(tmp_path, pages=3)
    assert [p["number"] for p in parse(rep, pages="1,3")["pages"]] == [1, 3]
    assert "<!-- page 2 -->" not in convert(rep, pages="1,3")
    # A page number past the last page names nothing: no page is read, in either mode, and it is no error.
    assert parse(rep, pages="9")["pages"] == [] and convert(rep, pages="9") == ""
    assert parse(two_pages(tmp_path), pages="9")["pages"] == []


@pytest.mark.parametrize("spec, expected", [("1-3,7", [1, 2, 3, 7]), ("2", [2]), (" 4 - 5 , 4", [4, 5]), (None, None),
                                            ([3, 1, 3], [1, 3])])
def test_page_specs(spec, expected):
    assert parse_pages(spec) == expected


@pytest.mark.parametrize("spec", ["0", "3-1", "a", "1-", ",", "", [0]])
def test_bad_page_specs_are_refused(spec):
    with pytest.raises(ValueError):
        parse_pages(spec)


def test_json_text_is_the_result_as_data(tmp_path):
    path = report(tmp_path)
    text = convert(path, to="json")
    assert json.loads(text) == parse(path)
    assert text.endswith("\n")


def test_the_json_keeps_non_ascii_text_as_it_is(tmp_path):
    pdf = PdfSpec()
    pdf.page().text(20, 60, "Café crème", 10)
    path = _write(tmp_path, pdf.build())
    assert "Café crème" in convert(path, to="json") and "Café crème" in convert(path)


def test_bad_arguments_and_unreadable_files(tmp_path):
    path = tagged(tmp_path)
    with pytest.raises(ValueError, match="mode"):
        convert(path, mode="all")
    with pytest.raises(ValueError, match="to must"):
        convert(path, to="html")
    with pytest.raises(ConversionError, match="no such file"):
        convert(tmp_path / "missing.pdf")
    with pytest.raises(ConversionError, match="not a readable PDF"):
        convert(_write(tmp_path, b"not a pdf at all", "bad.pdf"), mode="tables")
    assert parseiropdf.__version__ == "0.2.0"


def test_a_pdf_with_another_name_is_still_read_page_by_page(tmp_path):
    path = report(tmp_path)
    renamed = path.with_suffix(".bin")
    path.rename(renamed)
    assert parse(renamed, mode="tables")["reader"] == "tables"
