"""Tests of the extraction of every section of an invoice worksheet."""

from datetime import date, datetime
from decimal import Decimal

import pytest
from openpyxl import Workbook

from extraction.invoice_extractor import InvoiceExtractor


def build_final_invoice(path):
    """
    Writes an invoice like the final ones (number and date, lines with amount only,
    helper columns outside the print area).

    Returns:
        Path: The file written.
    """
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "CEPSA 654"
    sheet["B5"] = "CIF:   B 82738675"
    sheet["G6"] = "Datos cliente"
    sheet.merge_cells("G6:I6")
    sheet["G7"] = "MOEVE PRO SERVICES SAU"
    sheet["G8"] = "CIF: A25009192"
    sheet["G9"] = "Torre CEPSA, Pº de la Castellana 259-A"
    sheet["G10"] = "28046 Madrid"
    sheet["B11"] = "N.º DE FACTURA"
    sheet.merge_cells("B11:C11")
    sheet["D11"] = "FECHA"
    sheet["B12"] = "PF2604000654"
    sheet["D12"] = datetime(2026, 10, 8)
    sheet["G12"] = "ATT: Antonio Osuna Ruiz"
    sheet["B15"] = "DESCRIPCIÓN"
    sheet.merge_cells("B15:F15")
    sheet["G15"] = "CANT."
    sheet["H15"] = "PRECIO UNITARIO"
    sheet["I15"] = "IMPORTE"
    sheet["B19"] = "Por la prestación de Servicios de SEPTIEMBRE 2026"
    sheet["B22"] = "Horas Trabajadas Operadores"
    sheet["C22"] = "Horas Trabajadas Operadores"
    sheet["I22"] = 12570.18
    sheet["B23"] = "Fase II"
    sheet["C23"] = "[Salesland- LEVANTE]0008-C.C Pintor Sorolla"
    sheet["G23"] = 1
    sheet["H23"] = 3503
    sheet["I23"] = 3503
    sheet["B24"] = "Sevilla Este"
    sheet["I24"] = 0
    sheet["B40"] = "Los derechos de crédito se encuentran cedidos a Findango Finance, S.L."
    sheet["G51"] = "SUBTOTAL"
    sheet["I51"] = 16073.18
    sheet["G52"] = "TIPO IMPOSITIVO"
    sheet["I52"] = 0.21
    sheet["G53"] = "IMPUESTOS "
    sheet["I53"] = 3375.3678
    sheet["G54"] = "TOTAL"
    sheet["I54"] = 19448.5478
    # Columnas auxiliares fuera del área de impresión: no deben leerse
    sheet["M7"] = "23.208,99 € 112807 CEPSA - CRT VR CONVERGENTE"
    sheet["O22"] = "facturas_cap@cepsa.com"
    sheet["M25"] = 56603.29
    sheet.print_area = "A1:J65"
    workbook.save(path)
    return path


def build_data_sheet(path, self_billing_mark="x"):
    """
    Writes an invoice like the TOMA DE DATOS template (no number or date, self-billing
    box, REPARTO block and MAIL DE ENVIO).

    Returns:
        Path: The file written.
    """
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "TOMA DE DATOS"
    sheet["G6"] = "Datos cliente"
    sheet.merge_cells("G6:I6")
    sheet["G7"] = "LP PROMOCIONES DE TABACO SL"
    sheet["G8"] = "C.I.F: B82764796\t\t\t"
    sheet["G9"] = "Av. Corts Catalanes, 13 2º oficina 5\t\t"
    sheet["G10"] = "08713 - Sant Cugat del Vallés"
    sheet["B11"] = "AUTOFACTURA"
    sheet.merge_cells("B11:C11")
    if self_billing_mark:
        sheet["D11"] = self_billing_mark
    sheet["G11"] = "BARCELONA"
    sheet["G12"] = "ATT: Miguel Angel López"
    sheet["B15"] = "DESCRIPCIÓN"
    sheet.merge_cells("B15:F15")
    sheet["G15"] = "CANT."
    sheet["H15"] = "PRECIO UNITARIO"
    sheet["I15"] = "IMPORTE"
    sheet["B17"] = "ACCIÓN: LP PROMOCIONES"
    sheet["B21"] = "BBOO"
    sheet["G21"] = 2
    sheet["H21"] = 2912.17
    sheet["I21"] = 5824.34
    sheet["B22"] = "LOGÍSTICA Y MENSAJERÍA"
    sheet["G22"] = 1
    sheet["H22"] = 1157.34
    sheet["I22"] = 1157.34
    sheet["D28"] = "FACTORING. Regla de negocio"
    sheet["G32"] = "SUBTOTAL"
    sheet["I32"] = 6981.68
    sheet["G33"] = "TIPO IMPOSITIVO"
    sheet["I33"] = 0.21
    sheet["J33"] = "INDICAR"
    sheet["G34"] = "IMPUESTOS "
    sheet["I34"] = 1466.1528
    sheet["G35"] = "TOTAL"
    sheet["I35"] = 8447.8328
    sheet["B42"] = "REPARTO"
    sheet.merge_cells("B42:C42")
    sheet["B43"] = 100000
    sheet["C43"] = 1000
    sheet["B44"] = 174201
    sheet["C44"] = 5981.68
    sheet["B55"] = "MAIL DE ENVIO"
    sheet["D55"] = "facturas@lp.es; contabilidad@lp.es"
    sheet.print_area = "A4:I57"
    workbook.create_sheet("Hoja1")
    workbook.save(path)
    return path


