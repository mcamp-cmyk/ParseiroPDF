"""The document model (docmodel/model.py) and its Markdown (docmodel/render.py)."""
from parseiropdf.docmodel.model import (Cell, Document, Heading, Paragraph,
                                          Run, Table, row_page)
from parseiropdf.docmodel.render import render_lines, render_markdown


def _cell(*texts, **kw):
    return Cell([t if isinstance(t, Run) else Run(t) for t in texts], **kw)


def _doc(*blocks, artefacts=()):
    return Document(source="docs/x/doc.pdf", sha256="ab" * 32,
                    reader="test", blocks=list(blocks), artefacts=list(artefacts))


def test_render_shape():
    doc = _doc(Heading(3, [Run("2.1.5 Stock Values")]),
               Paragraph([Run("Remark")]),
               Table([[_cell("Type"), _cell("Code"), _cell("Seq")],
                      [_cell("a", col_span=2), _cell("c")],
                      [_cell("AX")],
                      [_cell("Value"), _cell("A|B"), _cell("")]]))
    assert render_markdown(doc).splitlines() == [
        "", "### 2.1.5 Stock Values", "Remark", "",
        "|Type|Code|Seq|", "|---|---|---|", "|a||c|", "|AX|||", "|Value|A\\|B||", ""]


def test_runs_carry_their_own_spacing():
    doc = _doc(Table([[_cell("KT@", "STOCK_UNI", "T ", "Code")]]))
    assert "|KT@STOCK_UNIT Code|" in render_markdown(doc).splitlines()


def test_deleted_text_is_dropped_or_struck():
    doc = _doc(Table([[_cell("Code"), _cell(Run("W(27)", "deleted"), Run("W(30)", "inserted"))]]))
    assert "|Code|W(30)|" in render_markdown(doc).splitlines()
    assert "|Code|~~W(27)~~ W(30)|" in render_markdown(doc, deleted="strike").splitlines()


def test_a_wholly_deleted_paragraph_is_not_an_empty_line():
    doc = _doc(Paragraph([Run("Removed section", "deleted")]), Paragraph([Run("Kept")]))
    assert [l for l in render_markdown(doc).splitlines() if l] == ["Kept"]
    assert "~~Removed section~~" in render_markdown(doc, deleted="strike")


def test_artefacts_are_never_rendered():
    doc = _doc(Paragraph([Run("Kept")]), artefacts=[Run("Page 1 of 9", "artefact")])
    assert "Page 1" not in render_markdown(doc)
    assert "Page 1" not in render_markdown(doc, deleted="strike")


def test_cell_text():
    cell = _cell(Run("W(27)", "deleted"), Run(" W(30)  with  gaps", "inserted"))
    assert cell.text() == "W(30) with gaps"
    assert cell.text(include_deleted=True) == "W(27) W(30) with gaps"


def test_a_cells_lines_can_be_kept_as_breaks():
    doc = _doc(Table([[_cell("Legend"), _cell("PND - Pending\nHLD - On hold")]]))
    assert "|Legend|PND - Pending HLD - On hold|" in render_markdown(doc).splitlines()
    assert "|Legend|PND - Pending<br>HLD - On hold|" in \
        render_markdown(doc, breaks=True).splitlines()


def test_a_row_s_anchor_carries_its_own_page():
    """A table drawn over two pages: each row's anchor names the page its
    cells are on, not the table's first page; a row with no page (a Word
    file's) keeps the table's."""
    table = Table([[_cell(Run("Code", page=3)), _cell(Run("Y", page=3))],
                   [_cell(Run("Name", page=4)), _cell(Run("N", page=4))],
                   [_cell(Run("Order")), _cell(Run("N"))]], page=3)
    assert [where["page"] for _, where in render_lines(_doc(table)) if where] == [3, 4, 3]
    # The first run with a page, in reading order: a continued cell has none.
    assert row_page([_cell(continued=True), _cell(Run("W(3)", page=5))], 4) == 5
    assert row_page([_cell(continued=True)], 4) == 4
