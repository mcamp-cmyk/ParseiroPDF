"""Sections: Markdown split at its headings, with a running page header left as text. Joining the sections' texts
gives the Markdown back exactly."""
from __future__ import annotations

from parseiropdf.sections import MAX_SECTION_CHARS, split_sections


def test_headings_start_sections_and_text_before_them_is_a_preamble():
    md = "intro line\n\n# One\nbody\n## Two\nmore\n"
    s = split_sections(md)
    assert [(x.level, x.heading) for x in s] == [(0, ""), (1, "One"), (2, "Two")]
    assert s[0].anchor == "preamble"
    assert s[1].text == "# One\nbody\n"


def test_a_document_starting_with_a_heading_has_no_empty_preamble():
    assert [x.level for x in split_sections("# A\nx\n")] == [1]


def test_blank_lines_before_the_first_heading_make_no_preamble():
    md = "\n\n# A\nx\n"
    s = split_sections(md)
    assert [x.heading for x in s] == ["A"] and "".join(x.text for x in s) == md


def test_a_hash_line_inside_a_code_fence_is_not_a_heading():
    md = "# Real\n```\n# not a heading\n```\n~~~~\n## nor this\n~~~~\n"
    assert [x.heading for x in split_sections(md)] == ["Real"]


def test_hashtags_and_closing_hashes():
    s = split_sections("#hashtag is text\n# Title ##\n# C#\n")
    assert [x.heading for x in s if x.level] == ["Title", "C#"]


def test_repeated_headings_get_unique_anchors():
    s = split_sections("# KX-2031-PLN-4.1 Draft\na\n# KX-2031-PLN-4.1 Draft\nb\n")
    assert [x.anchor for x in s] == ["kx-2031-pln-4-1-draft", "kx-2031-pln-4-1-draft-2"]


def test_an_oversized_section_is_split_into_parts_at_blank_lines():
    para = "word " * 400 + "\n\n"            # about 2 KB a paragraph
    md = "# Big\n" + para * 20                # about 40 KB under one heading
    s = split_sections(md)
    assert len(s) > 1
    assert all(len(x.text) <= MAX_SECTION_CHARS + len(para) for x in s)
    assert [x.part for x in s] == list(range(1, len(s) + 1))
    assert {x.heading for x in s} == {"Big"}
    assert s[1].anchor == "big-part-2"
    assert "".join(x.text for x in s) == md


def test_a_fence_is_never_split_even_when_oversized():
    fence = "```\n" + ("x\n\n" * (MAX_SECTION_CHARS // 2)) + "```\n"
    assert any(fence in x.text for x in split_sections("# Code\n" + fence))


def _paged(pages: int, header: str = "#### KX-2031-PLN-4.2 Draft") -> str:
    """A converted PDF: a real heading every other page, the running header on every page."""
    out = []
    for n in range(pages):
        out.append(f"{header}\n\ntext on page {n}\n\n")
        if n % 2 == 0:
            out.append(f"## Topic {n}\n\nbody {n}\n\n")
    return "".join(out)


def test_a_running_page_header_does_not_start_sections():
    md = _paged(30)
    s = split_sections(md)
    assert "KX-2031-PLN-4.2 Draft" not in {x.heading for x in s}
    assert [x.heading for x in s if x.level][:2] == ["Topic 0", "Topic 2"]
    assert "".join(x.text for x in s) == md          # still in the text


def test_a_heading_repeated_for_real_still_starts_sections():
    md = "".join(f"# Recipe {n}\n\ntext\n\n## Example\n\n<x/>\n\n" for n in range(18))
    assert sum(x.heading == "Example" for x in split_sections(md)) == 18


def test_a_short_document_never_loses_its_headings():
    assert [x.heading for x in split_sections("# A\nx\n# A\ny\n# B\nz\n")] == ["A", "A", "B"]


def test_a_date_repeated_on_every_page_is_a_running_header():
    md = _paged(30, header="##### 3 March 2031")
    assert "3 March 2031" not in {x.heading for x in split_sections(md)}


def test_heading_text_is_plain_but_keeps_underscores():
    s = split_sections("## <u>2.4</u> Linked **Papers**\n# STOCK_LEVEL `x`\n")
    assert [x.heading for x in s] == ["2.4 Linked Papers", "STOCK_LEVEL x"]
    assert s[0].anchor == "2-4-linked-papers"
