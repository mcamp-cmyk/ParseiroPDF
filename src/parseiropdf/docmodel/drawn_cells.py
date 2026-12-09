"""Tagged table text put back in the cells the page draws.

Word's tag tree sometimes files a run in the wrong cell: a row's Description
in the cell above, the cells of two rows fused column by column (a header
table), the next page's header word at the end of a cell, a row's cells in
the table above and its name in the row below, or the next table's title
line in the bottom row's empty cell. Where the page draws its
borders, the ruled grid reads the cells as drawn.

regroup_by_drawn_cells finds each tagged cell holding text of two drawn
cells (on one page; over a page break only when the second drawn row also
holds another tagged row's text, since a row the page break splits is one
cell the ruled grid may not join), and each drawn row two tagged rows share
on two pages (a row the tag tree split where the page breaks, the part on
the next page tagged as a row of its own), and each tagged row whose cells
lie in one drawn row of their own, in order, but at other columns (a row
under a cell merged down the rows, which Word tags without a cell there),
takes every tagged row and table sharing
a drawn row with it, and rebuilds those rows from the drawn rows, each run
in the drawn cell it lies in. The runs are the tag tree's (their text,
status, ActualText): only where they sit changes. It leaves the tables as
tagged, and records why, when the drawn grid cannot be trusted there: text
it holds in no cell, a drawn row wider than the tagged table (a border the
ruled grid inferred), or text outside the tables between two tables to be
joined.
"""
from __future__ import annotations

from .model import Cell, Document, Run, Table

# How far outside a drawn cell's text a run's centre may lie and still be
# in that cell.
_SLACK = 0.5


