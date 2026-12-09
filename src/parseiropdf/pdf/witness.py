"""The witness: what a second reading of a page says of the tables
the reader gives, with no reference reading to hand. It changes no table.

The second reading is the region pass (regions.py) run on top of the same engines, on the page's own lines and
readings, where it is not on (body_table.read_body_tables, Layer.WITNESS): the page cut where its drawing's frames
stand apart, and the tables read across a cut read again part by part. A layer that is on gives no second opinion: the
layers replace the reader's table where their evidence is stronger, so where they differ from the reader, they are most
often right. A layer that is off is an independent reading.

A table of the reading is marked PARTS (reading.Mark) when the second reading holds no table of its page with the same
column names and the same rows, row for row, each row the same words (the same Word objects, in its parts, whatever
their order). A table with no row is compared by its page and its column names, against a table with no row. In plain
words: the page draws this table in parts, and read part by part it comes out otherwise.
"""
from __future__ import annotations

import dataclasses
from collections.abc import Iterable, Sequence

from .reading import Mark, TableReading


def _key(reading: TableReading) -> tuple:
    """A table's page, column names and rows, each row the words it holds."""
    return (reading.page, tuple(column.name for column in reading.columns),
            tuple(frozenset(id(w) for part in row.parts for cell in part for w in cell) for row in reading.rows))


def mark(readings: Sequence[TableReading], other: Iterable[TableReading]) -> list[TableReading]:
    """Each of `readings`, as given when `other` holds a table read alike (the module's docstring), else with
    Mark.PARTS."""
    alike = {_key(reading) for reading in other}
    return [reading if _key(reading) in alike else dataclasses.replace(reading, marks=reading.marks | {Mark.PARTS})
            for reading in readings]
