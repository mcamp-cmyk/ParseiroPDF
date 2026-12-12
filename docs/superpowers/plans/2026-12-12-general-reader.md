# All-in-one general reader: implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** ParseiroPDF reads, checks and corrects any document the way the validator it came from does, through the
same command and both calls.

**Architecture:** Port the validator's general modules (`<V>` = the validator checkout, read only, never written) into
`src/parseiropdf/`, scrubbed of family-specific code and examples; add small readers for `.xlsx`, `.xsd`, `.md`; wire
everything into `api._read` behind keyword arguments, and the CLI behind flags.

**Tech Stack:** Python 3.11+, pdfplumber, pypdfium2, lxml (as now); new: openpyxl, pyyaml, pdf-inspector,
markitdown[docx]; optional extra `docling`.

**Spec:** `docs/superpowers/specs/2026-12-12-general-reader-design.md`

## Global Constraints

- The validator checkout is never written: no edit, commit or push there.
- Public repository: no line may quote the private documents. Every ported comment, docstring and test example is
  reworded with invented content (no discipline codes, Games names, report codes, document names). Gate: from the
  validator checkout, `python scripts/public_quotes.py --tree /home/user/ParseiroPDF` reports 0 lines.
- JSON form `version` stays 1; keys are only added.
- Page numbers in the JSON count from 1 (the model counts from 0): convert at output, flags included.
- Dependencies: `openpyxl>=3.1`, `pyyaml>=6.0`, `pdf-inspector>=0.2.6,<0.3`, `markitdown[docx]>=0.1.8,<0.2`;
  extra `docling = ["docling>=2.0"]`.
- Package version becomes 0.2.0 (`pyproject.toml`, `__init__.__version__`).
- Before each commit: `python -m pytest -q` in ParseiroPDF passes.

## Review Focus

1. A corrections file that is not YAML, not a list, or has an entry missing `id`/`anchor`/`fingerprint`/`action` →
   `ValueError` naming the file and the entry; CLI exit 2. (Task 7)
2. `verify=True` where the second reader is missing or raises (no pdf-inspector, Docling not installed) → the
   second-reading stage is `unavailable` with the reason, `verified` false, no traceback. (Task 6)
3. A workbook with an empty sheet, formulas, merged cells or dates → empty sheet left out, formula values not
   formulas, a merged range's text in its first cell, a midnight date as `YYYY-MM-DD`. (Task 3)
4. A file whose name lies (a `.pdf` that is text, a `.docx` that is not a zip) or that markitdown returns as its
   own bytes → `ConversionError`, exit 1, no traceback. (Task 2)
5. Options that make no sense together: `--sections` with `--to md`, `--pages` with a workbook, schema or Markdown
   file → a wrong option (exit 2) / `ConversionError` with the reason. (Tasks 3, 8)

---

### Task 1: Readers level with the validator

**Files:**
- Modify: `src/parseiropdf/docmodel/page_breaks.py` (from `<V>/odf_validator/docmodel/page_breaks.py`, commits
  `2ccc17e`, `9b32f18`: `_above`, the repeat rule, `second_reading=` keyword)
- Modify: `src/parseiropdf/ingestion/tagged_pdf.py` (add `actual_texts` from `<V>` tagged_pdf.py)
- Test: `tests/test_docmodel_page_breaks.py`, `tests/test_ingestion_tagged_pdf.py`

**Interfaces:**
- Produces: `join_page_split_rows(blocks: list, *, second_reading: bool = False) -> int`;
  `actual_texts(path: Path) -> list[tuple[int | None, str]]` (page from 0).

- [ ] Port the tests the two commits added to `<V>/tests/unit/test_docmodel_page_breaks.py`, invented cell texts;
  run, expect FAIL.
- [ ] Port the code; keep ParseiroPDF's `join_split_rows` call sites, which call with the default.
- [ ] Test `actual_texts` on a `tests/tagged_pdfgen.py` PDF with an ActualText span: returns `[(0, "<its text>")]`;
  on an untagged PDF: `[]`.