def regroup_by_drawn_cells(doc: Document, drawn: Document) -> list[dict]:
    """Regroup `doc`'s misfiled table rows into `drawn`'s cells, in place.

    Returns one region per misfiling: {"kind": "regrouped", "page", "rows",
    "into"} when rebuilt, {"kind": "moved", "page", "text"} when only the
    runs of another table's row moved to it, {"kind": "misfiled", "page",
    "reason", "text"} when left as tagged.
    """
    where = _locator(drawn)
    regions = _split_outside_runs(doc, where)
    units, place, rows_of = [], {}, {}
    for bi, block in enumerate(doc.blocks):
        if not isinstance(block, Table):
            continue
        for ri, row in enumerate(block.rows):
            unit = (bi, ri)
            units.append(unit)
            for cell in row:
                for run in _boxed(cell.runs):
                    place[id(run)] = where(run)
            rows_of[unit] = {place[id(r)][:2] for c in row for r in _boxed(c.runs) if place[id(r)]}
    holders: dict[tuple, set] = {}
    for unit, drawn_rows in rows_of.items():
        for d in drawn_rows:
            holders.setdefault(d, set()).add(unit)

    def misfiled(unit, cell) -> bool:
        cells = {place[id(r)] for r in _boxed(cell.runs) if place[id(r)]}
        if len(cells) < 2:
            return False
        if len({r.page for r in _boxed(cell.runs) if place[id(r)]}) == 1:
            return True
        return any(holders[c[:2]] - {unit} for c in cells)

    pages = {unit: {r.page for c in doc.blocks[unit[0]].rows[unit[1]] for r in _boxed(c.runs)}
             for unit in units}

    def two_rows_in_one(unit) -> bool:
        """Its runs start two drawn rows, each in column one: two rows
        the tag tree tagged as one (a row continued over a page break has
        no text in column one of its second part)."""
        bi, ri = unit
        starts = {place[id(r)][:2] for c in doc.blocks[bi].rows[ri] for r in _boxed(c.runs)
                  if place.get(id(r)) and place[id(r)][2] == 0}
        return len(starts) > 1

    def in_two_tables(unit) -> bool:
        """Its runs on one page lie in two drawn tables: the next table's
        title line, which the page draws as a table of its own, filed in
        the row's empty cell."""
        tables = {}
        for c in doc.blocks[unit[0]].rows[unit[1]]:
            for r in _boxed(c.runs):
                if place[id(r)]:
                    tables.setdefault(r.page, set()).add(place[id(r)][0])
        return any(len(t) > 1 for t in tables.values())

    def rows_on_one_page(unit) -> bool:
        """Its runs on one page lie in two drawn rows: two rows the tag tree
        tagged as one, cell by cell (a title line in the first cell, the
        header below it in the others)."""
        bi, ri = unit
        drawn_rows: dict = {}
        for c in doc.blocks[bi].rows[ri]:
            for r in _boxed(c.runs):
                if place[id(r)]:
                    drawn_rows.setdefault(r.page, set()).add(place[id(r)][:2])
        # Only drawn rows of its own: a drawn row another tagged row shares
        # (a header read with the row below as one) vouches for neither.
        return any(len(d) > 1 and all(holders[x] == {unit} for x in d)
                   for d in drawn_rows.values())

    def runs_in(unit, d):
        bi, ri = unit
        return [r for c in doc.blocks[bi].rows[ri] for r in _boxed(c.runs)
                if place[id(r)] and place[id(r)][:2] == d]

    def split_on_one_line(unit) -> bool:
        """Its drawn row is another tagged row's too, their text in it on
        one line of one page: one row the tag tree split across two (a
        header, its first word with the title line above it, the rest in
        the next row). Rows on two lines of one drawn row are rows the page
        draws no border between: no sign of a split."""
        for d in rows_of[unit]:
            mine = runs_in(unit, d)
            for other in holders[d] - {unit}:
                theirs = runs_in(other, d)
                if mine and theirs and len({r.page for r in mine + theirs}) == 1 and all(
                        a.bbox[1] < b.bbox[3] and b.bbox[1] < a.bbox[3] for a in mine for b in theirs):
                    return True
        return False

    def first_column(d) -> int:
        row = drawn.blocks[d[0]].rows[d[1]]
        return next((k for k, c in enumerate(row) if c.text().strip()), len(row))

    def nodes_over_a_page_break(unit) -> bool:
        """A cell's runs lie in drawn rows on two pages, the later starting
        in the very column of the earlier or before it: two rows, not one
        the page breaks (a split row goes on in a later column, and the
        drawn reading joins it). Such are two nodes of one level of a tree
        printed as a table."""
        bi, ri = unit
        for c in doc.blocks[bi].rows[ri]:
            at = sorted({(r.page, place[id(r)][:2]) for r in _boxed(c.runs) if place[id(r)]})
            if any(q > p and d2 != d1 and first_column(d2) <= first_column(d1)
                   and holders[d1] == holders[d2] == {unit}
                   for p, d1 in at for q, d2 in at):
                return True
        return False

    def split_at_a_page_break(unit) -> bool:
        """Its drawn row is also another tagged row's, on another page: one
        row the tag tree split where the page breaks."""
        return any(pages[other] and pages[unit] and pages[other].isdisjoint(pages[unit])
                   for d in rows_of[unit] for other in holders[d] - {unit})

    def shifted(unit) -> bool:
        """Its cells lie in the drawn cells of one drawn row, which holds no
        other tagged row's text, each in its own and in order, but not at
        their tagged columns: a row under a cell merged down the rows, which
        Word tags without a cell there (or with one too many)."""
        bi, ri = unit
        row = doc.blocks[bi].rows[ri]
        if len(rows_of[unit]) != 1 or holders[next(iter(rows_of[unit]))] != {unit}:
            return False
        (t, r), = rows_of[unit]
        column, at = 0, []
        for cell in row:
            cells = {place[id(x)] for x in _boxed(cell.runs)}
            if None in cells or len(cells) > 1:
                return False
            if cells:
                at.append((column, next(iter(cells))[2]))
            column += cell.col_span
        drawn_columns = [c for _, c in at]
        return (drawn_columns == sorted(set(drawn_columns)) and len(drawn.blocks[t].rows[r]) >= column
                and any(tagged != drawn_column for tagged, drawn_column in at))

    order = {unit: k for k, unit in enumerate(units)}
    plans, done = [], set()
    for unit in units:
        bi, ri = unit
        if unit in done or not (any(misfiled(unit, c) for c in doc.blocks[bi].rows[ri])
                                or split_at_a_page_break(unit) or two_rows_in_one(unit)
                                or in_two_tables(unit) or rows_on_one_page(unit)
                                or nodes_over_a_page_break(unit) or split_on_one_line(unit)):
            continue
        span, drawn_rows = _closure(unit, units, order, rows_of, holders)
        done.update(span)
        reason = _refusal(doc, drawn, span, drawn_rows, place)
        page = _first_page(doc, span)
        if reason == "text between the tables":
            # A word of another table's row (a header's last word filed in the cell
            # above it, past the next table's title line): only it moves.
            moved = _move_strays(doc, span, place, holders)
            if moved:
                regions.append({"kind": "moved", "page": page, "text": " | ".join(moved)[:200]})
                continue
        if reason:
            regions.append({"kind": "misfiled", "page": page, "reason": reason,
                            "text": _text(doc, span)[:200]})
            continue
        rebuilt = _rebuild(doc, drawn, span, sorted(drawn_rows), place)
        plans.append((span, rebuilt))
        regions.append({"kind": "regrouped", "page": page, "rows": len(span), "into": len(rebuilt)})
    # Then the shifted rows no misfiling took in: each is a span of its own,
    # left as tagged (no flag: nothing is misfiled) where the drawn grid
    # cannot vouch for it.
    for unit in units:
        if unit in done or not shifted(unit):
            continue
        span, drawn_rows = [unit], rows_of[unit]
        if _refusal(doc, drawn, span, drawn_rows, place):
            continue
        rebuilt = _rebuild(doc, drawn, span, sorted(drawn_rows), place)
        plans.append((span, rebuilt))
        regions.append({"kind": "regrouped", "page": _first_page(doc, span), "rows": 1,
                        "into": len(rebuilt)})
    for span, rebuilt in sorted(plans, key=lambda plan: order[plan[0][0]], reverse=True):
        (b0, r0), (b1, r1) = span[0], span[-1]
        first, last = doc.blocks[b0], doc.blocks[b1]
        doc.blocks[b0:b1 + 1] = [Table(first.rows[:r0] + rebuilt + last.rows[r1 + 1:], first.page)]
    return regions


