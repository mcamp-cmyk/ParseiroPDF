"""A second, independent reading of a document, compared with the first.

Two readers that work from different evidence (the tag tree and the drawn
borders; a Word grid and pdf-inspector's text layout) rarely make the same
mistake in the same cell. Where they disagree, one of them misread the page,
and the flag says where to look.

Rows are paired over the whole document by aligning their text (difflib),
whatever tables the readers cut them into: rows only one reading has are
reported once and do not shift every pair after them. Cells are compared by
position, on their kept text with all whitespace removed (spacing is each
reader's own business). A page the other reading holds no text on (its
text drawn as outlines) is one flag, not a missing row for each
of its rows: it is not checked, and the flag says so. A row the other reading
holds as a paragraph, with the same text, is no missing row either; rows
the other reading has as one row, their text in their order, are one flag:
not checked, since the page draws nothing between them to check them by.
A table's opening rows repeated at the top of a later page (a header Word
repeats) are compared with the copy the other reading holds on that page,
and are no data rows there: the page furniture the drawn grid makes of the
copy where it joins the table over the page (its cells left on the page's
first drawn row), or the other reading's own first rows on that page.

Rows the two readings do not have alike are paired by their place on the
page, not by their order alone. A row the other reading holds as
its paragraphs, lying over the row, is compared with them before any row is
paired. Unequal rows pair only on the same page or the next, the rows with
the same text first, whatever their cells; a row both readings have alike
at one place on a page but in another order among the rows is paired and
flagged as such. A row whose cells the other reading holds as one drawn
cell (it finds no border between them) is compared by their joined text:
which of those cells holds which part is not checked, and the stage counts
the row so.
"""
from __future__ import annotations

import difflib
import re
from pathlib import Path

from .flags import Flag
from .markdown import read_markdown
from .model import DELETED, INSERTED, KEPT, Cell, Document, Paragraph, Run, Table, join_runs, row_page


# Readers that keep a table's cells as the page draws them. A Markdown
# converter (pdf-inspector, markitdown) merges and splits cells, so against
# one a row is compared on its text alone.
CELL_READERS = frozenset({"tag-tree", "ruled-grid", "word-grid"})


