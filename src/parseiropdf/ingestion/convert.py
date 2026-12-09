"""The structured reading of a file: which reader takes it, and the error all readers raise."""
from __future__ import annotations

import asyncio
import hashlib
from pathlib import Path

_PDF_SUFFIXES = {".pdf"}


# Control-flow exceptions that must never be turned into a ConversionError.
# CancelledError is a BaseException too (since 3.8) and would otherwise be
# swallowed if conversion ever moves onto an async path.
_NEVER_SWALLOW = (KeyboardInterrupt, SystemExit, GeneratorExit,
                  asyncio.CancelledError)



class ConversionError(RuntimeError):
    """A file could not be read: it is not a readable PDF, or no reader finds in it what it reads."""


def content_hash(path: Path) -> str:
    """The SHA-256 of the file's bytes, as hex."""
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def read_structured(path: Path, *, source: str | None = None, join_split_rows: bool = True,
                    shading: bool = False):
    """The page model of `path` from its structured reader, or None.

    A tagged PDF whose tag tree holds tables is read from its tree, an
    untagged one that draws its table borders from those borders, a .docx
    from its table grid. None for anything else, or when that reader cannot
    read the document; the caller then reads the page layout.
    """
    path = Path(path)
    suffix = path.suffix.lower()
    try:
        if suffix in _PDF_SUFFIXES:
            from . import ruled_pdf, tagged_pdf
            if tagged_pdf.has_table_tags(path):
                return tagged_pdf.read_tagged_pdf(path, source=source, join_split_rows=join_split_rows,
                                          shading=shading)
            if ruled_pdf.has_ruled_tables(path):
                return ruled_pdf.read_ruled_pdf(path, source=source, join_split_rows=join_split_rows,
                                        shading=shading)
        elif suffix == ".docx":
            from . import word_grid
            return word_grid.read_docx(path, source=source)
    except _NEVER_SWALLOW:
        raise
    except BaseException:
        pass
    return None
