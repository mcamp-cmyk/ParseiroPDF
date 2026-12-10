"""PDFium's generated characters where the page draws no separator
(pdf/separators.py), read by both PDF readers on PDFs the test
generators draw, with invented content.

- Text drawn as images, its characters laid over them invisible (as some
  producers draw): runs whose images touch are one word, and a run's
  characters are placed where its image draws them.
- A word broken at its cell's edge with no hyphen and no space glyph: one
  word, decided from the line's geometry.

Beside each, the negative controls: what the page draws as a separator stays
one.
"""
from parseiropdf.docmodel.model import DELETED, INSERTED, KEPT, Table
from parseiropdf.ingestion.ruled_pdf import read_ruled_pdf
from parseiropdf.ingestion.tagged_pdf import read_tagged_pdf
from tests import tagged_pdfgen as gen
from tests.tagged_pdfgen import Run, tagged_pdf


def _write(tmp_path, data, name="doc.pdf"):
    path = tmp_path / name
    path.write_bytes(data)
    return path


def _rows(doc):
    return [[cell.text() for cell in row] for table in doc.tables() for row in table.rows]


def _tag_tree(tmp_path, data):
    return read_tagged_pdf(_write(tmp_path, data))


def _ruled_grid(tmp_path, data):
    return read_ruled_pdf(_write(tmp_path, data))


def _both(tmp_path, data):
    path = _write(tmp_path, data)
    return read_tagged_pdf(path), read_ruled_pdf(path)


def _outside(doc) -> list[str]:
    """The text a reading holds outside its tables."""
    return [b.text() for b in doc.blocks if not isinstance(b, Table) and hasattr(b, "text")]


# -- text drawn as images under invisible characters  ---------------------------

def _image_runs(**kw):
    return [Run("Pa", invisible=True, **kw), Run("lle", invisible=True, joined=True, **kw),
            Run("tRack", invisible=True, joined=True, **kw)]


def test_invisible_runs_over_touching_images_are_one_word_in_the_tag_tree(tmp_path):
    doc = _tag_tree(tmp_path, tagged_pdf([[["Component", "Opt", "Value"], ["Value", "Y", _image_runs()]]],
                                         ruled=True))
    assert _rows(doc)[1] == ["Value", "Y", "PalletRack"]


def test_invisible_runs_over_touching_images_are_one_word_in_the_ruled_grid(tmp_path):
    doc = _ruled_grid(tmp_path, tagged_pdf([[["Component", "Opt", "Value"], ["Value", "Y", _image_runs()]]],
                                           ruled=True))
    assert _rows(doc)[1] == ["Value", "Y", "PalletRack"]


def test_invisible_runs_whose_images_overlap_by_their_bleed_are_one_word(tmp_path):
    """Some producers' images reach some 5 pt past their words, over the next run."""
    tagged, ruled = _both(tmp_path, tagged_pdf([[["Component", "Value"], ["Value", _image_runs(bleed=5.0)]]],
                                               ruled=True))
    assert _rows(tagged)[1] == _rows(ruled)[1] == ["Value", "PalletRack"]


def test_invisible_runs_whose_images_stand_apart_stay_two_words(tmp_path):
    """A word space the page draws (the images do not touch)."""
    cell = [Run("PalletRack", invisible=True), Run("Code", invisible=True)]
    tagged, ruled = _both(tmp_path, tagged_pdf([[["Component", "Value"], ["Value", cell]]], ruled=True))
    assert _rows(tagged)[1] == _rows(ruled)[1] == ["Value", "PalletRack Code"]


def test_a_space_drawn_as_a_text_object_of_its_own_between_overlapping_images_stays_a_space(tmp_path):
    """Some producers write a space between two runs as a
    text object holding only the space. Their images overlap (they bleed
    further than a space is wide) and PDFium drops the space's character;
    the space object says the words are two."""
    cell = [Run("PalletRack", invisible=True, bleed=5.0),
            Run("Code", invisible=True, blank_before=True, bleed=5.0)]
    tagged, ruled = _both(tmp_path, tagged_pdf([[["Component", "Value"], ["Value", cell]]], ruled=True))
    assert _rows(tagged)[1] == _rows(ruled)[1] == ["Value", "PalletRack Code"]


