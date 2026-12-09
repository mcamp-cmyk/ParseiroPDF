"""A tagged PDF with its text placed freely: tables set beside one another, a table in
two columns, a cell's text centred over several rows, a row sitting at the page foot.
tests/tagged_pdfgen.py lays tables out one under another; this lays out
nothing, so a test states every line's place and the structure tree itself.

    free_pdf(texts, blocks, pages=1)

`texts` maps an id to (page, x, y, text): a line of 10 pt Helvetica whose
baseline starts at (x, y), in its own marked content. `blocks` is the
document's structure in tag order:

- ("P", [ids]): a paragraph of those lines;
- ("P", [], "text"): a paragraph that draws nothing, its text only in
  /ActualText (it has no place on the page);
- ("Table", [tr, ...]): a table; each TR a list of TDs, each TD a list of
  ids. ("Table", []) is a table with no rows.

The marked content of each page is drawn in the order of `texts`. Widget
content only (the tests are public).
"""
from __future__ import annotations

from tests.tagged_pdfgen import _esc, write_pdf


def free_pdf(texts: dict, blocks: list, pages: int = 1) -> bytes:
    page_objs = [3] + [20 + 2 * i for i in range(1, pages)]
    content_objs = [4] + [21 + 2 * i for i in range(1, pages)]
    counter = [100]

    def new() -> int:
        counter[0] += 1
        return counter[0]

    contents: list[list[str]] = [[] for _ in range(pages)]
    owners: list[list[int]] = [[] for _ in range(pages)]
    span_of: dict[str, int] = {}
    struct: dict[int, str] = {}
    doc = new()

    # Each line's span, drawn in the order of `texts`.
    for tid, (page, x, y, text) in texts.items():
        span = new()
        mcid = len(owners[page])
        owners[page].append(span)
        contents[page].append(f"/Span <</MCID {mcid}>> BDC 0 0 0 rg BT /F1 10 Tf {x:.1f} {y:.1f} Td "
                              f"({_esc(text)}) Tj ET EMC")
        struct[span] = f"/S /Span /Pg {page_objs[page]} 0 R /K {mcid}"
        span_of[tid] = span

    def refs(kids: list[int]) -> str:
        return " ".join(f"{k} 0 R" for k in kids)

    def adopt(parent: int, ids: list[str]) -> list[int]:
        kids = [span_of[i] for i in ids]
        for k in kids:
            struct[k] += f" /P {parent} 0 R"
        return kids

    def page_of(ids: list[str]) -> int:
        return page_objs[texts[ids[0]][0]] if ids else page_objs[0]

    doc_kids = []
    for block in blocks:
        kind, body = block[0], block[1]
        node = new()
        doc_kids.append(node)
        if kind == "P":
            actual = f" /ActualText ({_esc(block[2])})" if len(block) > 2 else ""
            struct[node] = (f"/S /P /P {doc} 0 R /Pg {page_of(body)} 0 R "
                            f"/K [{refs(adopt(node, body))}]{actual}")
            continue
        trs = []
        for tr_cells in body:
            tr = new()
            tds = []
            for ids in tr_cells:
                td = new()
                struct[td] = f"/S /TD /P {tr} 0 R /Pg {page_of(ids)} 0 R /K [{refs(adopt(td, ids))}]"
                tds.append(td)
            first = next((ids for ids in tr_cells if ids), [])
            struct[tr] = f"/S /TR /P {node} 0 R /Pg {page_of(first)} 0 R /K [{refs(tds)}]"
            trs.append(tr)
        first = next((ids for tr in body for ids in tr if ids), [])
        struct[node] = f"/S /Table /P {doc} 0 R /Pg {page_of(first)} 0 R /K [{refs(trs)}]"
    struct[doc] = f"/S /Document /P 5 0 R /K [{refs(doc_kids)}]"

    objs = {1: b"<< /Type /Catalog /Pages 2 0 R /StructTreeRoot 5 0 R /MarkInfo << /Marked true >> >>",
            2: (f"<< /Type /Pages /Kids [{refs(page_objs)}] /Count {pages} >>").encode(),
            6: b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"}
    for i, (p, c) in enumerate(zip(page_objs, content_objs)):
        stream = "\n".join(contents[i]).encode("latin-1")
        objs[p] = (b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] "
                   b"/Resources << /Font << /F1 6 0 R >> >> /Contents %d 0 R /StructParents %d >>" % (c, i))
        objs[c] = b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream"
    nums = " ".join(f"{k} [{refs(kids)}]" for k, kids in enumerate(owners))
    objs[5] = f"<< /Type /StructTreeRoot /K [{doc} 0 R] /ParentTree 7 0 R /ParentTreeNextKey {pages} >>".encode()
    objs[7] = f"<< /Nums [{nums}] >>".encode()
    for n, body in struct.items():
        objs[n] = f"<< /Type /StructElem {body} >>".encode()
    return write_pdf(objs)
