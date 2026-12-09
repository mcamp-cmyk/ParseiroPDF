"""The engines' contract: what an engine that reads a page's body as tables gives, and how what it gives becomes
the BodyTable the readers' callers get.

An engine reads a page, or a view of it (a side of tables set side by side, a panel), with the lines of its body
(TableEngine), and gives a TableReading for each table it reads:

- its columns, each by the extent its words are placed by (ColumnRead);
- its header, as cells (HeaderCell), each naming the columns `first` to `last` at a `tier`, 0 on top: a label set
  over two columns is one cell over both, above a cell of each column's own words;
- its rows (RowRead), each the printed lines the record took, in order, each line as its words per column; a group's
  heading is flagged;
- the lines it left out, each with a word that fits no column;
- what read it, and from what (Source);
- what a second reading of the page says of it (Mark), with no reference reading to hand: nothing by default, and with the witness
  on (Layer.WITNESS, witness.py) PARTS where the page, read part by part, gives it otherwise. A mark changes nothing
  of the table, and no comparison of two readings sees it. With Layer.BODY on, a table read on a page whose body was
  placed where the page layout states its separator lines, a line not being found, carries BODY.

An engine never names a column: `table` names each from the header cells whose span holds it, the upper tier first,
as a reader of the page names them (a cell spanning columns names each, the label first: `names`). `as_body_table` gives the
table the callers read: a cell's text is its parts in order, each part's words left to right, joined by a space, and
its box their union; each line left out counts in `unplaced`; a group's heading is in `groups`. It carries its
reading's `marks`, and whether its rows were read from the grid the page draws (`grid`: its source's evidence holds
Evidence.GRID).

The switch (Layer): read_body_tables reads with the layers body_table.LAYERS names, or those it is given. With none,
the reader reads as it always has; with SEAM alone, it reads the same tables through this contract. The layers to
come add theirs.
"""
from __future__ import annotations

import enum
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field

from .document import Box, Page, Word


class Layer(enum.Flag):
    """The reader's layers, switched on in read_body_tables (body_table.LAYERS, or its `layers`)."""
    SEAM = enum.auto()          # the reader's tables, read through this contract
    LATTICE = enum.auto()       # the grids a page draws read as tables, replacing the reader's there (lattice.py)
    COLUMNS = enum.auto()       # the body's own alignment: tables read on, and found, from it (columns.py)
    REGIONS = enum.auto()       # the page cut at its drawing's frames, a table read across a cut read again
    RECORDS = enum.auto()       # a row joined to the record above it where the stream writes it inside it (records.py)
    WITNESS = enum.auto()       # the page read again by the region pass, a table it reads otherwise marked (witness.py)
    BODY = enum.auto()          # a page whose separator line is not found read at the page layout's places, marked


class Engine(enum.Enum):
    """What read a table."""
    READER = 1                  # body_table.py: a header row first, then the rows under it
    LATTICE = 2                 # lattice.py: a grid's top rows its header, its rulings its rows
    COLUMNS = 3                 # columns.py: a table read on, or found, from the body's own alignment


class Evidence(enum.Flag):
    """What a table was read from."""
    HEADER_WORDS = enum.auto()  # a header read from its words
    HEADER_BAND = enum.auto()   # a header drawn as a band of cells, read from them
    RULED = enum.auto()         # a grid whose borders part its records
    SIDE = enum.auto()          # a side of tables set side by side
    PANEL = enum.auto()         # one of the panels drawn under one frame
    GRID = enum.auto()          # the grid it is drawn in: its columns its upright sides, its rows its rulings
    COLUMNS = enum.auto()       # the body's own alignment: the gutters and the edges its lines share
    REGION = enum.auto()        # read again in a region the drawing's frames cut, the table read across the cut


class Mark(enum.Enum):
    """What a second reading of the page says of a table (witness.py)."""
    PARTS = 1                   # the page read part by part (the region pass) gives no table with its names and rows
    BODY = 2                    # read on a page whose body was placed where the page layout states it, a separator
                                # line not found (body_table, Layer.BODY)


@dataclass(frozen=True)
class ColumnRead:
    """A column: its name (`names`) and the extent its words are placed by, in mm from the page's left edge."""
    name: str
    x0: float
    x1: float


@dataclass(frozen=True)
class HeaderCell:
    """A cell of a header: its text, its words' box (None when it was read from no words), and the columns it names,
    `first` to `last`, at its `tier`: 0 on top, a cell set under another one more."""
    text: str
    box: Box | None
    first: int
    last: int
    tier: int


@dataclass(frozen=True)
class RowRead:
    """A record: the printed lines it took, in order, each as its words per column, left to right; a group's heading
    is `group`."""
    parts: tuple[tuple[tuple[Word, ...], ...], ...]
    group: bool = False