def _split_outside_runs(doc: Document, where) -> list[dict]:
    """A run in no drawn cell, on a later page than the rest of its row,
    which the drawn cells hold: text outside the tables (the next page's
    title line) the tag tree filed in the row's cell. It becomes a row of
    its own after that row, where the page has it. So does the text in no
    drawn cell that starts a cell above all of its row on the page (the
    next table's title line before the header's first word): a row of its
    own before that row."""
    regions = []
    for block in doc.blocks:
        if not isinstance(block, Table):
            continue
        out = []
        for row in block.rows:
            mapped = [r for c in row for r in _boxed(c.runs) if where(r) is not None]
            if mapped:
                first = min(r.page for r in mapped)
                top = max(r.bbox[3] for r in mapped if r.page == first)
                before = []
                for cell in row:
                    runs = _boxed(cell.runs)
                    k = next((i for i, r in enumerate(cell.runs) if r in runs and where(r) is not None), None)
                    lead = _boxed(cell.runs[:k]) if k else []
                    if lead and all(r.page == first and r.bbox[1] > top for r in lead):
                        before += _trim(cell.runs[:k])
                        cell.runs = _trim(cell.runs[k:])
                if before:
                    out.append([Cell(before)])
                    regions.append({"kind": "moved", "page": before[0].page,
                                    "text": "".join(r.text for r in before)[:200]})
            out.append(row)
            if not mapped:
                continue
            last = max(r.page for r in mapped)
            pulled = []
            for cell in row:
                runs = _boxed(cell.runs)
                k = next((i for i, r in enumerate(cell.runs) if r in runs and r.page > last
                          and where(r) is None
                          and all(where(x) is None for x in _boxed(cell.runs[i:]))), None)
                if k is not None:
                    pulled += _trim(cell.runs[k:])
                    cell.runs = _trim(cell.runs[:k])
            if pulled:
                out.append([Cell(pulled)])
                regions.append({"kind": "moved", "page": pulled[0].page,
                                "text": "".join(r.text for r in pulled)[:200]})
        block.rows = out
    return regions