def compare_tables(primary: Document, secondary: Document,
                   unchecked: list[dict] | None = None,
                   as_text: dict | None = None) -> list[Flag]:
    """Every disagreement between the two readings' table rows. The primary's
    rows it leaves uncompared (rows the other reading does not have, holds as
    one row, or has no text on the page of) are flags too, and go to
    `unchecked` as well, each run once, on its first row's own page where the
    runs say (None, with its table's page, where they do not): the second
    reading's coverage (docmodel/stages.py), which no flag's settling makes
    compared. Rows only the other reading has are a question about the
    primary reading, a flag only. A primary row the other reading holds as
    text outside its tables is taken as compared by that text, not cell by
    cell: `as_text`, a dict, counts them, {"text": by its whole text,
    "words": only by its words on the row's page, "furniture": a table's
    opening row repeated at a page top that the other reading holds there
    as the page furniture its join makes of it (_repeated_headers), "cells":
    a row some of whose cells the other reading holds as one drawn cell,
    compared by their joined text there (_joined_cells)}; a key with no row
    is left out."""
    by_text = not {primary.reader, secondary.reader} <= CELL_READERS
    # A cell reader keeps the page furniture out of its tables itself; only
    # a converter's rows can be the running header.
    furniture = [] if secondary.reader in CELL_READERS else \
        ["".join(r.text.split()) for r in primary.artefacts if r.text.strip()]
    a, b = _rows(primary, by_text), _rows(secondary, by_text, furniture)
    if by_text:
        b = _join_wrapped(a, b)
    else:
        # Judged on both readings' rows as the pages hold them, before any
        # is taken out of the comparison.
        held, paired = _repeated_headers(a, b, secondary)
    flags: list[Flag] = []
    # Text the other reading holds outside its tables: a row of one reading
    # can be a paragraph of the other (a heading line drawn as a bar above
    # the table, which the drawn borders do not enclose).
    prose = _prose_pages(secondary)
    prose_words = _prose_words(secondary)
    read = _pages_with_text(secondary)
    if read:
        # A page the other reading holds no text on (drawn as outlines, no
        # text layer) is not read there: its rows are not missing.
        unread = [x for x in a if _row_page(x) not in read]
        a = [x for x in a if _row_page(x) in read]
        flags += _unread_flags(primary, secondary, unread, unchecked)
    if not by_text:
        a, b, merged = _merged_rows(a, b)
        flags += [Flag("second-reading-merged", primary.source, row_page(run[0][4], run[0][2]),
                       f"the {secondary.reader} reading has these {len(run)} rows as one row "
                       f"(the page draws no borders between them): they are not checked",
                       " / ".join(_row_text(x[4]) for x in run)[:400],
                       {"table": run[0][0], "row": run[0][1]}) for run in merged]
        if unchecked is not None:
            unchecked += [_unchecked("merged", run[0][4], run[0][2], len(run),
                                     {"table": run[0][0], "row": run[0][1]},
                                     " / ".join(_row_text(x[4]) for x in run))
                          for run in merged]
        # A repeated header's copy the other reading holds as furniture is
        # compared with that text; one it holds as a row on the same page is
        # that row, equal cell for cell. Neither is left to the alignment,
        # which pairs equal rows in their order, whatever their pages.
        ids = lambda rows: {(x[0], x[1]) for x in rows}
        here_a, here_b = ids(a), ids(b)
        paired = [(x, y) for x, y in paired if x in here_a and y in here_b]
        drop_a = (held & here_a) | {x for x, _ in paired}
        drop_b = {y for _, y in paired}
        if held & here_a and as_text is not None:
            as_text["furniture"] = as_text.get("furniture", 0) + len(held & here_a)
        a = [x for x in a if (x[0], x[1]) not in drop_a]
        b = [y for y in b if (y[0], y[1]) not in drop_b]
        # A row the other reading holds as its paragraphs there, lying over
        # the row, is that text: compared with it before any row is paired,
        # so it is never paired with a row of the other reading's (an
        # Element bar the drawn borders do not enclose, with the header
        # under it).
        a, over = _held_as_paragraphs(a, secondary)
        if over and as_text is not None:
            as_text["text"] = as_text.get("text", 0) + over
    missing: list = []          # consecutive rows of one table only one reading has
    last = [None]               # the primary row the alignment last passed

    def close():
        if missing:
            reading, t, r, _, _, before = missing[0]
            # The page of the first row's own text, as its table's first page
            # is not where a row of a table drawn over several pages is.
            page = row_page(missing[0][4], missing[0][3])
            other = secondary if reading is primary else primary
            count = f"{len(missing)} rows" if len(missing) > 1 else "a row"
            if reading is primary:
                anchor = {"table": t, "row": r}
                # Never compared: the other reading has nothing to compare
                # them with. An accept settles the flag, not this.
                if unchecked is not None:
                    unchecked.append(_unchecked("missing", missing[0][4], page, len(missing),
                                                anchor, " / ".join(_row_text(m[4])
                                                                   for m in missing)))
            else:
                # The flag is the primary document's: anchored on the row
                # the missing rows follow (or the first), with their own
                # place in the other reading.
                pt, pr = before if before else (a[0][0], a[0][1]) if a else (0, 0)
                anchor = {"table": pt, "row": pr, "secondary": {"table": t, "row": r}}
            flags.append(Flag("second-reading-missing", primary.source, page,
                              f"{count} the {other.reader} reading does not have",
                              " / ".join(_row_text(m[4]) for m in missing)[:400], anchor))
            missing.clear()

    for i, j, crossed in _align(a, b, paged=not by_text):
        if crossed:
            # Both readings have the row alike at its place on its page, but
            # in another order among the rows (a tag tree's rows out of page
            # order): compared, equal, and the order is a flag, which names
            # where the other reading has the row.
            close()
            t, r, table_page, _, left = a[i]
            last[0] = (t, r)
            flags.append(Flag("second-reading", primary.source, row_page(left, table_page),
                              f"{primary.reader} and {secondary.reader} read this row the same, "
                              f"but in another order among the rows ({secondary.reader} table "
                              f"{b[j][0]} row {b[j][1]})", _row_text(left)[:400], {"table": t, "row": r}))
            continue
        if i is None or j is None:
            reading, (t, r, page, _, row) = (primary, a[i]) if j is None else (secondary, b[j])
            whole = reading is primary and _whole_in_prose(a[i], prose)
            if reading is primary and (whole or _in_prose(row, prose_words)):
                # Held by the other reading as text outside its tables: its
                # whole text on the row's page or the next, or only its words
                # on the row's page.
                if as_text is not None:
                    key = "text" if whole else "words"
                    as_text[key] = as_text.get(key, 0) + 1
                last[0] = (t, r)
                continue
            if missing and (missing[0][0] is not reading or missing[-1][1] != t
                            or missing[-1][2] != r - 1):
                close()
            missing.append((reading, t, r, page, row, last[0]))
            if i is not None:
                last[0] = (t, r)
            continue
        close()
        last[0] = (a[i][0], a[i][1])
        (t, r, table_page, _, left), right = a[i], b[j][4]
        page = row_page(left, table_page)
        if by_text:
            # A converter keeps a row's words, not their order.
            if a[i][3] == b[j][3] or _words(left, True) == _words(right):
                continue
            x, y = _row_text(left), _row_text(right)
            flags.append(Flag("second-reading", primary.source, page,
                              f"{primary.reader} reads {x!r}, {secondary.reader} reads {y!r}",
                              x, {"table": t, "row": r}))
            continue
        if _merged_indent(left, right):
            continue
        if _joined_cells(left, right):
            # Cells the other reading holds as one drawn cell: their joined
            # text is compared; which cell holds which part is not checked.
            if as_text is not None:
                as_text["cells"] = as_text.get("cells", 0) + 1
            continue
        for c in range(max(len(left), len(right))):
            x = left[c].text() if c < len(left) else ""
            y = right[c].text() if c < len(right) else ""
            if "".join(x.split()) != "".join(y.split()):
                flags.append(Flag("second-reading", primary.source, page,
                                  f"{primary.reader} reads {x!r}, {secondary.reader} reads {y!r}",
                                  x, {"table": t, "row": r, "cell": c}))
    close()
    return flags


def _unchecked(kind: str, cells: list[Cell], table_page, rows: int, anchor: dict,
               text: str) -> dict:
    """A run of the primary's rows the second reading did not compare, on
    its first row's own page (model.row_page); where the row's runs carry no
    page, the page is None and its table's page is given apart."""
    page = row_page(cells, None)
    out = {"kind": kind, "page": page, "rows": rows, "anchor": anchor, "text": text[:200]}
    if page is None:
        out["table_page"] = table_page
    return out


