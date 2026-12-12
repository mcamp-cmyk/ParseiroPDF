"""Reviewed corrections to a reading, one entry per cell.

A corrections file (YAML: a list of entries, or a mapping whose `corrections` is one) holds entries such as:

    - id: C-1
      anchor: {page: 3, table: 2, row: 4, cell: 1}   # page counted from 1, as the JSON counts them;
                                                     # table, row and cell from 0 as read (row 0 is
                                                     # the table's first row, its header)
      fingerprint: M4                  # the anchored cell's text, exactly; or [M4, "30"]: it and the
                                       # cells to its right (quote what YAML reads otherwise: "30", "NO")
      action: replace                  # move, not_a_table, accept
      value: M6
      explains: [second-reading]       # optional: flags of the reading its place makes obsolete
      reason: ...
      author: ...
      date: ...

`replace` gives a cell new text; `move` puts it in another cell of its table (`value: {cell: N}` on its row, or
`{row: N, cell: N}`); `not_a_table` turns a table (`anchor: {page, table}`, fingerprinted by its first text) into
paragraphs; `accept` changes nothing and records that a flag was reviewed and stands: it names its check
(`check: second-reading`), on the cell, row or table the flag is on, or on a page (`anchor: {page: N}`) with the
flag's text as its fingerprint for a flag on no cell (accounting, a region).

An entry applies only while its fingerprint is the text at its anchor. When the file's text moved (a new edition),
the entry is re-anchored on the one place that holds its fingerprint (a cell, or consecutive cells of one row; a
table, by its first text), and is stale -- flagged, not applied -- when no place, or more than one, does. An empty
cell is in many places: an entry on one is never re-anchored.

**The entries are one batch.** Each is checked on its own (its fields, anchor, value, check, `explains`) and against
the others (two entries changing one cell, a table removed while another entry edits a cell of it): one refused entry
and none is applied, each problem a flag. A stale entry is no refusal: it alone is skipped.

**What settles a flag.** An accept of the flag's check where the flag is: on its cell; a flag on a whole row, on a
cell of that row; a flag on a table, on that table; a flag on no cell, on its page with its text as the fingerprint.
A second-reading flag on a cell or a row can also be made obsolete by a correction of that place, only when the
entry says so (`explains: [second-reading]`). What settled each flag is recorded; an accept or an `explains` that
settles nothing is noted as unused.
"""
from __future__ import annotations

import datetime
from dataclasses import dataclass, field
from pathlib import Path

from .flags import Flag
from .model import DELETED, Cell, Document, Paragraph, Run, Table, row_page

ACTIONS = ("replace", "move", "not_a_table", "accept")
# The checks a verification runs on the reading (verification.py): an accept names one. Not
# second-reading-unavailable: a second reading that never ran compared nothing, so no accept settles it.
CHECKS = ("accounting", "accounting-extra", "region", "second-reading", "second-reading-missing",
          "second-reading-merged", "second-reading-unread")
# Those whose flags are on a cell or a row: a correction of that place may explain one. The others' flags are on no
# cell: only a page accept settles them.
EXPLAINS_CHECKS = ("second-reading", "second-reading-missing", "second-reading-merged")
ENTRY_FIELDS = ("id", "author", "date", "anchor", "fingerprint", "action", "value", "check", "explains", "reason")
_REQUIRED = ("id", "anchor", "fingerprint", "action")
_PLACE = ("table", "row", "cell")


@dataclass
class Correction:
    id: str
    # page (from 0 here: load_corrections takes it from 1), table, row, cell.
    anchor: dict
    # The anchored cell's text; or a list: that cell's and the cells' to its right, in order.
    fingerprint: str | list[str]
    action: str
    value: object = None
    check: str = ""             # an accept: the one check it accepts
    explains: list[str] = field(default_factory=list)
    reason: str = ""
    author: str = ""
    date: str = ""
    # Where it applied: its anchor, or where its fingerprint moved; empty when not applied.
    applied_at: dict = field(default_factory=dict, compare=False)


def _index(value) -> bool:
    """A count from 0, as anchors count tables, rows and cells."""
    return isinstance(value, int) and not isinstance(value, bool) and value >= 0


def _yaml(value) -> str:
    return "null" if value is None else type(value).__name__


