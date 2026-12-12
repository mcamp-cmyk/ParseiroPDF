"""XSD schemas read as two tables (ingestion/schema.py): the elements they declare and the attributes."""
import pytest

from parseiropdf import ConversionError, parse
from parseiropdf.docmodel.model import Heading
from parseiropdf.ingestion.schema import read_schema

XSD = """<?xml version="1.0"?>
<xs:schema xmlns:xs="http://www.w3.org/2001/XMLSchema">
  <xs:element name="Order" type="OrderType"/>
  <xs:complexType name="OrderType">
    <xs:sequence>
      <xs:element name="Line" type="xs:string" maxOccurs="unbounded"/>
      <xs:element ref="Note" minOccurs="0"/>
      <xs:element name="Box">
        <xs:complexType>
          <xs:attribute name="Size" type="xs:integer"/>
        </xs:complexType>
      </xs:element>
    </xs:sequence>
    <xs:attribute name="Id" type="xs:ID" use="required"/>
  </xs:complexType>
</xs:schema>
"""


def _write(tmp_path, text=XSD):
    path = tmp_path / "order.xsd"
    path.write_text(text, encoding="utf-8")
    return path


def _shape(doc):
    return [b.text() if isinstance(b, Heading) else [[c.text() for c in row] for row in b.rows] for b in doc.blocks]


def test_a_schema_s_declared_elements_and_attributes(tmp_path):
    doc = read_schema(_write(tmp_path))
    assert doc.reader == "schema"
    assert _shape(doc) == [
        "Elements",
        [["Element", "Type", "Min", "Max", "In"],
         ["Order", "OrderType", "", "", "(top level)"],
         ["Line", "xs:string", "1", "unbounded", "OrderType"],
         ["Note", "", "0", "1", "OrderType"],
         ["Box", "", "1", "1", "OrderType"]],
        "Attributes",
        [["Attribute", "Type", "Use", "In"],
         ["Size", "xs:integer", "optional", "Box"],
         ["Id", "xs:ID", "required", "OrderType"]]]


def test_a_schema_reads_in_document_mode(tmp_path):
    result = parse(_write(tmp_path))
    assert result["mode"] == "document" and result["reader"] == "schema"
    with pytest.raises(ConversionError, match="no pages"):
        parse(_write(tmp_path), pages="2")


def test_a_markdown_file_reads_as_it_is(tmp_path):
    path = tmp_path / "notes.md"
    path.write_text("# Notes\n\n|a|b|\n|---|---|\n|1|2|\n", encoding="utf-8")
    result = parse(path)
    assert result["mode"] == "document" and result["reader"] == "markdown"
    assert result["pages"][0]["blocks"][0] == {"type": "heading", "level": 1, "text": "Notes"}
    with pytest.raises(ConversionError, match="no pages"):
        parse(path, pages="1")


def test_a_schema_has_no_title_from_the_headings_its_reading_makes(tmp_path):
    assert "title" not in parse(_write(tmp_path))