def _pages_with_text(doc: Document) -> set[int]:
    """The pages a reading holds any text on; none for a reading that does
    not say where a page ends."""
    runs = list(doc.artefacts)
    for block in doc.blocks:
        if isinstance(block, Table):
            runs += [r for row in block.rows for c in row for r in c.runs]
        else:
            runs += getattr(block, "runs", [])
    return {r.page for r in runs if r.page is not None and r.text.strip()}


def _row_page(row: tuple):
    """The page a row's text starts on, else its table's."""
    pages = [r.page for c in row[4] for r in c.runs if r.page is not None and r.text.strip()]
    return pages[0] if pages else row[2]


def _unread_flags(primary: Document, secondary: Document, rows: list[tuple],
                  unchecked: list[dict] | None = None) -> list[Flag]:
    """One flag per run of consecutive pages whose rows the other reading
    could not check, with the first row's text; each run in `unchecked` too,
    with its count of rows."""
    flags, start = [], None
    pages = sorted({_row_page(x) for x in rows})
    for i, page in enumerate(pages):
        if start is None:
            start = page
        if i + 1 < len(pages) and pages[i + 1] == page + 1:
            continue
        count = page - start + 1
        first = next(x for x in rows if _row_page(x) == start)
        flags.append(Flag("second-reading-unread", primary.source, start,
                          f"the {secondary.reader} reading has no text on "
                          f"{f'{count} pages' if count > 1 else 'this page'} (no text layer): "
                          f"its tables are not checked", _row_text(first[4])[:400], {}))
        if unchecked is not None:
            unchecked.append({"kind": "unread", "page": start, "pages": count,
                              "rows": sum(1 for x in rows if start <= _row_page(x) <= page),
                              "text": _row_text(first[4])[:200]})
        start = None
    return flags


def _prose_pages(doc: Document) -> dict:
    """{text: the pages it is on}: each block of the reading's text outside
    its tables, its whitespace removed; None among the pages of a block
    whose runs carry none (a converter's)."""
    out: dict = {}
    for block in doc.blocks:
        if isinstance(block, Table) or not hasattr(block, "text"):
            continue
        text = "".join(block.text().split())
        if text:
            pages = {r.page for r in getattr(block, "runs", []) if r.text.strip()}
            out.setdefault(text, set()).update(pages or {None})
    return out


def _whole_in_prose(row: tuple, prose: dict) -> bool:
    """The row's whole text is a block of the other reading's text outside
    its tables on the row's page or a page next to it, as rows pair
    (_near); a row or block that carries no page is held anywhere."""
    pages = prose.get("".join(row[3]))
    if not pages:
        return False
    page = _row_page(row)
    return page is None or None in pages or any(abs(p - page) <= 1 for p in pages)


def _prose_words(doc: Document) -> dict:
    """{page: the words of the reading's text outside its tables there}."""
    import collections
    out: dict = collections.defaultdict(collections.Counter)
    for block in doc.blocks:
        if isinstance(block, Table):
            continue
        for run in getattr(block, "runs", []):
            if run.page is not None and run.status != DELETED:
                out[run.page].update(run.text.split())
    return out


def _in_prose(row: list[Cell], prose_words: dict) -> bool:
    """Every word of the row, three or more, is in the other reading's text
    outside its tables on the row's pages: a DD's cover, a table to the tag
    tree and lines to the ruled grid, or a sample's shaded box."""
    import collections
    words = collections.Counter(w for c in row for w in c.text().split())
    pages = {r.page for c in row for r in c.runs if r.page is not None and r.text.strip()}
    if sum(words.values()) < 3 or not pages:
        return False
    available = sum((prose_words.get(p, collections.Counter()) for p in pages), collections.Counter())
    return not words - available


def _merged_rows(a: list, b: list):
    """(a, b, runs): the rows of the other reading `b` that hold the text of
    two or more consecutive rows of `a`, in their order: row after row in
    one run of text, or column by column, a cell holding its column of the
    run. Taken out of both, with the runs of `a` they hold.

    The run is looked for among the rows of `a` on the row's own page, then
    on the page before: the rows' own pages (_row_page), not their tables',
    as a table drawn over several pages has rows on each. A row of `b` that
    equals, cell for cell, a row of `a` on its own page, not yet taken, is
    no such row: it is left to the alignment, which pairs equal rows (in
    their order, so not always these two). A bar printed whole then never
    takes the two halves of a copy the page breaks, which the other reading
    has as two rows as well. Only its own page counts: a row of `a` equal to
    it on the page before can be a whole row with its own copy there, beside
    a run the next page draws as one.

    A run's last row can go on over the page (a row the primary reading
    joins over a page break): the row of `b` then holds its part on that
    page, and the next row of `b`, on the next page, its rest, exactly; both
    are taken with the run. The rest held by no next row, the run
    is none.

    A limit: a run is never paired row by row. The page draws no border
    between its rows, so the drawn grid has no row to pair each of them with;
    which row holds which part, and in a message tree each node's level (the
    page shows it by the text's indent), are the tag tree's alone: what is
    unchecked is the split, not the words. No pairing rule reads them without
    taking the indent from the glyphs' positions, which the second reading
    does not hold: that is a reading of the tree, not a comparison."""
    keys = lambda x: ["".join(c.text().split()) for c in x[4]]
    joined = ["".join(x[3]) for x in a]
    by_page: dict = {}
    for i, x in enumerate(a):
        by_page.setdefault(_row_page(x), []).append(i)
    taken_a, taken_b, runs = set(), set(), []
    for j, y in enumerate(b):
        whole = "".join(y[3])
        if len(whole) < 20 or j in taken_b:
            continue
        columns = keys(y)
        page = _row_page(y)
        window = [i for p in ([page] if page is None else [page, page - 1])
                  for i in by_page.get(p, ())]
        if any(a[i][3] == y[3] for i in by_page.get(page, ()) if i not in taken_a):
            continue
        for i in window:
            if i in taken_a:
                continue
            k, rest = _run_end(a, joined, i, whole, columns, keys, taken_a, page)
            if rest and not (j + 1 < len(b) and j + 1 not in taken_b
                             and _row_page(b[j + 1]) == page + 1 and "".join(b[j + 1][3]) == rest):
                continue
            if k - i >= 2:
                taken_a.update(range(i, k))
                taken_b.update([j, j + 1] if rest else [j])
                runs.append(a[i:k])
                break
    return ([x for i, x in enumerate(a) if i not in taken_a],
            [y for j, y in enumerate(b) if j not in taken_b], runs)


