"""Tests of the assembly logic that does not need Excel: layout, placeholder texts, names and template."""

from datetime import date
from decimal import Decimal
from pathlib import Path

import openpyxl
import pytest

from sender.assembly.excel_invoice_assembler import AssemblyResult
from sender.assembly.file_names import invoice_base_name
from sender.assembly.grid import Grid, normalize_label
from sender.assembly.invoice_document_builder import InvoiceDocumentBuilder
from sender.assembly.source_layout import LayoutError, locate
from sender.assembly.template_values import absolute, fill, format_due, placeholder_values, wrapped_row_height
from sender.invoices.outgoing_invoice import OutgoingInvoice
from sender.invoices.repository import COLUMNS, to_invoice
from sender.paths import DEFAULT_TEMPLATE


def invoice(**changes) -> OutgoingInvoice:
    """
    Returns:
        OutgoingInvoice: Sample invoice (fictitious data) with the given fields changed.
    """
    values = dict(
        id=1, documento_id="DOC1", version=1, referencia="PF2612000001", fecha_factura=date(2026, 12, 15),
        nombre_cliente="CLIENTE DE PRUEBA, S.L.", original_filename="FACTURA_20261215_111944",
        email_envio="cliente@example.com", path_adjunto=None, iban="ES00 0000 0000 0000 0000 0000",
        vencimiento="45", factoring=None, base_imponible_total=Decimal("-1044.28"),
        total_iva=Decimal("219.30"), importe_total=Decimal("1263.58"),
    )
    values.update(changes)
    return OutgoingInvoice(**values)


def capture_grid(subtotal_row=31, swift=None, extra=None) -> Grid:
    """
    Returns:
        Grid: Captured workbook like the real ones (labels in their usual columns).
    """
    cells = {
        (6, 7): "Datos cliente", (7, 7): "CLIENTE DE PRUEBA, S.L.", (8, 7): "C.I.F: B00000000\t\t\t",
        (9, 7): "Calle Falsa 1", (10, 7): "28000 - Madrid", (11, 2): "AUTOFACTURA",
        (15, 2): "DESCRIPCIÓN", (15, 7): "CANT.", (15, 8): "PRECIO UNITARIO", (15, 9): "IMPORTE",
        (17, 2): "ACCIÓN DE PRUEBA", (21, 2): "AZAFATAS", (21, 7): 4, (21, 8): 261.07, (21, 9): 1044.28,
        (subtotal_row, 7): "SUBTOTAL", (subtotal_row, 9): 1044.28,
        (subtotal_row + 1, 7): "TIPO IMPOSITIVO", (subtotal_row + 1, 9): 0.21, (subtotal_row + 1, 10): "INDICAR",
        (subtotal_row + 2, 7): "IMPUESTOS ", (subtotal_row + 3, 7): "TOTAL",
        # Notas de trabajo fuera de B:I (se ignoran)
        (21, 15): "otro@example.com",
    }
    if swift:
        cells[(subtotal_row + 7, 2)] = swift
    cells.update(extra or {})
    return Grid(cells)


# ---------------------------------------------------------------- rejilla y etiquetas

def test_labels_are_normalized():
    assert normalize_label("  Descripción ") == "DESCRIPCION"
    assert normalize_label("IMPUESTOS ") == "IMPUESTOS"
    assert normalize_label("Vencimiento:") == "VENCIMIENTO"
    assert normalize_label(12) == ""


def test_grid_from_a_com_block_keeps_the_real_positions():
    grid = Grid.from_block(((None, "a"), ("b", "  ")), first_row=4, first_column=2)
    assert grid.value(4, 3) == "a" and grid.value(5, 2) == "b"
    # Los vacíos no se guardan
    assert list(grid.cells()) == [(4, 3, "a"), (5, 2, "b")]
    assert Grid.from_block("solo", 3, 3).value(3, 3) == "solo"


def test_currency_cells_are_read_as_numbers():
    # Celdas con formato de moneda (COM devuelve Decimal): cuentan en la suma de las líneas
    grid = Grid.from_block(((Decimal("6536.58"),),), first_row=21, first_column=9)
    assert grid.value(21, 9) == 6536.58 and isinstance(grid.value(21, 9), float)


# ---------------------------------------------------------------- zonas del Excel de captura

def test_layout_of_a_capture_workbook():
    layout = locate(capture_grid())
    assert layout.client_rows == (
        ("CLIENTE DE PRUEBA, S.L.", None, None), ("C.I.F: B00000000", None, None),
        ("Calle Falsa 1", None, None), ("28000 - Madrid", None, None))
    assert (layout.description_first_row, layout.description_last_row) == (16, 30)
    assert (layout.description_first_column, layout.description_last_column) == (2, 9)
    assert layout.description_rows == 15
    assert layout.tax_rate == 0.21
    assert layout.description_amount == pytest.approx(1044.28)
    assert layout.swift == ""


def test_the_zones_move_with_the_labels():
    layout = locate(capture_grid(subtotal_row=63))
    assert (layout.description_first_row, layout.description_last_row) == (16, 62)


def test_swift_below_the_totals():
    assert locate(capture_grid(swift="SWIFT XXXXESMMXXX")).swift == "XXXXESMMXXX"
    assert locate(capture_grid(swift="SWIFT", extra={(38, 3): " XXXXESMMXXX "})).swift == "XXXXESMMXXX"


def test_swift_inside_the_description_is_ignored():
    assert locate(capture_grid(extra={(20, 2): "SWIFT XXXXESMMXXX"})).swift == ""