@dataclass(frozen=True)
class Source:
    """The engine that read a table, and what it read it from."""
    engine: Engine
    evidence: Evidence


@dataclass(frozen=True)
class TableReading:
    """A table as an engine reads it (the module's docstring)."""
    page: int                                       # 1-based
    columns: tuple[ColumnRead, ...]
    header: tuple[HeaderCell, ...]
    rows: tuple[RowRead, ...]
    left_out: tuple[tuple[Word, ...], ...]          # each line left out, its words
    source: Source
    marks: frozenset[Mark] = field(default=frozenset(), compare=False, repr=False)     # never compared


# An engine: a page, or a view of it, and the lines of its body (body_table's), read as tables.
TableEngine = Callable[[Page, list], list[TableReading]]


@dataclass(frozen=True)
class BodyTable:
    page: int                           # 1-based
    columns: list[str]
    rows: list[list[str]]               # a cell per column; empty when nothing is read in it
    boxes: list[list[Box | None]]       # per row, per column: the cell's words
    unplaced: int                       # lines left out: a word fitting no column
    groups: tuple[int, ...] = ()        # the rows that are a group's heading (rule 4)
    # The reading it is made from (as_body_table), on the contract's path only; never compared, and not an argument:
    # a table made again from this one (dataclasses.replace, a caller trimming its rows) has none, so that no table
    # carries a reading that does not read it.
    reading: TableReading | None = field(default=None, init=False, compare=False, repr=False)

    def read_from(self, reading: TableReading | None) -> BodyTable:
        """This table, carrying `reading`, the reading it is made from."""
        vars(self).update(reading=reading)             # frozen: set as dataclasses' own __init__ sets a field
        return self

    @property
    def marks(self) -> frozenset[Mark]:
        """Its reading's marks; none for a table that carries no reading."""
        return self.reading.marks if self.reading is not None else frozenset()

    @property
    def grid(self) -> bool:
        """Whether its rows were read from the grid the page draws: its reading's evidence holds Evidence.GRID."""
        return self.reading is not None and bool(self.reading.source.evidence & Evidence.GRID)


def names(header: Iterable[HeaderCell], n: int) -> list[str]:
    """The names of `n` columns: each, the texts of the header cells whose span holds it, the upper tier first,
    joined by a space (a cell spanning columns names each, the label first)."""
    cells = sorted(header, key=lambda cell: cell.tier)
    return [" ".join(cell.text for cell in cells if cell.first <= k <= cell.last and cell.text) for k in range(n)]


def table(page: int, extents: Sequence[tuple[float, float]], header: Iterable[HeaderCell], rows: Iterable[RowRead],
          left_out: Iterable[Iterable[Word]], source: Source) -> TableReading:
    """A table an engine read on page `page`: its columns by their extents, named from its header (`names`)."""
    header = tuple(header)
    titles = names(header, len(extents))
    return TableReading(page, tuple(ColumnRead(title, x0, x1) for title, (x0, x1) in zip(titles, extents)), header,
                        tuple(rows), tuple(tuple(words) for words in left_out), source)


def _cells(part: Sequence[Sequence[Word]], n: int) -> tuple[list[str], list[Box | None]]:
    """A line of a record, per column: its words' text, left to right, joined by a space; their box (None for none)."""
    texts: list[str] = []
    boxes: list[Box | None] = []
    for k in range(n):
        words = sorted(part[k], key=lambda word: word.box.x0) if k < len(part) else []
        texts.append(" ".join(word.text for word in words))
        box = None
        for word in words:
            box = word.box if box is None else box.union(word.box)
        boxes.append(box)
    return texts, boxes


def as_body_table(reading: TableReading) -> BodyTable:
    """The table the callers read (the module's docstring), carrying `reading`."""
    n = len(reading.columns)
    rows: list[list[str]] = []
    boxes: list[list[Box | None]] = []
    for record in reading.rows:
        parts = record.parts or (tuple(() for _ in range(n)),)
        row, row_boxes = _cells(parts[0], n)
        for part in parts[1:]:
            more, more_boxes = _cells(part, n)
            for k, box in enumerate(more_boxes):
                if box is None:
                    continue
                row[k] = " ".join(filter(None, (row[k], more[k])))
                row_boxes[k] = box if row_boxes[k] is None else row_boxes[k].union(box)
        rows.append(row)
        boxes.append(row_boxes)
    return BodyTable(reading.page, [column.name for column in reading.columns], rows, boxes, len(reading.left_out),
                     tuple(r for r, record in enumerate(reading.rows) if record.group)).read_from(reading)
