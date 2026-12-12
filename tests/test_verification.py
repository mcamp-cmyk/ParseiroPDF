"""Verification: whether a document's reading was checked, stage by stage, and what is left open."""
import pytest

from parseiropdf import convert, parse
from parseiropdf.cli import main
from parseiropdf.docmodel import second_reading
from parseiropdf.docmodel.flags import Flag
from parseiropdf.docmodel.second_reading import SecondReaderUnavailable
from parseiropdf.ingestion.convert import read_structured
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


# -- Corrections -------------------------------------------------------------------------------------------------------

def _fix(**kw):
    return {"id": "C-1", "anchor": {"page": 1, "table": 0, "row": 2, "cell": 2}, "fingerprint": "30",
            "action": "replace", "value": "36", **kw}


def test_a_correction_fixes_a_cell_and_the_markdown_shows_it(tmp_path):
    path = _ruled(tmp_path)
    result = parse(path, corrections=[_fix()])
    assert result["corrections"] == {"applied": ["C-1"], "stale": [], "refused": []}
    (table,) = result["pages"][0]["blocks"]
    assert table["index"] == 0 and [c["text"] for c in table["rows"][1]] == ["Nut", "M4", "36"]
    assert "|Nut|M4|36|" in convert(path, corrections=[_fix()])
    assert "corrections" not in parse(path)


def test_a_stale_correction_is_reported_and_the_others_applied(tmp_path):
    stale = _fix(id="C-2", anchor={"page": 1, "table": 0, "row": 3, "cell": 2}, fingerprint="80", value="9")
    out = parse(_ruled(tmp_path), corrections=[_fix(), stale])["corrections"]
    assert out["applied"] == ["C-1"] and out["refused"] == []
    assert [s["id"] for s in out["stale"]] == ["C-2"] and "or anywhere else in the document" in out["stale"][0]["detail"]


def test_two_corrections_of_one_cell_leave_the_reading_as_read(tmp_path):
    path = _ruled(tmp_path)
    result = parse(path, corrections=[_fix(), _fix(id="C-2", value="37")])
    assert result["corrections"]["applied"] == [] and [r["id"] for r in result["corrections"]["refused"]] == ["C-2"]
    assert result["pages"] == parse(path)["pages"]


def test_not_a_table_turns_a_table_into_paragraphs(tmp_path):
    fix = {"id": "C-1", "anchor": {"page": 1, "table": 0}, "fingerprint": "Item", "action": "not_a_table"}
    blocks = parse(_ruled(tmp_path), corrections=[fix])["pages"][0]["blocks"]
    assert [b["type"] for b in blocks] == ["paragraph"] * 4 and blocks[1]["text"] == "Bolt M4 12"


def test_the_page_reader_takes_no_corrections(tmp_path):
    out = parse(report(tmp_path), mode="tables", corrections=[_fix()])["corrections"]
    assert out == {"applied": [], "stale": [], "refused": [
        {"id": "C-1", "detail": "the tables reading takes no corrections"}]}


def _disagreeing(tmp_path, monkeypatch):
    """A ruled PDF whose second reading reads the Bolt's size as M5, not M4."""
    rows = [list(row) for row in _PARTS]
    rows[1][1] = "M5"
    other = _write(tmp_path, ruled_pdf([[rows]]), "other.pdf")
    monkeypatch.setattr(second_reading, "secondary_for", lambda path, doc, **kw: read_structured(other))
    return _ruled(tmp_path)


