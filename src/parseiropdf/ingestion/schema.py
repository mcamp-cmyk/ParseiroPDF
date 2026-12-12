"""XSD schemas read as two tables: the elements they declare and the attributes."""
from __future__ import annotations

from pathlib import Path

from ..docmodel.model import Cell, Document, Heading, Run, Table
from .convert import ConversionError, content_hash

_XS = "{http://www.w3.org/2001/XMLSchema}"
# The declarations a name is given in: what a declaration inside them belongs to.
_OWNERS = {_XS + "complexType", _XS + "element", _XS + "attributeGroup", _XS + "group"}
TOP_LEVEL = "(top level)"


def _owner(el) -> str:
    """The name of the nearest named declaration around `el`, or TOP_LEVEL."""
    parent = el.getparent()
    while parent is not None:
        if parent.tag in _OWNERS and (parent.get("name") or parent.get("ref")):
            return parent.get("name") or parent.get("ref")
        parent = parent.getparent()
    return TOP_LEVEL


def _table(header: list[str], rows: list[list[str]]) -> Table:
    return Table([[Cell([Run(v)] if v else []) for v in row] for row in [header] + rows])


def read_schema(path: Path, *, source: str | None = None) -> Document:
    """The schema at `path`: Heading "Elements" and a table [Element, Type, Min, Max, In], Heading "Attributes" and
    a table [Attribute, Type, Use, In], in the order the file declares them. A declaration by `ref` is named by its
    ref; an inline type leaves Type empty; Min and Max default to 1 and are empty for a top-level declaration, where they do
    not apply; Use defaults to optional. In: the named declaration around it, else "(top level)"."""
    from lxml import etree

    path = Path(path)
    try:
        root = etree.parse(str(path)).getroot()
    except (etree.XMLSyntaxError, OSError) as exc:
        raise ConversionError(f"{path.name}: not a readable XML file ({exc})") from exc
    if root.tag != _XS + "schema":
        raise ConversionError(f"{path.name}: not an XML schema (its root is {root.tag})")
    elements, attributes = [], []
    for el in root.iter(_XS + "element", _XS + "attribute"):
        name = el.get("name") or el.get("ref") or ""
        owner = _owner(el)
        if el.tag == _XS + "element":
            top = el.getparent() is root
            elements.append([name, el.get("type", ""), "" if top else el.get("minOccurs", "1"),
                             "" if top else el.get("maxOccurs", "1"), owner])
        else:
            attributes.append([name, el.get("type", ""), el.get("use", "optional"), owner])
    blocks = [Heading(2, [Run("Elements")]), _table(["Element", "Type", "Min", "Max", "In"], elements),
              Heading(2, [Run("Attributes")]), _table(["Attribute", "Type", "Use", "In"], attributes)]
    return Document(source=source or path.name, sha256=content_hash(path), reader="schema", blocks=blocks)
