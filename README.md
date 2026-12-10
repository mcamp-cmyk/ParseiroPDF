# ParseiroPDF

Convert a PDF to Markdown or JSON, with its tables read as tables.

ParseiroPDF reads the text layer of a PDF (and the lines the page draws) and gives back headings, paragraphs and
tables, in reading order, page by page. It does not guess from pixels and it does not do OCR: a PDF with no text layer
(a scan) is refused.

Two readings are behind one call:

- **`document`**: the document reader. A PDF that tags its tables in its structure tree is read from the tree; an
  untagged PDF that draws its table borders is read from the borders (a grid of cells, merged cells included); a Word
  file (`.docx`) from its table grid. The result is headings, paragraphs and tables, with the cells where the file
  puts them.
- **`tables`**: the page reader. Each page gives its lines of text and the tables its body holds, found from where the
  words stand and from the rules and boxes the page draws, whatever the file tags or leaves untagged.

`auto` (the default) uses the document reader when it can read the file, and the page reader when it cannot: a file
whose structure tree has no tables and that draws no table borders is read page by page.

## Install

Python 3.11 or later.

```
pip install .            # from a clone of https://github.com/mcamp-cmyk/ParseiroPDF
```

It needs `pdfplumber`, `pdfminer.six`, `pypdfium2` and `lxml`, which pip installs with it.

## Command line

```
parseiropdf <in.pdf> [-o out] [--to md|json] [--mode auto|document|tables] [--pages 1-3,7]
            [--header-mm MM] [--footer-mm MM] [--shading]
```

| Option | Meaning |
|---|---|
| `-o`, `--output` | Write the result here. Standard output when omitted. |
| `--to` | `md` or `json`. By default `json` when `-o` ends in `.json`, else `md`. |
| `--mode` | `auto` (default), `document` or `tables`. |
| `--pages` | The pages to read, such as `1-3,7`; all by default. PDFs only. A page number past the last page selects nothing (below). |
| `--shading` | Document mode: a cell filled red or green is read as the cell's colour and its text is kept (below). |
| `--header-mm`, `--footer-mm` | Tables mode: where the page body starts and ends (below). |

Exit status: 0 on success, 1 when the file cannot be read (the reason is printed on standard error), 2 for a wrong
option.

```
parseiropdf report.pdf                       # Markdown on standard output
parseiropdf report.pdf -o report.json        # JSON in a file
parseiropdf report.pdf --mode tables --pages 2-4
```

## Python

```python
import parseiropdf

text = parseiropdf.convert("report.pdf", to="md", mode="auto", pages="1-3")   # str
data = parseiropdf.parse("report.pdf", mode="auto", pages=None)               # dict, the JSON form below
```

`convert(path, to="md", mode="auto", pages=None, *, header_mm=None, footer_mm=None, shading=False) -> str` gives Markdown
(`to="md"`) or JSON text (`to="json"`). `parse` takes the same arguments after `path` (except `to`) and gives the
result as a `dict`. `pages` is a string such as `"1-3,7"`, or a list of page numbers (counted from 1).
Both raise `parseiropdf.ConversionError` when the file cannot be read, and `ValueError` for a wrong argument.

## Markdown

Headings are `#` lines, a paragraph is a line, and a table is one `|cell|cell|` line per row with a `|---|` line after
the first (a merged cell is followed by empty cells, short rows are padded to the table's width, a `|` inside a cell
is written `\|`). Text deleted in a revised document (a red highlight) is left out, as is any text set over a red or
green fill that marks it deleted or inserted. A cell that is filled red or green by its design is not such a mark:
`--shading` (`shading=True`) reads a fill that spans its cell from border to border as the cell's colour and keeps its
text. It applies to the document reader.

In `tables` mode every page starts with an HTML comment, `<!-- page 3 -->`, and the table's header is its column
names.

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
- `mode`: the reading used, `document` or `tables` (what `auto` chose). `reader`: `tag-tree`, `ruled-grid` or
  `word-grid` for the document reader, `tables` for the page reader.
- `pages`: the pages read, each with its `number` (counted from 1; `null` for a Word file, which has no pages) and
  its `blocks` in reading order. The document reader lists the pages that have blocks; `tables` mode lists every page
  read, one with nothing on it too (its `blocks` is empty).
- A block is one of
  - `{"type": "heading", "level": 1, "text": "..."}` (document reader only),
  - `{"type": "paragraph", "text": "..."}`: a paragraph, or in `tables` mode one line of text,
  - `{"type": "table", ...}`:
    - `page`: the page the table starts on;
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

## How `tables` mode finds the body

The page reader reads the main part of a page: the stretch between a header line and a footer line, the horizontal
rules wider than half the page drawn near 35 mm below the page's top edge and 20 mm above its bottom edge. On a page
that draws no such line it takes the body between those places, and marks the tables it reads there
(`"marks": ["body"]`). Text outside the body (a title above 35 mm, a page footer) is still given, as lines of text.

If your pages have narrower margins, say where the body starts and ends: `--header-mm 15 --footer-mm 12`, or
`header_mm=15, footer_mm=12`. A value of 0 reads up to the page's edge. A table drawn partly outside the body is read
only as far as the body goes.

## Limits

- A text layer is needed. Scans and images of text are not read; there is no OCR.
- The document reader reads files that tag their tables or draw their table borders. A table printed as aligned text
  with no rules and no tags is found by the page reader only.
- The page reader decides tables from the words' places; a table of very few columns, or a body of prose, may be
  read as lines of text.
- In `tables` mode, a line of text set close under a table in the body (a note a few millimetres below it) may be read
  as one more row of that table.
- The document reader follows the order the file gives; the page reader goes top to bottom, so a page set in
  several columns of text is not put in column order by it.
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