def _over_the_page(row: tuple, page) -> tuple[str, str]:
    """(the row's text on `page`, its text on the next), cell by cell, its
    whitespace removed, for a row that starts on `page` and goes on to the
    next; ("", "") for any other row."""
    here = rest = ""
    for cell in row[4]:
        runs = _text_runs(cell.runs)
        if page is None or any(r.page not in (page, page + 1) for r in runs):
            return "", ""
        here += "".join(join_runs([r for r in runs if r.page == page]).split())
        rest += "".join(join_runs([r for r in runs if r.page == page + 1]).split())
    return (here, rest) if here and rest else ("", "")


def _run_end(a, joined, i, whole, columns, keys, taken, page=None) -> tuple[int, str]:
    """(the end of the run of `a` from `i` that `whole` (row after row) or
    `columns` (column by column) holds exactly, else `i`; the text of its
    last row on the page after `page`, where `whole` holds that row's part
    on `page` only, else "")."""
    k, text = i, ""
    while k < len(a) and k not in taken and len(text) < len(whole) \
            and whole.startswith(text + joined[k]):
        text += joined[k]
        k += 1
    if text == whole and joined[i]:
        return k, ""
    if k < len(a) and k not in taken and text:
        here, rest = _over_the_page(a[k], page)
        if here and text + here == whole:
            return k + 1, rest
    k, acc = i, [""] * len(columns)
    while k < len(a) and k not in taken:
        row = keys(a[k])
        if len(row) > len(columns) and any(row[len(columns):]):
            break
        nxt = [acc[c] + (row[c] if c < len(row) else "") for c in range(len(columns))]
        if not all(columns[c].startswith(nxt[c]) for c in range(len(columns))):
            break
        acc, k = nxt, k + 1
        if acc == columns:
            return k, ""
    return i, ""


# Word repeats a table's first rows, at most a few, as its header on each page.
HEADER_ROWS = 3
# Points: two edges this close are one border (the drawn grid's own SNAP).
EDGE = 1.5


def _repeated_headers(a: list, b: list, secondary: Document) -> tuple[set, list]:
    """(held, paired): the rows of `a` that repeat their table's opening
    rows at the top of a later page (a header Word repeats), where the other
    reading holds that copy on that page too. Such a row is among its
    table's first rows on the page, after rows of earlier pages only, and it
    and the rows above it there are the table's opening rows, in order (at
    most HEADER_ROWS). The other reading holds the copy as the page
    furniture its join makes of it (`held`), or as its own first rows on
    that page (`paired`, each with that row of `b`), or its first rows as
    furniture and the rest as rows; the rows first, where both would do.
    Each artefact run and each row of `b` holds one copy only.

    Furniture holds a copy only where the drawn grid's join puts the row it
    moves: artefact runs whose texts are the row's exactly, run after run,
    whose cell boxes sit directly on the page's first drawn row (their
    bottom edge its top edge) and within its table's columns
    (_artefact_span). A running header, a footer or any other line with
    the same text holds nothing.

    Opening rows the other reading does not hold so are none of these, and
    are compared as any row: the longest run of them it holds is taken, so a
    data row among them that the readings read differently is still
    compared. Furniture on another page, or a row further down the page,
    holds no copy."""
    artefacts: dict = {}
    for run in secondary.artefacts:
        text = "".join(run.text.split())
        if text and run.page is not None:
            artefacts.setdefault(run.page, []).append((text, run.bbox))
    tops: dict = {}
    columns: dict = {}      # table of b -> the left and right of its cells' boxes
    for y in b:
        tops.setdefault(_row_page(y), []).append(y)
        for box in (r.bbox for c in y[4] for r in c.runs if r.bbox is not None):
            left, right = columns.get(y[0], (box[0], box[2]))
            columns[y[0]] = (min(left, box[0]), max(right, box[2]))
    tables: dict = {}
    for x in a:
        tables.setdefault(x[0], []).append(x)
    used: dict = {}         # page -> the artefact runs that hold a copy
    taken: set = set()      # the rows of b that are a copy
    held, paired = set(), []
    for rows in tables.values():
        pages = [_row_page(x) for x in rows]
        opening = [x[3] for x in rows[:HEADER_ROWS]]
        latest = pages[0]   # the latest page of the rows before row i (None: one has none)
        for i in range(1, len(rows)):
            page = pages[i]
            before, latest = latest, (None if None in (latest, page) else max(latest, page))
            if page is None or before is None or before >= page:
                continue
            k = 0
            while k < min(len(opening), i) and i + k < len(rows) and pages[i + k] == page \
                    and rows[i + k][3] == opening[k]:
                k += 1
            top = tops.get(page, [])
            edge = _top_edge(top[0], columns) if top else None
            for n in range(k, 0, -1):
                found = _held_on_page(rows[i:i + n], artefacts.get(page, []), used.get(page, set()),
                                      top, taken, edge)
                if found:
                    as_furniture, as_rows, used[page] = found
                    held |= {(x[0], x[1]) for x in as_furniture}
                    paired += [((x[0], x[1]), (y[0], y[1])) for x, y in as_rows]
                    taken |= {(y[0], y[1]) for _, y in as_rows}
                    break
    return held, paired


