"""Reviewed corrections to a reading, one entry per cell (docmodel/corrections.py)."""
import copy

import pytest

from parseiropdf.docmodel.corrections import Correction, apply_corrections, load_corrections, resolve_flags
from parseiropdf.docmodel.flags import Flag
from parseiropdf.docmodel.model import Cell, Document, Paragraph, Run, Table

SOURCE = "parts.pdf"
ROWS = [["Item", "Size", "Count"],
        ["Bolt", "M4", "12"],
        ["Nut", "M4", "30"],
        ["Washer", "M5", "8"]]
NUT = {"table": 0, "row": 2, "cell": 0}
NUT_SIZE = {"table": 0, "row": 2, "cell": 1}
NUT_COUNT = {"table": 0, "row": 2, "cell": 2}
WASHER_COUNT = {"table": 0, "row": 3, "cell": 2}


def _doc(*tables):
    tables = tables or (ROWS,)
    blocks = [Paragraph([Run("Stock list", page=0)])]
    blocks += [Table([[Cell([Run(text, page=0)]) for text in row] for row in rows], page=0) for rows in tables]
    return Document(source=SOURCE, sha256="ab" * 32, reader="ruled-grid", blocks=blocks)


def _fix(**kw):
    base = dict(id="C-1", anchor=dict(NUT_COUNT), fingerprint="30", action="replace", value="36")
    base.update(kw)
    return Correction(**base)


def _accept(**kw):
    return _fix(**{"action": "accept", "check": "second-reading", "value": None, **kw})


def _flag(check, anchor, page=0, text=""):
    return Flag(check, SOURCE, page, f"a {check} flag", text, anchor)


def _resolution(flag, *by):
    return {"flag": flag.to_json(), "by": [{"correction": c, "how": how} for c, how in by]}


def _texts(doc, table=0):
    return [[c.text() for c in row] for row in doc.tables()[table].rows]


# -- Applying: an entry applies where its fingerprint is -----------------------------------------------------------

def test_a_replace_corrects_its_cell():
    doc = _doc()
    fix = _fix()
    applied, flags = apply_corrections(doc, [fix])
    assert applied == ["C-1"] and flags == []
    assert _texts(doc)[2] == ["Nut", "M4", "36"]
    assert fix.applied_at == NUT_COUNT


def test_an_entry_whose_cell_moved_is_re_anchored_by_its_fingerprint():
    doc = _doc()
    doc.tables()[0].rows.insert(2, [Cell([Run("Pin", page=1)]), Cell([Run("M2", page=1)]), Cell([Run("5", page=1)])])
    for cell in doc.tables()[0].rows[3]:
        cell.runs[0].page = 1
    fix = _fix()
    applied, flags = apply_corrections(doc, [fix])
    assert applied == ["C-1"] and flags == []
    assert _texts(doc)[3] == ["Nut", "M4", "36"]
    assert fix.applied_at == {"page": 1, "table": 0, "row": 3, "cell": 2}


def test_a_fingerprint_of_several_cells_names_a_row_whose_first_cell_is_common():
    doc = _doc()
    fix = _fix(anchor={"table": 0, "row": 9, "cell": 1}, fingerprint=["M4", "30"], value="M6")
    applied, flags = apply_corrections(doc, [fix])
    assert applied == ["C-1"] and _texts(doc)[2] == ["Nut", "M6", "30"]
    two = _fix(anchor={"table": 0, "row": 9, "cell": 1}, fingerprint="M4", value="M6")
    applied, flags = apply_corrections(_doc(), [two])
    assert applied == [] and [f.check for f in flags] == ["correction-stale"]
    assert "2 places hold it (table 0, row 1, cell 1; table 0, row 2, cell 1)" in flags[0].detail


def test_a_stale_entry_alone_is_skipped_and_flagged():
    doc = _doc()
    stale = _fix(id="C-2", anchor=dict(WASHER_COUNT), fingerprint="80", value="9")
    applied, flags = apply_corrections(doc, [_fix(), stale])
    assert applied == ["C-1"] and stale.applied_at == {}
    assert [(f.check, f.anchor) for f in flags] == [("correction-stale", {"correction": "C-2"})]
    assert "(it reads '8') or anywhere else in the document" in flags[0].detail


