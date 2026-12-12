"""Icons set in a symbol font, read as the symbols they show.

A PDF that sets an icon in Wingdings carries the font's own code for it, and
text extraction gives that as a private-use character: the code plus U+F000
(Wingdings "n", 0x6E, comes out as U+F06E). Nothing shows it outside that
font, and the same code is another icon in another symbol font: 0x70 is the
triangle of Wingdings 3 and an outlined square in Wingdings. Reports use the
icons below (to mark a member of a group, or a break in a series); each was
checked against the page it is drawn on. A code not listed is left as
extracted.
"""
from __future__ import annotations
import re

_PRIVATE = 0xF000
_GLYPHS = {
    "Wingdings": {0x20: " ", 0x6C: "●", 0x6E: "■", 0x6F: "□", 0xAE: "✹", 0xFE: "☑"},
    "Wingdings3": {0x20: " ", 0x70: "▲"},
}
# "ABCDEE+Wingdings-Regular" -> "Wingdings"; "Wingdings 3,Bold" -> "Wingdings3".
_SUBSET = re.compile(r"^[A-Z]{6}\+")


def symbol_text(text: str, font: str) -> str:
    """`text`, set in `font`, with each icon of a known symbol font as the
    symbol it shows."""
    glyphs = _GLYPHS.get(re.split(r"[-,]", _SUBSET.sub("", font or ""))[0].replace(" ", ""))
    if not glyphs:
        return text
    return "".join(glyphs.get(ord(ch) - _PRIVATE, ch) for ch in text)


def symbol_char(cp: int, font: str) -> str:
    """The character PDFium reports as `cp`, in `font`: an icon of a known
    symbol font as the symbol it shows, anything else as it is."""
    ch = chr(cp)
    return symbol_text(ch, font) if _PRIVATE <= cp <= _PRIVATE + 0xFF else ch


def utf16_chars(codes: list[int]) -> list[str]:
    """The character at each of PDFium's positions, from its codes (FPDFText_GetUnicode). PDFium gives a character
    beyond the Basic Multilingual Plane (a mathematical letter, an emoji) as its two UTF-16 halves at two positions:
    the first position holds the character, the second "". A half without its partner is U+FFFD."""
    chars = []
    for i, cp in enumerate(codes):
        if 0xD800 <= cp <= 0xDBFF and i + 1 < len(codes) and 0xDC00 <= codes[i + 1] <= 0xDFFF:
            chars.append(chr(0x10000 + ((cp - 0xD800) << 10) + (codes[i + 1] - 0xDC00)))
        elif 0xDC00 <= cp <= 0xDFFF and i and 0xD800 <= codes[i - 1] <= 0xDBFF:
            chars.append("")
        else:
            chars.append("�" if 0xD800 <= cp <= 0xDFFF else chr(cp))
    return chars


def pdfium_font(textpage, index: int) -> str:
    """The name of the font PDFium reports for character `index`."""
    import ctypes
    import pypdfium2.raw as raw

    name = ctypes.create_string_buffer(128)
    flags = ctypes.c_int()
    raw.FPDFText_GetFontInfo(textpage.raw, index, name, len(name), flags)
    return name.value.decode("latin-1")