def fingerprint_text(c: Correction) -> str:
    """The fingerprint as one string: a list's cell texts joined by " | "."""
    fp = c.fingerprint
    return " | ".join(map(str, fp)) if isinstance(fp, list) else str(fp)


def _fingerprint_problems(c: Correction, anchor: dict) -> list[str]:
    fp = c.fingerprint
    if isinstance(fp, list):
        if not ("row" in anchor and "cell" in anchor):
            return ["a fingerprint on several cells needs a cell anchor"]
        odd = [x for x in fp if not isinstance(x, str)]
        if odd:
            return [f"a fingerprint cell reads as {_yaml(odd[0])} {odd[0]!r} in YAML, not as text: quote it"]
        if not fp or not all(text.strip() for text in fp):
            return ["a fingerprint on several cells names each cell's text, none empty"]
        texts = fp
    elif not isinstance(fp, str):
        return [f"the fingerprint reads as {_yaml(fp)} {fp!r} in YAML, not as text: quote it"]
    elif not fp.strip() and "cell" not in anchor:
        return ["the fingerprint is empty: it names no table and no flag's text"]
    else:
        texts = [fp]
    if "table" in anchor and any(t != " ".join(t.split()) for t in texts):
        return ["the fingerprint has spaces no cell's text has (leading, trailing or doubled): it can never match"]
    return []


def _anchor_problems(c: Correction, action: str | None) -> list[str]:
    a = c.anchor
    if not isinstance(a, dict):
        return [f"the anchor reads as {_yaml(a)}, not as {{page, table, row, cell}}"]
    problems = []
    unknown = sorted(map(str, set(a) - {"page", "secondary", *_PLACE}))
    if unknown:
        problems.append(f"the anchor has {', '.join(unknown)}: it names a page, table, row and cell only (and the "
                        f"secondary rows of a second-reading-missing flag)")
    if "secondary" in a:
        other = a["secondary"]
        if not (action == "accept" and c.check == "second-reading-missing" and all(k in a for k in _PLACE)):
            problems.append("only an accept of second-reading-missing on a cell names a secondary place: the rows "
                            "of the other reading its flag is about")
        elif not (isinstance(other, dict) and set(other) == {"table", "row"} and all(map(_index, other.values()))):
            problems.append(f"the anchor's secondary is {other!r}, not {{table: N, row: N}} as the flag's anchor "
                            f"names it")
    if "page" in a and a["page"] is not None and not _index(a["page"]):
        problems.append(f"the anchor's page is {a['page'] + 1 if _index(a['page'] + 1) else a['page']!r}, not a "
                        f"page counted from 1" if isinstance(a["page"], int) and not isinstance(a["page"], bool)
                        else f"the anchor's page is {a['page']!r}, not a page counted from 1")
    problems += [f"the anchor's {k} is {a[k]!r}, not a count from 0" for k in _PLACE if k in a and not _index(a[k])]
    shape = tuple(k for k in _PLACE if k in a)
    if shape not in ((), ("table",), _PLACE):
        return problems + ["the anchor names a page, a table, or a cell (table, row and cell)"]
    if shape == () and "page" not in a:
        problems.append("an anchor on no table names its page")
    if action in ("replace", "move") and shape != _PLACE:
        problems.append(f"a {action} changes one cell: its anchor names table, row and cell")
    elif action == "not_a_table" and shape != ("table",):
        problems.append("not_a_table names a table: its anchor is {page, table}")
    return problems


def _value_problems(c: Correction, action: str) -> list[str]:
    v = c.value
    if action == "replace":
        if v is None:
            return ["a replace needs the cell's new text as its value"]
        if not isinstance(v, str):
            return [f"the value reads as {_yaml(v)} {v!r} in YAML, not as text: quote it"]
        fp = c.fingerprint
        first = (fp[0] if fp else None) if isinstance(fp, list) else fp
        if isinstance(first, str) and " ".join(v.split()) == first:
            return ["the value is the text the cell already reads: the entry changes nothing"]
        return []
    if action == "move":
        if not isinstance(v, dict) or "cell" not in v or set(v) - {"row", "cell"}:
            return ["a move's value names where its text goes: {cell: N} on its row, or {row: N, cell: N} in its "
                    "table"]
        bad = [k for k in ("row", "cell") if k in v and not _index(v[k])]
        if bad:
            return [f"the move's {k} is {v[k]!r}, not a count from 0" for k in bad]
        if c.fingerprint in ("", [""]):
            return ["the anchored cell is empty: moving it changes nothing"]
        a = c.anchor if isinstance(c.anchor, dict) else {}
        if v["cell"] == a.get("cell") and v.get("row", a.get("row")) == a.get("row"):
            return ["the move puts the cell's text where it is: the entry changes nothing"]
        return []
    if v is not None:
        return [f"{action} takes no value"]
    return []


