"""The converters a file falls back on (ingestion/convert.py: to_markdown) and mode "convert"."""
import zipfile

import pytest

import parseiropdf.ingestion.convert as convert_module
from parseiropdf import ConversionError, convert, parse
from parseiropdf.cli import main
from parseiropdf.ingestion.convert import ImageOnlyPdfError, to_markdown
from tests.tagged_pdfgen import tagged_pdf


class _Fails:
    def convert(self, path):
        raise RuntimeError("no wheel for this platform")


class _Panics:
    def convert(self, path):
        raise _Panic("a panic crossing the extension boundary")


class _Panic(BaseException):
    """A Rust panic arrives as a BaseException, not an Exception."""


class _ImageOnly:
    def convert(self, path):
        raise ImageOnlyPdfError("scan.pdf: no extractable text")


class _Gives:
    def __init__(self, text):
        self.text = text

    def convert(self, path):
        class _Result:
            text_content = self.text
        return _Result()


def _pdf(tmp_path, data=b"%PDF-1.7"):
    path = tmp_path / "in.pdf"
    path.write_bytes(data)
    return path


def _markitdown(monkeypatch, converter):
    calls = []

    def made():
        calls.append(1)
        return converter
    monkeypatch.setattr(convert_module, "_markitdown_converter", made)
    return calls


def test_a_pdf_falls_back_to_markitdown_when_pdf_inspector_fails(tmp_path, monkeypatch):
    monkeypatch.setattr(convert_module, "PdfInspectorConverter", _Fails)
    _markitdown(monkeypatch, _Gives("# fallback"))
    assert to_markdown(_pdf(tmp_path)) == ("# fallback", "markitdown")


def test_a_panic_in_pdf_inspector_falls_back_too(tmp_path, monkeypatch):
    monkeypatch.setattr(convert_module, "PdfInspectorConverter", _Panics)
    _markitdown(monkeypatch, _Gives("# fallback"))
    assert to_markdown(_pdf(tmp_path))[1] == "markitdown"


def test_pdf_inspector_is_named_when_it_reads_the_file(tmp_path, monkeypatch):
    monkeypatch.setattr(convert_module, "PdfInspectorConverter", lambda: _Gives("# primary"))
    assert to_markdown(_pdf(tmp_path)) == ("# primary", "pdf-inspector")


def test_both_failing_is_one_error_naming_both(tmp_path, monkeypatch):
    monkeypatch.setattr(convert_module, "PdfInspectorConverter", _Fails)
    _markitdown(monkeypatch, _Fails())
    with pytest.raises(ConversionError, match="pdf-inspector failed .*markitdown"):
        to_markdown(_pdf(tmp_path))


def test_markitdown_handing_back_the_file_itself_is_no_conversion(tmp_path, monkeypatch):
    monkeypatch.setattr(convert_module, "PdfInspectorConverter", _Fails)
    _markitdown(monkeypatch, _Gives("%PDF-1.4 garbage"))
    with pytest.raises(ConversionError, match="own bytes"):
        to_markdown(_pdf(tmp_path))


def test_markitdown_finding_no_text_is_no_conversion(tmp_path, monkeypatch):
    monkeypatch.setattr(convert_module, "PdfInspectorConverter", _Fails)
    _markitdown(monkeypatch, _Gives("  \n"))
    with pytest.raises(ConversionError, match="no text"):
        to_markdown(_pdf(tmp_path))


def test_an_image_only_pdf_is_refused_without_the_fallback(tmp_path, monkeypatch):
    monkeypatch.setattr(convert_module, "PdfInspectorConverter", _ImageOnly)
    calls = _markitdown(monkeypatch, _Gives("page furniture"))
    with pytest.raises(ImageOnlyPdfError):
        to_markdown(_pdf(tmp_path))
    assert calls == []


def test_markdown_is_read_as_it_is_and_a_word_file_goes_to_markitdown(tmp_path, monkeypatch):
    md = tmp_path / "notes.md"
    md.write_text("# Notes\n", encoding="utf-8")
    assert to_markdown(md) == ("# Notes\n", "passthrough")
    _markitdown(monkeypatch, _Gives("# From Word"))
    docx = tmp_path / "in.docx"
    docx.write_bytes(b"PK")
    assert to_markdown(docx) == ("# From Word", "markitdown")


def test_convert_mode_reads_a_pdf_with_pdf_inspector(tmp_path):
    pytest.importorskip("pdf_inspector")
    path = _pdf(tmp_path, tagged_pdf(["A line of text", [["Name", "Qty"], ["Bolt", "4"]]]))
    result = parse(path, mode="convert")
    assert result["mode"] == "convert" and result["reader"] == "pdf-inspector"
    assert [page["number"] for page in result["pages"]] == [None]
    assert "Bolt" in convert(path, mode="convert")


def test_convert_mode_gives_the_converter_s_markdown_and_its_blocks(tmp_path, monkeypatch):
    monkeypatch.setattr(convert_module, "PdfInspectorConverter", lambda: _Gives("# Title\n\n|a|b|\n|---|---|\n|1|2|\n"))
    path = _pdf(tmp_path)
    assert convert(path, mode="convert") == "# Title\n\n|a|b|\n|---|---|\n|1|2|\n"
    blocks = parse(path, mode="convert")["pages"][0]["blocks"]
    assert blocks[0] == {"type": "heading", "level": 1, "text": "Title"}
    assert blocks[1]["type"] == "table" and blocks[1]["rows"] == [[{"text": "1"}, {"text": "2"}]]


