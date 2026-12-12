"""The structured reading of a file: which reader takes it, and the error all readers raise."""
from __future__ import annotations

import asyncio
import hashlib
from pathlib import Path

_PDF_SUFFIXES = {".pdf"}
_PASSTHROUGH_SUFFIXES = {".md", ".markdown"}
# Kinds ParseiroPDF reads itself: a converter handing one back as its own text has not converted it.
_OWN_SUFFIXES = _PDF_SUFFIXES | {".docx", ".xlsx", ".xsd"}


def starts_as_pdf(path: Path) -> bool:
    """Whether the file at `path` is a PDF by its first bytes, whatever its name says."""
    with open(path, "rb") as f:
        return f.read(5) == b"%PDF-"


def read_text(path: Path) -> str:
    """A text file's text (UTF-8, a byte-order mark dropped); a ConversionError when it is not UTF-8."""
    try:
        return Path(path).read_text(encoding="utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ConversionError(f"{Path(path).name}: not UTF-8 text ({exc.reason} at byte {exc.start})") from None


# Control-flow exceptions that must never be turned into a ConversionError.
# CancelledError is a BaseException too (since 3.8) and would otherwise be
# swallowed if conversion ever moves onto an async path.
_NEVER_SWALLOW = (KeyboardInterrupt, SystemExit, GeneratorExit,
                  asyncio.CancelledError)



class ConversionError(RuntimeError):
    """A file could not be read: it is not a readable PDF, or no reader finds in it what it reads."""


class ImageOnlyPdfError(ConversionError):
    """pdf-inspector found no text in a PDF and classes it as scanned: an image-only file.

    Not handed to the markitdown fallback: on a scan markitdown extracts a few hundred characters of page
    furniture, which is not empty and would pass for a reading. Only OCR or a file with a text layer can be read.
    """


class _Converted:
    """markitdown-shaped result (`.text_content`), so both converters present the same duck type."""

    def __init__(self, text_content: str, source=None):
        self.text_content = text_content
        self.source = source            # pdf-inspector's own result: its classification of the file


class PdfInspectorConverter:
    """PDF -> Markdown with pdf-inspector (Rust, PyO3 bindings): fast, with real table rows, heading levels,
    unwrapped paragraphs, and repeated page headers and footers dropped."""

    def convert(self, path):
        import pdf_inspector

        result = pdf_inspector.process_pdf(str(path))
        markdown = result.markdown
        if not markdown or not markdown.strip():
            found = (f"pdf_type={result.pdf_type!r}, confidence={result.confidence:.2f}, "
                     f"pages_needing_ocr={result.pages_needing_ocr}")
            if result.pdf_type == "scanned":
                raise ImageOnlyPdfError(f"{Path(path).name}: no extractable text ({found}); "
                                        "a scanned, image-only PDF needs OCR")
            # Not a bare scan: a text layer pdf-inspector leaves out, such as an earlier OCR pass drawn
            # invisibly over the page's picture. Handed on to markitdown, which reads it.
            raise ConversionError(f"{Path(path).name}: pdf-inspector wrote no text ({found})")
        return _Converted(markdown, source=result)


def _markitdown_converter():
    """markitdown, imported when first needed."""
    from markitdown import MarkItDown
    _keep_xml_namespaces_in_beautifulsoup()
    return MarkItDown()


def _keep_xml_namespaces_in_beautifulsoup() -> None:
    """Make BeautifulSoup's XML parsing keep namespace prefixes on lxml 6.2.

    markitdown pre-processes a .docx's XML parts with BeautifulSoup(..., features="xml"), whose lxml builder reads
    each element's declared namespaces from the `nsmap` lxml passes to a parser target's start(). lxml 6.2.0 builds
    that mapping only for a target that also has an end_ns() method, which bs4's builder lacks: the prefixes were
    then dropped (`<w:body>` became `<body>`) and no Word file converted. Registering a subclass with a no-op
    end_ns() makes lxml hand the mapping over again; bs4 picks the builder registered last for "xml". Idempotent.
    """
    try:
        from bs4.builder import LXMLTreeBuilderForXML, builder_registry
    except ImportError:          # bs4 without lxml: nothing to adjust
        return
    if getattr(builder_registry.lookup("xml"), "_keeps_xml_namespaces", False):
        return

    class _NamespaceKeepingXMLBuilder(LXMLTreeBuilderForXML):
        _keeps_xml_namespaces = True
        # Only the XML names: the parent's list also has "lxml", which would make BeautifulSoup(html, "lxml")
        # parse HTML as XML once this is registered.
        features = ["lxml-xml", "xml"]

        def end_ns(self, prefix):
            """Unused: present so lxml passes start() the namespaces declared."""

    builder_registry.register(_NamespaceKeepingXMLBuilder)


def _markitdown_text(path) -> str:
    """markitdown's text, its failure as a ConversionError.

    markitdown signals a failed conversion with an exception that derives from BaseException, not Exception:
    re-raised here as a ConversionError, the control-flow exceptions untouched. A conversion that found no text is
    no conversion either (markitdown returns empty text for a scan rather than raising)."""
    try:
        text = _markitdown_converter().convert(str(path)).text_content
    except _NEVER_SWALLOW:
        raise
    except BaseException as exc:
        raise ConversionError(f"markitdown failed: {exc}") from exc
    if not text or not text.strip():
        raise ConversionError("markitdown extracted no text (an image-only file needs OCR)")
    return text


def _is_the_file_itself(text: str, path: Path) -> bool:
    """markitdown hands a file it does not recognise back as its bytes decoded as text: a PDF "converted" to a
    string beginning `%PDF`, or a text file named .pdf (.docx, .xlsx, .xsd) returned as its text. A real
    conversion of a kind ParseiroPDF reads itself does neither; a plain text file's text is its conversion."""
    if path.suffix.lower() not in _OWN_SUFFIXES and not starts_as_pdf(path):
        return False
    own = Path(path).read_bytes().decode("utf-8", errors="replace")
    return text.lstrip().startswith("%PDF") or text.strip() == own.strip()


def to_markdown(path: Path) -> tuple[str, str]:
    """The file at `path` as Markdown, by a converter: (markdown, converter).

    `.md`/`.markdown` is read as it is ("passthrough"). A PDF goes to pdf-inspector, then to markitdown when
    pdf-inspector fails (no wheel for the platform, a file it cannot process, a text layer it leaves out; a panic
    from the Rust side arrives as a BaseException and falls back too); a PDF pdf-inspector classes as scanned is
    refused (ImageOnlyPdfError), not handed on. Anything else goes to markitdown. A conversion that did not happen is a ConversionError."""
    path = Path(path)
    suffix = path.suffix.lower()
    if suffix in _PASSTHROUGH_SUFFIXES:
        return read_text(path), "passthrough"
    if suffix in _PDF_SUFFIXES or starts_as_pdf(path):
        try:
            return PdfInspectorConverter().convert(str(path)).text_content, "pdf-inspector"
        except (*_NEVER_SWALLOW, ImageOnlyPdfError):
            raise
        except BaseException as primary:
            try:
                text = _markitdown_text(path)
                if _is_the_file_itself(text, path):
                    raise ConversionError(f"{path.name}: markitdown returned the file's own bytes "
                                          "rather than converting it")
                return text, "markitdown"
            except ConversionError as fallback:
                raise ConversionError(f"{path.name}: pdf-inspector failed ({primary}) and the markitdown "
                                      f"fallback also failed ({fallback})") from primary
    text = _markitdown_text(path)
    if _is_the_file_itself(text, path):
        raise ConversionError(f"{path.name}: markitdown returned the file's own bytes rather than converting it")
    return text, "markitdown"


def content_hash(path: Path) -> str:
    """The SHA-256 of the file's bytes, as hex."""
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def read_structured(path: Path, *, source: str | None = None, join_split_rows: bool = True,
                    shading: bool = False):
    """The page model of `path` from its structured reader, or None.

    A tagged PDF whose tag tree holds tables is read from its tree, an
    untagged one that draws its table borders from those borders, a .docx
    from its table grid, a workbook sheet by sheet, a schema as its
    declarations, a Markdown file as it is. None for anything else, or when
    that reader cannot read the document; the caller then reads the page
    layout, or converts the file.
    """
    path = Path(path)
    suffix = path.suffix.lower()
    try:
        if suffix in _PDF_SUFFIXES or starts_as_pdf(path):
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
        elif suffix == ".xlsx":
            from .workbook import read_workbook
            return read_workbook(path, source=source)
        elif suffix == ".xsd":
            from .schema import read_schema
            return read_schema(path, source=source)
        elif suffix in _PASSTHROUGH_SUFFIXES:
            from ..docmodel.markdown import read_markdown
            return read_markdown(read_text(path), source=source or path.name, reader="markdown",
                                 sha256=content_hash(path))
    except _NEVER_SWALLOW:
        raise
    except BaseException:
        pass
    return None
