"""Tests of the Kodak Info Input import XML of an extracted invoice."""

from datetime import date
from decimal import Decimal
from xml.etree import ElementTree

import pytest

from export.atomic_file import write_atomically
from export.kodak_values import flag, kodak_date, money, text
from export.kodak_xml_builder import NAMESPACE, KodakXmlBuilder
from extraction.model import DistributionLine, ExtractedInvoice, FieldValue

TC = f"{{{NAMESPACE}}}"


def invoice_with_distribution():
    """
    Returns:
        ExtractedInvoice: Self-billed invoice with two PEP in its REPARTO block.
    """
    return ExtractedInvoice(
        sheet_name="TOMA DE DATOS",
        client=FieldValue("LP PROMOCIONES & CO", "G7"),
        tax_id=FieldValue("B82764796", "G8"),
        is_self_billing=FieldValue(True, "D11"),
        invoice_date=FieldValue(date(2026, 10, 13), "D12"),
        subtotal=FieldValue(Decimal("10841.42"), "I32"),
        total=FieldValue(Decimal("13118.1182"), "I35"),
        email=FieldValue("facturas@lp.es;contabilidad@lp.es", "D55"),
        distribution=[
            DistributionLine(FieldValue("100000", "B43"), FieldValue(Decimal("10000"), "C43")),
            DistributionLine(FieldValue("174201", "B44"), FieldValue(Decimal("10841.42"), "C44")),
        ],
    )


def parse(xml: bytes):
    """
    Returns:
        tuple: Root element, document element, its field values and its properties.
    """
    root = ElementTree.fromstring(xml)
    document = root.find(f"{TC}Batch/{TC}Document")
    fields = {item.get("fieldName"): item.get("value") for item in document.findall(f"{TC}FieldValue")}
    properties = {item.get("name"): item.get("value") for item in document.findall(f"{TC}Property")}
    return root, document, fields, properties


@pytest.mark.parametrize("value, expected", [(Decimal("13118.1182"), "13118.12"), (6259, "6259.00"), (None, None), ("", None)])
def test_money(value, expected):
    assert money(value) == expected


def test_other_values():
    assert kodak_date(date(2026, 10, 13)) == "2026-10-13T00:00:00"
    assert kodak_date(None) is None
    assert (flag(True), flag(False)) == ("1", "0")
    assert (text("  B82764796 "), text("   "), text(None)) == ("B82764796", None, None)


def test_declaration_and_definitions():
    xml = KodakXmlBuilder().build(invoice_with_distribution(), "RETOCADO.xlsx", "RETOCADO")
    root, _, _, _ = parse(xml)

    assert xml.startswith(b"<?xml version='1.0' encoding='UTF-8'?>")
    assert b"<tc:ImageTrust" in xml
    assert root.get("version") == "1.0"
    assert root.find(f"{TC}DocumentClass").get("name") == "FIELDSALESLAND_SALIENTES"
    assert root.find(f"{TC}DocumentClass/{TC}FormType").get("name") == "Form Type "
    assert root.find(f"{TC}Job").get("name") == "SALESLAND_FACTURAS_SALIENTES_V1"
    assert root.find(f"{TC}Batch").get("jobName") == "SALESLAND_FACTURAS_SALIENTES_V1"
    assert root.find(f"{TC}Batch").get("name") == "RETOCADO"
    declared = [field.get("name") for field in root.findall(f"{TC}DocumentClass/{TC}Field")]
    assert "Email_Envio" in declared


def test_field_values():
    _, document, fields, _ = parse(KodakXmlBuilder().build(invoice_with_distribution(), "RETOCADO.xlsx", "RETOCADO"))

    assert fields == {
        "Referencia": "RETOCADO",
        "FechaFactura": "2026-10-13T00:00:00",
        "AutoFactura": "1",
        "Nombre_Cliente": "LP PROMOCIONES & CO",
        "CIF_Cliente": "B82764796",
        "ImporteTotal": "13118.12",
        "BaseImponibleTotal": "10841.42",
        "Email_Envio": "facturas@lp.es;contabilidad@lp.es",
    }
    assert document.get("formTypeName") == "Form Type "


def test_distribution_as_multi_properties():
    _, _, _, properties = parse(KodakXmlBuilder().build(invoice_with_distribution(), "RETOCADO.xlsx", "RETOCADO"))

    assert properties == {"multi.PEP": "100000|174201", "multi.BaseImponible": "10000.00|10841.42"}


def test_page_is_the_excel_rasterized_by_kodak():
    _, document, _, _ = parse(KodakXmlBuilder().build(invoice_with_distribution(), "RETOCADO.xlsx", "RETOCADO"))
    page = document.find(f"{TC}Page")

    # eDoc="false": Kodak convierte el Excel en imagen al importarlo
    assert (page.get("fileName"), page.get("eDoc")) == ("RETOCADO.xlsx", "false")
    assert len(page.get("uuid")) == 36


def test_missing_values_are_not_sent():
    xml = KodakXmlBuilder().build(ExtractedInvoice(sheet_name="Hoja1"), "VACIA.xlsx", "VACIA")
    _, _, fields, properties = parse(xml)

    # Solo van la referencia y la marca de autofactura; el resto lo deja Kodak vacío
    assert fields == {"Referencia": "VACIA", "AutoFactura": "0"}
    assert properties == {}


def test_each_page_gets_its_own_uuid():
    builder = KodakXmlBuilder()
    first = parse(builder.build(invoice_with_distribution(), "A.xlsx", "A"))[1].find(f"{TC}Page").get("uuid")
    second = parse(builder.build(invoice_with_distribution(), "A.xlsx", "A"))[1].find(f"{TC}Page").get("uuid")

    assert first != second


def test_write_atomically(tmp_path):
    path = write_atomically(tmp_path / "salida" / "RETOCADO.xml", b"<xml/>")

    assert path.read_bytes() == b"<xml/>"
    assert not (tmp_path / "salida" / "RETOCADO.xml.tmp").exists()
