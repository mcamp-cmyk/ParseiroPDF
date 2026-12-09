"""A document model as Markdown: one `|cell|cell|` line per table row with a `|---|` line
after the first, a merged cell followed by empty cells, short rows padded to
the table's width, `#` headings, one line per paragraph.

`deleted="drop"` leaves deleted text out; `deleted="strike"` shows it struck
through. Page furniture (artefact runs) is never rendered.
"""
from __future__ import annotations

from .model import ARTEFACT, DELETED, INSERTED, KEPT, Heading, Paragraph, Table, row_page


_BREAK = "\x01"


def _text(runs, deleted: str, breaks: bool = False) -> str:
    if breaks:
        runs = [type(r)(r.text.replace("\n", _BREAK), r.status) for r in runs]
        text = _text(runs, deleted)
        return "<br>".join(part.strip() for part in text.split(_BREAK) if part.strip())
    if deleted == "drop":
        return " ".join("".join(r.text for r in runs if r.status in (KEPT, INSERTED)).split())
    parts: list[str] = []
    struck: list[str] = []

    def close():
        text = " ".join("".join(struck).split())
        if text:
            parts.append(f" ~~{text}~~ ")
        struck.clear()

    for run in runs:
        if run.status == DELETED:
            struck.append(run.text)
            continue
        if run.status == ARTEFACT:      # layout inside a word: no break in the strike
            continue
        close()
        if run.status in (KEPT, INSERTED):
            parts.append(run.text)
    close()
    return " ".join("".join(parts).split())


def render_markdown(doc, *, deleted: str = "drop", breaks: bool = False) -> str:
    """`breaks=True` keeps a table cell's lines as `<br>` (a cell that holds a
    line per entry)."""
    return "\n".join(line for line, _ in render_lines(doc, deleted=deleted, breaks=breaks)) + "\n"


def render_lines(doc, *, deleted: str = "drop", breaks: bool = False) -> list[tuple[str, dict | None]]:
    """The Markdown's lines, each with where it came from: a table row's
    {"page", "table", "row"} (`page` is the row's own, `table` counts the
    document's tables; with "cells", the cell of each column, when a cell
    spans columns), a heading's or paragraph's {"page", "block"}; None for
    the blank and `|---|` lines the Markdown adds."""
    if deleted not in ("drop", "strike"):
        raise ValueError(f"deleted must be 'drop' or 'strike', not {deleted!r}")
    lines: list[tuple[str, dict | None]] = []
    tables = 0
    for b, block in enumerate(doc.blocks):
        if isinstance(block, Table):
            index, tables = tables, tables + 1
            rows, spans = [], []
            for row in block.rows:
                cells, columns = [], []
                for c, cell in enumerate(row):
                    # The lower portion of a vertical merge is drawn empty.
                    text = "" if cell.continued else _text(cell.runs, deleted, breaks)
                    cells.append(text.replace("|", "\\|"))
                    cells.extend([""] * (cell.col_span - 1))
                    columns += [c] * cell.col_span
                rows.append(cells)
                spans.append(columns)
            if not rows:
                continue
            width = max(len(r) for r in rows)
            lines.append(("", None))
            for i, cells in enumerate(rows):
                anchor = {"page": row_page(block.rows[i], block.page), "table": index, "row": i}
                if len(spans[i]) != len(block.rows[i]):
                    # A cell spans columns: which cell each column is.
                    anchor["cells"] = spans[i]
                lines.append(("|" + "|".join(cells + [""] * (width - len(cells))) + "|", anchor))
                if i == 0:
                    lines.append(("|" + "|".join(["---"] * width) + "|", None))
            lines.append(("", None))
        elif isinstance(block, (Heading, Paragraph)):
            text = _text(block.runs, deleted)
            if not text:
                continue
            anchor = {"page": next((r.page for r in block.runs if r.page is not None), None),
                      "block": b}
            if isinstance(block, Heading):
                lines += [("", None), ("#" * block.level + " " + text, anchor)]
            else:
                lines.append((text, anchor))
    return lines