def test_an_entry_on_an_empty_cell_is_never_re_anchored():
    fill = _fix(anchor={"table": 0, "row": 1, "cell": 1}, fingerprint="", value="4")
    doc = _doc([["Item", "Count"], ["Bolt", ""]])
    assert apply_corrections(doc, [fill])[0] == ["C-1"] and _texts(doc)[1] == ["Bolt", "4"]
    doc = _doc([["Item", "Count"], ["Pin", "2"], ["Bolt", ""]])
    applied, flags = apply_corrections(doc, [fill])
    assert applied == [] and [f.check for f in flags] == ["correction-stale"]


def test_not_a_table_turns_its_rows_into_paragraphs():
    doc = _doc([["Contents", "Page"], ["Parts", "2"]], ROWS)
    applied, _ = apply_corrections(doc, [_fix(anchor={"table": 0}, fingerprint="Contents", action="not_a_table",
                                              value=None)])
    assert applied == ["C-1"] and len(doc.tables()) == 1
    assert [b.text() for b in doc.blocks if isinstance(b, Paragraph)] == ["Stock list", "Contents Page", "Parts 2"]


def test_a_move_puts_its_text_beside_its_cell():
    doc = _doc()
    applied, _ = apply_corrections(doc, [_fix(action="move", value={"cell": 1})])
    assert applied == ["C-1"] and _texts(doc)[2] == ["Nut", "M4 30", ""]


def test_anchors_after_a_removed_table_keep_their_numbers_as_read():
    doc = _doc([["Contents", "Page"]], ROWS)
    removal = _fix(id="C-1", anchor={"table": 0}, fingerprint="Contents", action="not_a_table", value=None)
    fix = _fix(id="C-2", anchor={"table": 1, "row": 2, "cell": 2})
    applied, flags = apply_corrections(doc, [removal, fix])
    assert applied == ["C-1", "C-2"] and flags == [] and _texts(doc)[2] == ["Nut", "M4", "36"]


# -- A document's entries are one batch: one refused, none applied -------------------------------------------------

REFUSED = {
    "a replacement by the cell's own text": dict(value="30"),
    "an anchor counted below zero": dict(anchor={"table": 0, "row": -1, "cell": 2}),
    "an anchor on a row and no cell": dict(anchor={"table": 0, "row": 2}),
    "a move beyond its row": dict(action="move", value={"cell": 7}),
    "a move beyond its table": dict(action="move", value={"row": 9, "cell": 0}),
    "a move onto itself": dict(action="move", value={"row": 2, "cell": 2}),
    "an accept with a value": dict(action="accept", check="second-reading", value="36"),
    "an accept naming no check": dict(action="accept", value=None),
    "an accept of a check that is not run": dict(action="accept", check="spelling", value=None),
    "an accept of a second reading that never ran": dict(action="accept", check="second-reading-unavailable",
                                                         value=None),
    "a correction naming a check": dict(check="second-reading"),
    "a correction explaining a flag on no cell": dict(explains=["region"]),
    "not_a_table on a cell": dict(action="not_a_table", value=None),
}


@pytest.mark.parametrize("bad", REFUSED.values(), ids=REFUSED.keys())
def test_a_refused_entry_leaves_its_whole_batch_unapplied(bad):
    doc = _doc()
    before = doc.to_json()
    good = _fix(id="C-0", anchor=dict(WASHER_COUNT), fingerprint="8", value="9")
    applied, flags = apply_corrections(doc, [good, _fix(**bad)])
    assert applied == [] and doc.to_json() == before and good.applied_at == {}
    assert flags and {f.check for f in flags} == {"correction-invalid"}
    assert all(f.anchor == {"correction": "C-1"} and f.detail.startswith("correction C-1: ")
               and f.detail.endswith("no correction is applied until it is settled") for f in flags)


def test_two_corrections_of_one_cell_are_refused():
    doc = _doc()
    applied, flags = apply_corrections(doc, [_fix(), _fix(id="C-2", value="37")])
    assert applied == [] and _texts(doc)[2] == ["Nut", "M4", "30"]
    assert [f.check for f in flags] == ["correction-conflict"]
    assert "correction C-1 also changes table 0, row 2, cell 2" in flags[0].detail


