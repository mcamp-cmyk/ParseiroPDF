"""Whether a document's reading was checked, and what the checks left open.

A reading is checked in stages, each recorded with its state and why:

- `accounting`: every character the file holds is in the reading (docmodel/accounting.py);
- `regions`: what the reader placed with doubt (text in no tag, text outside every drawn table set in columns, text
  the tags file across drawn cells) is a flag;
- `second-reading`: an independent reading's tables compared with this one's, row by row (docmodel/second_reading.py);
- `corrections`: when a corrections file is given (docmodel/corrections.py).

A stage is `performed` (it ran over all it is meant to check), `partial` (it left places unchecked, listed in
`unchecked`), `skipped` (turned off), `unavailable` (it could not run: its reader is not installed, failed, or found
nothing to read) or `not-applicable` (it means nothing for this reading). A reading is verified only when every stage
was performed or does not apply, and no flag is left unresolved.

Only the document reader's readings (tag tree, ruled grid, Word grid) are checked: the page reader and the
converters have nothing to check them against.
"""
from __future__ import annotations

from importlib import metadata
from pathlib import Path

from .docmodel import second_reading
from .docmodel.accounting import account_docx, account_pdf
from .docmodel.flags import Flag

PERFORMED, PARTIAL, SKIPPED, UNAVAILABLE, NOT_APPLICABLE = (
    "performed", "partial", "skipped", "unavailable", "not-applicable")
SECOND_READERS = ("auto", "docling", "none")
VERIFIED_READERS = frozenset({"tag-tree", "ruled-grid", "word-grid"})
LABELS = {"accounting": "character accounting", "regions": "regions", "second-reading": "second reading",
          "corrections": "corrections"}
_CONVERTERS = ("pdf-inspector", "markitdown", "docling")

# What a reader read with doubt (Document.regions), each a flag. A region the reader repaired ("regrouped") is
# recorded in the reading, not flagged.
_REGIONS = {
    "untagged": "text in no marked content, placed by its position on the page",
    "unreached": "text only the structure tree's ParentTree reaches, placed by position",
    "unruled": "text outside every table the page draws",
    "misfiled": "text the tag tree files across the cells the page draws, left as tagged",
}
# The Word grid reads the file's own table grid and places no text by position: it has no regions.
NO_REGIONS = {"word-grid": "nothing to check: the Word grid reads the document's own table grid and places no text "
                           "by its position"}


def stage(state: str, *, reasons=(), unchecked=(), **fields) -> dict:
    """One stage's record."""
    return {"state": state, "reasons": list(reasons), "unchecked": list(unchecked),
            **{k: v for k, v in fields.items() if v is not None}}


def reader_identity(name: str) -> dict:
    """{"name"} of a reader, and its installed version for a converter."""
    out = {"name": name}
    if name in _CONVERTERS:
        try:
            out["version"] = metadata.version(name)
        except metadata.PackageNotFoundError:
            pass
    return out


def unverifiable(reader: str) -> dict:
    """The verification of a reading nothing can check."""
    return {"verified": False, "stages": {}, "reasons": [f"the {reader} reading has no verification"]}


def read_flags(doc, path, second_reader: str) -> tuple[list[Flag], dict[str, dict]]:
    """The flags of `doc`, the reading of the file at `path`, and its stages accounting, regions and
    second-reading."""
    if second_reader not in SECOND_READERS:
        raise ValueError(f"second_reader must be among {', '.join(SECOND_READERS)}, not {second_reader!r}")
    path = Path(path)
    reader = reader_identity(doc.reader)
    accounting = account_docx(doc, path) if doc.reader == "word-grid" else account_pdf(doc, path)
    second, second_stage = _second_reading(doc, path, second_reader)
    regions = (stage(NOT_APPLICABLE, reader=reader, reasons=[NO_REGIONS[doc.reader]]) if doc.reader in NO_REGIONS
               else stage(PERFORMED, reader=reader))
    return accounting + _region_flags(doc) + second, {
        "accounting": stage(PERFORMED, reader=reader), "regions": regions, "second-reading": second_stage}


def _region_flags(doc) -> list[Flag]:
    return [Flag("region", doc.source, r.get("page"),
                 _REGIONS[r["kind"]] + (f" ({r['reason']})" if r.get("reason") else ""), r.get("text", ""))
            for r in doc.regions if r.get("kind") in _REGIONS]


def _plural(n: int, word: str) -> str:
    return f"{n} {word}{'s' if n != 1 else ''}"


