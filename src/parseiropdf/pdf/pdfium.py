"""One lock for every PDFium call this process makes.

PDFium is not safe to call from several threads at once, not even for
different documents, and pypdfium2's calls release the GIL, so two threads
can be inside it together. They corrupt its memory and the whole process dies
without a Python traceback: exit status 139 on Linux.

The document readers (tag-tree, ruled-grid) reach PDFium, and a program that
reads from several threads would run them together. Each holds this lock for
the whole of its work, from opening the document to closing it, so no PDFium
object outlives the lock that guarded it. A separate process has a PDFium of
its own and needs none.
"""
from __future__ import annotations

import functools
import threading

# Reentrant: the tag-tree reader holds it while it asks the ruled-grid reader
# to confirm the cells it read, and that reader takes it again.
PDFIUM_LOCK = threading.RLock()


def holding_pdfium_lock(function):
    """`function`, run while this thread holds PDFIUM_LOCK."""
    @functools.wraps(function)
    def locked(*args, **kwargs):
        with PDFIUM_LOCK:
            return function(*args, **kwargs)
    return locked