def _past_the_border(dx: float):
    """A last column whose 'data' image ends 1 pt inside the table's right
    border, its invisible characters set `dx` right of the image . The
    column's header fits it."""
    width = gen.PAD + gen._width("the") + gen.RUN_GAP + gen._width("data") + gen.IMAGE_BLEED + 1.0
    cell = [Run("the", invisible=True), Run("data", invisible=True, text_dx=dx)]
    return tagged_pdf([[["Component", "Note"], ["Item", cell]]], ruled=True, widths=[100, width])


def test_invisible_characters_set_past_the_border_are_read_in_the_cell_their_image_is_in(tmp_path):
    doc = _ruled_grid(tmp_path, _past_the_border(16.0))
    assert _rows(doc)[1] == ["Item", "the data"]
    assert _outside(doc) == []


def test_the_tag_tree_reads_invisible_characters_by_their_tags_wherever_they_are_set(tmp_path):
    assert _rows(_tag_tree(tmp_path, _past_the_border(16.0)))[1] == ["Item", "the data"]


def test_an_invisible_word_whose_image_is_drawn_past_the_table_stays_outside_it(tmp_path):
    """What the page draws outside the table is not the cell's."""
    width = gen.PAD + gen._width("the") + 2.0
    cell = [Run("the", invisible=True), Run("data", invisible=True)]
    doc = _ruled_grid(tmp_path, tagged_pdf([[["Component", "Description"], ["Item", cell]]], ruled=True,
                                           widths=[100, width]))
    assert _rows(doc)[1] == ["Item", "the"]
    assert any("data" in text for text in _outside(doc))


def test_visible_runs_a_gap_apart_keep_pdfium_s_space(tmp_path):
    """Only text the page draws as images is read by its
    images; visible runs a gap apart are two words, as before."""
    tagged, ruled = _both(tmp_path, tagged_pdf([[["Component", "Value"], ["Value", ["AC", "GHJ"]]]],
                                               ruled=True))
    assert _rows(tagged)[1] == _rows(ruled)[1] == ["Value", "AC GHJ"]


# -- a word broken at a cell's edge, with no hyphen and no space glyph -----------------

def _wrapped(text, at, room, *, wrap_header=True, **kw):
    first = text[:at]
    return tagged_pdf([[["Component", "Value"], ["Code", Run(text, wrap_at=at, **kw)]]], ruled=True,
                      widths=[100, gen.fit(first, room)], wrap_header=wrap_header)


def test_a_code_wrapped_at_the_cell_s_edge_is_one_word_in_the_tag_tree(tmp_path):
    # 2 pt of room left, the next glyph (S) 6.7 pt wide: Word had to break.
    assert _rows(_tag_tree(tmp_path, _wrapped("PLANK_BOARDS", 11, 2.0)))[1] == ["Code", "PLANK_BOARDS"]


def test_a_code_wrapped_at_the_cell_s_edge_is_one_word_in_the_ruled_grid(tmp_path):
    from tests import ruled_pdfgen
    from tests.ruled_pdfgen import ruled_pdf

    rows = [["Component", "Value"], ["Code", Run("PLANK_BOARDS", wrap_at=11)]]
    doc = _ruled_grid(tmp_path, ruled_pdf([[rows]], widths=[100, ruled_pdfgen.fit("PLANK_BOARD", 2.0)]))
    assert _rows(doc)[1] == ["Code", "PLANK_BOARDS"]


def test_an_invisible_code_wrapped_at_the_cell_s_edge_is_one_word(tmp_path):
    """A code drawn as images: its narrower invisible characters leave room
    that the drawing does not; its image's edge is the line's."""
    run = Run("PRICE_BAND_SETS", wrap_at=14, invisible=True)
    data = tagged_pdf([[["Component", "Value"], ["Code", run]]], ruled=True,
                      widths=[100, gen.fit("PRICE_BAND_SET", 2.0 + gen.IMAGE_BLEED)])
    assert _rows(_tag_tree(tmp_path, data))[1] == ["Code", "PRICE_BAND_SETS"]