def _top_edge(row: tuple, columns: dict):
    """(top, left, right): the top edge of the other reading's row, from its
    cells' boxes, and its table's columns; None where its runs carry none."""
    boxes = [r.bbox for c in row[4] for r in c.runs if r.bbox is not None]
    if not boxes or row[0] not in columns:
        return None
    return (max(box[3] for box in boxes), *columns[row[0]])


def _held_on_page(copy: list, artefacts: list, used: set, top: list, taken: set, edge):
    """(rows held as furniture, (row, its row of the other reading) pairs,
    the artefact runs used now) when the other reading holds the rows `copy`
    on their page: the rest as the page's first rows of the other reading
    `top`, not yet taken, and the first rows as artefact runs there, not yet
    used, each sitting on the next (the last on `edge`, the top of the
    page's first drawn row); else None. All as rows is tried first."""
    for f in range(len(copy) + 1):
        rest = copy[f:]
        if len(rest) > len(top) or [y[3] for y in top[:len(rest)]] != [x[3] for x in rest] \
                or any((y[0], y[1]) in taken for y in top[:len(rest)]):
            continue
        free, under = set(used), edge
        for x in reversed(copy[:f]):
            span = _artefact_span(artefacts, "".join(x[3]), free, under)
            if span is None:
                break
            free.update(span)
            under = (max(artefacts[j][1][3] for j in span), *under[1:])
        else:
            return copy[:f], list(zip(rest, top)), free
    return None


def _artefact_span(artefacts: list, key: str, used: set, under) -> range | None:
    """The consecutive artefact runs, none of them `used`, whose texts are
    `key` exactly, run after run, and whose boxes sit on `under` (top,
    left, right): their lowest bottom edge on its top (within EDGE), none
    outside its columns. The drawn grid's runs carry their cell's box, so
    the copy its join moves sits so on the row that followed it; else None."""
    if under is None:
        return None
    top, left, right = under

    def placed(span) -> bool:
        boxes = [artefacts[j][1] for j in span]
        return all(box is not None and left - EDGE <= box[0] and box[2] <= right + EDGE
                   for box in boxes) and abs(min(box[1] for box in boxes) - top) <= EDGE

    for i in range(len(artefacts)):
        text = ""
        for j in range(i, len(artefacts)):
            if j in used:
                break
            text += artefacts[j][0]
            if text == key and placed(range(i, j + 1)):
                return range(i, j + 1)
            if not key.startswith(text):
                break
    return None


def _join_wrapped(a: list, b: list) -> list:
    """A converter's rows joined where it cut one row at a wrapped line (the
    rest of a Value, `Id`, as a row of its own) or at a page break (the rest
    as the next table's first row): consecutive rows that match no primary
    row alone, and whose words together are a primary row's, become that row. Joined only where the primary has the
    row, so no disagreement is joined away."""
    keys = {x[3] for x in a}
    bags = {tuple(_words(x[4], True)): x[3] for x in a}
    out, k = [], 0
    while k < len(b):
        t, r, page, key, row = b[k]
        words, end = _words(row), None
        if key not in keys and tuple(words) not in bags:
            for m in range(k + 1, min(k + 4, len(b))):
                # The next row of its table, or the first of the next table
                # (the part of a row on the next page, a table of its own).
                if not (b[m][0] == b[m - 1][0] and b[m][1] == b[m - 1][1] + 1
                        or b[m][0] == b[m - 1][0] + 1 and b[m][1] == 0):
                    break
                words = sorted(words + _words(b[m][4]))
                if tuple(words) in bags:
                    end = m
                    break
        if end is None:
            out.append(b[k])
            k += 1
            continue
        rows = [y[4] for y in b[k:end + 1]]
        cells = [Cell([run for x in rows if c < len(x) for run in x[c].runs + [Run(" ")]])
                 for c in range(max(len(x) for x in rows))]
        out.append((t, r, page, bags[tuple(words)], cells))
        k = end + 1
    return out


def _merged_indent(left: list[Cell], right: list[Cell]) -> bool:
    """`left`, the primary row, is the other reading's but for empty cells
    the other does not draw: a sub-table's header, whose first heading the
    page draws over the empty indent cell with no border between, or a narrow
    column Word keeps with hidden borders. Only that way round: a row lacking
    a cell the drawn grid has (a value read one column off) stays a
    disagreement."""
    keys = lambda row: ["".join(c.text().split()) for c in row]
    a, b = keys(left), keys(right)
    while b and not b[-1]:
        b.pop()
    while a and not a[-1]:
        a.pop()
    if not b or len(b) >= len(a):
        return False
    j = 0
    for key in a:
        if j < len(b) and key == b[j]:
            j += 1
        elif key:
            return False
    return j == len(b)


