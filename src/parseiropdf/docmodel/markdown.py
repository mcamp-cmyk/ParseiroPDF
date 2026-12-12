"""Markdown read back into a document model: what a converter (pdf-inspector, markitdown) or a Markdown file says,
as headings, paragraphs and tables. A converter does not say where a page ends: nothing read here has a page."""
from __future__ import annotations

import re

from .model import Cell, Document, Heading, Paragraph, Run, Table

_HEADING = re.compile(r"^ {0,3}(#{1,6})[ \t]+(.*?)[ \t#]*$")
_CELL_SPLIT = re.compile(r"(?<!\\)\|")
_RULE = re.compile(r"^\|(?:\s*:?-{3,}:?\s*\|)+\s*$")
_STRONG = re.compile(r"\*\*(.+?)\*\*")
_LINK = re.compile(r"\[([^\]]*)\]\([^)]*\)")
_EMPHASIS = re.compile(r"(?<![*\w])\*(?!\s)(.+?)(?<!\s)\*(?![*\w])")
_ESCAPE = re.compile(r"\\([\\`*_{}\[\]()#+\-.!|~<>])")


def plain(text: str) -> str:
    """A Markdown cell or line as its text: links, bold and emphasis reduced to their words, escapes undone."""
    text = _LINK.sub(r"\1", text)
    text = _STRONG.sub(r"\1", text)
    text = _EMPHASIS.sub(r"\1", text)
    return _ESCAPE.sub(r"\1", text).strip()


def table_cells(line: str) -> list[str]:
    """The cells of one `|cell|cell|` line, an escaped `|` kept in its cell."""
    cells = _CELL_SPLIT.split(line.strip())[1:]
    if cells and not cells[-1].strip():
        cells = cells[:-1]
    return [plain(c) for c in cells]


def read_markdown(markdown: str, *, source: str, reader: str, sha256: str = "") -> Document:
    """`markdown` as a Document: an ATX heading is a Heading, a run of `|` lines a Table (its `|---|` line left
    out), and the remaining lines, up to a blank line, one Paragraph."""
    blocks: list = []
    rows: list[list[Cell]] = []
    lines: list[str] = []

    def close():
        if rows:
            blocks.append(Table(list(rows)))
            rows.clear()
        if lines:
            blocks.append(Paragraph([Run(" ".join(lines))]))
            lines.clear()

    for line in markdown.splitlines():
        stripped = line.strip()
        if stripped.startswith("|"):
            if lines:
                close()
            if not _RULE.match(stripped):
                rows.append([Cell([Run(text)] if text else []) for text in table_cells(stripped)])
            continue
        if rows:
            close()
        heading = _HEADING.match(line)
        if heading is not None:
            close()
            blocks.append(Heading(len(heading.group(1)), [Run(plain(heading.group(2)))]))
        elif stripped:
            lines.append(plain(stripped))
        else:
            close()
    close()
    return Document(source=source, sha256=sha256, reader=reader, blocks=blocks)
