"""Character accounting (docmodel/accounting.py): every character the page holds is in the model, and the model
holds no character the page does not."""
import zipfile

from parseiropdf.docmodel.accounting import account_docx, account_pdf, model_runs
from parseiropdf.docmodel.flags import Flag
from parseiropdf.docmodel.model import Run, Table
from parseiropdf.ingestion.ruled_pdf import read_ruled_pdf
from parseiropdf.ingestion.tagged_pdf import read_tagged_pdf
from parseiropdf.ingestion.word_grid import read_docx
from tests.ruled_pdfgen import ruled_pdf
from tests.tagged_pdfgen import Run as DrawnRun, tagged_pdf


def _ruled(tmp_path):
    path = tmp_path / "ruled.pdf"
    path.write_bytes(ruled_pdf([[[["Item", "Qty"], ["Bolt", "4"], ["Washer", "12"]]]]))
    return path


def _first_table(doc) -> Table:
    return next(b for b in doc.blocks if isinstance(b, Table))


def test_a_whole_reading_accounts_for_every_character(tmp_path):
    path = _ruled(tmp_path)
    assert account_pdf(read_ruled_pdf(path), path) == []


def test_a_cell_the_reading_lost_is_a_flag_with_its_characters(tmp_path):
    path = _ruled(tmp_path)
    doc = read_ruled_pdf(path)
    _first_table(doc).rows[2][0].runs = []
    flags = account_pdf(doc, path)
    assert [(f.check, f.page, f.text) for f in flags] == [("accounting", 0, "Washer")]


def test_text_the_reading_invented_is_an_extra_flag(tmp_path):
    path = _ruled(tmp_path)
    doc = read_ruled_pdf(path)
    cell = _first_table(doc).rows[1][1]
    cell.runs = cell.runs + [Run("Z", page=0)]
    flags = account_pdf(doc, path)
    assert [(f.check, f.page, f.text) for f in flags] == [("accounting-extra", 0, "Z")]


def test_drawn_words_are_counted_by_their_actual_text(tmp_path):
    path = tmp_path / "drawn.pdf"
    path.write_bytes(tagged_pdf([[["Plain", DrawnRun("Outlined", drawn=True)]]]))
    doc = read_tagged_pdf(path)
    assert account_pdf(doc, path) == []
    for run in model_runs(doc):
        if run.actual:
            run.text = "Outline"
    assert [f.check for f in account_pdf(doc, path)] == ["accounting"]


def test_a_word_file_s_body_is_accounted_for(tmp_path):
    path = tmp_path / "in.docx"
    w = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
    cell = lambda t: f"<w:tc><w:p><w:r><w:t>{t}</w:t></w:r></w:p></w:tc>"  # noqa: E731
    table = "<w:tbl>" + "".join("<w:tr>" + "".join(cell(t) for t in row) + "</w:tr>"
                                for row in (["Name", "Qty"], ["Bolt", "4"])) + "</w:tbl>"
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("word/document.xml", f"<w:document {w}><w:body>{table}</w:body></w:document>")
    doc = read_docx(path)
    assert account_docx(doc, path) == []
    _first_table(doc).rows[1][0].runs = []
    assert [(f.check, f.text) for f in account_docx(doc, path)] == [("accounting", "Bolt")]


def test_a_flag_s_json_leaves_out_what_it_does_not_say():
    assert Flag("region", "a.pdf", 2, "text outside every table").to_json() == {
        "check": "region", "document": "a.pdf", "page": 2, "detail": "text outside every table"}
    assert Flag("accounting", "a.pdf", None, "lost").to_json()["page"] is None