def _check_problems(c: Correction, action: str) -> list[str]:
    problems = []
    explains = c.explains
    if action == "accept":
        if not isinstance(c.check, str):
            problems.append(f"the check reads as {_yaml(c.check)} {c.check!r} in YAML: quote it")
        elif not c.check:
            problems.append(f"an accept names the check it accepts (check: one of {', '.join(CHECKS)})")
        elif c.check == "second-reading-unavailable":
            problems.append("the second reader did not run, so nothing was compared: an accept cannot settle that; "
                            "reading with a second reader that is installed settles it")
        elif c.check not in CHECKS:
            problems.append(f"an accept of {c.check!r} accepts no check a verification runs ({', '.join(CHECKS)})")
        if explains != []:
            problems.append("an accept explains nothing: it names the check it accepts")
        return problems
    if c.check != "":
        problems.append("only an accept names a check: a correction names the flags it makes obsolete with "
                        "`explains`")
    if explains == []:
        return problems
    if not isinstance(explains, list) or not all(isinstance(x, str) for x in explains):
        return problems + [f"explains is a list of checks ([second-reading]), not {explains!r}"]
    for check in explains:
        if check in CHECKS and check not in EXPLAINS_CHECKS:
            problems.append(f"{check!r} flags are on no cell, so no correction's place holds one: accept them on "
                            f"their page (explains takes {', '.join(EXPLAINS_CHECKS)})")
        elif check not in CHECKS:
            problems.append(f"{check!r} is no check a verification runs (explains takes "
                            f"{', '.join(EXPLAINS_CHECKS)})")
    if len(set(explains)) != len(explains):
        problems.append("explains names a check twice")
    return problems


def validate_entry(c: Correction) -> list[str]:
    """What is wrong with `c` on its own: its action, fingerprint, anchor, value, check and `explains`. Each problem
    is a sentence; none when the entry is well formed."""
    problems = []
    if c.id is None or not str(c.id).strip():
        problems.append("it has no id")
    action = None
    if not isinstance(c.action, str):
        problems.append(f"the action reads as {_yaml(c.action)} {c.action!r} in YAML, not as text "
                        f"({', '.join(ACTIONS)})")
    elif c.action not in ACTIONS:
        problems.append(f"unknown action {c.action!r} ({', '.join(ACTIONS)})")
    else:
        action = c.action
    problems += _fingerprint_problems(c, c.anchor if isinstance(c.anchor, dict) else {})
    problems += _anchor_problems(c, action)
    if action is not None:
        problems += _value_problems(c, action) + _check_problems(c, action)
    return problems


