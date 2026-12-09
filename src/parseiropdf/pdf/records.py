"""Records against wrapped lines: a pass over the tables as read, after every
engine, that joins to the record above it a line that is one cell of text, where the file writes that line inside the
record.

The source is one: the order in which the content stream writes the words (Word.seq). A producer that writes a table
row by row writes a cell's second line with its cell, before the row's later cells. Set in the page, a cell's second
line (part of its line) and a line of its own (a person's, a second heading, a line of values) are alike, and what
they are parts them; the sequence is the one fact that differs. It shows only where
a later cell of the row is written after the line: in a record's last cell it shows nothing.

A row of one printed line is joined to the row above it (the record, as joined so far) when:
1. its words lie in one column of the table: a line with two cells holds a cell of its own;
2. that cell holds a word with a letter: a cell of figures alone is a value;
3. its first word is written before the record's last-written word, every place known;
4. the table is written by rows: no line of it that starts at or left of the first cell of the line above is written
   before that line's last word (the lattice's own guard: a table written by columns, or with cells set across its
   lines, shows nothing by its order; so a line in the table's first column, written inside the record above it, is
   never joined);
5. it stands clear of the record's last line and of the line under it: their heights overlap by the reader's SNAP at
   most (two printed lines do not lie across each other; one that does is a cell's line clipped from view, or a cell
   set half a line off);
6. no ruling is drawn between it and the record's last line, over it (a border between two lines parts them).
A group's heading is never joined. Whether a line of the record fills the column is not asked: written inside the
record, the line is its cell's, filled above or not.

What it returns (`regroup`): the same tables, in unchanged sequence, each with the same columns, header, lines left out and
source. A row joined is the record's parts and then the line's, the record's flag kept: a cell's text is then its
lines in order (reading.as_body_table). A table of the lattice is returned as given: a grid's sides say what its
records are. No row is parted, and no word is read that the tables do not hold.
"""
from __future__ import annotations

import dataclasses
from collections.abc import Sequence

from . import body_table
from .document import Page, Word
from .drawing import drawing
from .reading import Engine, RowRead, TableReading

Line = tuple[tuple[Word, ...], ...]     # a printed line of a record: its words per column


def _words(line: Line) -> list[Word]:
    return [w for cell in line for w in cell]


def _first(line: Line) -> int:
    """The column of a line's first cell."""
    return min(k for k, cell in enumerate(line) if cell)


def _inside(upper: Sequence[Word], lower: Sequence[Word]) -> bool:
    """Whether the stream writes the lower line's first word before the upper line's last, every place known."""
    if not upper or not lower or any(w.seq < 0 for w in (*upper, *lower)):
        return False
    return min(w.seq for w in lower) < max(w.seq for w in upper)


def _by_rows(reading: TableReading) -> bool:
    """Condition 4: no line of the table that starts at or left of the first cell of the line above is written before
    that line's last word."""
    lines = [part for row in reading.rows for part in row.parts if any(part)]
    return not any(_first(lower) <= _first(upper) and _inside(_words(upper), _words(lower))
                   for upper, lower in zip(lines, lines[1:]))


def _height(words: Sequence[Word]) -> tuple[float, float]:
    return min(w.box.top for w in words), max(w.box.bottom for w in words)


def _clear(words: Sequence[Word], other: Sequence[Word]) -> bool:
    """Condition 5: two lines' heights overlap by SNAP at most."""
    (a0, a1), (b0, b1) = _height(words), _height(other)
    return min(a1, b1) - max(a0, b0) <= body_table.SNAP


def _parted(page: Page, upper: Sequence[Word], lower: Sequence[Word]) -> bool:
    """Condition 6: a ruling drawn between the upper line's middle height and the lower's, over the lower's middle."""
    above, below = sum(_height(upper)) / 2, sum(_height(lower)) / 2
    middle = (min(w.box.x0 for w in lower) + max(w.box.x1 for w in lower)) / 2
    return any(above < r.level < below and r.lo <= middle <= r.hi
               for r in drawing(page).horizontal if not r.dotted)


def _goes_on(page: Page, record: RowRead, row: RowRead, under: Sequence[Word] | None) -> bool:
    """Whether `row` is the next line of `record` (the module's docstring, 1 to 3, 5 and 6)."""
    if row.group or len(row.parts) != 1:
        return False
    line = row.parts[0]
    columns = [k for k, cell in enumerate(line) if cell]
    if len(columns) != 1:
        return False
    [k] = columns
    if not any(ch.isalpha() for w in line[k] for ch in w.text):
        return False
    lines = [part for part in record.parts if any(part)]
    words = _words(line)
    if not _inside([w for part in lines for w in _words(part)], words):
        return False
    last = _words(lines[-1])
    if not _clear(words, last) or (under is not None and not _clear(words, under)):
        return False
    return not _parted(page, last, words)


def regroup(page: Page, readings: list[TableReading]) -> list[TableReading]:
    """The tables of `page` with each row that goes on the record above it joined to that record (the module's
    docstring); a table with no row joined, and every table of the lattice, as given."""
    out = []
    for reading in readings:
        if reading.source.engine is Engine.LATTICE or not _by_rows(reading):
            out.append(reading)
            continue
        rows: list[RowRead] = []
        for q, row in enumerate(reading.rows):
            under = next((_words(part) for later in reading.rows[q + 1:] for part in later.parts if any(part)), None)
            if rows and _goes_on(page, rows[-1], row, under):
                rows[-1] = RowRead(rows[-1].parts + row.parts, rows[-1].group)
            else:
                rows.append(row)
        out.append(reading if len(rows) == len(reading.rows) else dataclasses.replace(reading, rows=tuple(rows)))
    return out
