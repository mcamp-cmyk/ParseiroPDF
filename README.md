# ParseiroPDF

Read a PDF, a Word file, a workbook, an XML schema or a Markdown file as Markdown or JSON, with its tables read as
tables, and say whether the reading can be trusted.

ParseiroPDF reads the text layer of a PDF (and the lines the page draws) and gives back headings, paragraphs and
tables, in reading order, page by page. It does not guess from pixels and it does not do OCR: a PDF with no text layer
(a scan) is refused. Asked to, it checks its own reading (`--verify`): every character of the file accounted for, text
placed with doubt flagged, and a second, independent reading compared row by row. Reviewed corrections can be applied
to a reading (`--corrections`), and the flags they settle are recorded.

Three readings are behind one call:

- **`document`**: the document reader. A PDF that tags its tables in its structure tree is read from the tree; an
  untagged PDF that draws its table borders is read from the borders (a grid of cells, merged cells included); a Word
  file (`.docx`) from its table grid. The result is headings, paragraphs and tables, with the cells where the file
  puts them.
- **`tables`**: the page reader. Each page gives its lines of text and the tables its body holds, found from where the
  words stand and from the rules and boxes the page draws, whatever the file tags or leaves untagged.
- **`convert`**: a converter. pdf-inspector reads a PDF (markitdown when it cannot, or when it leaves out a text layer,
  such as an earlier OCR pass drawn invisibly over a scan's picture), markitdown any other file; the result is their
  Markdown, read back into blocks for the JSON. They do not say where a page ends.

`auto` (the default) uses the document reader when it can read the file, a converter when it cannot (a PDF whose
structure tree has no tables and that draws no table borders goes to pdf-inspector, which keeps its headings and
reads its columns in order), and the page reader when no converter can. A PDF with `--pages`, `--header-mm` or
`--footer-mm`, which only the page reader honours, goes to the page reader before the converters.

Besides PDFs and Word files, the document reader reads:

- a workbook (`.xlsx`): each sheet with a value is a heading (its name) and a table; a formula gives its stored value (its
  formula, `=B2*2`, when the file stores none), a date at midnight is written `2031-05-05`, the empty rows and columns
  around the values are left out; a workbook gives no title;
- an XML schema (`.xsd`): its elements (`Element`, `Type`, `Min`, `Max`, `In`: the named type or group declaring
  it) and its attributes (`Attribute`, `Type`, `Use`, `In`) as two tables;
- a Markdown file (`.md`, UTF-8): its headings, paragraphs, list items and tables, a fenced block as one paragraph;
  its Markdown output is the file as it is.

A file is a PDF when it starts as one, whatever its name says. A `.docx`, `.xlsx` or `.xsd` file that is not one is
refused, never read as text.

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