def test_an_accept_of_a_second_reading_flag_settles_it(tmp_path, monkeypatch):
    path = _disagreeing(tmp_path, monkeypatch)
    check = parse(path, verify=True)["verification"]
    assert [(f["check"], f["anchor"]) for f in check["unresolved"]] == [
        ("second-reading", {"table": 0, "row": 1, "cell": 1})]
    accept = {"id": "C-1", "anchor": {"page": 1, "table": 0, "row": 1, "cell": 1}, "fingerprint": "M4",
              "action": "accept", "check": "second-reading", "reason": "the page prints M4"}
    check = parse(path, verify=True, corrections=[accept])["verification"]
    assert check["verified"] is True and check["unresolved"] == []
    assert check["resolved"] == [{"flag": check["flags"][0], "by": [{"correction": "C-1", "how": "accept"}]}]
    assert check["flags"][0]["page"] == 1
    assert check["stages"]["corrections"] == {"state": "performed", "reasons": [], "unchecked": [], "entries": 1,
                                              "applied": 1}


def test_a_correction_settles_the_flag_on_its_cell_when_it_explains_it(tmp_path, monkeypatch):
    path = _disagreeing(tmp_path, monkeypatch)
    fix = {"id": "C-1", "anchor": {"page": 1, "table": 0, "row": 1, "cell": 1}, "fingerprint": "M4",
           "action": "replace", "value": "M5"}
    assert parse(path, verify=True, corrections=[fix])["verification"]["verified"] is False
    result = parse(path, verify=True, corrections=[{**fix, "explains": ["second-reading"]}])
    assert result["verification"]["verified"] is True
    assert result["pages"][0]["blocks"][0]["rows"][0][1]["text"] == "M5"


def test_a_stale_correction_leaves_the_reading_unverified(tmp_path):
    stale = _fix(fingerprint="80", value="9")
    check = parse(_ruled(tmp_path), verify=True, corrections=[stale])["verification"]
    assert check["stages"]["corrections"]["state"] == "partial"
    assert [f["check"] for f in check["unresolved"]] == ["correction-stale"] and check["verified"] is False


def test_corrections_on_the_command_line(tmp_path, capsys):
    path = _ruled(tmp_path)
    fixes = tmp_path / "fixes.yaml"
    fixes.write_text("- id: C-1\n  anchor: {page: 1, table: 0, row: 2, cell: 2}\n  fingerprint: '30'\n"
                     "  action: replace\n  value: '36'\n"
                     "- id: C-2\n  anchor: {page: 1, table: 0, row: 3, cell: 2}\n  fingerprint: '80'\n"
                     "  action: replace\n  value: '9'\n", encoding="utf-8")
    assert main([str(path), "--corrections", str(fixes)]) == 0
    out, err = capsys.readouterr()
    assert "|Nut|M4|36|" in out
    assert err.startswith("parseiropdf: correction C-2 is stale: correction C-2: '80' is no longer at its anchor")
    fixes.write_text("- id: C-1\n  anchor: {page: 1}\n", encoding="utf-8")
    with pytest.raises(SystemExit) as exit:
        main([str(path), "--corrections", str(fixes)])
    assert exit.value.code == 2 and "fixes.yaml: correction C-1: it has no fingerprint, action" in capsys.readouterr().err


# -- Sections ----------------------------------------------------------------------------------------------------------

def test_sections_are_given_in_the_json(tmp_path):
    notes = tmp_path / "notes.md"
    notes.write_text("Stock notes\n\n# Bolts\n\nCounted twice.\n\n## Sizes\n\nM4 and M5.\n", encoding="utf-8")
    sections = parse(notes, sections=True)["sections"]
    assert [(s["level"], s["heading"], s["anchor"], s["part"]) for s in sections] == [
        (0, "", "preamble", 1), (1, "Bolts", "bolts", 1), (2, "Sizes", "sizes", 1)]
    assert sections[1]["text"].startswith("# Bolts\n")
    assert "sections" not in parse(notes)


def test_sections_are_refused_in_markdown(tmp_path, capsys):
    path = _ruled(tmp_path)
    with pytest.raises(ValueError, match="sections"):
        convert(path, to="md", sections=True)
    assert '"sections"' in convert(path, to="json", sections=True)
    with pytest.raises(SystemExit) as exit:
        main([str(path), "--sections"])
    assert exit.value.code == 2 and "--sections" in capsys.readouterr().err
    assert main([str(path), "--sections", "--to", "json"]) == 0
