"""The Word table reader (ingestion/word_grid.py).

The .docx files are written here from WordprocessingML, so the table grid
is known exactly and no third-party writer decides it.
"""
import zipfile

from parseiropdf.ingestion.word_grid import docx_to_markdown

W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'


def _docx(tmp_path, body: str, styles: str = ""):
    path = tmp_path / "doc.docx"
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("[Content_Types].xml",
                   '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                   '<Default Extension="xml" ContentType="application/xml"/></Types>')
        z.writestr("word/document.xml", f"<w:document {W}><w:body>{body}</w:body></w:document>")
        if styles:
            z.writestr("word/styles.xml", f"<w:styles {W}>{styles}</w:styles>")
    return path


def _p(*runs: str) -> str:
    return "<w:p>" + "".join(r if r.startswith("<") else f"<w:r><w:t>{r}</w:t></w:r>" for r in runs) + "</w:p>"


def _tc(*content: str, pr: str = "") -> str:
    inner = "".join(c if c.startswith("<") else _p(c) for c in content) or "<w:p/>"
    return f"<w:tc>{'<w:tcPr>' + pr + '</w:tcPr>' if pr else ''}{inner}</w:tc>"


def _tbl(*rows) -> str:
    return "<w:tbl>" + "".join("<w:tr>" + "".join(r) + "</w:tr>" for r in rows) + "</w:tbl>"


def _run(text: str, rpr: str) -> str:
    return f"<w:r><w:rPr>{rpr}</w:rPr><w:t>{text}</w:t></w:r>"


def test_table_rows_become_markdown_rows(tmp_path):
    md = docx_to_markdown(_docx(tmp_path, _tbl([_tc("Component"), _tc("Opt")],
                                                [_tc("Code"), _tc("Y")])))
    assert md.splitlines()[1:4] == ["|Component|Opt|", "|---|---|", "|Code|Y|"]


def test_grid_span_is_followed_by_empty_cells(tmp_path):
    md = docx_to_markdown(_docx(tmp_path, _tbl(
        [_tc("x"), _tc("y"), _tc("z")],
        [_tc("a", pr='<w:gridSpan w:val="2"/>'), _tc("c")])))
    assert "|a||c|" in md.splitlines()


def test_vertical_merge_continuation_is_empty(tmp_path):
    md = docx_to_markdown(_docx(tmp_path, _tbl(
        [_tc("Type", pr='<w:vMerge w:val="restart"/>'), _tc("AX"), _tc("CRATE")],
        [_tc("Type", pr="<w:vMerge/>"), _tc("AX"), _tc("BALE")])))
    lines = md.splitlines()
    assert "|Type|AX|CRATE|" in lines
    assert "||AX|BALE|" in lines


def test_red_highlight_run_is_dropped(tmp_path):
    md = docx_to_markdown(_docx(tmp_path, _p(
        _run("W(27)", '<w:highlight w:val="red"/>'), _run("W(30)", '<w:highlight w:val="green"/>'))))
    assert md.strip() == "W(30)"


def test_red_shading_run_is_dropped(tmp_path):
    md = docx_to_markdown(_docx(tmp_path, _p(
        _run("Start", ""), _run(" (Deleted)", '<w:shd w:val="clear" w:fill="FF0000"/>'))))
    assert md.strip() == "Start"


def test_tracked_deletion_is_dropped(tmp_path):
    md = docx_to_markdown(_docx(tmp_path, _p(
        "Kept", '<w:del w:id="1" w:author="x"><w:r><w:delText>Gone</w:delText></w:r></w:del>',
        '<w:ins w:id="2" w:author="x"><w:r><w:t> New</w:t></w:r></w:ins>')))
    assert md.strip() == "Kept New"


def test_nested_table_rows_stay_inside_their_cell(tmp_path):
    inner = _tbl([_tc("AX")], [_tc("CRATE")])
    md = docx_to_markdown(_docx(tmp_path, _tbl([_tc("Type"), _tc("Code")],
                                               [_tc("Extension"), _tc(inner)])))
    rows = [l for l in md.splitlines() if l.startswith("|")]
    assert rows == ["|Type|Code|", "|---|---|", "|Extension|AX CRATE|"]


def test_pipe_in_cell_is_escaped(tmp_path):
    md = docx_to_markdown(_docx(tmp_path, _tbl([_tc("Value"), _tc("A|B")])))
    assert "|Value|A\\|B|" in md.splitlines()


def test_paragraphs_in_a_cell_are_joined_with_a_space(tmp_path):
    md = docx_to_markdown(_docx(tmp_path, _tbl([_tc("Value", _p("CHARACTERISTICS"), _p("Id"))])))
    assert "|Value CHARACTERISTICS Id|" in md.splitlines()


def test_body_order_and_headings_are_kept(tmp_path):
    styles = ('<w:style w:type="paragraph" w:styleId="Heading2"><w:name w:val="heading 2"/></w:style>')
    body = ('<w:p><w:pPr><w:pStyle w:val="Heading2"/></w:pPr><w:r><w:t>Garden furniture</w:t></w:r></w:p>'
            + _p("Aisle 4: garden tools, spades")
            + _tbl([_tc("Rank"), _tc("N")])
            + "<w:sdt><w:sdtContent>" + _p("Remark") + "</w:sdtContent></w:sdt>")
    lines = [l for l in docx_to_markdown(_docx(tmp_path, body, styles)).splitlines() if l]
    assert lines == ["## Garden furniture", "Aisle 4: garden tools, spades",
                     "|Rank|N|", "|---|---|", "Remark"]



# -- the document model ------------------------------------------------------

from parseiropdf.docmodel.model import DELETED, INSERTED, Table
from parseiropdf.ingestion.word_grid import read_docx

_MC = 'xmlns:mc="http://schemas.openxmlformats.org/markup-compatibility/2006"'


def _rows(doc):
    return [[c for c in row] for t in doc.tables() for row in t.rows]


def test_red_and_green_runs_are_kept_with_their_status(tmp_path):
    doc = read_docx(_docx(tmp_path, _tbl([_tc("Code"), _tc(_p(
        _run("W(27)", '<w:highlight w:val="red"/>'), _run("W(30)", '<w:highlight w:val="green"/>')))])))
    runs = _rows(doc)[0][1].runs
    assert [(r.text, r.status) for r in runs if r.text.strip()] == [("W(27)", DELETED), ("W(30)", INSERTED)]
    assert doc.reader == "word-grid"


def test_tracked_changes_are_kept_with_their_status(tmp_path):
    doc = read_docx(_docx(tmp_path, _p(
        "Kept", '<w:del w:id="1" w:author="x"><w:r><w:delText>Gone</w:delText></w:r></w:del>',
        '<w:ins w:id="2" w:author="x"><w:r><w:t> New</w:t></w:r></w:ins>')))
    runs = doc.blocks[0].runs
    assert [(r.text.strip(), r.status) for r in runs if r.text.strip()] == [
        ("Kept", "kept"), ("Gone", DELETED), ("New", INSERTED)]


def test_fallback_text_box_is_read_once(tmp_path):
    body = (f'<w:p><w:r><mc:AlternateContent {_MC}><mc:Choice Requires="wps"><w:drawing>'
            '<w:txbxContent><w:p><w:r><w:t>Boxed</w:t></w:r></w:p></w:txbxContent>'
            '</w:drawing></mc:Choice><mc:Fallback><w:pict><w:txbxContent><w:p><w:r><w:t>Boxed</w:t>'
            '</w:r></w:p></w:txbxContent></w:pict></mc:Fallback></mc:AlternateContent></w:r></w:p>')
    path = _docx(tmp_path, body)
    assert docx_to_markdown(path).strip() == "Boxed"


def test_grid_offsets_are_not_cells(tmp_path):
    """gridBefore/gridAfter indent a sub-table under its Chapter row; the
    same table exported to PDF has no cells for them."""
    row = ('<w:tr><w:trPr><w:gridBefore w:val="1"/><w:gridAfter w:val="1"/></w:trPr>'
           + _tc("Value") + _tc("Y") + "</w:tr>")
    md = docx_to_markdown(_docx(tmp_path, "<w:tbl>" + "<w:tr>" + "".join(_tc(c) for c in "abcd")
                                + "</w:tr>" + row + "</w:tbl>"))
    assert "|Value|Y|||" in md.splitlines()


def test_a_span_over_a_sliver_column_is_one_cell(tmp_path):
    """A table with a 13-twip sliver column at the left that one
    row skips (gridBefore) and the next spans (gridSpan 2). On the page both
    rows start at the same edge; the sliver is not a column of either."""
    grid = '<w:tblGrid><w:gridCol w:w="13"/><w:gridCol w:w="1906"/><w:gridCol w:w="611"/></w:tblGrid>'
    before = '<w:trPr><w:gridBefore w:val="1"/></w:trPr>'
    span = '<w:gridSpan w:val="2"/>'           # a backslash in an f-string needs Python 3.12
    body = (f"<w:tbl>{grid}<w:tr>{before}{_tc('BayPartName')}{_tc('Y')}</w:tr>"
            f"<w:tr>{_tc('DockName', pr=span)}{_tc('N')}</w:tr></w:tbl>")
    md = docx_to_markdown(_docx(tmp_path, body))
    assert md.splitlines()[1:4] == ["|BayPartName|Y|", "|---|---|", "|DockName|N|"]
