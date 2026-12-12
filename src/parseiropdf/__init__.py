"""ParseiroPDF: a PDF, Word file, workbook, XML schema or Markdown file to Markdown or JSON, with the tables read as
tables, and the reading verified when asked.

    >>> import parseiropdf
    >>> text = parseiropdf.convert("report.pdf", to="md")
    >>> data = parseiropdf.parse("report.pdf", pages="1-3", verify=True)

`convert` returns the text, `parse` the same result as a dict. See the README for the readings (`document`, `tables`
and `convert`), the `auto` rule that chooses between them, verification and corrections.
"""
from .api import FORMAT_VERSION, ConversionError, convert, parse

__version__ = "0.2.0"

__all__ = ["FORMAT_VERSION", "ConversionError", "__version__", "convert", "parse"]
