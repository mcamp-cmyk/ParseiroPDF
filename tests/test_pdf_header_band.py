"""A header is what its band holds: the top line of a heading alone on its printed line inside the band.
Invented words, set with tests/pdfgen.py.

(a) `_header_block` reaches up over each bold line directly above it that lies under the border drawn above the
header's lines and within that border's run). Each condition is mutated in memory below and
caught by a case."""
from __future__ import annotations

import inspect

import pytest

from parseiropdf.pdf import body_table
from parseiropdf.pdf.body_table import read_body_tables
from parseiropdf.pdf.document import read_pdf
from tests.pdfgen import PdfSpec, report_page

ENDS = [18, 33, 110, 150, 175]
XS = (20, 35, 112, 152)
NAMES = ["Rank", "Name", "Entry", "Mark"]
ROWS = [["1", "Alpha Partner", "6.12", "9"], ["2", "Bravo Partner", "6.41", "8"]]


def _read(pdf: PdfSpec) -> list[tuple[list[str], list[list[str]], int]]:
    return [(t.columns, t.rows, t.unplaced) for t in read_body_tables(read_pdf(pdf.build()))]


def _page(pdf: PdfSpec):
    return report_page(pdf, body=False)


# -- (a) the top line ---------------------------------------------------------------------------------------------

def label_header(variant: str) -> PdfSpec:
    """A header drawn in a band (borders at 56 and 69 mm): one label on three lines, 3.5 mm apart, the other
    headings on the middle line, so that the label's top line stands alone on its printed line. `variant`: "band",
    as so; "above", the top line set over the band's top border; "plain", the top line in plain type; "short right"
    and "short left", the top border drawn so that its run ends short of the label's words, on either side; "none",
    no band drawn; "four", a label of four lines, its two upper lines alone."""
    pdf = PdfSpec()
    p = _page(pdf)
    ys, words = [57.5, 61.0, 64.5], ["Event", "Entry", "Points"]
    if variant == "above":
        ys = [52.5, 57.5, 61.0]
    if variant == "four":
        ys, words = [56.0, 59.5, 63.0, 66.5], ["Zone", "Event", "Entry", "Points"]
    mid = ys[2] if variant == "four" else ys[1]
    for x, name in ((20, "Rank"), (35, "Name"), (152, "Mark")):
        p.text(x, mid, name, 9, bold=True)
    for y, word in zip(ys, words):
        p.text(112, y, word, 9, bold=not (variant == "plain" and word == "Event"))
    for k, row in enumerate(ROWS):
        for x, cell in zip(XS, row):
            p.text(x, (74.0 if variant == "four" else 72.0) + 5.6 * k, cell, 9)
    top, bottom = (55.5, 71.0) if variant == "four" else (56.0, 69.0)
    if variant == "short right":
        p.pieces(top, [18, 33, 110, 118]).pieces(top, [150, 175]).pieces(bottom, ENDS)
    elif variant == "short left":
        p.pieces(top, [120, 150, 175]).pieces(bottom, ENDS)
    elif variant != "none":
        p.pieces(top, ENDS).pieces(bottom, ENDS)
    return pdf


AS_TODAY = (["Rank", "Name", "Entry Points", "Mark"], ROWS, 0)

TOP_LINE_CASES = [
    # (a): the label's top line, alone on its printed line inside the band, is read into the column's name
    ("a header in a drawn band", "band", (["Rank", "Name", "Event Entry Points", "Mark"], ROWS, 0)),
    ("each such line, not the first only", "four", (["Rank", "Name", "Zone Event Entry Points", "Mark"], ROWS, 0)),
    # the same line over the band's top border, in plain type, over a run that ends short of it, no band: as today
    ("set above the top border", "above", AS_TODAY),
    ("in plain type", "plain", AS_TODAY),
    ("beyond the border's run, on the right", "short right", AS_TODAY),
    ("beyond the border's run, on the left", "short left", AS_TODAY),
    ("a header with no band", "none", AS_TODAY),
]


@pytest.mark.parametrize("name, variant, read", TOP_LINE_CASES, ids=[c[0] for c in TOP_LINE_CASES])
def test_the_top_line_of_a_heading_in_a_drawn_band_is_in_its_header(name, variant, read):
    """The header block reaches up over each bold line directly above it that lies under
    the border drawn above the header's lines and within that border's run."""
    assert _read(label_header(variant)) == [read]


# -- each condition of the clause, mutated in memory --------------------------------------------------------------

CASES = [("top", v, r) for _, v, r in TOP_LINE_CASES]


def _readings() -> list:
    return [_read(label_header(v)) for _, v, _ in CASES]


def _mutated(name: str, old: str, new: str):
    source = inspect.getsource(getattr(body_table, name))
    assert old in source, old
    namespace = dict(vars(body_table))
    exec(source.replace(old, new, 1), namespace)
    return namespace[name]


# (function, old text, new text): a mutated rule reads one case other than it is asked to.
MUTATIONS = {
    # (a)
    "(a) the border's level is not asked": (
        "_reach_up", "min(w.box.top for w in lines[first - 1].words) >= top - SNAP", "True"),
    "(a) the border's level is turned": (
        "_reach_up", "min(w.box.top for w in lines[first - 1].words) >= top - SNAP",
        "min(w.box.top for w in lines[first - 1].words) <= top - SNAP"),
    "(a) the weight is not asked": ("_reach_up", "lines[first - 1].bold", "True"),
    "(a) the weight is turned": ("_reach_up", "lines[first - 1].bold", "not lines[first - 1].bold"),
    "(a) the border's stretch is not asked": (
        "_reach_up", "all(run[0] - SNAP <= w.box.x0 and w.box.x1 <= run[1] + SNAP for w in lines[first - 1].words)",
        "True"),
    "(a) the stretch's left end is not asked": ("_reach_up", "run[0] - SNAP <= w.box.x0 and ", ""),
    "(a) the stretch's right end is not asked": ("_reach_up", " and w.box.x1 <= run[1] + SNAP", ""),
    "(a) one line only": ("_reach_up", "while (", "if ("),
    "(a) the stretch of another border": ("_reach_up", "run = _band_run(page, top,", "run = _band_run(page, top + 99.0,"),
}


@pytest.mark.parametrize("name", sorted(MUTATIONS))
def test_each_condition_of_the_rule_is_caught_by_a_case(name, monkeypatch):
    function, old, new = MUTATIONS[name]
    monkeypatch.setattr(body_table, function, _mutated(function, old, new))
    asked = [read for _, _, read in CASES]
    assert _readings() != asked, f"{name}: no case reads differently"