def test_the_converters_do_not_choose_pages(tmp_path, monkeypatch):
    monkeypatch.setattr(convert_module, "PdfInspectorConverter", lambda: _Gives("text"))
    with pytest.raises(ConversionError, match="pages"):
        parse(_pdf(tmp_path), mode="convert", pages="1")


def test_auto_reads_a_word_file_its_grid_cannot_read_with_markitdown(tmp_path, monkeypatch):
    path = tmp_path / "in.docx"
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("word/other.xml", "<x/>")
    _markitdown(monkeypatch, _Gives("Plain words"))
    result = parse(path)
    assert result["mode"] == "convert" and result["reader"] == "markitdown"
    assert result["pages"][0]["blocks"] == [{"type": "paragraph", "text": "Plain words"}]


def test_a_file_whose_name_lies_is_refused_with_no_traceback(tmp_path, capsys):
    path = _pdf(tmp_path, b"just some text, not a PDF")
    with pytest.raises(ConversionError, match="not a readable PDF"):
        parse(path)
    assert main([str(path)]) == 1
    assert "parseiropdf:" in capsys.readouterr().err


# -- Files whose kind ParseiroPDF reads itself are never "read" as their own bytes ------------------------------------

@pytest.mark.parametrize("name", ["fake.docx", "fake.xlsx", "fake.xsd"])
def test_a_file_of_a_kind_it_reads_that_is_not_one_is_refused(tmp_path, name):
    path = tmp_path / name
    path.write_text("plain notes, not the file its name says\n", encoding="utf-8")
    with pytest.raises(ConversionError, match="own bytes"):
        parse(path)


def test_a_markdown_file_that_is_not_utf8_is_a_conversion_error(tmp_path, capsys):
    path = tmp_path / "latin.md"
    path.write_bytes("# Caf\xe9 notes\n".encode("latin-1"))
    with pytest.raises(ConversionError, match="not UTF-8"):
        parse(path)
    assert main([str(path)]) == 1 and "not UTF-8" in capsys.readouterr().err


def test_a_pdf_with_another_name_is_read_by_the_document_reader(tmp_path):
    from tests.ruled_pdfgen import ruled_pdf
    for name in ("parts.bin", "parts"):
        path = tmp_path / name
        path.write_bytes(ruled_pdf([[[["Item", "Count"], ["Bolt", "12"]]]]))
        result = parse(path, verify=True)
        assert result["reader"] == "ruled-grid" and result["verification"]["verified"] is True


@pytest.mark.parametrize("name, message", [
    ("parts.docx", "the document reader cannot read it as a Word file"),
    ("notes.txt", "the document reader reads PDF, Word (.docx), workbook (.xlsx), schema (.xsd) and Markdown"),
])
def test_document_mode_says_why_it_cannot_read_a_file_that_is_no_pdf(tmp_path, name, message):
    path = tmp_path / name
    path.write_text("plain notes\n", encoding="utf-8")
    with pytest.raises(ConversionError, match=message.replace("(", r"\(").replace(")", r"\)").replace(".", r"\.")):
        parse(path, mode="document")


def test_a_file_it_may_not_read_is_a_conversion_error(tmp_path, monkeypatch, capsys):
    from pathlib import Path
    path = tmp_path / "notes.md"
    path.write_text("# Notes\n", encoding="utf-8")
    real = Path.open

    def denied(self, *args, **kwargs):
        if self.name == "notes.md":
            raise PermissionError(13, "Permission denied")
        return real(self, *args, **kwargs)
    monkeypatch.setattr(Path, "open", denied)
    with pytest.raises(ConversionError, match="notes.md: cannot be read \\(Permission denied\\)"):
        parse(path)
    exit_status = main([str(path)])
    assert "cannot be read" in capsys.readouterr().err and exit_status == 1


def _scan(tmp_path, text_layer: bool):
    """A page that is one picture, as a scanner makes it; with `text_layer`, an earlier OCR pass's text drawn
    invisibly over it (text render mode 3), as archives publish old books."""
    from tests.tagged_pdfgen import IMAGE, write_pdf
    content = b"q 595 0 0 842 0 0 cm /Im0 Do Q"
    if text_layer:
        content += (b" BT /F1 12 Tf 3 Tr 72 760 Td (A page of old print read by an earlier pass) Tj"
                    b" 0 -16 Td (and a second line of it) Tj ET")
    path = tmp_path / "scan.pdf"
    path.write_bytes(write_pdf({
        1: b"<< /Type /Catalog /Pages 2 0 R >>", 2: b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        3: b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 5 0 R >>"
           b" /XObject << /Im0 6 0 R >> >> /Contents 4 0 R >>",
        4: b"<< /Length %d >>\nstream\n" % len(content) + content + b"\nendstream",
        5: b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>", 6: IMAGE}))
    return path


def test_a_scan_with_a_text_layer_pdf_inspector_leaves_out_goes_to_markitdown(tmp_path):
    pytest.importorskip("pdf_inspector")
    pytest.importorskip("markitdown")
    text, backend = to_markdown(_scan(tmp_path, text_layer=True))
    assert backend == "markitdown"
    assert "read by an earlier pass" in text


def test_a_scan_without_a_text_layer_is_still_refused(tmp_path):
    pytest.importorskip("pdf_inspector")
    with pytest.raises(ImageOnlyPdfError):
        to_markdown(_scan(tmp_path, text_layer=False))
