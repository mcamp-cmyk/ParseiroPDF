"""Words Word broke over two lines with a hyphen (docmodel/hyphens.py)."""
from parseiropdf.docmodel.hyphens import LINE_HYPHEN, resolve_line_hyphens
from parseiropdf.docmodel.model import ARTEFACT, DELETED, Cell, Document, Paragraph, Run, Table
from parseiropdf.docmodel.render import render_markdown

H = LINE_HYPHEN


def _doc(*paragraphs, artefacts=()):
    blocks = [Paragraph([r if isinstance(r, Run) else Run(r) for r in (p if isinstance(p, list) else [p])])
              for p in paragraphs]
    doc = Document(source="doc.pdf", sha256="0" * 64, reader="test", blocks=blocks,
                   artefacts=list(artefacts))
    resolve_line_hyphens(doc)
    return doc


def _lines(doc, **kw):
    return [l for l in render_markdown(doc, **kw).splitlines() if l]


def test_a_code_broken_at_a_line_end_is_joined():
    doc = _doc("STOCK_SCHED" + H + "\nULE_UPDATE", "PARTIAL_SHIP" + H + " MENT_CURRENT")
    assert _lines(doc) == ["STOCK_SCHEDULE_UPDATE", "PARTIAL_SHIPMENT_CURRENT"]


def test_the_document_decides_between_a_compound_and_a_broken_word():
    assert _lines(_doc("the sub" + H + " total", "a sub-total"))[0] == "the sub-total"
    assert _lines(_doc("the sub" + H + " total", "a subtotal"))[0] == "the subtotal"


def test_with_no_evidence_a_compound_keeps_its_hyphen():
    doc = _doc("head-to" + H + " head", "Check" + H + " In", "LOT" + H + " 12", "18-year" + H + " old")
    assert _lines(doc) == ["head-to-head", "Check-In", "LOT-12", "18-year-old"]


def test_with_no_evidence_a_lowercase_word_is_joined():
    assert _lines(_doc("the com" + H + " panies"))[0] == "the companies"


def test_a_hyphen_across_runs_and_statuses():
    doc = _doc([Run("x "), Run("PARTIAL_SHIP" + H, DELETED), Run(" "), Run("MENT", DELETED)])
    assert _lines(doc) == ["x"]
    assert _lines(doc, deleted="strike") == ["x ~~PARTIAL_SHIPMENT~~"]


def test_a_hyphen_with_nothing_after_it_stays():
    assert _lines(_doc("open" + H))[0] == "open-"


def test_cells_and_artefacts():
    doc = Document(source="doc.pdf", sha256="0" * 64, reader="test",
                   blocks=[Table([[Cell([Run("Compil" + H + " ation")])]])],
                   artefacts=[Run("Ex" + H + " ample", ARTEFACT)])
    resolve_line_hyphens(doc)
    assert "|Compilation|" in render_markdown(doc).splitlines()
    assert H not in doc.artefacts[0].text and "-" in doc.artefacts[0].text