@pytest.fixture
def final_invoice(tmp_path):
    return InvoiceExtractor().extract(build_final_invoice(tmp_path / "final.xlsx"))


@pytest.fixture
def data_sheet(tmp_path):
    return InvoiceExtractor().extract(build_data_sheet(tmp_path / "toma.xlsx"), "TOMA DE DATOS")


def test_header(final_invoice, data_sheet):
    assert (final_invoice.invoice_number.value, final_invoice.invoice_number.reference) == ("PF2604000654", "B12")
    assert (final_invoice.invoice_date.value, final_invoice.invoice_date.reference) == (date(2026, 10, 8), "D12")
    # La plantilla de toma de datos no tiene número ni fecha: quedan vacíos
    assert data_sheet.invoice_number.value is None
    assert data_sheet.invoice_date.value is None


def test_client_block_ignores_helper_columns_and_attention(final_invoice):
    assert (final_invoice.client.value, final_invoice.client.reference) == ("MOEVE PRO SERVICES SAU", "G7")
    # El CIF de Salesland (B5) está fuera del bloque del cliente
    assert (final_invoice.tax_id.value, final_invoice.tax_id.reference) == ("A25009192", "G8")
    assert [(line.value, line.reference) for line in final_invoice.address] == [
        ("Torre CEPSA, Pº de la Castellana 259-A", "G9"),
        ("28046 Madrid", "G10"),
    ]


def test_client_block_of_the_data_sheet(data_sheet):
    assert data_sheet.client.value == "LP PROMOCIONES DE TABACO SL"
    assert data_sheet.tax_id.value == "B82764796"
    assert [line.value for line in data_sheet.address] == [
        "Av. Corts Catalanes, 13 2º oficina 5",
        "08713 - Sant Cugat del Vallés",
        "BARCELONA",
    ]


def test_lines_are_rows_with_amount(final_invoice):
    lines = [
        (line.description.value, line.quantity.value, line.unit_price.value, line.amount.value, line.amount.reference)
        for line in final_invoice.lines
    ]
    # Textos repetidos en dos columnas aparecen una vez; las filas sin importe no son líneas
    assert lines == [
        ("Horas Trabajadas Operadores", None, None, Decimal("12570.18"), "I22"),
        ("Fase II [Salesland- LEVANTE]0008-C.C Pintor Sorolla", Decimal("1"), Decimal("3503"), Decimal("3503"), "I23"),
        ("Sevilla Este", None, None, Decimal("0"), "I24"),
    ]
    assert final_invoice.lines[1].description.reference == "B23"


def test_lines_stop_at_the_totals(data_sheet):
    assert [line.description.value for line in data_sheet.lines] == ["BBOO", "LOGÍSTICA Y MENSAJERÍA"]


def test_totals(final_invoice, data_sheet):
    assert (final_invoice.subtotal.value, final_invoice.subtotal.reference) == (Decimal("16073.18"), "I51")
    assert final_invoice.tax_rate.value == Decimal("0.21")
    assert final_invoice.taxes.value == Decimal("3375.3678")
    assert (final_invoice.total.value, final_invoice.total.reference) == (Decimal("19448.5478"), "I54")
    # "INDICAR" (J33) está fuera del área de impresión y no estorba
    assert data_sheet.tax_rate.reference == "I33"


@pytest.mark.parametrize("mark, expected", [("x", True), ("X", True), ("Sí", True), (None, False)])
def test_self_billing_box(tmp_path, mark, expected):
    invoice = InvoiceExtractor().extract(build_data_sheet(tmp_path / "toma.xlsx", mark), "TOMA DE DATOS")

    assert (invoice.is_self_billing.value, invoice.is_self_billing.reference) == (expected, "D11")


def test_without_self_billing_label(final_invoice):
    assert (final_invoice.is_self_billing.value, final_invoice.is_self_billing.reference) == (False, "")


def test_distribution(data_sheet, final_invoice):
    assert [
        (line.pep.value, line.pep.reference, line.amount.value, line.amount.reference)
        for line in data_sheet.distribution
    ] == [
        ("100000", "B43", Decimal("1000"), "C43"),
        ("174201", "B44", Decimal("5981.68"), "C44"),
    ]
    assert final_invoice.distribution == []


def test_email(data_sheet, final_invoice):
    assert (data_sheet.email.value, data_sheet.email.reference) == ("facturas@lp.es;contabilidad@lp.es", "D55")
    # Los correos de las columnas auxiliares no cuentan
    assert final_invoice.email.value is None


def test_uses_the_requested_sheet(tmp_path):
    path = build_data_sheet(tmp_path / "toma.xlsx")

    with pytest.raises(KeyError):
        InvoiceExtractor().extract(path, "NO EXISTE")

    assert InvoiceExtractor().extract(path, "Hoja1").client.value is None
