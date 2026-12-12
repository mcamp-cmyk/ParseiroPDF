"""Markdown split at its headings into sections: what a search hit or a citation can point at.

Joining every section's text in order gives the Markdown back exactly. A running page header that a converter keeps
as a heading on every page is left in the text and starts no section; a section larger than MAX_SECTION_CHARS is
split into parts at blank lines.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

# A section larger than this is split into parts at blank lines: a hit that only says "it is somewhere in these
# 50 KB" answers nothing, and a converted document can have no heading at all.
MAX_SECTION_CHARS = 12_000

# A converted PDF keeps its running page header as a heading on every page: a document reference or an issue
# date, repeated tens or hundreds of times. Split on those and a table crossing a page break lands in a section
# named after the reference. A heading is a running header when it is frequent both in number and in share of the
# headings, and carries a digit: a real heading repeated under every entry ("Example") carries none.
RUNNING_HEADER_MIN_COUNT = 10
RUNNING_HEADER_MIN_SHARE = 0.2

_HEADING = re.compile(r"^ {0,3}(#{1,6})(?:[ \t]+(.*?))?[ \t]*$")
_CLOSING_HASHES = re.compile(r"(?:^|[ \t]+)#+$")
_FENCE_OPEN = re.compile(r"^ {0,3}(`{3,}|~{3,})")
_SLUG_JUNK = re.compile(r"[^a-z0-9]+")
_INLINE_MARKUP = re.compile(r"</?[A-Za-z][^>]*>|\*+|`+")


@dataclass(frozen=True)
class Section:
    """One addressable stretch of the Markdown.

    `text` is the raw Markdown, heading line included. `level` is 0 for text before the first heading. `part` is 1
    unless an oversized section was split: the continuations carry the same heading and part 2, 3, ...
    """
    ordinal: int
    level: int
    heading: str
    anchor: str
    part: int
    text: str


def _heading(line: str) -> tuple[int, str] | None:
    """(level, plain text): inline markup a converter kept ("<u>1.5</u> Linked Papers", "**Note**") is dropped.
    Underscores are not emphasis here: they are part of many names (STOCK_LEVEL)."""
    m = _HEADING.match(line.rstrip("\r\n"))
    if m is None:
        return None
    text = _CLOSING_HASHES.sub("", m.group(2) or "").strip()
    text = _INLINE_MARKUP.sub("", text)
    return len(m.group(1)), " ".join(text.split())


def _closes(fence: str, line: str) -> bool:
    stripped = line.strip()
    return (len(stripped) >= len(fence) and set(stripped) == {fence[0]}
            and len(line) - len(line.lstrip(" ")) <= 3)


def _slug(text: str) -> str:
    return _SLUG_JUNK.sub("-", text.lower()).strip("-") or "section"


def _parts(lines: list[str]) -> list[list[str]]:
    """Greedy split at blank lines outside fences, each part under the cap.

    A stretch with no usable blank line is split at a line boundary instead;
    a single line longer than the cap stays whole.
    """
    parts: list[list[str]] = []
    current: list[str] = []
    size = 0
    fence = None
    for line in lines:
        current.append(line)
        size += len(line)
        if fence is not None:
            if _closes(fence, line):
                fence = None
            continue
        m = _FENCE_OPEN.match(line)
        if m:
            fence = m.group(1)
            continue
        if size >= MAX_SECTION_CHARS or (not line.strip()
                                         and size >= MAX_SECTION_CHARS * 0.75):
            parts.append(current)
            current, size = [], 0
    if current:
        parts.append(current)
    return parts


def _headings(lines: list[str]) -> dict[int, tuple[int, str]]:
    """Line index -> (level, text) for every ATX heading outside a fence."""
    found: dict[int, tuple[int, str]] = {}
    fence = None
    for i, line in enumerate(lines):
        if fence is not None:
            if _closes(fence, line):
                fence = None
            continue
        m = _FENCE_OPEN.match(line)
        if m:
            fence = m.group(1)
            continue
        h = _heading(line)
        if h is not None:
            found[i] = h
    return found


def running_headers(headings: list[str]) -> set[str]:
    """Heading texts repeated often enough to be a page header, not structure."""
    counts: dict[str, int] = {}
    for text in headings:
        counts[text] = counts.get(text, 0) + 1
    return {text for text, n in counts.items()
            if n >= RUNNING_HEADER_MIN_COUNT
            and n >= RUNNING_HEADER_MIN_SHARE * len(headings)
            and any(ch.isdigit() for ch in text)}


def split_sections(markdown: str) -> list[Section]:
    """Split Markdown into sections at ATX headings.

    A `#` line inside a ``` or ~~~ fence is code, not a heading, and a running page header (see
    RUNNING_HEADER_MIN_SHARE) is text. Setext headings (text underlined with === or ---) are not split on: the
    readers do not write them, and a `---` line is far more often a table rule or a thematic break.
    """
    all_lines = markdown.splitlines(keepends=True)
    headings = _headings(all_lines)
    skip = running_headers([text for _, text in headings.values()])
    raw: list[tuple[int, str, list[str]]] = []
    level, heading, lines = 0, "", []
    for i, line in enumerate(all_lines):
        h = headings.get(i)
        if h is not None and h[1] not in skip:
            # Blank lines before the first heading are no preamble: they go with that heading.
            if level or any(map(str.strip, lines)):
                raw.append((level, heading, lines))
                lines = []
            level, heading = h
            lines.append(line)
        else:
            lines.append(line)
    if lines or level:
        raw.append((level, heading, lines))

    sections: list[Section] = []
    seen: dict[str, int] = {}

    def unique(base: str) -> str:
        n = seen.get(base, 0) + 1
        seen[base] = n
        return base if n == 1 else f"{base}-{n}"

    for level, heading, lines in raw:
        anchor = unique(_slug(heading) if level else "preamble")
        chunks = (_parts(lines) if sum(map(len, lines)) > MAX_SECTION_CHARS
                  else [lines])
        for part, chunk in enumerate(chunks, start=1):
            sections.append(Section(
                ordinal=len(sections), level=level, heading=heading,
                anchor=anchor if part == 1 else unique(f"{anchor}-part-{part}"),
                part=part, text="".join(chunk)))
    return sections