def test_a_code_wrapped_where_pdfium_generates_a_space_is_one_word(tmp_path):
    """On a page whose text PDFium does not take for horizontal lines it
    generates a space at the break, not a line break: the geometry decides."""
    tagged, ruled = _both(tmp_path, _wrapped("PLANK_BOARDS", 11, 2.0, wrap_header=False))
    assert _rows(tagged)[1] == _rows(ruled)[1] == ["Code", "PLANK_BOARDS"]


def test_a_struck_code_wrapped_at_the_cell_s_edge_is_one_struck_word(tmp_path):
    for doc in _both(tmp_path, _wrapped("PLANK_BOARDS", 11, 2.0, red=True)):
        runs = [(r.text, r.status) for r in doc.tables()[0].rows[1][1].runs if r.text.strip()]
        assert runs == [("PLANK_BOARDS", DELETED)]


def test_a_line_running_a_little_past_its_cell_s_inner_edge_is_still_filled(tmp_path):
    """Measured room a point under none (an image's bleed, a border's
    width) is still less than the next character."""
    tagged, ruled = _both(tmp_path, _wrapped("ABCDEFI", 6, -1.0))
    assert _rows(tagged)[1] == _rows(ruled)[1] == ["Code", "ABCDEFI"]


def test_a_line_running_past_its_cell_s_inner_edge_by_more_than_a_character_stays_apart(tmp_path):
    """A line wider than its cell's padding allows by
    more than the next character is not set as Word fills a line (a
    right-aligned number over another, a cell inside the cell)."""
    tagged, ruled = _both(tmp_path, _wrapped("ABCDEFI", 6, -3.8))     # the I is 2.8 pt wide
    assert _rows(tagged)[1] == _rows(ruled)[1] == ["Code", "ABCDEF I"]


def test_a_line_broken_where_there_is_room_left_stays_two_words(tmp_path):
    """Word broke the line at a space (24 pt of room is
    left), though no space glyph is drawn there: CHARACTERISTICS / Id."""
    tagged, ruled = _both(tmp_path, _wrapped("CHARACTERISTICS Id", 15, 24.0))
    assert _rows(tagged)[1] == _rows(ruled)[1] == ["Code", "CHARACTERISTICS Id"]


def test_a_code_and_a_word_broken_where_word_drew_no_space_stay_apart(tmp_path):
    """Word broke `CHARACTERISTICS Id` at its space with
    less room left than the next character, and drew no space: the geometry
    is a broken word's, but a code in capitals does not go on in small
    letters."""
    tagged, ruled = _both(tmp_path, _wrapped("CHARACTERISTICS Id", 15, 2.0))
    assert _rows(tagged)[1] == _rows(ruled)[1] == ["Code", "CHARACTERISTICS Id"]


def test_a_code_filling_its_cell_and_the_one_in_the_cell_below_stay_in_their_rows(tmp_path):
    """The next line is the next row's, in a cell of its
    own, though it starts at the same left edge one row lower."""
    rows = [["Component", "Value"], ["Code", "PLANK_BOARD"], ["Code", "S"]]
    tagged, ruled = _both(tmp_path, tagged_pdf([rows], ruled=True,
                                               widths=[100, gen.fit("PLANK_BOARD", 2.0)]))
    assert _rows(tagged)[1:] == _rows(ruled)[1:] == [["Code", "PLANK_BOARD"], ["Code", "S"]]


def test_a_code_filling_a_one_column_cell_and_the_one_in_the_cell_below_stay_in_their_rows(tmp_path):
    """The next line, on the same left edge one row
    lower, is in the next row's cell."""
    rows = [["Value"], ["PLANK_BOARD"], ["S"]]
    tagged, ruled = _both(tmp_path, tagged_pdf([rows], ruled=True, widths=[gen.fit("PLANK_BOARD", 2.0)]))
    assert _rows(tagged)[1:] == _rows(ruled)[1:] == [["PLANK_BOARD"], ["S"]]


