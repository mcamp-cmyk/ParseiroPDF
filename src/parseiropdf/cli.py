"""The command line: `parseiropdf <file> [-o out] [--to md|json] [--mode auto|document|tables|convert] [--pages 1-3,7]
[--verify] [--corrections FILE] [--sections]`."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import __version__
from .api import FORMATS, MODES, ConversionError, _read, _text, parse_pages
from .verification import SECOND_READERS


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="parseiropdf", description="Read a PDF, Word file, workbook, XML schema or Markdown file as Markdown or "
                                        "JSON, its tables as tables, and verify the reading when asked.")
    parser.add_argument("input", type=Path, help="the file to read: a PDF, .docx, .xlsx, .xsd or .md (another kind "
                                                 "goes to the converters)")
    parser.add_argument("-o", "--output", type=Path, help="write here; standard output when omitted")
    parser.add_argument("--to", choices=FORMATS, help="md or json (default: json for an -o ending in .json, else md)")
    parser.add_argument("--mode", choices=MODES, default="auto",
                        help="document: headings, paragraphs and tagged or ruled tables; tables: each page's text "
                             "lines and body tables; convert: pdf-inspector or markitdown's Markdown; auto: "
                             "document when it can read the file, else tables (a PDF), else convert")
    parser.add_argument("--pages", help="pages to read, such as 1-3,7 (default: all)")
    parser.add_argument("--header-mm", type=float, metavar="MM",
                        help="tables mode: the page body starts this far from the top when no header line is drawn "
                             "(default 35)")
    parser.add_argument("--footer-mm", type=float, metavar="MM",
                        help="tables mode: the page body ends this far from the bottom when no footer line is drawn "
                             "(default 20)")
    parser.add_argument("--shading", action="store_true",
                        help="document mode: a cell filled red or green is the cell's colour and its text is kept "
                             "(by default such a fill marks the text deleted or inserted, and deleted text is left out)")
    parser.add_argument("--verify", action="store_true",
                        help="check the document reader's reading of the whole document (characters accounted for, "
                             "text placed with doubt, a second reading compared row by row) and say whether it is "
                             "verified: a closing comment in Markdown, a verification key in JSON")
    parser.add_argument("--second-reader", choices=SECOND_READERS, default="auto",
                        help="with --verify: the reading to compare with; auto: the drawn borders or pdf-inspector "
                             "(markitdown for Word); docling: Docling (pip install 'parseiropdf[docling]'); none: "
                             "skip it, which leaves the reading unverified")
    parser.add_argument("--corrections", type=Path, metavar="FILE",
                        help="a YAML file of reviewed corrections to apply to the document reader's reading (cells "
                             "to replace or move, tables that are not tables, flags accepted); a stale or refused "
                             "entry is reported on standard error")
    parser.add_argument("--sections", action="store_true",
                        help="JSON only: add the Markdown split at its headings, a running page header left as text")
    parser.add_argument("--version", action="version", version=f"parseiropdf {__version__}")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    to = args.to or ("json" if args.output is not None and args.output.suffix.lower() == ".json" else "md")
    if args.sections and to != "json":
        parser.error("--sections is given in the JSON form only: add --to json, or an -o ending in .json")
    try:
        parse_pages(args.pages)
        result, markdown = _read(args.input, args.mode, args.pages, args.header_mm, args.footer_mm, args.shading,
                                 args.verify, args.second_reader, args.corrections, args.sections)
    except ValueError as exc:
        parser.error(str(exc))
    except ConversionError as exc:
        print(f"parseiropdf: {exc}", file=sys.stderr)
        return 1
    done = result.get("corrections", {})
    for how, entries in (("is stale", done.get("stale", [])), ("was refused", done.get("refused", []))):
        for entry in entries:
            print(f"parseiropdf: correction {entry['id']} {how}: {entry['detail']}", file=sys.stderr)
    text = _text(result, markdown, to)
    if args.output is None:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stdout.write(text)
    else:
        args.output.write_text(text, encoding="utf-8", newline="\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
