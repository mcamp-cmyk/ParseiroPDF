# ParseiroPDF

ParseiroPDF turns documents into Markdown or JSON that keeps their structure. Headings stay headings, paragraphs stay
paragraphs, and tables come out as tables, cell by cell, in reading order, page by page. It reads PDFs, Word files
(`.docx`), Excel workbooks (`.xlsx`), XML schemas (`.xsd`) and Markdown files.

```
parseiropdf report.pdf -o report.md
```

It works from a PDF's text layer and the lines the page draws. It does not read pixels and does not do OCR, so a
scanned PDF with no text layer is refused. It can also check its own reading. With `--verify` it accounts for every
character in the file, flags text it placed with doubt, and compares its reading row by row with a second,
independent one. With `--corrections` you can apply reviewed corrections to a reading, and the flags they settle are
recorded.

## How it reads a file

There are three readers behind one call. `--mode` picks one; the default, `auto`, picks for you.

- `document`, the document reader. A PDF that tags its tables in its structure tree is read from the tree. An
  untagged PDF that draws its table borders is read from the borders, as a grid of cells, merged cells included. A
  Word file is read from its table grid. The result is headings, paragraphs and tables, with the cells where the file
  puts them.
- `tables`, the page reader (PDFs only). Each page gives its lines of text and the tables its body holds, found from
  where the words stand and from the rules and boxes the page draws, whether the file tags them or not.
- `convert`, a converter. pdf-inspector reads a PDF, and markitdown reads any other file. markitdown also takes a PDF
  that pdf-inspector cannot read or whose text layer it leaves out, such as an earlier OCR pass drawn invisibly over a
  scan's picture. The result is their Markdown, read back into blocks for the JSON. Converters do not say where a
  page ends.

`auto` uses the document reader when it can read the file. When it cannot, a converter reads it: a PDF whose
structure tree has no tables and that draws no table borders goes to pdf-inspector, which keeps its headings and
reads its columns in order. The page reader takes a file no converter can read. A PDF read with `--pages`,
`--header-mm` or `--footer-mm`, which only the page reader honours, goes to the page reader before the converters.

Besides PDFs and Word files, the document reader reads:

- a workbook (`.xlsx`): each sheet with a value becomes a heading (its name) and a table. A formula gives its stored
  value, or its formula (`=B2*2`) when the file stores none. A date at midnight is written `2031-05-05`, and the empty
  rows and columns around the values are left out. A workbook gives no title.
- an XML schema (`.xsd`): its elements (`Element`, `Type`, `Min`, `Max`, `In`: the named type or group declaring
  it) and its attributes (`Attribute`, `Type`, `Use`, `In`) as two tables.
- a Markdown file (`.md`, UTF-8): its headings, paragraphs, list items and tables, a fenced block as one paragraph.
  Its Markdown output is the file as it is.

A file is a PDF when it starts as one, whatever its name says. A `.docx`, `.xlsx` or `.xsd` file that is not one is
refused, never read as text.

## How it compares

These numbers come from three public benchmarks, run on 2026-12-12 on a shared 4-core machine:

- [opendataloader-bench](https://github.com/opendataloader-project/opendataloader-bench) converts 200 single-page
  PDFs to Markdown and scores reading order, tables and headings against hand-made Markdown (1.0 is perfect).
- [olmOCR-bench](https://huggingface.co/datasets/allenai/olmOCR-bench) runs about 7,000 pass/fail checks on the
  Markdown of 1,403 PDFs: text present or absent, reading order, table cells and formulas.
- [py-pdf/benchmarks](https://github.com/py-pdf/benchmarks) (its text part) scores the plain text of 15 long PDFs,
  2,042 pages in all. Markdown was stripped of its markup before scoring.

| Tool | opendataloader-bench | olmOCR-bench | py-pdf text |
|---|---:|---:|---:|
| **ParseiroPDF `auto`** | 0.879 | 33.4% | 90.0% |
| ParseiroPDF `--mode convert` | 0.876 | 33.1% | 88.0% |
| pdf-inspector 0.2.7 | 0.876 | 31.2% | 88.0% |
| pymupdf4llm 2.2 | 0.866 | 37.7% | 89.4% |
| markitdown 0.1.10 | 0.589 | 29.3% | 67.4% |
| pdfminer.six 20260107 | 0.583 | 28.1% | 89.7% |
| pypdf 7.3.1 | 0.578 | 30.3% | 96.9% |
| pdfplumber 0.11.11 | 0.562 | 20.0% | 74.9% |
| pypdfium2 5.15.2 | | | 96.9% |
| PyMuPDF 2.2 | | | 96.5% |
| Docling, published | 0.882 | | |
| Marker, published | 0.861 | 76.1% | |

Docling and Marker were not run here; their rows are the benchmarks' published results. A blank cell means the tool
was not run on that benchmark.

### Where it does well

- Of the tools run here, ParseiroPDF scores highest on opendataloader-bench. Its tables score 0.814 against
  pymupdf4llm's 0.773 and markitdown's 0.273, and its headings 0.804 against pdf-inspector's 0.788. pypdf, pdfminer
  and pdfplumber give plain text, so they score 0 on tables and headings.
- Docling and Marker score in the same range, but they run trained models. In the benchmark's own runs on an Apple M4
  they took about 0.76 s and 54 s per page. `auto` took about 0.014 s per page here. The machines differ, so read
  these as orders of magnitude.
- On the text of ordinary PDFs it scores 90.0% on py-pdf, ahead of every Markdown converter run here.
- With `--verify` it says whether its reading of a file is verified, and why not. None of the other tools run here
  checks its own output.
- It needs no model downloads and no GPU.

### Where it falls short

- If you only need plain text, use pypdf, pypdfium2 or PyMuPDF. They score about 7 points higher on py-pdf.
  pypdfium2 and PyMuPDF are also about 20 times faster, and pypdf about twice as fast.
- Its reading order on multi-column pages lags. On olmOCR-bench's multi-column group `auto` passes 42.5% of the
  checks, against 54.6% for pypdf and 66.7% for pymupdf4llm, which leads olmOCR-bench overall. A page of three
  columns or more is read as two.
- It has no OCR, so scanned pages are refused and formula checks score 0%. AI-based systems score 72% to 83% on
  olmOCR-bench by their published results; use one of them for scans.
- It is heavier to install than pypdf. pdf-inspector is compiled, and where pip finds no build of it for your
  platform it needs a Rust toolchain.

Every score here was measured once, and olmOCR-bench's margin is about 0.9 points either way. Its text checks pass a
page that holds only whitespace, so such pages were emptied before scoring. Speeds measured on a shared machine show
order of magnitude only.

## Install

Python 3.11 or later.

```
pip install .            # from a clone of https://github.com/mcamp-cmyk/ParseiroPDF
```

It needs `pdfplumber`, `pdfminer.six`, `pypdfium2`, `lxml`, `openpyxl`, `pyyaml`, `pdf-inspector` and
`markitdown`, which pip installs with it. `pdf-inspector` is a compiled package: where pip finds no build of it for
your platform, it needs a Rust toolchain to build it.

Docling, a second reader that reads tables with a trained model, is optional and large (it brings PyTorch):

```
pip install ".[docling]"
```

## Command line

```
parseiropdf <file> [-o out] [--to md|json] [--mode auto|document|tables|convert] [--pages 1-3,7]
            [--header-mm MM] [--footer-mm MM] [--shading] [--verify] [--second-reader auto|docling|none]
            [--corrections FILE] [--sections]
```

| Option | Meaning |
|---|---|
| `-o`, `--output` | Write the result here. Standard output when omitted. |
| `--to` | `md` or `json`. By default `json` when `-o` ends in `.json`, else `md`. |
| `--mode` | `auto` (default), `document`, `tables` (PDFs only) or `convert`. |
| `--pages` | The pages to read, such as `1-3,7`; all by default. PDFs only, and not with `convert`. A page number past the last page selects nothing (below). |
| `--shading` | Document mode: a cell filled red or green is read as the cell's colour and its text is kept (below). |
| `--header-mm`, `--footer-mm` | The page reader (tables mode, or `auto` on a PDF the document reader cannot read): where the page body starts and ends (below). |
| `--verify` | Check the document reader's reading of the whole file and say whether it is verified (below). |
| `--second-reader` | With `--verify`: the reading to compare with. `auto` (default), `docling`, or `none` to skip it, which leaves the reading unverified. |
| `--corrections` | A YAML file of reviewed corrections to apply to the document reader's reading (below). A stale or refused entry is reported on standard error. |
| `--sections` | JSON only: add the Markdown split at its headings. |

Exit status: 0 on success, 1 when the file cannot be read (the reason is printed on standard error), 2 for a wrong
option or a malformed corrections file. A reading that is not verified still exits 0: the result says why.

```
parseiropdf report.pdf                       # Markdown on standard output
parseiropdf report.pdf -o report.json        # JSON in a file
parseiropdf report.pdf --mode tables --pages 2-4
parseiropdf stock.xlsx -o stock.json
parseiropdf parts.pdf --verify --corrections parts-fixes.yaml -o parts.json
```

## Python

```python
import parseiropdf

text = parseiropdf.convert("report.pdf", to="md", mode="auto", pages="1-3")   # str
data = parseiropdf.parse("report.pdf", mode="auto", pages=None)               # dict, the JSON form below
```

`convert(path, to="md", mode="auto", pages=None, *, header_mm=None, footer_mm=None, shading=False, verify=False,
second_reader="auto", corrections=None, sections=False) -> str` gives Markdown (`to="md"`) or JSON text (`to="json"`).
`parse` takes the same arguments after `path` (except `to`) and gives the result as a `dict`. `pages` is a string such
as `"1-3,7"`, or a list of page numbers (counted from 1). `corrections` is the path of a corrections file, or its
entries as a list of dicts. `sections=True` needs `to="json"` in `convert`.
Both raise `parseiropdf.ConversionError` when the file cannot be read, and `ValueError` for a wrong argument or a
malformed corrections file.

## Markdown

Headings are `#` lines, a paragraph is a line, and a table is one `|cell|cell|` line per row with a `|---|` line after
the first (a merged cell is followed by empty cells, short rows are padded to the table's width, a `|` inside a cell
is written `\|`). Text deleted in a revised document (a red highlight) is left out, as is any text set over a red or
green fill that marks it deleted or inserted. A cell that is filled red or green by its design is not such a mark:
`--shading` (`shading=True`) reads a fill that spans its cell from border to border as the cell's colour and keeps its
text. It applies to the document reader.

In `tables` mode every page starts with an HTML comment, `<!-- page 3 -->`, and the table's header is its column
names. In `convert` mode the Markdown is the converter's own. With `--verify` the Markdown ends with
`<!-- verified -->` or `<!-- not verified: ... -->` and the reasons.

## JSON

```json
{
  "version": 1,
  "source": "stock.pdf",
  "sha256": "252999f8...",
  "mode": "tables",
  "reader": "tables",
  "pages": [
    {
      "number": 1,
      "blocks": [
        {"type": "paragraph", "text": "Stock report"},
        {
          "type": "table",
          "page": 1,
          "columns": ["Item", "Qty", "Price"],
          "header": [
            {"text": "Item", "first": 0, "last": 0, "tier": 0},
            {"text": "Qty", "first": 1, "last": 1, "tier": 0},
            {"text": "Price", "first": 2, "last": 2, "tier": 0}
          ],
          "rows": [
            [{"text": "Bolt"}, {"text": "4"}, {"text": "1.50"}],
            [{"text": "Nut"}, {"text": "8"}, {"text": "0.25"}]
          ],
          "marks": ["body"]
        }
      ]
    }
  ]
}
```

- `version`: the version of this form, 1. It changes only when a key is removed or changes its meaning.
- `source`: the file's name. `sha256`: the SHA-256 of the file.
- `mode`: the reading used, `document`, `tables` or `convert` (what `auto` chose). `reader`: `tag-tree`, `ruled-grid`,
  `word-grid`, `workbook`, `schema` or `markdown` for the document reader, `tables` for the page reader,
  `pdf-inspector` or `markitdown` for a converter (`passthrough` for a Markdown file it reads as it is).
- `pages`: the pages read, each with its `number` (counted from 1; `null` for a file that has no pages, or whose
  reader does not say where a page ends) and its `blocks` in reading order. The document reader lists the pages that
  have blocks; `tables` mode lists every page read, one with nothing on it too (its `blocks` is empty).
- `title`, when found: the PDF's own title, else the first heading. `edition`, when found: `version`, `release` and
  `date` (ISO), as the first 200 lines of the Markdown state them (`Release 3 Version 1.2`, `11 December 2031`). A
  lower-case "version" in running text, as in "Python version 3.11", is another thing's, not the document's.
- `sections`, with `--sections`: the Markdown split at its headings, each `{"level", "heading", "anchor", "part",
  "text"}` (level 0 for the text before the first heading); joining the texts gives the Markdown back. A heading
  repeated on every page with a number in it (a running header) starts no section, and a section over 12,000
  characters is split into parts at blank lines.
- `corrections` and `verification`, with `--corrections` and `--verify` (below).
- A block is one of
  - `{"type": "heading", "level": 1, "text": "..."}` (document reader only),
  - `{"type": "paragraph", "text": "..."}`: a paragraph, or in `tables` mode one line of text,
  - `{"type": "table", ...}`:
    - `page`: the page the table starts on;
    - `index` (`document` and `convert` modes): the table's number among the tables as read, counted from 0;
      corrections and flags name a table by it;
    - `header`: its header cells, each `{"text", "first", "last", "tier"}`: the columns it names, `first` to `last`
      (from 0), and its `tier` (0 on top; a label set over several columns is a cell of tier 0 above the cells
      of tier 1 under it). In `document` mode the header is the table's first row and every cell has tier 0;
    - `rows`: the rows after the header, each a list of cells `{"text"}`, with `"colspan"` and `"rowspan"` when
      the cell spans more than one column or row (where the file says so: a tagged `ColSpan`, a Word
      `gridSpan`), and `"continued": true` for the lower portion of a cell merged down. A row of a ruled table may
      have fewer cells than the header: its cells are merged;
    - `columns` (tables mode): one name per column, made of its label and the header cells under it, joined by a space;
    - `groups` (tables mode, when present): the indexes in `rows` of the rows that are a group's heading;
    - `marks` (tables mode, when present): `"body"`, the page draws no header or footer line and the body was
      taken between the usual places; `"parts"`, a second reading of the page, part by part, reads the table
      otherwise, so it deserves a second glance.

`--pages` and `pages=` keep the blocks that start on the pages asked for; a table that starts on a page asked for is
given whole. A page number past the last page selects nothing: the result has no pages, in either mode, and the exit
status is 0.

## Verification

`--verify` (`verify=True`) checks the document reader's reading of the whole file, whatever `--pages` asks, in stages:

- `accounting`: every character the file holds is in the reading;
- `regions`: text the reader placed with doubt is a flag (text in no tag, set in columns outside every drawn table,
  or filed by the tags across drawn cells); a Word file has none (`not-applicable`);
- `second-reading`: an independent reading's tables compared with this one's, row by row: the drawn borders for a
  tagged PDF that draws them (pdf-inspector's Markdown for one that does not), pdf-inspector's Markdown for a ruled PDF, markitdown's for a Word file, or Docling's with
  `--second-reader docling`;
- `corrections`, when a corrections file is given.

Each stage is `performed`, `partial` (it left places unchecked, listed in `unchecked` with the reason), `skipped`
(turned off), `unavailable` (its reader is not installed, failed, or found nothing to read: also a flag) or
`not-applicable`. The reading is verified when every stage was performed or does not apply and no flag is left
unresolved.

```json
"verification": {
  "verified": false,
  "reasons": ["1 unresolved flag (second-reading 1)"],
  "stages": {
    "accounting": {"state": "performed", "reasons": [], "unchecked": [], "reader": {"name": "ruled-grid"}},
    "regions": {"state": "performed", "reasons": [], "unchecked": [], "reader": {"name": "ruled-grid"}},
    "second-reading": {"state": "performed", "reasons": [], "unchecked": [], "requested": "auto",
                       "reader": {"name": "pdf-inspector", "version": "0.2.6"}, "compares": "words per row",
                       "notes": ["compared by the words of each row, not cell by cell: ..."]}
  },
  "flags": [{"check": "second-reading", "document": "parts.pdf", "page": 1,
             "detail": "ruled-grid reads 'M4', pdf-inspector reads 'M5'", "text": "M4",
             "anchor": {"table": 0, "row": 1, "cell": 1}}],
  "unresolved": [{"check": "second-reading", "page": 1, "...": "the flags no correction settles"}],
  "resolved": [],
  "notes": []
}
```

The page reader and the converters have nothing to check their reading against: with `--verify` their result says
`{"verified": false, "stages": {}, "reasons": ["the tables reading has no verification"]}`.

## Corrections

A corrections file lists reviewed corrections to the document reader's reading, as YAML (a list, or a mapping whose
`corrections` is one):

```yaml
- id: C-1
  anchor: {page: 2, table: 0, row: 3, cell: 2}   # page from 1; table, row and cell from 0 as read
  fingerprint: "30"                              # the cell's text now: quote what YAML would read as a number
  action: replace
  value: "36"
  explains: [second-reading]                     # the flag on this cell is explained by the fix
  reason: counted again on the shelf
- id: C-2
  anchor: {page: 1, table: 1}
  fingerprint: Contents                          # a table's first text
  action: not_a_table                            # its rows become paragraphs
- id: C-3
  anchor: {page: 3, table: 2, row: 1, cell: 0}
  fingerprint: Bolt
  action: accept                                 # reviewed: the flag stands, the page is right
  check: second-reading
```

- `anchor`: a cell (`table`, `row`, `cell`), a table, or a page alone for a flag on no cell (accounting, a region),
  with the flag's text as the fingerprint. Rows count from 0 as the reading holds them: row 0 is a table's first row,
  the JSON's `header`, so the JSON's `rows[0]` is row 1. A flag's `anchor` is written the same way.
- `fingerprint`: the anchored cell's text exactly, or a list of it and the cells to its right (`[M4, "30"]`) where one
  cell's text is common. When the file changes and the text moves, the entry follows it to the one place that holds
  it; when no place or several do, it is stale: reported, not applied. An entry on an empty cell never moves.
- `action`: `replace` (`value`: the new text), `move` (`value: {cell: N}` on its row, or `{row: N, cell: N}`),
  `not_a_table`, or `accept` (`check`: the flag's check; no value). A `second-reading-unavailable` flag takes no
  accept: nothing was compared; a second reader that runs settles it.
- `explains`: for a correction, the checks (`second-reading`, `second-reading-missing`, `second-reading-merged`)
  whose flags on the place it changes it settles.
- Optional: `reason`, `author`, `date`.

The entries are one batch: an entry that is malformed, or two that change one cell, and none is applied (`refused`). A
file that is not YAML, not a list, or has an entry missing `id`, `anchor`, `fingerprint` or `action` is refused
whole, naming the file and the entry. The JSON says what happened:

```json
"corrections": {"applied": ["C-1", "C-3"], "stale": [{"id": "C-2", "detail": "..."}], "refused": []}
```

With `--verify`, an applied accept or an `explains` settles the flags it names (`resolved`, with which entry and
how), a stale or refused entry is an unresolved flag, and an accept that settles nothing is a note. Corrections apply
to the document reader's reading only; the page reader's and the converters' report each entry refused.

## How `tables` mode finds the body

The page reader reads the main part of a page: the stretch between a header line and a footer line, the horizontal rules wider
than half the page drawn near 35 mm down from the top margin and 20 mm up from the bottom. On a page that draws no such line it
takes the body between those places, and marks the tables it reads there (`"marks": ["body"]`). Text outside the body
(a title above 35 mm, a page footer) is still given, as lines of text.

If your pages have narrower margins, say where the body starts and ends: `--header-mm 15 --footer-mm 12`, or
`header_mm=15, footer_mm=12`. A value of 0 reads up to the page's edge. A table drawn partly outside the body is read
only as far as the body goes.

## Limits

- A text layer is needed. Scans and images of text are not read; there is no OCR.
- The converters do not say where a page ends: `--pages` is refused with `convert`, and a converter's result has
  pages numbered `null`.
- The second reading compares a converter's Markdown by the words of each row: two cells of one row with their texts
  exchanged are not seen. Rows it cannot compare leave the stage `partial`, never verified.
- `--verify` and `--corrections` read the whole file, whatever `--pages` asks.
- The document reader reads files that tag their tables or draw their table borders. A table printed as aligned text
  with no rules and no tags is found by the page reader only.
- A ruled table that draws its column lines and no line between its records is read a record per row when three
  cells or more hold text and each holds two lines or more: a row border goes in above each line that most of those
  cells start. A table under three columns wide, a row where some cell keeps to one line, and the first row of a table
  that draws more than one stay whole; a value that wraps onto a line the other cells leave empty stays in its record.
- The page reader decides tables from the words' places; a table of very few columns, or a body of prose, may be
  read as lines of text.
- In `tables` mode, a line of text set close under a table in the body (a note a few millimetres below it) may be read
  as one more row of that table.
- A page set in two columns is read column by column: the left column, then the right, a line or table across both
  ending the columns above it. A tagged PDF keeps the order its tags give. Three columns or more are read as two,
  the third mixed with its neighbour. The page reader puts a table of the right column before the left column's next
  line.
- It reads a single file per call and holds it in memory; a long file takes time (the document reader and the page
  reader each read the whole text layer of every page asked for).

## Development

```
pip install -e ".[test]"
pytest
```

The tests draw their own PDFs (`tests/pdfgen.py`, `tests/tagged_pdfgen.py`, `tests/ruled_pdfgen.py`): no third-party
writer decides where a word or a border lies.

## License

MIT. See `LICENSE`.