def test_a_line_broken_at_a_space_drawn_as_a_text_object_of_its_own_stays_two_words(tmp_path):
    """Some producers draw the space Word broke a line at as
    a text object of its own at the line's end (PDFium drops its
    character)."""
    cell = [Run("CHARACTERISTICS", invisible=True), Run("ID", invisible=True, new_line=True, blank_before=True)]
    data = tagged_pdf([[["Component", "Value"], ["Code", cell]]], ruled=True,
                      widths=[100, gen.fit("CHARACTERISTICS", 2.0 + gen.IMAGE_BLEED)])
    tagged, ruled = _both(tmp_path, data)
    assert _rows(tagged)[1] == _rows(ruled)[1] == ["Code", "CHARACTERISTICS ID"]


def test_a_line_of_two_words_ending_where_the_next_character_would_not_fit_stays_apart(tmp_path):
    """Word breaks a word only where it is wider than the
    line; a line holding a space was broken at it (or, here, at its end)."""
    tagged, ruled = _both(tmp_path, _wrapped("BALE PLANK_BOARDS", 16, 2.0))
    assert _rows(tagged)[1] == _rows(ruled)[1] == ["Code", "BALE PLANK_BOARD S"]


def test_two_codes_on_two_lines_stay_two_items(tmp_path):
    """Two codes a cell lists one under the other."""
    tagged, ruled = _both(tmp_path, _wrapped("BALE PRICES", 4, 30.0))
    assert _rows(tagged)[1] == _rows(ruled)[1] == ["Code", "BALE PRICES"]


def test_a_glyph_gap_with_no_space_glyph_parts_words_solely_when_it_is_wide(tmp_path):
    """A gap a tab's width (6 pt), with no space glyph,
    parts two words; a kerning-size gap (0.5 pt) does not."""
    for gap, read in ((6.0, "Bin Code"), (0.5, "BinCode")):
        data = tagged_pdf([[["Component", "Value"], ["Code", Run("BinCode", gap=(3, gap))]]], ruled=True)
        tagged, ruled = _both(tmp_path, data)
        assert _rows(tagged)[1] == _rows(ruled)[1] == ["Code", read]


def test_a_line_ending_in_a_space_glyph_with_little_room_left_stays_two_words(tmp_path):
    """Word drew a space at the first line's end, so it
    broke the line at a space, though only 2 pt of room is left after the
    word and the next one would not fit."""
    run = Run("CHARACTERISTICS Id", wrap_at=16)        # the space drawn at the line's end
    data = tagged_pdf([[["Component", "Value"], ["Code", run]]], ruled=True,
                      widths=[100, gen.fit("CHARACTERISTICS", 2.0)])
    tagged, ruled = _both(tmp_path, data)
    assert _rows(tagged)[1] == _rows(ruled)[1] == ["Code", "CHARACTERISTICS Id"]


def test_a_line_ending_in_a_hyphen_is_left_to_the_hyphen_rule(tmp_path):
    """A hyphen at the line's end is hyphens.py's (here
    an automatic hyphen in a code: joined, the hyphen kept as layout)."""
    for doc in _both(tmp_path, _wrapped("HARBOR-TAGS", 7, 2.0)):
        assert [(r.text, r.status) for r in doc.tables()[0].rows[1][1].runs] == [
            ("HARBOR", KEPT), ("-", "artefact"), ("TAGS", KEPT)]


def test_a_struck_word_filling_the_line_and_an_inserted_one_below_stay_apart(tmp_path):
    """A deleted fragment filling its line, then an
    inserted one under it, keep their statuses and their separation ."""
    cell = [Run("PALLETS", red=True), Run("COUNT", green=True, new_line=True)]
    data = tagged_pdf([[["Component", "Value"], ["Code", cell]]], ruled=True,
                      widths=[100, gen.fit("PALLETS", 2.0)])
    for doc in _both(tmp_path, data):
        cell = doc.tables()[0].rows[1][1]
        assert [(r.text.strip(), r.status) for r in cell.runs if r.text.strip()] == [
            ("PALLETS", DELETED), ("COUNT", INSERTED)]
        assert cell.text(include_deleted=True).split() == ["PALLETS", "COUNT"]