def _rows(doc: Document, by_text: bool = False, furniture: list[str] = ()) -> list[tuple]:
    """(table, row, page, key, cells) of every row with text, in order. The
    readers cut tables differently (a tag tree where Word's tables meet, the
    drawn borders where they stop touching), so rows, not tables, are what
    two readings share. A row whose every cell is page furniture of the
    other reading (a converter keeps the running header as a row) is none."""
    out = []
    for t, table in enumerate(doc.tables()):
        for r, row in enumerate(table.rows):
            # A converter reads the page's text, struck text and all.
            key = _row_key(row, include_deleted=by_text)
            if key and furniture and all(not k or any(k in f for f in furniture) for k in key):
                continue
            if key and by_text:
                # A `|` in a cell is a cell edge to a converter.
                key = ("".join(key).replace("|", "").translate(_TYPOGRAPHY),)
            if key:
                out.append((t, r, table.page, key, row))
    return out


# A converter writes the page's dashes and curly quotes plain (Docling).
_TYPOGRAPHY = str.maketrans({"–": "-", "—": "-", "‘": "'", "’": "'", "“": '"', "”": '"'})
# A word or code a converter keeps broken at a line end: `quali- fying`,
# `ITEM_STOCK_UP- DATE`.
_BROKEN = re.compile(r"(?<=[a-z])- (?=[a-z])|(?<=[A-Z_])- (?=[A-Z_])")


def _words(row: list[Cell], include_deleted: bool = False) -> list[str]:
    return sorted(w for c in row for w in _BROKEN.sub("", c.text(include_deleted=include_deleted))
                  .replace("|", " ").translate(_TYPOGRAPHY).split())


def _row_key(row: list[Cell], include_deleted: bool = False) -> tuple:
    """A row's cells' text with no space, without the empty cells at either
    end: an indent the tag tree holds as the cells of the levels it spans
    (_in_header_column), the drawn grid as one cell, is the same row."""
    keys = ["".join(c.text(include_deleted=include_deleted).split()) for c in row]
    while keys and not keys[-1]:
        keys.pop()
    first = next((i for i, key in enumerate(keys) if key), 0)
    return tuple(keys[first:])


def _row_text(row: list[Cell]) -> str:
    return " | ".join(c.text() for c in row)


def _align(a: list, b: list, paged: bool = True):
    """(i, j, crossed) for the rows of `a` and `b`, each (table, row, page,
    key, cells), in order: rows with equal keys matched by content
    (difflib), None on the side that has nothing there; equal rows pages
    apart are no pair (_near), each a row the other reading does not have
    there. The rows between them pair by their place (_pair_block): on the
    same page or the next only. Of the rows left with nothing on the other
    side, a row of each reading with the same key on the same page, at the
    same place on it (_same_place), is a pair the two readings hold in
    another order (`crossed`), each row in one such pair. Rows with the
    same text at two places are two rows, each missing from one reading.

    Not `paged` (a converter's reading, whose rows carry their table's page
    at most), the rows between equal ones are paired in order, as they
    come, and none is crossed."""
    keys_a, keys_b = [x[3] for x in a], [y[3] for y in b]
    events: list = []
    matcher = difflib.SequenceMatcher(None, keys_a, keys_b, autojunk=False)
    for op, i1, i2, j1, j2 in matcher.get_opcodes():
        if op == "equal":
            for i, j in zip(range(i1, i2), range(j1, j2)):
                events += [(i, j)] if not paged or _near(a[i], b[j]) else [(i, None), (None, j)]
        elif paged:
            events += _pair_block(a, b, range(i1, i2), range(j1, j2))
        else:
            n = min(i2 - i1, j2 - j1)
            events += zip(range(i1, i1 + n), range(j1, j1 + n))
            events += [(i, None) for i in range(i1 + n, i2)] + [(None, j) for j in range(j1 + n, j2)]
    if not paged:
        yield from ((i, j, False) for i, j in events)
        return
    free: dict = {}             # (key, page) -> the rows of b left over there
    for i, j in events:
        page = _row_page(b[j]) if i is None else None
        if page is not None:
            free.setdefault((keys_b[j], page), []).append(j)
    crossed: dict = {}
    for i, j in events:
        page = _row_page(a[i]) if j is None else None
        if page is None:
            continue
        here = [k for k in free.get((keys_a[i], page), ()) if _same_place(a[i], b[k])]
        if here:
            crossed[i] = here[0]
            free[(keys_a[i], page)].remove(here[0])
    held = set(crossed.values())
    for i, j in events:
        if i is None and j in held:
            continue
        if j is None and i in crossed:
            yield i, crossed[i], True
        else:
            yield i, j, False


def _same_place(x: tuple, y: tuple) -> bool:
    """Two rows at the same place on their page: the centre of one's text
    there (its runs' boxes on the row's page) inside the other's, within
    EDGE; False where a run carries no box."""
    boxes = [_box([r for r in _text_runs(r for c in row[4] for r in c.runs) if r.page == _row_page(row)])
             for row in (x, y)]
    if None in boxes:
        return False

    def within(box, outer) -> bool:
        middle = ((box[0] + box[2]) / 2, (box[1] + box[3]) / 2)
        return (outer[0] - EDGE <= middle[0] <= outer[2] + EDGE
                and outer[1] - EDGE <= middle[1] <= outer[3] + EDGE)

    return within(boxes[0], boxes[1]) or within(boxes[1], boxes[0])


def _near(x: tuple, y: tuple) -> bool:
    """Two rows on the same page or the next (a row the page breaks starts
    on one page in one reading and the next in the other); a row whose runs
    carry no page (a Word file's, a converter's) is near any."""
    p, q = _row_page(x), _row_page(y)
    return p is None or q is None or abs(p - q) <= 1