def load_corrections(source) -> list[Correction]:
    """The entries of a corrections file (a path) or of a list of entries (as the file's YAML reads). Raises
    ValueError naming the file and the entry when the file cannot be read or an entry is malformed: a file holding
    one malformed entry is refused whole."""
    import yaml

    if isinstance(source, (str, Path)):
        path = Path(source)
        name = f"{path}: "
        if not path.is_file():
            raise ValueError(f"{name}no such file")
        try:
            data = yaml.safe_load(path.read_text(encoding="utf-8"))
        except (yaml.YAMLError, UnicodeDecodeError) as exc:
            raise ValueError(f"{name}not YAML ({exc})") from None
    else:
        name, data = "corrections: ", source
    entries = data.get("corrections") if isinstance(data, dict) else data
    if not isinstance(entries or [], list) or (isinstance(data, dict) and "corrections" not in data):
        raise ValueError(f"{name}the corrections are a list of entries, or a mapping whose `corrections` is one")
    raw = []
    for n, e in enumerate(entries or [], start=1):
        if not isinstance(e, dict):
            raise ValueError(f"{name}entry {n} is not a mapping of fields")
        what = f"correction {e['id']}" if e.get("id") is not None else f"entry {n}"
        missing = [k for k in _REQUIRED if k not in e or (k == "id" and e[k] is None)]
        if missing:
            raise ValueError(f"{name}{what}: it has no {', '.join(missing)}")
        if isinstance(e.get("id"), (list, dict)):
            raise ValueError(f"{name}{what}: the id reads as {_yaml(e['id'])} in YAML, not as a name")
        unknown = sorted(map(str, set(e) - set(ENTRY_FIELDS)))
        if unknown:
            raise ValueError(f"{name}{what}: unknown field {', '.join(unknown)} (an entry has "
                             f"{', '.join(ENTRY_FIELDS)})")
        raw.append(e)
    ids = [str(e["id"]) for e in raw]
    for entry_id in ids:
        if ids.count(entry_id) > 1:
            raise ValueError(f"{name}correction {entry_id}: two entries have this id")
    out = []
    for e in raw:
        anchor = dict(e["anchor"]) if isinstance(e["anchor"], dict) else e["anchor"]
        # The file counts pages from 1, as the JSON does; the reading counts them from 0.
        if isinstance(anchor, dict) and _index(anchor.get("page")):
            anchor["page"] -= 1
        date = e.get("date", "")
        entry = Correction(
            id=str(e["id"]), anchor=anchor,
            fingerprint=list(e["fingerprint"]) if isinstance(e["fingerprint"], list) else e["fingerprint"],
            action=e["action"], value=e.get("value"),
            # As written: `check: no` reads as False, which is refused, not taken for no check.
            check="" if e.get("check") is None else e["check"],
            explains=[] if e.get("explains") is None else e["explains"],
            reason=str(e.get("reason") or ""), author=str(e.get("author") or ""),
            date=date.isoformat() if isinstance(date, datetime.date) else str(date or ""))
        problems = validate_entry(entry)
        if problems:
            raise ValueError(f"{name}correction {entry.id}: " + "; ".join(problems))
        out.append(entry)
    return out


def _table_text(table: Table) -> str:
    return next((c.text() for row in table.rows for c in row if c.text()), "")


def _texts(doc: Document, anchor: dict, count: int) -> list[str] | None:
    """The texts of `count` cells of the anchored row, from the anchored cell rightwards; None when the anchor names
    no cell of the document, or the row ends before the last of them."""
    tables = doc.tables()
    t, r, c = anchor.get("table"), anchor.get("row"), anchor.get("cell")
    if not (isinstance(t, int) and 0 <= t < len(tables)):
        return None
    rows = tables[t].rows
    if not (isinstance(r, int) and 0 <= r < len(rows) and isinstance(c, int) and 0 <= c
            and c + count <= len(rows[r])):
        return None
    return [cell.text() for cell in rows[r][c:c + count]]


def _where(place: dict) -> str:
    return ", ".join(f"{k} {place[k]}" for k in _PLACE if k in place)


def _at_anchor(doc: Document, anchor: dict, count: int) -> str:
    """What the anchor names in `doc`, for a stale entry's flag."""
    tables = doc.tables()
    t, r, c = anchor.get("table"), anchor.get("row"), anchor.get("cell")
    if t >= len(tables):
        return f"the document has {len(tables)} tables"
    if r is None:
        return f"table {t} begins {_table_text(tables[t])!r}"
    rows = tables[t].rows
    if r >= len(rows):
        return f"table {t} has {len(rows)} rows"
    if c + count > len(rows[r]):
        return f"row {r} of table {t} has {len(rows[r])} cells"
    return "it reads " + repr(" | ".join(cell.text() for cell in rows[r][c:c + count]))


