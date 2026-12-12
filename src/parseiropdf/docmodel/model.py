"""The page layer of a document model: what is on the page, in reading order.

A document is a list of blocks (headings, paragraphs, tables). A table is a
grid of cells; a cell, heading or paragraph holds runs. A run is a piece of
text with its status, the place it is drawn at, and its own spacing: the reader that
made it decides where spaces go, so a cell's text is its runs joined as they
are. Deleted text is kept, marked `deleted`, so it can be shown struck
through and counted; page furniture is kept as `artefact` runs.

Stored as gzipped JSON, one file per source document, keyed by the source's
sha256 and MODEL_VERSION.
"""
from __future__ import annotations

from dataclasses import dataclass, field

MODEL_VERSION = 1

KEPT, DELETED, INSERTED, ARTEFACT = "kept", "deleted", "inserted", "artefact"
STATUSES = (KEPT, DELETED, INSERTED, ARTEFACT)


def join_runs(runs, *, include_deleted: bool = False) -> str:
    """The text of runs as one line: joined as they are, whitespace collapsed."""
    text = "".join(r.text for r in runs
                   if r.status in (KEPT, INSERTED) or (include_deleted and r.status == DELETED))
    return " ".join(text.split())


@dataclass
class Run:
    text: str
    status: str = KEPT
    page: int | None = None
    # (left, bottom, right, top) in the page's PDF coordinates.
    bbox: tuple[float, float, float, float] | None = None
    # The text came from /ActualText: the page draws it (as outlines or an
    # image) rather than typing it, so the page has no characters for it.
    actual: bool = False
    # Set in an italic or oblique face.
    italic: bool = False

    def to_json(self) -> dict:
        out = {"text": self.text}
        if self.actual:
            out["actual"] = True
        if self.italic:
            out["italic"] = True
        if self.status != KEPT:
            out["status"] = self.status
        if self.page is not None:
            out["page"] = self.page
        if self.bbox is not None:
            out["bbox"] = [round(v, 2) for v in self.bbox]
        return out

    @classmethod
    def from_json(cls, data: dict) -> "Run":
        bbox = data.get("bbox")
        return cls(data["text"], data.get("status", KEPT), data.get("page"),
                   tuple(bbox) if bbox is not None else None, data.get("actual", False),
                   data.get("italic", False))


def _runs_json(runs) -> list[dict]:
    return [r.to_json() for r in runs]


def _runs(data) -> list[Run]:
    return [Run.from_json(r) for r in data]


@dataclass
class Cell:
    runs: list[Run] = field(default_factory=list)
    col_span: int = 1
    row_span: int = 1
    # The lower portion of a vertically merged cell: drawn empty, its text is in
    # the cell above (row_span > 1).
    continued: bool = False
    # Edges of the cell that no border is drawn at, which the ruled-grid
    # reader put there from where the text stands: {"left" | "right" | "top" |
    # "bottom": the rule, "interrupted", "invisible" or "records"}. Empty for a
    # cell all of whose edges are drawn, whatever any other reader makes of them
    # (ingestion/ruled_pdf.py: _find_interrupted_borders, _find_invisible_borders,
    # _find_unruled_rows).
    added_borders: dict = field(default_factory=dict)

    def text(self, include_deleted: bool = False) -> str:
        return join_runs(self.runs, include_deleted=include_deleted)

    def to_json(self) -> dict:
        out: dict = {"runs": _runs_json(self.runs)}
        if self.col_span != 1:
            out["col_span"] = self.col_span
        if self.row_span != 1:
            out["row_span"] = self.row_span
        if self.continued:
            out["continued"] = True
        if self.added_borders:
            out["added_borders"] = dict(self.added_borders)
        return out

    @classmethod
    def from_json(cls, data: dict) -> "Cell":
        return cls(_runs(data.get("runs", [])), data.get("col_span", 1),
                   data.get("row_span", 1), data.get("continued", False),
                   dict(data.get("added_borders", {})))


def row_page(cells: list[Cell], default: int | None) -> int | None:
    """The page a table row is on, where its runs carry pages: that of the
    first run with a page among its cells' runs, in reading order. Otherwise
    `default`, its table's page: a Word file's runs carry none, nor do a few
    tag-tree tables'. A row of a PDF table drawn over several pages is then
    on its own page, not its table's first."""
    return next((r.page for cell in cells for r in cell.runs if r.page is not None), default)


@dataclass
class Table:
    rows: list[list[Cell]]
    page: int | None = None

    def to_json(self) -> dict:
        return {"type": "table", "page": self.page,
                "rows": [[c.to_json() for c in row] for row in self.rows]}


@dataclass
class Heading:
    level: int
    runs: list[Run]

    def text(self, include_deleted: bool = False) -> str:
        return join_runs(self.runs, include_deleted=include_deleted)

    def to_json(self) -> dict:
        return {"type": "heading", "level": self.level, "runs": _runs_json(self.runs)}


@dataclass
class Paragraph:
    runs: list[Run]

    def text(self, include_deleted: bool = False) -> str:
        return join_runs(self.runs, include_deleted=include_deleted)

    def to_json(self) -> dict:
        return {"type": "paragraph", "runs": _runs_json(self.runs)}


def _block(data: dict):
    kind = data["type"]
    if kind == "table":
        return Table([[Cell.from_json(c) for c in row] for row in data["rows"]], data.get("page"))
    if kind == "heading":
        return Heading(data["level"], _runs(data["runs"]))
    if kind == "paragraph":
        return Paragraph(_runs(data["runs"]))
    raise ValueError(f"unknown block type {kind!r}")


@dataclass
class Document:
    source: str                     # the file's name
    sha256: str
    reader: str                     # "tag-tree", "word-grid", "ruled-grid"
    blocks: list = field(default_factory=list)
    artefacts: list[Run] = field(default_factory=list)
    # Areas a reader could not read with certainty: {"kind": "unruled" |
    # "unreached", "page", "bbox", "text"}. Verification flags each one.
    # Also the tag tree's misfiled cells (docmodel.drawn_cells): "regrouped"
    # into the drawn cells, or "misfiled" and left as tagged, with a reason.
    regions: list[dict] = field(default_factory=list)

    def tables(self) -> list[Table]:
        return [b for b in self.blocks if isinstance(b, Table)]

    def to_json(self) -> dict:
        return {"model_version": MODEL_VERSION, "source": self.source, "sha256": self.sha256,
                "reader": self.reader,
                "blocks": [b.to_json() for b in self.blocks],
                "artefacts": _runs_json(self.artefacts), "regions": self.regions}

    @classmethod
    def from_json(cls, data: dict) -> "Document":
        return cls(data["source"], data["sha256"], data["reader"],
                   [_block(b) for b in data.get("blocks", [])],
                   _runs(data.get("artefacts", [])), list(data.get("regions", [])))