def _move_strays(doc, span, place, holders) -> list[str]:
    """Move each run a tagged row holds for another table's drawn row into
    the tagged row that holds the rest of it, at its drawn column. A run is
    a stray when its drawn row is not the one most of its row's runs are in
    and another table's tagged row holds that drawn row."""
    import collections

    def homes_of(unit):
        bi, ri = unit
        return collections.Counter(place[id(r)][:2] for c in doc.blocks[bi].rows[ri]
                                   for r in _boxed(c.runs) if place.get(id(r)))

    def home(unit):
        """The drawn row most of a tagged row's runs lie in, when most do."""
        homes = homes_of(unit)
        if not homes:
            return None
        (d, n), total = homes.most_common(1)[0], sum(homes.values())
        return d if n * 2 > total else None

    def claimed(unit, d):
        """Another table's tagged row is at home in drawn row `d`."""
        return any(v[0] != unit[0] and home(v) == d for v in holders.get(d, ()))

    moves = []
    for unit in span:
        bi, ri = unit
        mine = home(unit)
        if mine is None:
            # No majority (a node of one other run):
            # the row's own drawn row is the one no other table claims.
            free = [d for d in homes_of(unit) if not claimed(unit, d)]
            mine = free[0] if len(free) == 1 else None
        if mine is None:
            continue
        for cell in doc.blocks[bi].rows[ri]:
            for run in _boxed(cell.runs):
                at = place[id(run)]
                if at is None or at[:2] == mine:
                    continue
                # Moved only to a row of another table at home in that
                # drawn row.
                owners = [v for v in holders.get(at[:2], ()) if v[0] != bi and home(v) == at[:2]]
                if owners:
                    moves.append((unit, cell, run, at, owners[0]))
    if not moves:
        return []
    for unit, cell, run, at, (bj, rj) in moves:
        cell.runs = _trim([r for r in cell.runs if r is not run])
        target = doc.blocks[bj].rows[rj]
        columns = []
        for c in target:
            first = next((place[id(r)] for r in _boxed(c.runs) if place.get(id(r))), None)
            columns.append(first[2] if first and first[:2] == at[:2] else None)
        same = next((k for k, col in enumerate(columns) if col == at[2]), None)
        if same is not None:
            target[same].runs = target[same].runs + [Run(" "), run]
            continue
        index = sum(1 for col in columns if col is not None and col < at[2])
        index += sum(1 for k, col in enumerate(columns[:index]) if col is None)
        if index < len(target) and columns[index] is None and not _boxed(target[index].runs):
            target[index].runs = [run]
        else:
            target.insert(index, Cell([run]))
    return [m[2].text for m in moves]


def _boxed(runs):
    return [r for r in runs if r.bbox is not None and r.text.strip()]


def _locator(drawn: Document):
    """run -> (table, row, cell) of the drawn cell it lies in, or None."""
    boxes: dict[int, list] = {}
    for ti, table in enumerate(drawn.blocks):
        if not isinstance(table, Table):
            continue
        for ri, row in enumerate(table.rows):
            for ci, cell in enumerate(row):
                runs = _boxed(cell.runs)
                for page in {r.page for r in runs}:
                    on = [r.bbox for r in runs if r.page == page]
                    boxes.setdefault(page, []).append(
                        (min(b[0] for b in on), min(b[1] for b in on),
                         max(b[2] for b in on), max(b[3] for b in on), (ti, ri, ci)))

    def where(run: Run):
        x, y = (run.bbox[0] + run.bbox[2]) / 2, (run.bbox[1] + run.bbox[3]) / 2
        hits = [b[4] for b in boxes.get(run.page, ())
                if b[0] - _SLACK <= x <= b[2] + _SLACK and b[1] - _SLACK <= y <= b[3] + _SLACK]
        return hits[0] if len(hits) == 1 else None

    return where


def _closure(unit, units, order, rows_of, holders):
    """The tagged rows to rebuild from `unit`: every row between the first
    and last that share a drawn row with it, and the drawn rows they hold."""
    todo = {unit}
    while True:
        ks = [order[u] for u in todo]
        todo = set(units[min(ks):max(ks) + 1])
        drawn_rows = set().union(*(rows_of[u] for u in todo))
        more = set().union(*(holders[d] for d in drawn_rows)) - todo
        if not more:
            return units[min(ks):max(ks) + 1], drawn_rows
        todo |= more