def test_a_table_removed_and_a_cell_of_it_corrected_are_refused():
    removal = _fix(id="C-2", anchor={"table": 0}, fingerprint="Item", action="not_a_table", value=None)
    applied, flags = apply_corrections(_doc(), [_fix(), removal])
    assert applied == [] and [f.check for f in flags] == ["correction-conflict"]
    assert "correction C-2 removes table 0 (not_a_table) and correction C-1 changes table 0, row 2, cell 2" \
        in flags[0].detail


def test_an_accept_of_rows_the_second_reading_never_compared_is_refused():
    unchecked = [{"kind": "missing", "page": 0, "rows": 2, "anchor": {"table": 0, "row": 1}, "text": "Bolt"}]
    applied, flags = apply_corrections(_doc(), [_accept(check="second-reading-missing", anchor=dict(NUT),
                                                        fingerprint="Nut")], unchecked)
    assert applied == [] and [f.check for f in flags] == ["correction-invalid"]
    assert "the second reading never compared table 0, row 1 and the 1 rows after it" in flags[0].detail


# -- What settles a flag ---------------------------------------------------------------------------------------------

def test_an_accept_settles_its_check_at_its_place_only():
    mine = _flag("second-reading", dict(NUT_COUNT))
    others = [_flag("second-reading-merged", dict(NUT_COUNT)), _flag("second-reading", dict(NUT_SIZE)),
              _flag("second-reading", dict(WASHER_COUNT)), _flag("second-reading", {}, text="30")]
    unresolved, notes, resolved = resolve_flags([mine, *others], [_accept()], ["C-1"])
    assert unresolved == others and notes == [] and resolved == [_resolution(mine, ("C-1", "accept"))]


def test_a_flag_on_no_cell_is_settled_only_by_a_page_accept_of_its_check_and_text():
    flag = Flag("accounting", SOURCE, 2, "characters the reading lacks", "DRAFT")
    other = Flag("accounting", SOURCE, 2, "characters the reading lacks", "DRAFT 2")
    accept = _accept(check="accounting", anchor={"page": 2}, fingerprint="DRAFT")
    assert resolve_flags([flag, other], [accept], ["C-1"])[0] == [other]


def test_an_accept_that_settles_nothing_is_noted():
    _, notes, _ = resolve_flags([], [_accept()], ["C-1"])
    assert [(n.check, n.anchor) for n in notes] == [("correction-unused", {"correction": "C-1"})]
    assert resolve_flags([], [_accept()], []) == ([], [], [])


def test_a_correction_settles_a_flag_on_its_cell_only_when_it_explains_it():
    disagreement = _flag("second-reading", dict(NUT_COUNT), text="30")
    assert resolve_flags([disagreement], [_fix()], ["C-1"])[0] == [disagreement]
    told = _fix(explains=["second-reading"])
    assert resolve_flags([disagreement], [told], ["C-1"]) == ([], [], [_resolution(disagreement, ("C-1", "explains"))])
    other_cell = _flag("second-reading", dict(NUT_SIZE))
    unresolved, notes, _ = resolve_flags([other_cell], [told], ["C-1"])
    assert unresolved == [other_cell]
    assert [n.detail for n in notes] == ["correction C-1 explains a second-reading flag this reading does not "
                                         "raise where it corrects"]


def test_an_accept_of_rows_only_the_other_reading_has_names_them():
    first = _flag("second-reading-missing", {"table": 0, "row": 2, "secondary": {"table": 5, "row": 0}})
    own = _flag("second-reading-missing", {"table": 0, "row": 2})
    names = _accept(check="second-reading-missing", anchor={**NUT, "secondary": {"table": 5, "row": 0}},
                    fingerprint="Nut")
    assert resolve_flags([first, own], [names], ["C-1"])[0] == [own]


# -- The file ----------------------------------------------------------------------------------------------------------

def test_a_corrections_file_is_a_list_or_a_mapping_with_a_list(tmp_path):
    entry = ("  - id: C-1\n    anchor: {page: 1, table: 0, row: 2, cell: 2}\n    fingerprint: '30'\n"
             "    action: replace\n    value: '36'\n    explains: [second-reading]\n    reason: counted again\n")
    for text in (entry, "corrections:\n" + entry):
        path = tmp_path / "fixes.yaml"
        path.write_text(text, encoding="utf-8")
        (c,) = load_corrections(path)
        assert (c.id, c.anchor, c.value, c.explains) == ("C-1", {"page": 0, "table": 0, "row": 2, "cell": 2}, "36",
                                                         ["second-reading"])
    (c,) = load_corrections([{"id": "C-1", "anchor": {"page": 1}, "fingerprint": "DRAFT", "action": "accept",
                              "check": "accounting"}])
    assert c.anchor == {"page": 0}


