"""Markdown read back into a document model (docmodel/markdown.py): what a converter wrote, as headings,
paragraphs and tables."""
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