def _pair_block(a: list, b: list, rows_a: range, rows_b: range) -> list:
    """(i, j) for a block of rows the readings do not have alike, in order.
    Rows whose text is the same, whatever cells it is cut into (a header
    with an empty indent cell the other reading draws no border for), pair
    first, where near (_near); the rows between those pair in order where
    near; the rest have None on the other side. A row is never paired with
    another reading's row pages away (a cover page that repeats a table
    printed six pages on)."""
    loose_a = ["".join(a[i][3]) for i in rows_a]
    loose_b = ["".join(b[j][3]) for j in rows_b]
    blocks = difflib.SequenceMatcher(None, loose_a, loose_b, autojunk=False).get_matching_blocks()
    anchors = [(rows_a[k], rows_b[m]) for block in blocks
               for k, m in zip(range(block.a, block.a + block.size), range(block.b, block.b + block.size))
               if _near(a[rows_a[k]], b[rows_b[m]])]
    events: list = []
    i, j = rows_a.start, rows_b.start
    for anchor_a, anchor_b in anchors + [(rows_a.stop, rows_b.stop)]:
        while i < anchor_a and j < anchor_b:
            if _near(a[i], b[j]):
                events.append((i, j))
                i, j = i + 1, j + 1
            elif _row_page(a[i]) < _row_page(b[j]):
                events.append((i, None))
                i += 1
            else:
                events.append((None, j))
                j += 1
        events += [(k, None) for k in range(i, anchor_a)]
        events += [(None, k) for k in range(j, anchor_b)]
        if anchor_a < rows_a.stop:
            events.append((anchor_a, anchor_b))
        i, j = anchor_a + 1, anchor_b + 1
    return events


def _text_runs(runs) -> list:
    return [r for r in runs if r.text.strip() and r.status in (KEPT, INSERTED)]


def _box(runs) -> tuple | None:
    """The box around the runs' boxes, or None where one has none."""
    boxes = [r.bbox for r in runs]
    if not boxes or any(box is None for box in boxes):
        return None
    return (min(x[0] for x in boxes), min(x[1] for x in boxes),
            max(x[2] for x in boxes), max(x[3] for x in boxes))


def _inside(box, outer) -> bool:
    return (outer[0] - EDGE <= box[0] and box[2] <= outer[2] + EDGE
            and outer[1] - EDGE <= box[1] and box[3] <= outer[3] + EDGE)


def _paragraph_parts(doc: Document) -> dict:
    """{page: [(text, box)]}: the reading's text outside its tables, each
    block's part on each page, in order, its whitespace removed; a part
    whose runs carry no box has None."""
    out: dict = {}
    for block in doc.blocks:
        if isinstance(block, Table):
            continue
        parts: dict = {}
        for run in _text_runs(getattr(block, "runs", [])):
            if run.page is not None:
                parts.setdefault(run.page, []).append(run)
        for page, runs in parts.items():
            text = "".join(join_runs(runs).split())
            if text:
                out.setdefault(page, []).append((text, _box(runs)))
    return out


def _held_as_paragraphs(a: list, secondary: Document) -> tuple[list, int]:
    """(the rows of `a` left, how many were taken): the rows the other
    reading holds as its text outside its tables there. A row is taken when
    its whole text, on one page, is that of consecutive paragraphs of the
    other reading on its page, each lying over the row (its box's centre in
    the row's): the same text at the same place. Each paragraph holds one
    row. A row with the same text elsewhere on the page, or on another, is
    left to the alignment."""
    parts = _paragraph_parts(secondary)
    used: set = set()
    left, taken = [], 0
    for x in a:
        span = _paragraphs_over(x, parts, used)
        if span is None:
            left.append(x)
        else:
            used |= span
            taken += 1
    return left, taken


def _paragraphs_over(x: tuple, parts: dict, used: set) -> set | None:
    runs = _text_runs(r for c in x[4] for r in c.runs)
    pages = {r.page for r in runs}
    box = _box(runs)
    if box is None or len(pages) != 1 or None in pages:
        return None
    page = pages.pop()
    key, lines = "".join(x[3]), parts.get(page, [])

    def over(part) -> bool:
        if part is None:
            return False
        middle = ((part[0] + part[2]) / 2, (part[1] + part[3]) / 2)
        return (box[0] - EDGE <= middle[0] <= box[2] + EDGE
                and box[1] - EDGE <= middle[1] <= box[3] + EDGE)

    for start in range(len(lines)):
        text, k = "", start
        while k < len(lines) and (page, k) not in used and over(lines[k][1]) \
                and key.startswith(text + lines[k][0]):
            text += lines[k][0]
            k += 1
            if text == key:
                return {(page, m) for m in range(start, k)}
    return None