def _locate(doc: Document, c: Correction) -> tuple[dict | None, str]:
    """(the anchor `c` applies at in `doc`, ""): its own while the fingerprint is there, else the one place that holds
    it. (None, why) when no place holds it, or more than one: stale. A page accept is where it says: its fingerprint
    is checked against the flags."""
    if "table" not in c.anchor:
        return dict(c.anchor), ""
    tables = doc.tables()
    if "row" not in c.anchor:
        own = c.anchor["table"]
        if own < len(tables) and _table_text(tables[own]) == c.fingerprint:
            return dict(c.anchor), ""
        found = [{"page": table.page, "table": t} for t, table in enumerate(tables)
                 if _table_text(table) == c.fingerprint]
        count = 1
    else:
        cells = c.fingerprint if isinstance(c.fingerprint, list) else [c.fingerprint]
        count = len(cells)
        if _texts(doc, c.anchor, count) == cells:
            return dict(c.anchor), ""
        # An empty cell is in many places: it names none of them.
        found = [] if cells == [""] else [
            {"page": row_page(row, table.page), "table": t, "row": r, "cell": k}
            for t, table in enumerate(tables)
            for r, row in enumerate(table.rows)
            for k in range(len(row) - count + 1)
            if [cell.text() for cell in row[k:k + count]] == cells]
    if len(found) == 1:
        if "secondary" in c.anchor:         # the other reading's rows, as written
            found[0]["secondary"] = c.anchor["secondary"]
        return found[0], ""
    said = f"correction {c.id}: {fingerprint_text(c)!r} is no longer at its anchor ({_at_anchor(doc, c.anchor, count)})"
    if not found:
        return None, said + " or anywhere else in the document"
    places = "; ".join(_where(p) for p in found[:5]) + ("; ..." if len(found) > 5 else "")
    return None, said + f", and {len(found)} places hold it ({places}): which one is meant cannot be told"


def _stale(doc: Document, c: Correction, detail: str) -> Flag:
    return Flag("correction-stale", doc.source, c.anchor.get("page"), detail, fingerprint_text(c),
                {"correction": c.id})


def _refusal(doc: Document, c: Correction, problem: str, check: str = "correction-invalid") -> Flag:
    page = c.anchor.get("page") if isinstance(c.anchor, dict) else None
    return Flag(check, doc.source, page if _index(page) else None,
                f"correction {c.id}: {problem}; no correction is applied until it is settled", fingerprint_text(c),
                {"correction": c.id})


def _destination(c: Correction, where: dict) -> dict:
    """Where a move puts its cell's text: the value's row (else the cell's own) and cell, at the same distance from
    the cell when the cell moved."""
    row = where["row"] + c.value.get("row", c.anchor["row"]) - c.anchor["row"]
    cell = where["cell"] + c.value["cell"] - c.anchor["cell"]
    return {"table": where["table"], "row": row, "cell": cell}


def _edits(c: Correction, where: dict) -> list[dict]:
    """The places an entry located at `where` changes: none for an accept; a whole table for not_a_table; a move's
    two cells; otherwise its cell."""
    if c.action == "accept":
        return []
    if c.action == "not_a_table":
        return [{"table": where["table"]}]
    cell = {k: where[k] for k in _PLACE}
    return [cell, _destination(c, where)] if c.action == "move" else [cell]


def _overlap(a: dict, b: dict) -> bool:
    """Whether two changed places share a cell: a cell and itself, or a table and anything in it."""
    if a["table"] != b["table"]:
        return False
    if "row" not in a or "row" not in b:
        return True
    return a["row"] == b["row"] and a["cell"] == b["cell"]


def _conflicts(located: list[tuple[Correction, dict]]) -> list[tuple[Correction, str]]:
    """The entries that change the same place, or accept the same check at the same place: never composed."""
    problems = []
    changes = [(c, _edits(c, where)) for c, where in located if c.action != "accept"]
    for i, (a, mine) in enumerate(changes):
        for b, theirs in changes[:i]:
            shared = next(((x, y) for x in mine for y in theirs if _overlap(x, y)), None)
            if shared is None:
                continue
            x, y = shared
            if "row" not in x or "row" not in y:
                gone, other = (a, b) if "row" not in x else (b, a)
                inside = y if "row" not in x else x
                problems.append((a, f"correction {gone.id} removes table {inside['table']} (not_a_table) and "
                                    f"correction {other.id} changes {_where(inside)}: a table that is not one has no "
                                    f"cells to correct; keep one of them"))
            else:
                problems.append((a, f"correction {b.id} also changes {_where(x)}: corrections of one cell are not "
                                    f"composed; make them one entry, or drop one"))
    seen: dict[tuple, Correction] = {}
    for c, where in located:
        if c.action != "accept":
            continue
        key = (c.check, tuple((k, where[k]) for k in _PLACE if k in where),
               tuple(sorted(where.get("secondary", {}).items()))) if "table" in where \
            else (c.check, where.get("page"), fingerprint_text(c))
        if key in seen:
            place = _where(where) or f"page {where.get('page', 0) + 1}"
            problems.append((c, f"correction {seen[key].id} already accepts {c.check} at {place}: drop one"))
        seen.setdefault(key, c)
    return problems


