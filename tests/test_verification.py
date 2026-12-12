"""Verification: whether a document's reading was checked, stage by stage, and what is left open."""
import pytest

from parseiropdf import convert, parse
from parseiropdf.cli import main
from parseiropdf.docmodel import second_reading
from parseiropdf.docmodel.flags import Flag
from parseiropdf.docmodel.second_reading import SecondReaderUnavailable
from parseiropdf.verification import verdict
from tests.ruled_pdfgen import ruled_pdf
from tests.test_api import _write, docx, report

_PARTS = [["Item", "Size", "Count"], ["Bolt", "M4", "12"], ["Nut", "M4", "30"], ["Washer", "M5", "8"]]


def _ruled(tmp_path):
    return _write(tmp_path, ruled_pdf([[_PARTS]]))


def test_a_reading_both_readers_agree_on_is_verified(tmp_path):
    check = parse(_ruled(tmp_path), verify=True)["verification"]
    assert check["verified"] is True and check["reasons"] == []
    assert {name: stage["state"] for name, stage in check["stages"].items()} == {
        "accounting": "performed", "regions": "performed", "second-reading": "performed"}
    assert check["stages"]["second-reading"]["reader"]["name"] == "pdf-inspector"
    assert check["flags"] == check["unresolved"] == []


def test_without_verify_the_result_is_as_before(tmp_path):
    assert "verification" not in parse(_ruled(tmp_path))


def test_a_second_reading_turned_off_leaves_the_reading_unverified(tmp_path):
    check = parse(_ruled(tmp_path), verify=True, second_reader="none")["verification"]
    assert check["stages"]["second-reading"]["state"] == "skipped"
    assert check["verified"] is False
    assert check["reasons"] == ["second reading skipped: turned off (second reader: none)"]


def test_a_second_reader_that_fails_is_unavailable_and_a_flag(tmp_path, monkeypatch):
    def fails(*args, **kwargs):
        raise RuntimeError("the converter stopped")
    monkeypatch.setattr(second_reading, "secondary_for", fails)
    check = parse(_ruled(tmp_path), verify=True)["verification"]
    stage = check["stages"]["second-reading"]
    assert stage["state"] == "unavailable"
    assert stage["reasons"] == ["the second reader failed: the converter stopped"]
    assert [f["check"] for f in check["unresolved"]] == ["second-reading-unavailable"]
    assert check["verified"] is False


def test_a_second_reader_not_installed_is_unavailable(tmp_path, monkeypatch):
    def missing(*args, **kwargs):
        raise SecondReaderUnavailable("needs a package that is not installed")
    monkeypatch.setattr(second_reading, "secondary_for", missing)
    check = parse(_ruled(tmp_path), verify=True, second_reader="docling")["verification"]
    stage = check["stages"]["second-reading"]
    assert (stage["state"], stage["requested"]) == ("unavailable", "docling")
    assert stage["reasons"] == ["needs a package that is not installed"]
    assert check["verified"] is False


def test_docling_asked_for_where_it_is_not_installed_says_how_to_install_it(tmp_path):
    pytest.importorskip("pypdfium2")
    try:
        import docling  # noqa: F401
        pytest.skip("docling is installed")
    except ImportError:
        pass
    stage = parse(_ruled(tmp_path), verify=True, second_reader="docling")["verification"]["stages"]["second-reading"]
    assert stage["state"] == "unavailable" and "pip install 'parseiropdf[docling]'" in stage["reasons"][0]


def test_an_unknown_second_reader_is_refused(tmp_path):
    with pytest.raises(ValueError, match="second_reader"):
        parse(_ruled(tmp_path), verify=True, second_reader="other")


def test_a_word_grid_places_no_text_by_position_so_it_has_no_regions(tmp_path):
    check = parse(docx(tmp_path), verify=True)["verification"]
    assert check["stages"]["regions"]["state"] == "not-applicable"


def test_the_page_reader_has_no_verification(tmp_path):
    check = parse(report(tmp_path), mode="tables", verify=True)["verification"]
    assert check == {"verified": False, "stages": {}, "reasons": ["the tables reading has no verification"]}


def test_flag_pages_count_from_one():
    flag = Flag("region", "doc.pdf", 0, "text outside every table the page draws")
    out = verdict({"accounting": {"state": "performed", "reasons": [], "unchecked": [
        {"kind": "unread", "page": 2, "pages": 1, "rows": 3, "anchor": {}, "text": ""}]}},
        [flag], [flag], [], [])
    assert out["flags"][0]["page"] == out["unresolved"][0]["page"] == 1
    assert out["stages"]["accounting"]["unchecked"][0]["page"] == 3
    assert out["verified"] is False and out["reasons"] == ["1 unresolved flag (region 1)"]


def test_the_markdown_ends_with_whether_the_reading_is_verified(tmp_path):
    path = _ruled(tmp_path)
    assert convert(path, verify=True).endswith("\n<!-- verified -->\n")
    assert convert(path, verify=True, second_reader="none").endswith(
        "\n<!-- not verified: second reading skipped: turned off (second reader: none) -->\n")
    assert "<!--" not in convert(path)


def test_verify_on_the_command_line(tmp_path, capsys):
    path = _ruled(tmp_path)
    assert main([str(path), "--verify"]) == 0
    assert capsys.readouterr().out.endswith("<!-- verified -->\n")
    assert main([str(path), "--verify", "--second-reader", "none"]) == 0
    assert "<!-- not verified: second reading skipped" in capsys.readouterr().out
