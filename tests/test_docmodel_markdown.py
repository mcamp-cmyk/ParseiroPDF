"""Markdown read back into a document model (docmodel/markdown.py): what a converter wrote, as headings,
paragraphs and tables."""
import pytest

from parseiropdf.docmodel.markdown import read_markdown
from parseiropdf.docmodel.model import Heading, Paragraph, Table


def _shape(doc):
    out = []
    for block in doc.blocks:
        if isinstance(block, Table):
            out.append(("table", [[c.text() for c in row] for row in block.rows]))
        elif isinstance(block, Heading):
            out.append(("heading", block.level, block.text()))
        else:
            out.append(("paragraph", block.text()))
    return out


def test_headings_paragraphs_and_tables_in_order():
    doc = read_markdown("# Stock\n\nA short note.\n\n|Item|Qty|\n|---|---|\n|Bolt|4|\n\n## Notes\n",
                        source="stock.md", reader="markdown")
    assert _shape(doc) == [("heading", 1, "Stock"), ("paragraph", "A short note."),
                           ("table", [["Item", "Qty"], ["Bolt", "4"]]), ("heading", 2, "Notes")]
    assert doc.source == "stock.md" and doc.reader == "markdown"


def test_lines_of_one_paragraph_are_joined_and_a_blank_line_parts_them():
    doc = read_markdown("first line\nsecond line\n\nanother", source="x", reader="markdown")
    assert _shape(doc) == [("paragraph", "first line second line"), ("paragraph", "another")]


def test_a_cell_keeps_an_escaped_pipe_and_loses_inline_markup():
    doc = read_markdown("|**Name**|[the link](https://example.org)|\n|---|---|\n|a \\| b|*c*|",
                        source="x", reader="markdown")
    assert _shape(doc) == [("table", [["Name", "the link"], ["a | b", "c"]])]


def test_nothing_has_a_page():
    doc = read_markdown("# T\n\n|a|\n|---|\n|1|", source="x", reader="markdown")
    assert doc.blocks[1].page is None
    assert all(run.page is None for block in doc.blocks for run in getattr(block, "runs", []))


def test_a_fence_is_one_paragraph_and_never_a_heading_or_a_table():
    md = "# Notes\n\n```python\n# a comment\nx = 1 | 2\n```\n"
    assert _shape(read_markdown(md, source="n.md", reader="markdown")) == [
        ("heading", 1, "Notes"), ("paragraph", "```python # a comment x = 1 | 2 ```")]


def test_a_heading_ending_in_a_hash_keeps_it_and_a_closing_sequence_is_dropped():
    md = "# Learn C#\n## Parts ##\n"
    assert _shape(read_markdown(md, source="n.md", reader="markdown")) == [
        ("heading", 1, "Learn C#"), ("heading", 2, "Parts")]


@pytest.mark.parametrize("rule", ["|-|-|", "|:-|-:|", "| --- | --- "])
def test_a_short_or_open_delimiter_row_is_no_table_row(rule):
    md = f"|Item|Qty|\n{rule}\n|Bolt|4|\n"
    assert _shape(read_markdown(md, source="n.md", reader="markdown")) == [
        ("table", [["Item", "Qty"], ["Bolt", "4"]])]


def test_list_items_and_quoted_lines_are_paragraphs_of_their_own():
    md = "- item one\n- item two\n1. first\n> quoted\n"
    assert _shape(read_markdown(md, source="n.md", reader="markdown")) == [
        ("paragraph", "- item one"), ("paragraph", "- item two"), ("paragraph", "1. first"),
        ("paragraph", "> quoted")]


def test_a_markdown_file_gives_its_own_text_and_its_first_real_heading_as_title(tmp_path):
    from parseiropdf import convert, parse
    path = tmp_path / "notes.md"
    text = "```sh\n# not a title\n```\n\n# Shelf notes\n\n- item one\n- item two\n"
    path.write_text(text, encoding="utf-8")
    assert convert(path) == text
    result = parse(path)
    assert result["title"] == "Shelf notes"
    assert [b["text"] for b in result["pages"][0]["blocks"] if b["type"] == "paragraph"][1:] == [
        "- item one", "- item two"]
