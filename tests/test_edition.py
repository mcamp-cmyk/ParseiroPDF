"""A document's title and edition, as its cover states them."""
import re

import pytest

from parseiropdf import parse
from parseiropdf.edition import edition_of, title_of
from tests.ruled_pdfgen import ruled_pdf
from tests.test_api import _write

_PARTS = [["Item", "Size", "Count"], ["Bolt", "M4", "12"]]


def _titled(data: bytes, title: str) -> bytes:
    """`data`, a PDF, with an incremental update giving it an Info dictionary with `title`."""
    size = int(re.search(rb"/Size (\d+)", data).group(1))
    prev = int(re.findall(rb"startxref\s+(\d+)", data)[-1])
    obj = b"%d 0 obj\n<< /Title (%s) >>\nendobj\n" % (size, title.encode())
    at, xref = len(data), len(data) + len(obj)
    return data + obj + (b"xref\n%d 1\n%010d 00000 n \ntrailer\n<< /Size %d /Root 1 0 R /Info %d 0 R /Prev %d >>\n"
                         b"startxref\n%d\n%%%%EOF\n" % (size, at, size + 1, size, prev, xref))


def test_the_title_is_the_pdfs_own_else_the_first_heading(tmp_path):
    titled = _write(tmp_path, _titled(ruled_pdf([[_PARTS]]), "Parts list"), "titled.pdf")
    assert title_of(titled, "# Something else\n") == "Parts list"
    plain = _write(tmp_path, ruled_pdf([[_PARTS]]), "plain.pdf")
    assert title_of(plain, "intro\n\n## The **parts** list\n\n# Later\n") == "The parts list"
    assert title_of(plain, "no heading\n") is None
    notes = tmp_path / "notes.md"
    notes.write_text("# Notes\n", encoding="utf-8")
    assert title_of(notes, "# Notes\n") == "Notes"


@pytest.mark.parametrize("text, edition", [
    ("Version 2.3\n", {"version": "2.3"}),
    ("|Version:|1.0.4|\n", {"version": "1.0.4"}),
    ("Release 3 Version 1.2\n", {"release": "3", "version": "1.2"}),
    ("Release 3 Version 2\n", {"release": "3", "version": "2"}),
    ("Version 2\n", {"version": "2"}),
    ("Built with Python version 3.11 and more\n", None),
    ("Needs Python version 3.11\nDocument Version 2.0\n", {"version": "2.0"}),
    ("we keep version 2 of the form\n", None),
    ("Issued 11 December 2031\n", {"date": "2031-12-11"}),
    ("issued on December 1, 2031 as Version 4.0\n", {"version": "4.0", "date": "2031-12-01"}),
    ("Plain text with 2 numbers, version unknown\n", None),
])
def test_the_edition_is_read_from_the_first_lines(text, edition):
    assert edition_of(text) == edition


def test_an_edition_past_the_first_200_lines_is_not_read():
    assert edition_of("line\n" * 200 + "Version 2.0\n") is None
    assert edition_of("line\n" * 199 + "Version 2.0\n") == {"version": "2.0"}


def test_the_json_gives_the_title_and_edition_when_found(tmp_path):
    path = _write(tmp_path, _titled(ruled_pdf([[_PARTS, [["Version 2.1", "5 May 2031"]]]]), "Parts list"))
    result = parse(path)
    assert (result["title"], result["edition"]) == ("Parts list", {"version": "2.1", "date": "2031-05-05"})
    bare = parse(_write(tmp_path, ruled_pdf([[_PARTS]]), "bare.pdf"))
    assert "title" not in bare and "edition" not in bare