def _second_reading(doc, path: Path, mode: str) -> tuple[list[Flag], dict]:
    """The second reading's flags and stage: skipped when turned off; unavailable when its reader is not installed,
    fails, or has nothing to read, which is also a flag; partial when it leaves rows uncompared."""
    if mode == "none":
        return [], stage(SKIPPED, requested=mode, reasons=["turned off (second reader: none)"])
    why: list[str] = []
    try:
        other = second_reading.secondary_for(path, doc, reader=mode, why=why)
    except second_reading.SecondReaderUnavailable as exc:      # not installed
        other, why = None, [str(exc)]
    except Exception as exc:        # a second reader that fails is a fact to report, not a crash
        other, why = None, [f"the second reader failed: {exc}"]
    if other is None:
        reason = "; ".join(why) or "no second reader reads this document"
        return ([Flag("second-reading-unavailable", doc.source, None, reason)],
                stage(UNAVAILABLE, requested=mode, reasons=[reason]))
    unchecked: list[dict] = []
    as_text: dict = {}
    flags = second_reading.compare_tables(doc, other, unchecked, as_text)
    # A converter's Markdown is compared with the reading by the words of each row: two cells of one row exchanged
    # look the same.
    cells = {doc.reader, other.reader} <= second_reading.CELL_READERS
    notes = [] if cells else ["compared by the words of each row, not cell by cell: two cells' texts exchanged "
                              "within a row are not seen"]
    furniture = as_text.pop("furniture", 0)
    joined = as_text.pop("cells", 0)
    text_rows = sum(as_text.values())
    if text_rows:
        words = as_text.get("words", 0)
        notes.append(f"{_plural(text_rows, 'row')} the {other.reader} reading holds only as text outside its "
                     f"tables, compared by that text, not cell by cell: {text_rows - words} by the row's whole text, "
                     f"{words} only by its words on the row's page")
    if furniture:
        notes.append(f"{_plural(furniture, 'header row')} repeated at a page top, which the {other.reader} reading "
                     "holds there as page furniture, compared with that text, not cell by cell")
    if joined:
        notes.append(f"{_plural(joined, 'row')} with cells the {other.reader} reading holds as one drawn cell (it "
                     "finds no border between them), compared by their joined text, not cell by cell")
    compares = "cells" if cells else "words per row"
    if text_rows or furniture or joined:
        compares += ", and some rows as text"
    return flags, stage(PARTIAL if unchecked else PERFORMED, requested=mode, reader=reader_identity(other.reader),
                        compares=compares, notes=notes or None,
                        reasons=[_unchecked_reason(unchecked, other.reader)] if unchecked else [],
                        unchecked=unchecked)


def _unchecked_reason(unchecked: list[dict], reader: str) -> str:
    """What a partial second reading left uncompared, in one line."""
    parts = []
    for kind, held in (("missing", "does not have"), ("merged", "holds as one row")):
        runs = [u for u in unchecked if u["kind"] == kind]
        if runs:
            parts.append(f"{_plural(sum(u['rows'] for u in runs), 'row')} the {reader} reading {held} "
                         f"({_plural(len(runs), 'run')})")
    unread = [u for u in unchecked if u["kind"] == "unread"]
    if unread:
        parts.append(f"{_plural(sum(u['rows'] for u in unread), 'row')} on "
                     f"{_plural(sum(u['pages'] for u in unread), 'page')} it holds no text on")
    return " and ".join(parts) + ": never compared"


def corrections_stage(corrections: list, applied: list[str], left: list[Flag]) -> dict:
    """The corrections, one batch: performed when every entry applied, partial when some are stale, unavailable when
    the batch was refused and none applied."""
    refused = [f for f in left if f.check in ("correction-invalid", "correction-conflict")]
    stale = [f for f in left if f.check == "correction-stale"]
    if refused:
        state, reasons = UNAVAILABLE, [f"the batch was refused ({_plural(len(refused), 'problem')}): none of its "
                                       f"{len(corrections)} entries is applied"]
    elif stale:
        state, reasons = PARTIAL, [f"{len(stale)} entr{'ies' if len(stale) != 1 else 'y'} stale: not applied"]
    else:
        state, reasons = PERFORMED, []
    return stage(state, reasons=reasons, entries=len(corrections), applied=len(applied))


def _paged(record: dict) -> dict:
    """`record` with its pages counted from 1, as the JSON counts them (the reading counts from 0)."""
    return {k: v + 1 if k in ("page", "table_page") and isinstance(v, int) else v for k, v in record.items()}


def verdict(stages: dict[str, dict], flags: list[Flag], unresolved: list[Flag], resolved: list,
            notes: list[Flag]) -> dict:
    """The verification as the JSON gives it: verified when every stage was performed or does not apply and no flag
    is left unresolved; `reasons` say why not."""
    reasons = []
    for name, record in stages.items():
        if record["state"] not in (PERFORMED, NOT_APPLICABLE):
            why = "; ".join(record["reasons"])
            reasons.append(f"{LABELS.get(name, name)} {record['state']}" + (f": {why}" if why else ""))
    if unresolved:
        counts: dict[str, int] = {}
        for f in unresolved:
            counts[f.check] = counts.get(f.check, 0) + 1
        detail = ", ".join(f"{check} {n}" for check, n in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0])))
        reasons.append(f"{_plural(len(unresolved), 'unresolved flag')} ({detail})")
    shown = {name: {**record, "unchecked": [_paged(u) for u in record["unchecked"]]} for name, record in stages.items()}
    return {"verified": not reasons, "reasons": reasons, "stages": shown,
            "flags": [_paged(f.to_json()) for f in flags], "unresolved": [_paged(f.to_json()) for f in unresolved],
            "resolved": [{**r, "flag": _paged(r["flag"])} for r in resolved],
            "notes": [_paged(f.to_json()) for f in notes]}


def closing_line(check: dict) -> str:
    """The Markdown's last line: whether the reading is verified, and why not."""
    return "<!-- verified -->" if check["verified"] else f"<!-- not verified: {'; '.join(check['reasons'])} -->"
