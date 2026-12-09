"""ParseiroPDF: PDF to Markdown or JSON, with the tables read as tables.

    >>> import parseiropdf
    >>> text = parseiropdf.convert("report.pdf", to="md")
    >>> data = parseiropdf.parse("report.pdf", pages="1-3")

`convert` returns the text, `parse` the same result as a dict. See the README for the two readings (`document` and
`tables`) and the `auto` rule that chooses between them.
"""
from .api import FORMAT_VERSION, ConversionError, convert, parse

__version__ = "0.1.0"

__all__ = ["FORMAT_VERSION", "ConversionError", "__version__", "convert", "parse"]