def _refusal(doc, drawn, span, drawn_rows, place) -> str | None:
    blocks = sorted({bi for bi, _ in span})
    for k in range(blocks[0], blocks[-1] + 1):
        if k not in blocks and _block_text(doc.blocks[k]).strip():
            return "text between the tables"
    if any(place[id(r)] is None for bi, ri in span for c in doc.blocks[bi].rows[ri]
           for r in _boxed(c.runs)):
        return "text in no drawn cell"
    widest = max(len(row) for bi in blocks for row in doc.blocks[bi].rows)
    for t, r in drawn_rows:
        row = drawn.blocks[t].rows[r]
        if len(row) <= widest:
            continue
        # Wider than the tagged table, it is vouched for only when each of
        # its cells with text has it from a tagged cell of its own (a
        # header tagged as two tables): one tagged cell across two drawn
        # cells is a border the ruled grid inferred.
        # Only for a row two tagged rows share (the split the tag tree made).
        sources = [({place[id(x)][2] for x in _boxed(c.runs) if place[id(x)] and place[id(x)][:2] == (t, r)}, unit)
                   for unit in span for c in doc.blocks[unit[0]].rows[unit[1]]]
        sources = [(cols, unit) for cols, unit in sources if cols]
        texts = sum(1 for c in row if c.text().strip())
        if (len({unit for _, unit in sources}) < 2 or any(len(cols) > 1 for cols, _ in sources)
                or len(set().union(*(cols for cols, _ in sources))) < texts):
            return "the drawn rows are wider than the tagged table"
    return None


def _rebuild(doc, drawn, span, drawn_rows, place) -> list[list[Cell]]:
    shape = {d: drawn.blocks[d[0]].rows[d[1]] for d in drawn_rows}
    runs_of = {d: [[] for _ in shape[d]] for d in drawn_rows}
    sources = {d: set() for d in drawn_rows}    # (tagged row, drawn column) drawn from
    for unit in span:
        bi, ri = unit
        for cell in doc.blocks[bi].rows[ri]:
            target = None
            for run in cell.runs:
                at = place.get(id(run))
                if at is not None:
                    sources[at[:2]].add((unit, at[2]))
                    into = runs_of[at[:2]][at[2]]
                    if at != target and into and not into[-1].text.endswith(" "):
                        into.append(Run(" "))
                    target = at
                if target is not None:
                    runs_of[target[:2]][target[2]].append(run)
    out: list[list[Cell]] = []
    previous = None
    for d in drawn_rows:
        if previous is not None and _continues(d, previous, runs_of, sources, shape):
            # The tag tree put this drawn row's text with the row above,
            # cell for cell, and the page break between them is where the
            # ruled grid did not join a split row: one row.
            for ci, runs in enumerate(runs_of[d]):
                runs = _trim(runs)
                if runs:
                    if out[-1][ci].runs:
                        out[-1][ci].runs.append(Run(" "))
                    out[-1][ci].runs.extend(runs)
            continue
        out.append([Cell(_trim(runs), continued=shape[d][ci].continued and not _trim(runs))
                    for ci, runs in enumerate(runs_of[d])])
        previous = d
    return out


def _continues(d, previous, runs_of, sources, shape) -> bool:
    pages = lambda row: [r.page for runs in runs_of[row] for r in _boxed(runs)]
    # A row the page breaks goes on in a later column than it starts in.
    start = lambda row: next((k for k, runs in enumerate(runs_of[row]) if _boxed(runs)), len(runs_of[row]))
    return (bool(sources[d]) and sources[d] <= sources[previous]
            and len(shape[d]) == len(shape[previous]) and start(d) > start(previous)
            and bool(pages(d)) and bool(pages(previous)) and min(pages(d)) > max(pages(previous)))


def _trim(runs: list[Run]) -> list[Run]:
    start, end = 0, len(runs)
    while start < end and not runs[start].text.strip():
        start += 1
    while end > start and not runs[end - 1].text.strip():
        end -= 1
    return runs[start:end]


def _block_text(block) -> str:
    if isinstance(block, Table):
        return "".join(c.text() for row in block.rows for c in row)
    return block.text() if hasattr(block, "text") else ""


def _first_page(doc, span):
    pages = [r.page for bi, ri in span for c in doc.blocks[bi].rows[ri] for r in _boxed(c.runs)]
    return min(pages) if pages else None


def _text(doc, span) -> str:
    return " | ".join(c.text() for bi, ri in span for c in doc.blocks[bi].rows[ri] if c.text())
