"""Tests of the label catalogue and the LabelLocator."""

from datetime import datetime

import pytest
from openpyxl import Workbook

from extraction.grid import SheetGridReader
from extraction.labels import Direction, InvoiceLabels, LabelLocator
from extraction.text import fold_text, parse_amount, parse_date


@pytest.mark.parametrize(
    "label, text",
    [
        (InvoiceLabels.INVOICE_NUMBER, "N.º DE FACTURA"),
        (InvoiceLabels.INVOICE_NUMBER, "Nº Factura"),
        (InvoiceLabels.INVOICE_NUMBER, "Número de factura"),
        (InvoiceLabels.INVOICE_NUMBER, "FACTURA Nº"),
        (InvoiceLabels.INVOICE_DATE, "FECHA"),
        (InvoiceLabels.INVOICE_DATE, "Fecha de emisión"),
        (InvoiceLabels.CLIENT, "Datos cliente"),
        (InvoiceLabels.DESCRIPTION, "DESCRIPCIÓN"),
        (InvoiceLabels.QUANTITY, "CANT."),
        (InvoiceLabels.UNIT_PRICE, "PRECIO UNITARIO"),
        (InvoiceLabels.AMOUNT, "IMPORTE"),
        (InvoiceLabels.SUBTOTAL, "SUBTOTAL"),
        (InvoiceLabels.SUBTOTAL, "Base imponible"),
        (InvoiceLabels.TAX_RATE, "TIPO IMPOSITIVO"),
        (InvoiceLabels.TAXES, "IMPUESTOS "),
        (InvoiceLabels.TOTAL, "TOTAL"),
        (InvoiceLabels.SELF_BILLING, "AUTOFACTURA"),
        (InvoiceLabels.DISTRIBUTION, "REPARTO"),
        (InvoiceLabels.EMAIL, "MAIL DE ENVIO"),
    ],
)
def test_label_synonyms(label, text):
    assert label.matches(fold_text(text))


@pytest.mark.parametrize(
    "label, text",
    [
        (InvoiceLabels.TOTAL, "SUBTOTAL"),
        (InvoiceLabels.INVOICE_NUMBER, "Gracias por su confianza"),
        (InvoiceLabels.DESCRIPTION, "Por la prestación de Servicios de SEPTIEMBRE 2026"),
        (InvoiceLabels.AMOUNT, "IMPORTE NETO A FACTURAR EN SEPTIEMBRE"),
    ],
)
def test_label_does_not_match_other_texts(label, text):
    assert not label.matches(fold_text(text))


def build_locator():
    """
    Returns:
        LabelLocator: Locator over a sheet with values to the right, below and inline.
    """
    sheet = Workbook().active
    sheet["B11"] = "N.º DE FACTURA"
    sheet.merge_cells("B11:C11")
    sheet["D11"] = "FECHA"
    sheet["B12"] = "PF2604000654"
    sheet["D12"] = datetime(2026, 10, 8)
    sheet["G8"] = "C.I.F: B82764796"
    sheet["G32"] = "SUBTOTAL"
    sheet["I32"] = 10841.42
    sheet["G33"] = "TOTAL"
    sheet.print_area = "A1:J65"
    return LabelLocator(SheetGridReader().read(sheet))


def test_value_below_when_the_right_cell_is_another_label():
    locator = build_locator()
    match = locator.find_first(InvoiceLabels.INVOICE_NUMBER)

    value = locator.value_for(match)

    # A la derecha está "FECHA" (otra etiqueta): el valor se toma de debajo
    assert (value.text, value.reference) == ("PF2604000654", "B12")


def test_value_must_pass_the_check():
    locator = build_locator()
    match = locator.find_first(InvoiceLabels.INVOICE_DATE)

    value = locator.value_for(match, accept=lambda raw: parse_date(raw) is not None)

    assert value.reference == "D12"


def test_value_to_the_right_skipping_empty_cells():
    locator = build_locator()
    match = locator.find_first(InvoiceLabels.SUBTOTAL)

    value = locator.value_for(match, accept=lambda raw: parse_amount(raw) is not None, directions=(Direction.RIGHT,))

    assert value.reference == "I32"


def test_label_without_value_returns_none():
    locator = build_locator()
    match = locator.find_first(InvoiceLabels.TOTAL)

    assert locator.value_for(match, accept=lambda raw: parse_amount(raw) is not None) is None


def test_inline_value():
    locator = build_locator()
    match = locator.find_first(InvoiceLabels.TAX_ID)

    assert match.inline_value == "B82764796"
    assert locator.value_for(match).reference == "G8"
