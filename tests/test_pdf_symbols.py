"""Icons set in a symbol font are read as the symbols they show.

Text extraction gives a Wingdings icon as a private-use character, the font's
own code plus U+F000; the same code is another icon in another symbol font.
"""
from __future__ import annotations

from parseiropdf.pdf.symbols import symbol_text


def test_a_wingdings_icon_is_the_symbol_it_shows():
    assert symbol_text("", "ABCDEE+Wingdings-Regular") == "■"
    assert symbol_text("", "Wingdings-Regular") == "●"
    assert symbol_text("", "Wingdings") == "✹"


def test_the_same_code_is_another_icon_in_another_symbol_font():
    assert symbol_text("", "ABCDEE+Wingdings3") == "▲"
    assert symbol_text("", "ABCDEE+Wingdings-Regular") == ""


def test_a_symbol_font_s_space_is_a_space():
    assert symbol_text("", "Wingdings-Regular") == "✹ "


def test_text_in_any_other_font_is_left_as_it_is():
    assert symbol_text("", "Arial-BoldMT") == ""
    assert symbol_text("n", "Wingdings-Regular") == "n"