def _file(tmp_path, text):
    path = tmp_path / "fixes.yaml"
    path.write_text(text, encoding="utf-8")
    return path


def test_a_file_with_a_malformed_entry_is_refused_naming_the_file_and_the_entry(tmp_path):
    good = {"id": "C-1", "anchor": "{page: 1, table: 0, row: 2, cell: 2}", "fingerprint": "'30'",
            "action": "replace", "value": "'36'"}
    cases = [
        ({"valeu": "'36'"}, "C-1: unknown field valeu"),
        ({"value": "36"}, "C-1: the value reads as int 36 in YAML, not as text: quote it"),
        ({"fingerprint": "30"}, "C-1: the fingerprint reads as int 30 in YAML, not as text: quote it"),
        ({"anchor": "{page: 0, table: 0, row: 2, cell: 2}"}, "C-1: the anchor's page is 0, not a page counted from 1"),
        ({"anchor": "{page: 1, table: 0, row: 2, column: 2}"}, "C-1: the anchor has column"),
        ({"action": "set"}, "C-1: unknown action 'set'"),
        ({"explains": "second-reading"}, "C-1: explains is a list of checks"),
    ]
    for fields, message in cases:
        entry = {**good, **fields}
        path = _file(tmp_path, "- " + "\n  ".join(f"{k}: {v}" for k, v in entry.items()) + "\n")
        with pytest.raises(ValueError, match=f"fixes.yaml: correction {message}"):
            load_corrections(path)
    for text, message in (("- [not, a, mapping]\n", "entry 1 is not a mapping of fields"),
                          ("- id: C-1\n  action: accept\n", "correction C-1: it has no anchor, fingerprint"),
                          ("- {id: null, anchor: {page: 1}, fingerprint: x, action: accept, check: region}\n",
                           "entry 1: it has no id"),
                          ("corrections: {id: C-1}\n", "the corrections are a list of entries"),
                          ("- id: C-1\n  anchor: {page: 1\n", "not YAML"),
                          ("- {id: C-1, anchor: {page: 1}, fingerprint: x, action: accept, check: region}\n"
                           "- {id: C-1, anchor: {page: 2}, fingerprint: y, action: accept, check: region}\n",
                           "correction C-1: two entries have this id")):
        with pytest.raises(ValueError, match=f"fixes.yaml: {message}"):
            load_corrections(_file(tmp_path, text))
    with pytest.raises(ValueError, match="no such file"):
        load_corrections(tmp_path / "missing.yaml")


def test_an_accept_of_a_second_reading_that_never_ran_says_what_settles_it():
    with pytest.raises(ValueError, match="the second reader did not run, so nothing was compared"):
        load_corrections([{"id": "C-1", "anchor": {"page": None}, "fingerprint": "x", "action": "accept",
                           "check": "second-reading-unavailable"}])


def test_entries_given_as_data_are_checked_as_a_file_is():
    with pytest.raises(ValueError, match="correction C-1: it has no fingerprint"):
        load_corrections([{"id": "C-1", "anchor": {"page": 1}, "action": "accept", "check": "region"}])
    entries = [{"id": "C-1", "anchor": {"page": 1, "table": 0, "row": 2, "cell": 2}, "fingerprint": "30",
                "action": "replace", "value": "36"}]
    kept = copy.deepcopy(entries)
    load_corrections(entries)
    assert entries == kept


def test_a_mapping_with_no_corrections_list_is_refused(tmp_path):
    for text in ("id: C-1\nanchor: {page: 1}\nfingerprint: x\naction: accept\ncheck: region\n",
                 "fixes:\n  - id: C-1\n"):
        with pytest.raises(ValueError, match="fixes.yaml: the corrections are a list of entries, or a mapping whose "
                                             "`corrections` is one"):
            load_corrections(_file(tmp_path, text))