- [ ] `pytest -q` passes; commit "reader: a row's next-page part joins its row past the rows Word repeats".

### Task 2: Fallback converters and `mode="convert"`

**Files:**
- Modify: `src/parseiropdf/ingestion/convert.py` (from `<V>` convert.py: `ImageOnlyPdfError`,
  `PdfInspectorConverter`, `_markitdown_text`, `_is_the_file_itself`, `_keep_xml_namespaces_in_beautifulsoup`, the
  PDF chain of `dd_to_markdown`; not the worker, not `structured=`)
- Create: `src/parseiropdf/docmodel/markdown.py`
- Modify: `src/parseiropdf/api.py` (`MODES` gains `"convert"`), `src/parseiropdf/cli.py`, `pyproject.toml`
- Test: `tests/test_convert_fallback.py`, `tests/test_docmodel_markdown.py`

**Interfaces:**
- Produces: `to_markdown(path: Path) -> tuple[str, str]` (markdown, backend: `"pdf-inspector"`, `"markitdown"`,
  `"passthrough"` for `.md`/`.markdown`); `ImageOnlyPdfError(ConversionError)`;
  `read_markdown(markdown: str, *, source: str, reader: str, sha256: str = "") -> Document`: ATX headings →
  `Heading`, runs of `|` lines → `Table` (the `|---|` rule line dropped, `\|` kept in its cell, inline `**`/`*`/links
  reduced to text), other non-blank lines → `Paragraph`; no pages.

- [ ] Tests: `read_markdown("# T\n\npara\n\n|a|b|\n|---|---|\n|1|2|\n")` gives Heading(1,"T"), Paragraph("para"),
  Table [["a","b"],["1","2"]]; a PDF where pdf-inspector raises falls back to markitdown and `reader ==
  "markitdown"` (monkeypatch); both failing → `ConversionError` naming both; markitdown returning the file's bytes →
  `ConversionError`; an image-only PDF → `ImageOnlyPdfError`, no fallback; `parse(x, mode="convert")` gives
  `mode == "convert"`, `reader` the backend, pages `[{"number": None, "blocks": [...]}]`.
- [ ] `auto`: document reader → page reader (PDF) → converters; a `.docx` the Word grid cannot read → markitdown.
  `mode="tables"` stays PDF-only.
- [ ] Implement; `pytest -q`; commit.

### Task 3: Workbooks, schemas and Markdown files

**Files:**
- Create: `src/parseiropdf/ingestion/workbook.py`, `src/parseiropdf/ingestion/schema.py`
- Modify: `src/parseiropdf/ingestion/convert.py` (`read_structured` dispatches `.xlsx`, `.xsd`, `.md`/`.markdown`)
- Test: `tests/test_ingestion_workbook.py`, `tests/test_ingestion_schema.py` (fixtures written by the tests with
  openpyxl / as XSD text)

**Interfaces:**
- Produces: `read_workbook(path, *, source=None) -> Document` (reader `"workbook"`): per sheet with any value,
  `Heading(2, sheet title)` then a `Table` of its rows, trailing empty rows and columns cut; cells `str(v).strip()`,
  `None` → `""`, a `datetime` at midnight → `date.isoformat()`, read with `data_only=True`.
  `read_schema(path, *, source=None) -> Document` (reader `"schema"`): `Heading(2, "Elements")` + Table
  `[Element, Type, Min, Max, In]`, `Heading(2, "Attributes")` + Table `[Attribute, Type, Use, In]`, in document
  order; `In` = the nearest named `complexType`/`element`/`attributeGroup`/`group` around it, else `(top level)`; a
  `ref=` declaration is named by its ref; defaults `Min` 1, `Max` 1, `Use` optional, empty `Type` when inline.
  `.md` → `read_markdown(text, reader="markdown")`.