def _joined_cells(left: list[Cell], right: list[Cell]) -> bool:
    """`left`, the primary row, is the other reading's drawn row `right`
    with some drawn cell's text split over two or more of its cells: each
    of its cells with text lies wholly inside one drawn cell (every run's
    box inside that cell's box, on its page), in the drawn cells' order,
    and each drawn cell's text is the text of the cells inside it, joined
    in their order. The other reading finds no border between those cells
    (Word's narrow column with hidden borders holding `/`; a header bar), so
    which of them holds which part is not checked: only their joined text.

    The primary's cells never fall behind the drawn ones: the cells before
    each, empty ones included, must be as many as the drawn cells before its
    own, counted from the previous cell with text. A row lacking a cell the
    drawn grid has, its values one column off, stays a disagreement, as in
    _merged_indent (a value read one column off), even where another drawn
    cell holds two of its cells. So does a cell over a drawn border, cells
    in another order, or a drawn cell whose text is not theirs.

    A limit: the cells are compared by their joined text, never one by one.
    The ruled-grid reading holds a drawn cell as one run with the cell's box,
    no word's position, and the page draws no border between the parts, so
    nothing in the second reading says where the split falls; the page shows
    one only as a wide gap between words, which the ruled grid's own rules
    take only where several rows line up (_find_invisible_borders): a gap in
    one row of its drawn table, or text centred there, is too little evidence
    for that rule."""
    boxes = []                  # each drawn cell's box, by page
    for cell in right:
        pages: dict = {}
        for run in _text_runs(cell.runs):
            if run.page is not None and run.bbox is not None:
                pages.setdefault(run.page, []).append(run)
        boxes.append({page: _box(runs) for page, runs in pages.items()})
    groups: list = [[] for _ in right]
    last, previous = 0, None    # the drawn cell and the index of the last cell with text
    for index, cell in enumerate(left):
        key = "".join(cell.text().split())
        if not key:
            continue
        runs = _text_runs(cell.runs)
        if any(r.bbox is None or r.page is None for r in runs):
            return False
        homes = [d for d, box in enumerate(boxes)
                 if all(r.page in box and _inside(r.bbox, box[r.page]) for r in runs)]
        if len(homes) != 1 or homes[0] < last \
                or homes[0] - last > (index - previous if previous is not None else index):
            return False
        previous, last = index, homes[0]
        groups[last].append(key)
    return any(len(g) > 1 for g in groups) and all(
        "".join(g) == "".join(c.text().split()) for g, c in zip(groups, right))


def markdown_document(markdown: str, *, source: str, reader: str, sha256: str = "") -> Document:
    """A Markdown conversion as a Document of its tables, on no particular page (the converters do not say where
    a page ends)."""
    doc = read_markdown(markdown, source=source, reader=reader, sha256=sha256)
    doc.blocks = [b for b in doc.blocks if isinstance(b, Table)]
    return doc


def docling_document(data: dict, *, source: str, sha256: str = "") -> Document:
    """Docling's reading (its document as a dict) as a Document: its body's
    tables, cell by cell from TableFormer's grid, and its text, in order and
    on their pages, with the page furniture left out. Its Markdown would
    fuse a table's header rows into one and lose the pages. A row the page
    breaks, Docling keeps in two; it is joined as the primary readers join it."""
    from .page_breaks import join_page_split_rows

    blocks: list = []

    def page_of(item):
        return item["prov"][0]["page_no"] - 1 if item.get("prov") else None

    def walk(ref: str):
        _, kind, index = ref.split("/")
        item = data[kind][int(index)]
        if item.get("content_layer", "body") != "body":
            return
        if kind == "tables":
            page, grid = page_of(item), item["data"]
            rows = [[Cell() for _ in range(grid["num_cols"])] for _ in range(grid["num_rows"])]
            for c in grid["table_cells"]:
                r, k = c["start_row_offset_idx"], c["start_col_offset_idx"]
                if c["text"].strip() and r < len(rows) and k < len(rows[r]):
                    rows[r][k] = Cell([Run(c["text"], page=page)], col_span=c.get("col_span", 1))
            blocks.append(Table(rows, page))
            return
        if kind == "texts" and item.get("text", "").strip():
            blocks.append(Paragraph([Run(item["text"], page=page_of(item))]))
        for child in item.get("children", []):
            walk(child["$ref"])

    for child in data["body"]["children"]:
        walk(child["$ref"])
    join_page_split_rows(blocks)
    return Document(source=source, sha256=sha256, reader="docling", blocks=blocks)


class SecondReaderUnavailable(Exception):
    """The second reader asked for is not installed."""


def secondary_for(path: Path, primary: Document, *, reader: str = "auto",
                  why: list[str] | None = None) -> Document | None:
    """The independent reading to check `primary` against, or None when the
    document has none (and `why`, a list, says why): the drawn borders for a
    tag tree, pdf-inspector's (or markitdown's, for Word) Markdown for the
    ruled grid and the Word grid. `reader="docling"` asks Docling and its
    TableFormer model instead (the `docling` extra)."""
    from ..ingestion.convert import ConversionError, to_markdown
    from ..ingestion.ruled_pdf import has_ruled_tables, read_ruled_pdf
    from .page_breaks import join_page_split_rows

    path = Path(path)
    if reader == "docling":
        try:
            from docling.datamodel.base_models import InputFormat
            from docling.datamodel.pipeline_options import PdfPipelineOptions
            from docling.document_converter import DocumentConverter, PdfFormatOption
        except ImportError as exc:
            raise SecondReaderUnavailable(
                f"the docling second reading needs docling (pip install 'parseiropdf[docling]'): {exc}") from exc
        # The documents have a text layer: Docling reads it, not an OCR of it.
        options = PdfFormatOption(pipeline_options=PdfPipelineOptions(do_ocr=False))
        converted = DocumentConverter(format_options={InputFormat.PDF: options}).convert(str(path))
        return docling_document(converted.document.export_to_dict(), source=primary.source)
    if primary.reader == "tag-tree":
        if not has_ruled_tables(path):
            if why is not None:
                why.append("the page draws no table borders: the ruled grid, the tag tree's "
                           "second reader, has nothing to read")
            return None
        try:
            drawn = read_ruled_pdf(path, source=primary.source)
        except ConversionError as exc:
            if why is not None:
                why.append(f"the ruled grid could not read the document: {exc}")
            return None
        # Joined past the repeated rows as the tag tree it checks is (page_breaks).
        join_page_split_rows(drawn.blocks, second_reading=True)
        return drawn
    markdown, backend = to_markdown(path)
    return markdown_document(markdown, source=primary.source, reader=backend)