def _set_text(cell: Cell, text: str) -> None:
    """The cell reads `text`; its struck text stays, as the page has it."""
    first = next((r for r in cell.runs if r.status != DELETED), cell.runs[0] if cell.runs else None)
    kept = [r for r in cell.runs if r.status == DELETED]
    cell.runs = kept + [Run(text, page=first.page if first else None, bbox=first.bbox if first else None)]


def uncompared_problems(check: str, where: dict, uncompared) -> list[str]:
    """Why an accept of `check` at `where` is refused: it accepts the second reading's finding on rows (or pages) that
    reading never compared (`uncompared`: the stage's unchecked items). Such an accept would settle the flag, not the
    coverage: the stage stays partial whatever settles it."""
    problems = []
    for item in uncompared:
        kind = item.get("kind")
        if check != f"second-reading-{kind}":
            continue
        if kind == "unread":
            first, count = item.get("page"), item.get("pages") or 1
            page = where.get("page") if isinstance(where.get("page"), int) else -1
            if "table" in where or not isinstance(first, int) or not first <= page < first + count:
                continue
            what = f"the rows of page {first + 1}" + (f" and the {count - 1} after it" if count > 1 else "")
        else:
            at = item.get("anchor") or {}
            row, rows = at.get("row"), item.get("rows") or 1
            if "row" not in where or where.get("table") != at.get("table") or "secondary" in where \
                    or not isinstance(row, int) or not row <= where["row"] < row + rows:
                continue
            what = f"table {at['table']}, row {row}" + (f" and the {rows - 1} rows after it" if rows > 1 else "")
        problems.append(f"the second reading never compared {what} ({item.get('text', '')[:60]!r}): an accept "
                        f"settles the flag, not the coverage, and the stage stays partial whatever settles it")
    return problems


def apply_corrections(doc: Document, corrections: list[Correction],
                      uncompared: list[dict] | tuple = ()) -> tuple[list[str], list[Flag]]:
    """Apply `corrections` to `doc` as one batch. `uncompared`: the places the second reading never compared (its
    stage's `unchecked`): an accept of one is refused.

    Returns the ids applied and the flags of the entries that were not: a stale entry (`correction-stale`) alone is
    skipped; an entry refused on its own (`correction-invalid`) or with another (`correction-conflict`) leaves the
    document as it was read, no entry applied."""
    stale: list[Flag] = []
    refused: list[tuple[Correction, str]] = []
    located: list[tuple[Correction, dict]] = []
    for c in corrections:
        c.applied_at = {}
        problems = validate_entry(c)
        if problems:
            refused += [(c, p) for p in problems]
            continue
        where, why = _locate(doc, c)
        if where is None:
            stale.append(_stale(doc, c, why))
        else:
            located.append((c, where))
    tables = doc.tables()
    for c, where in located:
        if c.action == "move":
            to = _destination(c, where)
            rows = tables[to["table"]].rows
            if not (0 <= to["row"] < len(rows) and 0 <= to["cell"] < len(rows[to["row"]])):
                refused.append((c, f"its destination, {_where(to)}, is no cell of its table ({len(rows)} rows)"))
        elif c.action == "accept":
            refused += [(c, problem) for problem in uncompared_problems(c.check, where, uncompared)]
    conflicts = _conflicts(located)
    if refused or conflicts:
        return [], stale + [_refusal(doc, c, p) for c, p in refused] + \
            [_refusal(doc, c, p, "correction-conflict") for c, p in conflicts]
    removed: set[int] = set()
    for c, where in located:
        if c.action == "accept":
            continue
        table = tables[where["table"]]
        if c.action == "replace":
            _set_text(table.rows[where["row"]][where["cell"]], c.value)
        elif c.action == "move":
            source = table.rows[where["row"]][where["cell"]]
            to = _destination(c, where)
            target = table.rows[to["row"]][to["cell"]]
            target.runs = target.runs + ([Run(" ")] if target.text() else []) + \
                [r for r in source.runs if r.status != DELETED]
            source.runs = [r for r in source.runs if r.status == DELETED]
        else:
            removed.add(where["table"])
    if removed:
        gone = [tables[t] for t in removed]
        blocks, doc.blocks = doc.blocks, []
        for block in blocks:
            # By identity: two tables can hold the same text.
            if isinstance(block, Table) and any(block is table for table in gone):
                doc.blocks += [Paragraph([r for cell in row for r in cell.runs + [Run(" ")]][:-1])
                               for row in block.rows if any(cell.text() for cell in row)]
            else:
                doc.blocks.append(block)
    for c, where in located:
        c.applied_at = where
    # Corrections, then accepts.
    return ([c.id for c, _ in located if c.action != "accept"]
            + [c.id for c, _ in located if c.action == "accept"]), stale