- [ ] Tests from Review Focus 3; a two-sheet workbook gives two headings and tables in sheet order; an XSD with a
  top-level element, a named complexType holding an element with `maxOccurs="unbounded"` and a required attribute
  gives the rows exactly; `--pages 1` on each of these three kinds → `ConversionError` "has no pages"; `mode="tables"` →
  `ConversionError`.
- [ ] Implement; `pytest -q`; commit.

### Task 4: Flags and character accounting

**Files:**
- Create: `src/parseiropdf/docmodel/flags.py`, `src/parseiropdf/docmodel/accounting.py` (from `<V>`, with
  `pdf.pdfium.holding_pdfium_lock`, `pdf.symbols`)
- Test: `tests/test_docmodel_accounting.py`

**Interfaces:**
- Produces: `Flag(check, document, page, detail, text="", anchor={})` with `to_json()`; `model_runs(doc)`;
  `account_pdf(doc, path) -> list[Flag]`; `account_docx(doc, path) -> list[Flag]`.

- [ ] Tests: a ruled PDF from `tests/ruled_pdfgen.py` read whole → `[]`; the same model with one cell's text
  removed → one `accounting` flag on page 0 whose text is the removed characters; one cell with an extra word →
  one `accounting-extra`; a Word file from the existing word-grid fixtures → `[]`.
- [ ] Implement; `pytest -q`; commit.

### Task 5: The second reading

**Files:**
- Create: `src/parseiropdf/docmodel/second_reading.py` (from `<V>`, whole: `compare_tables`, `secondary_for`,
  `markdown_document`, `docling_document`, `SecondReaderUnavailable`, `CELL_READERS`; `kind` dropped: a ruled
  second reading always joins with `second_reading=True`; `markdown_document` built on `read_markdown`, its tables
  only; converters through `to_markdown`)
- Test: `tests/test_docmodel_second_reading.py` (ported from `<V>/tests/unit/test_docmodel_second_reading.py`:
  only the tests on built Documents and generated PDFs, every cell text invented)

**Interfaces:**
- Produces: `compare_tables(primary, secondary, unchecked=None, as_text=None) -> list[Flag]`;
  `secondary_for(path, primary, *, reader="auto", why=None) -> Document | None`.

- [ ] Port tests; run, expect FAIL; port code; `pytest -q`; commit.

### Task 6: Verification

**Files:**
- Create: `src/parseiropdf/verification.py`
- Modify: `src/parseiropdf/api.py`, `src/parseiropdf/cli.py`
- Test: `tests/test_verification.py`, `tests/test_api.py`, `tests/test_cli.py`

**Interfaces:**
- Consumes: Tasks 4, 5; Task 7's `apply_corrections`, `resolve_flags` when corrections are given.
- Produces: `read_flags(doc, path, second_reader: str) -> tuple[list[Flag], dict[str, dict]]` (the flags of the
  page as read and the stages `accounting`, `regions`, `second-reading`, each `{"state", ...}` with state among
  `performed`, `partial`, `skipped`, `unavailable`, `not-applicable`, as `<V>/odf_validator/compile.py`
  `_second_reading`/`_regions_stage`/`_region_flags` give them, ODF wording out);
  `verdict(stages, flags, unresolved, resolved, notes) -> dict`: `{"verified", "stages", "flags", "unresolved",
  "resolved", "notes"}`, flags' pages from 1. `verified` = every stage `performed` or `not-applicable` and no
  unresolved flag. `parse`/`convert` gain `verify=False, second_reader="auto"` (`auto`, `docling`, `none`); CLI
  `--verify`, `--second-reader`. Markdown ends `<!-- verified -->` or `<!-- not verified: N unresolved flags -->`.
  A non-document reader asked to verify: `{"verified": false, "stages": {}, "reasons": ["the <reader> reading has
  no verification"]}`.

- [ ] Tests: a clean ruled PDF, `verify=True` → `verified` true, `second-reading` state `performed` or `partial`
  with its reason; `second_reader="none"` → stage `skipped`, verified false; Review Focus 2 with `secondary_for`
  monkeypatched to raise; `--verify` on the CLI adds the closing line.
