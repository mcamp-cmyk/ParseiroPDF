"""Words Word broke over two lines with a hyphen.

Word can hyphenate a document automatically, identifiers included
(`TIME_SCHED-` / `ULE_UPDATE`), and then draws a real hyphen glyph at the break.
PDFium reports that glyph as U+0002 (a hyphen ending a line, not a word),
and the readers keep it in their run text as LINE_HYPHEN. The page cannot
say whether the hyphen belongs to the word: `ath-` / `letes` is one word,
`semi-` / `final` may be a compound. resolve_line_hyphens decides each one
from the document's own words:

* the document spells the word elsewhere, unbroken, joined or hyphenated:
  that spelling (the commoner one, if both);
* otherwise the hyphen stays when either side is a number, when the word is
  already a hyphenated chain (`head-to-` / `head`), or when a lowercase word
  is followed by a capital (`Weigh-` / `In`); every other word is joined,
  which is what automatic hyphenation does to a code or an ordinary word.

A hyphen that is dropped stays in the model as an artefact run: the page
draws it, so character accounting finds it, but it is layout, never text.
"""
from __future__ import annotations

import collections
import re

from .model import ARTEFACT, Document, Heading, Paragraph, Run, Table

LINE_HYPHEN = "\x02"

_WORD = re.compile(r"\w+")
_PAIR = re.compile(r"(?=(?<![\w-])(\w+)-(\w+))|(?=(?<=-)(\w+)-(\w+))")
_BROKEN = re.compile(r"[\w-]*" + LINE_HYPHEN + r"\s*\w*")


def resolve_line_hyphens(doc: Document) -> None:
    """Replace every LINE_HYPHEN in `doc` with a hyphen or a join, in place."""
    lists = list(_run_lists(doc))
    words, pairs = _vocabulary(lists)
    for runs in lists:
        if any(LINE_HYPHEN in r.text for r in runs):
            runs[:] = _resolve(runs, words, pairs)
    for run in doc.artefacts:
        run.text = run.text.replace(LINE_HYPHEN, "-")


def _run_lists(doc: Document):
    for block in doc.blocks:
        if isinstance(block, Table):
            for row in block.rows:
                for cell in row:
                    yield cell.runs
        elif isinstance(block, (Heading, Paragraph)):
            yield block.runs


def _vocabulary(lists) -> tuple[collections.Counter, collections.Counter]:
    """How often each word, and each hyphenated pair of words, is written
    out whole: the broken words themselves do not count."""
    words, pairs = collections.Counter(), collections.Counter()
    for runs in lists:
        text = _BROKEN.sub(" ", "".join(r.text for r in runs)).lower()
        words.update(_WORD.findall(text))
        for m in _PAIR.finditer(text):
            a, b = (m.group(1), m.group(2)) if m.group(1) else (m.group(3), m.group(4))
            pairs[f"{a}-{b}"] += 1
    return words, pairs


def _keep(text: str, at: int, resume: int, words, pairs) -> bool:
    """Whether the line-end hyphen at `at` is part of the word; the word goes
    on at `resume`."""
    before = re.search(r"\w+$", text[:at])
    after = _WORD.match(text, resume)
    if before is None or after is None:
        return True
    a, b = before.group(), after.group()
    joined, hyphenated = words[(a + b).lower()], pairs[f"{a}-{b}".lower()]
    if joined != hyphenated:
        return hyphenated > joined
    if a[-1].isdigit() or b[0].isdigit():
        return True
    if text[:before.start()].endswith("-"):
        return True
    return b[0].isupper() and any(c.islower() for c in a)


def _resolve(runs: list[Run], words, pairs) -> list[Run]:
    text = "".join(r.text for r in runs)
    owner = [i for i, r in enumerate(runs) for _ in r.text]
    hyphens: dict[int, bool] = {}       # position -> kept
    dropped: set[int] = set()           # the line break after a hyphen
    for at, ch in enumerate(text):
        if ch != LINE_HYPHEN:
            continue
        resume = at + 1
        while resume < len(text) and text[resume].isspace():
            resume += 1
        keep = _keep(text, at, resume, words, pairs)
        hyphens[at] = keep
        if resume < len(text):
            dropped.update(range(at + 1, resume))
    out: list[Run] = []

    def piece(i: int, chars: str, status: str | None = None):
        run = runs[i]
        status = status or run.status
        if out and out[-1].status == status and out[-1] is not run and status != ARTEFACT \
                and out[-1].page == run.page and out[-1].bbox == run.bbox and not run.actual \
                and not out[-1].actual and out[-1].italic == run.italic:
            out[-1].text += chars
        else:
            out.append(Run(chars, status, run.page, run.bbox, run.actual, run.italic))

    for at, ch in enumerate(text):
        if at in dropped:
            continue
        if at in hyphens:
            piece(owner[at], "-", None if hyphens[at] else ARTEFACT)
        else:
            piece(owner[at], ch)
    return out
