"""A character beyond the Basic Multilingual Plane (a mathematical italic letter, an emoji) comes from PDFium as two
UTF-16 halves at two character positions: the readers join them into the one character the page shows."""
import json

import pytest

import tests.ruled_pdfgen as ruled_gen
import tests.tagged_pdfgen as tagged_gen
from parseiropdf import parse
from parseiropdf.cli import main

THETA = "\U0001D703"        # MATHEMATICAL ITALIC SMALL THETA, drawn for the byte "~" below

# A ToUnicode map giving the byte "~" of Helvetica the character THETA, as a TeX font maps its letters.
_CMAP = (b"/CIDInit /ProcSet findresource begin 12 dict begin begincmap /CMapName /Wide def /CMapType 2 def\n"
         b"1 begincodespacerange <00> <FF> endcodespacerange\n"
         b"1 beginbfchar <7E> <D835DF03> endbfchar\n"
         b"endcmap CMapName currentdict /CMap defineresource pop end end")


@pytest.fixture
def wide_tilde(monkeypatch):
    """The generators' font 6 (Helvetica) draws "~" as THETA."""
    for module in (ruled_gen, tagged_gen):
        write = module.write_pdf

        def patched(objs, write=write, **kw):
            objs[6] = objs[6][:-2] + b" /ToUnicode 99 0 R >>"
            objs[99] = b"<< /Length %d >>\nstream\n" % len(_CMAP) + _CMAP + b"\nendstream"
            return write(objs, **kw)
        monkeypatch.setattr(module, "write_pdf", patched)


def _texts(result: dict) -> str:
    return json.dumps(result, ensure_ascii=False)


def test_a_ruled_table_reads_the_letter_as_one_character(tmp_path, wide_tilde):
    path = tmp_path / "ruled.pdf"
    path.write_bytes(ruled_gen.ruled_pdf([[[["Angle", "Unit"], ["~ value", "rad"]]]]))
    result = parse(path)
    assert result["reader"] == "ruled-grid"
    assert f"{THETA} value" in _texts(result)
    _texts(result).encode("utf-8")


def test_a_tagged_document_reads_the_letter_as_one_character(tmp_path, wide_tilde):
    path = tmp_path / "tagged.pdf"
    path.write_bytes(tagged_gen.tagged_pdf(["Angle ~ here", [["Name", "Qty"], ["~", "4"]]]))
    result = parse(path)
    assert result["reader"] == "tag-tree"
    assert f"Angle {THETA} here" in _texts(result)
    _texts(result).encode("utf-8")


def test_the_letter_is_accounted_for_once(tmp_path, wide_tilde):
    path = tmp_path / "tagged.pdf"
    path.write_bytes(tagged_gen.tagged_pdf(["Angle ~ here", [["Name", "Qty"], ["~", "4"]]]))
    verification = parse(path, verify=True, second_reader="none")["verification"]
    assert not [f for f in verification["flags"] if f["check"].startswith("accounting")]


def test_the_command_line_writes_the_letter(tmp_path, wide_tilde, capsysbinary):
    path = tmp_path / "ruled.pdf"
    path.write_bytes(ruled_gen.ruled_pdf([[[["Angle", "Unit"], ["~ value", "rad"]]]]))
    assert main([str(path)]) == 0
    assert f"{THETA} value".encode() in capsysbinary.readouterr().out


def test_utf16_halves_are_joined_and_a_lone_half_is_a_replacement_character():
    from parseiropdf.pdf.symbols import utf16_chars

    assert utf16_chars([0x61, 0xD835, 0xDF03, 0x62]) == ["a", THETA, "", "b"]
    assert utf16_chars([0xD835, 0x61]) == ["�", "a"]
    assert utf16_chars([0xDF03]) == ["�"]