def test_missing_label_is_reported():
    grid = Grid({(6, 7): "Datos cliente", (15, 2): "DESCRIPCIÓN", (15, 9): "IMPORTE"})
    with pytest.raises(LayoutError, match="SUBTOTAL"):
        locate(grid)


def test_tax_rate_must_be_a_number():
    grid = _without(capture_grid(), (32, 9), (32, 10))
    with pytest.raises(LayoutError, match="TIPO IMPOSITIVO"):
        locate(grid)


def _without(grid: Grid, *positions) -> Grid:
    """
    Returns:
        Grid: Copy of the grid without the given cells.
    """
    return Grid({(row, column): value for row, column, value in grid.cells() if (row, column) not in positions})


# ---------------------------------------------------------------- textos de la plantilla

def test_due_date_texts():
    assert format_due("45") == "45 días ff"
    assert format_due(" CONTADO ") == "CONTADO"
    assert format_due(None) == "" and format_due("") == ""


def test_placeholder_values_come_from_the_database():
    values = placeholder_values(invoice(factoring="Texto de cesión"), "XXXXESMMXXX")
    # El factoring no es un marcador: va al final de la descripción
    assert values == {
        "referencia": "PF2612000001", "fecha_factura": "15/12/2026", "iban": "ES00 0000 0000 0000 0000 0000",
        "swift": "XXXXESMMXXX", "vencimiento": "45 días ff",
    }


def test_a_line_without_its_data_is_left_empty():
    values = {"swift": "", "iban": "ES00", "referencia": "PF1"}
    assert fill("SWIFT {swift}", values) == ""
    assert fill("Pago: TRANSF. BANCARIA {iban}", values) == "Pago: TRANSF. BANCARIA ES00"
    # Los marcadores desconocidos se conservan
    assert fill("{referencia} {otro}", values) == "PF1 {otro}"


def test_amounts_are_written_without_sign():
    assert absolute(Decimal("-1044.28")) == 1044.28
    assert absolute(None) == 0.0


def test_long_texts_get_a_taller_row():
    long_text = "x" * 250
    assert wrapped_row_height(long_text, 74.5, 11, 15.75) > 15.75 * 3
    # Nunca reduce una fila más alta
    assert wrapped_row_height("corto", 74.5, 11, 30) == 30
    assert wrapped_row_height("x" * 100000, 10, 11, 15) == 409.0


# ---------------------------------------------------------------- nombres y lectura de la base de datos

def test_file_name_is_valid_in_windows():
    assert invoice_base_name(invoice()) == "PF2612000001 - CLIENTE DE PRUEBA, S.L"
    assert invoice_base_name(invoice(nombre_cliente='A/B: "C" <D>?')) == "PF2612000001 - A B C D"
    assert invoice_base_name(invoice(nombre_cliente="")) == "PF2612000001"


def test_database_row_is_trimmed():
    row = {column: None for column in COLUMNS}
    # intentos_envio NULL (no debería darse por el NOT NULL) se lee como 0
    row.update(id=1, documento_id="D", version=2, referencia=" PF1 ", nombre_cliente=" C ", original_filename=" F ")
    loaded = to_invoice(row)
    assert (loaded.referencia, loaded.nombre_cliente, loaded.original_filename) == ("PF1", "C", "F")
    assert loaded.intentos_envio == 0


# ---------------------------------------------------------------- montaje + PDF

class FakeAssembler:
    def __init__(self):
        self.calls = []

    def assemble(self, invoice, source, target):
        self.calls.append((source, target))
        return AssemblyResult(target, "", ["aviso"])


class FakeConverter:
    def convert(self, source, target):
        return target


def test_document_builder_names_the_files_after_the_invoice(tmp_path: Path):
    assembler = FakeAssembler()
    builder = InvoiceDocumentBuilder(tmp_path / "pending", assembler, FakeConverter())
    documents = builder.build(invoice(), tmp_path / "out")
    assert assembler.calls == [(tmp_path / "pending" / "FACTURA_20261215_111944.xlsx",
                                tmp_path / "out" / "PF2612000001 - CLIENTE DE PRUEBA, S.L.xlsx")]
    assert documents.pdf == tmp_path / "out" / "PF2612000001 - CLIENTE DE PRUEBA, S.L.pdf"
    assert documents.warnings == ("aviso",)


# ---------------------------------------------------------------- plantilla del repositorio

def test_template_has_the_zones_and_placeholders_used_by_the_assembler():
    book = openpyxl.load_workbook(DEFAULT_TEMPLATE)
    sheet = book.worksheets[0]
    assert {"DATOS_CLIENTE", "DESCRIPCION", "TIPO_IMPOSITIVO"} <= set(book.defined_names.keys())
    texts = [cell.value for row in sheet.iter_rows() for cell in row if isinstance(cell.value, str)]
    for placeholder in ("{referencia}", "{fecha_factura}", "{iban}", "{swift}", "{vencimiento}"):
        assert any(placeholder in text for text in texts), placeholder
    # El texto de factoring lo escribe el código al final de la descripción, no la plantilla
    assert not any("{factoring}" in text for text in texts)
    # El sufijo "días ff" lo pone el código solo cuando el vencimiento es un número de días
    assert "Vencimiento:  {vencimiento}" in texts
    labels = {normalize_label(sheet.cell(row, 7).value): row for row in range(1, sheet.max_row + 1)}
    tax_row = int(book.defined_names["TIPO_IMPOSITIVO"].attr_text.split("$")[-1])
    assert (labels["SUBTOTAL"], labels["IMPUESTOS"], labels["TOTAL"]) == (tax_row - 1, tax_row + 1, tax_row + 2)