- [ ] Implement; `pytest -q`; commit.

### Task 7: Corrections

**Files:**
- Create: `src/parseiropdf/docmodel/corrections.py` (from `<V>/odf_validator/docmodel/errata.py`: reading layer
  only; actions `replace`, `move`, `not_a_table`, `accept`; no `layer`, `source`, `sha256` required; no meaning or
  legend code; `CORRECTED_CHECKS` empty)
- Modify: `src/parseiropdf/api.py` (each document-mode table block gains `"index"`, its number among the tables as
  read), `cli.py`, `verification.py` (a `corrections` stage as `_errata_stage`)
- Test: `tests/test_docmodel_corrections.py` (ported from `<V>/tests/unit/test_docmodel_errata.py` where it tests
  the reading layer, invented texts)

**Interfaces:**
- Produces: `Correction` (dataclass: `id, anchor, fingerprint, action, value=None, check="", explains=[],
  reason="", author="", date=""`); `load_corrections(source: Path | list[dict]) -> list[Correction]` (top-level
  list, or `{"corrections": [...]}`; ValueError per Review Focus 1); `apply_corrections(doc, corrections,
  uncompared=()) -> tuple[list[str], list[Flag]]`; `resolve_flags(flags, corrections, applied) -> tuple[list[Flag],
  list[Flag], list[dict]]`. `parse`/`convert` gain `corrections=None` (path or list); JSON `"corrections":
  {"applied": [ids], "stale": [{"id", "detail"}], "refused": [{"id", "detail"}]}`; a stale or refused entry also
  printed on stderr by the CLI.

- [ ] Tests: replace fixes a cell and the Markdown shows it; the fingerprint at another unique cell re-anchors;
  at none → stale, others applied; two entries on one cell → both refused, none applied; `not_a_table` turns a
  table into paragraphs; an accept of a second-reading flag at its cell resolves it and `verified` turns true;
  `explains: [second-reading]` on a replace resolves that cell's flag.
- [ ] Implement; `pytest -q`; commit.

### Task 8: Sections, title and edition

**Files:**
- Create: `src/parseiropdf/sections.py` (from `<V>/odf_validator/library/sections.py`, whole),
  `src/parseiropdf/edition.py`
- Modify: `src/parseiropdf/api.py`, `cli.py`
- Test: `tests/test_sections.py` (ported from `<V>/tests/unit/test_library_sections.py`), `tests/test_edition.py`

**Interfaces:**
- Produces: `split_sections(markdown) -> list[Section]`; JSON `"sections": [{"level", "heading", "anchor", "part",
  "text"}]` when `sections=True` (CLI `--sections`, refused with `--to md`); `title_of(path, markdown) -> str |
  None` (PDF metadata Title if non-empty, else the first heading); `edition_of(markdown) -> dict | None` from the
  first 200 lines: `{"version": "X.Y"}` from `Version X.Y` / `Version: X.Y` / `Release N Version X.Y` (then
  `"release": "N"`), `"date"` ISO from `11 December 2026` / `December 11, 2026`; JSON keys `title`, `edition` only
  when found.
- [ ] Tests; implement; `pytest -q`; commit.

### Task 9: Documentation, version, gate, push

**Files:** `README.md`, `pyproject.toml`, `src/parseiropdf/__init__.py`

- [ ] README: the new modes, kinds, options and JSON keys; how a corrections file looks (an invented example);
  the converters' and Docling's install notes; Limits updated.
- [ ] Version 0.2.0; `pip install -e ".[test]"` in a clean venv succeeds; `pytest -q` passes.
- [ ] Gate: `cd <V> && python scripts/public_quotes.py --tree /home/user/ParseiroPDF` → `0 line(s)`; `git -C <V>
  status --short` empty.
- [ ] Commit; `git push -u origin claude/optimistic-heisenberg-9x7kde`.
