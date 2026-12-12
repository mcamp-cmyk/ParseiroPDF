# ParseiroPDF as an all-in-one general reader: design

Date: 2026-12-12. Status: approved by the owner ("go with the general reader, run with it").

## Intent

ParseiroPDF was extracted from a private validator's document readers. The owner wants it to read documents the
whole way that validator does: one reusable tool that reads any document as carefully, not only the documents of
the project it came from. Work happens only in this repository; the validator stays as it is.

## Goals

- The validator's general reading pipeline, ported: what reads a file, what checks the reading, what corrects it.
- More file kinds through the same command and the same two calls (`convert`, `parse`).
- Every new dependency installed by `pip install .` except the very large one (Docling), which is an extra.

## Non-goals

- Anything specific to one family of documents: reading a table's meaning as rules, timelines, legends, a style
  profile, a code list's shape. ParseiroPDF stays a general reader.
- A web page or a desktop window: it stays a command and a Python library.
- A conversion in a child process (a server's concern), OCR.

## Anti-goals

- Public text that quotes the private documents the readers were tuned on: the repository is public. Examples in
  comments, docstrings and tests are invented; synthetic fixtures only.
- A reader that guesses where it could say it does not know.

## Approaches

1. **Port the general layers, scrubbed (chosen).** Copy the validator's modules that read, check and correct any
   document, take out what belongs to one family of documents, reword every example. Keeps the repository public.
2. **Port the family-specific meaning too.** Rejected by the owner: the repository would have to go private, and
   ParseiroPDF would become that validator's engine rather than a general tool.
3. **One shared package both use.** Ruled out: the validator stays as it is.

## What is built

1. **Readers brought level** with the validator's: a row's next-page part joins its row past the table rows Word
   repeats at a page's top (also over three pages); `actual_texts` in the tag-tree reader.
2. **Fallback converters**: a file neither ParseiroPDF reader can read goes to pdf-inspector, then markitdown (a
   PDF), or markitdown (a Word file). `mode="convert"` asks for them directly. A PDF with no text layer is still
   refused. The result names the converter in `reader`; its Markdown is read back into headings, paragraphs and
   tables for the JSON.
3. **New file kinds**: `.xlsx` (one table per sheet, under a heading with the sheet's name; cells trimmed), `.xsd`
   (two tables: the elements it declares, with type, occurrences and where declared; the attributes, with type,
   use and where declared), `.md` read as it is. None has pages.
4. **`verify=True` / `--verify`** (document reader only) adds `verification` to the JSON and one closing line to
   the Markdown, from the validator's stages:
   - accounting: every character on each page (and each ActualText span), or in the Word body, is in the result;
   - regions: what the reader read with doubt (untagged, unreached, unruled, misfiled text);
   - second reading: an independent reading compared row by row (`second_reader`: `auto`, the drawn borders for a
     tag tree and a converter otherwise; `docling`; `none`);
   - corrections, when given.

   `verified` is true only when every stage was performed (or does not apply) and no flag is left unresolved. The
   page reader and the converters have no verification: asked for it, they say so.
5. **`corrections="file.yaml"` / `--corrections`**: reviewed corrections, one entry per cell, as the validator's
   reading-layer errata: `replace`, `move`, `not_a_table` and `accept` (settles a verification flag), anchored by
   page/table/row/cell and fingerprinted by the cell's text. An entry whose text no longer stands at its anchor is
   re-anchored on the one place that holds it, or is stale; one refused entry and none is applied. The JSON
   reports `corrections`: applied, stale, refused.
6. **`sections=True` / `--sections`** (JSON only): the Markdown split into sections by its headings, a running
   header (a heading repeated on most pages, carrying a number) starting none, an oversized section split at
   blank lines.
7. **`title` and `edition`** in the JSON when stated: the PDF's title, else the first heading; a `Version X.Y` (or
   `Release N Version X`) and a date from the first lines.

## Constraints

- JSON form version stays 1: keys are only added.
- Tests draw their own documents; nothing copied from the private documents.
- Before each push, the validator's quote check is run read-only against this tree (0 hits).

## Left to the builder

Module names and layout, the exact JSON key shapes inside `verification`, `corrections` and `sections`, and which
of the validator's tests port (rewritten on synthetic fixtures).