def _accepts(c: Correction, where: dict, flag: Flag) -> bool:
    """Whether an accept located at `where` is where `flag` is: on its cell; for a flag on a whole row, on a cell of
    that row; for a flag on a table, on that table; for a flag on no table, on its page with the flag's text as its
    fingerprint. A flag naming the other reading's rows (`secondary`) is one finding per run: the accept names the
    same rows."""
    at = flag.anchor or {}
    if "table" not in where:
        return "table" not in at and where.get("page") == flag.page and fingerprint_text(c) == flag.text
    if at.get("table") != where["table"] or at.get("secondary") != where.get("secondary"):
        return False
    if "row" not in where:
        return "row" not in at
    return at.get("row") == where["row"] and at.get("cell", where["cell"]) == where["cell"]


def _within(at: dict, place: dict) -> bool:
    """Whether a flag anchored `at` is on a place a correction changed: a cell (or the row a flag on a whole row
    names), or a table removed whole. A flag naming the other reading's rows (`secondary`) is about those rows."""
    if at.get("table") != place["table"] or "secondary" in at:
        return False
    if "row" not in place:
        return True
    return at.get("row") == place["row"] and at.get("cell", place["cell"]) == place["cell"]


def _settles(flag: Flag, c: Correction) -> str | None:
    """How an applied entry settles `flag`, or None: "accept", an accept of the flag's check where the flag is;
    "explains", a correction naming the flag's check at a place it changed."""
    where = c.applied_at or c.anchor
    if c.action == "accept":
        return "accept" if c.check == flag.check and _accepts(c, where, flag) else None
    if flag.check in c.explains and flag.check in EXPLAINS_CHECKS and "table" in (flag.anchor or {}) \
            and any(_within(flag.anchor, place) for place in _edits(c, where)):
        return "explains"
    return None


def resolve_flags(flags: list[Flag], corrections: list[Correction],
                  applied: list[str]) -> tuple[list[Flag], list[Flag], list[dict]]:
    """(unresolved flags, notes, resolutions). A flag is settled only by an applied entry that names it: an accept of
    its check where it is, or a correction that `explains` it. Each resolution is {"flag": the flag's JSON, "by":
    [{"correction", "how"}]}. An applied accept, or a check an entry explains, that settles no flag is noted."""
    done = [c for c in corrections if c.id in applied]
    unresolved: list[Flag] = []
    resolutions: list[dict] = []
    used: set[tuple[str, str]] = set()
    for f in flags:
        by = [{"correction": c.id, "how": how} for c in done if (how := _settles(f, c))]
        used.update((b["correction"], f.check) for b in by)
        if by:
            resolutions.append({"flag": f.to_json(), "by": by})
        else:
            unresolved.append(f)
    notes = []
    for c in done:
        page = (c.applied_at or c.anchor).get("page")
        if c.action == "accept" and (c.id, c.check) not in used:
            notes.append(Flag("correction-unused", "", page, f"correction {c.id} accepts a {c.check} flag this "
                              f"reading does not raise where it is", fingerprint_text(c), {"correction": c.id}))
        notes += [Flag("correction-unused", "", page, f"correction {c.id} explains a {check} flag this reading does "
                       f"not raise where it corrects", fingerprint_text(c), {"correction": c.id})
                  for check in c.explains if (c.id, check) not in used]
    return unresolved, notes, resolutions
