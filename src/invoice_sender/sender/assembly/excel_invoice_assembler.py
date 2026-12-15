"""
Assembly of the invoice workbook with Microsoft Excel (COM): template + captured workbook + database.
"""

from __future__ import annotations

import shutil
from collections.abc import Callable
from contextlib import AbstractContextManager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from sender.assembly.grid import Grid, normalize_label
from sender.assembly.source_layout import SourceLayout, locate
from sender.assembly.template_values import (
    absolute,
    fill,
    placeholder_values,
    wrapped_row_height,
)
from sender.invoices.outgoing_invoice import OutgoingInvoice

# Constantes de la API de Excel
DONT_UPDATE_LINKS = 0

# Nombres definidos en la plantilla
CLIENT_ZONE = "DATOS_CLIENTE"
DESCRIPTION_ZONE = "DESCRIPCION"
TAX_RATE_CELL = "TIPO_IMPOSITIVO"

# Etiquetas de los totales de la plantilla (columna de TIPO_IMPOSITIVO)
TOTAL_LABELS = {"SUBTOTAL": "base", "IMPUESTOS": "iva", "TOTAL": "total"}

# Diferencia admitida entre las líneas copiadas y la base imponible de la base de datos
AMOUNT_TOLERANCE = 0.01

# Texto de factoring: tamaño de letra y filas en blanco que lo separan de la última línea de la descripción
FACTORING_FONT_SIZE = 10
FACTORING_GAP_ROWS = 1

# Alineación de Excel
XL_LEFT = -4131
XL_TOP = -4160


@dataclass
class AssemblyResult:
    """Outcome of the assembly of one invoice."""

    workbook: Path
    swift: str
    warnings: list[str] = field(default_factory=list)


class ExcelInvoiceAssembler:
    """
    Builds the invoice workbook from a copy of the template:

    - "Datos cliente", the description block (formats and pictures) and the tax rate, from the captured workbook;
    - reference, date, IBAN and due date, from the database;
    - factoring text, from the database, at the end of the description block;
    - SUBTOTAL / IMPUESTOS / TOTAL, from the database (the amounts validated in Kodak);
    - SWIFT, from the captured workbook (below its totals).
    """

    def __init__(
        self, session_factory: Callable[[], AbstractContextManager[Any]], template: Path
    ):
        """
        Args:
            session_factory (Callable): Creates an ExcelSession (replaced in tests).
            template (Path): Invoice template (INVOICE_TEMPLATE).
        """
        self._session_factory = session_factory
        self._template = Path(template)

    def assemble(
        self, invoice: OutgoingInvoice, source: Path, target: Path
    ) -> AssemblyResult:
        """
        Args:
            invoice (OutgoingInvoice): Invoice data from the database.
            source (Path): Captured workbook (PENDING_TO_SEND, opened read-only).
            target (Path): Workbook to create (replaced when it exists).

        Returns:
            AssemblyResult: Created workbook, SWIFT found and warnings.

        Raises:
            FileNotFoundError: When the captured workbook or the template do not exist.
            LayoutError: When the captured workbook lacks a required label.
        """
        source, target = Path(source).resolve(), Path(target).resolve()
        for required in (source, self._template):
            if not required.is_file():
                raise FileNotFoundError(f"no existe {required}")
        target.parent.mkdir(parents=True, exist_ok=True)
        # El montado parte siempre de una copia limpia de la plantilla
        shutil.copyfile(self._template, target)

        with self._session_factory() as excel:
            source_book = excel.Workbooks.Open(str(source), DONT_UPDATE_LINKS, True)
            target_book = excel.Workbooks.Open(str(target), DONT_UPDATE_LINKS, False)
            source_sheet = source_book.Worksheets(1)
            target_sheet = target_book.Worksheets(1)

            layout = locate(read_grid(source_sheet))
            result = AssemblyResult(target, layout.swift)
            self._write_client(target_book, target_sheet, layout, result)
            self._copy_description(target_book, source_sheet, target_sheet, layout)
            self._write_factoring(target_book, target_sheet, layout, invoice.factoring)
            self._write_tax_rate(target_book, layout)
            self._write_totals(target_book, target_sheet, invoice)
            self._fill_placeholders(
                target_sheet, placeholder_values(invoice, layout.swift)
            )
            self._check_amounts(invoice, layout, result)

            target_book.Save()
            target_book.Close(False)
            source_book.Close(False)
        return result

    @staticmethod
    def _write_client(
        book: Any, sheet: Any, layout: SourceLayout, result: AssemblyResult
    ) -> None:
        """Writes the "Datos cliente" rows (values only) into the DATOS_CLIENTE zone."""
        zone = book.Names(CLIENT_ZONE).RefersToRange
        rows = layout.client_rows
        if len(rows) > zone.Rows.Count:
            result.warnings.append(
                f"'Datos cliente' tiene {len(rows)} filas y la plantilla {zone.Rows.Count}: se omiten las últimas"
            )
            rows = rows[: zone.Rows.Count]
        for row_offset, values in enumerate(rows):
            for column_offset, value in enumerate(values[: zone.Columns.Count]):
                if value is not None:
                    sheet.Cells(
                        zone.Row + row_offset, zone.Column + column_offset
                    ).Value = value

    @staticmethod
    def _copy_description(
        book: Any, source_sheet: Any, target_sheet: Any, layout: SourceLayout
    ) -> None:
        """
        Copies the description block (formats, row heights and pictures) and leaves only values.

        The template zone grows when the block has more rows; the SUM of the subtotal grows with it.
        """
        rows = layout.description_rows
        if rows == 0:
            return
        zone = book.Names(DESCRIPTION_ZONE).RefersToRange
        extra = rows - zone.Rows.Count
        if extra > 0:
            # Se insertan dentro de la zona para que el nombre DESCRIPCION y las fórmulas se amplíen
            target_sheet.Rows(f"{zone.Row + 1}:{zone.Row + extra}").Insert()
            zone = book.Names(DESCRIPTION_ZONE).RefersToRange

        source_range = source_sheet.Range(
            source_sheet.Cells(
                layout.description_first_row, layout.description_first_column
            ),
            source_sheet.Cells(
                layout.description_last_row, layout.description_last_column
            ),
        )
        target_first = target_sheet.Cells(zone.Row, zone.Column)
        # Copia directa (sin portapapeles): formatos e imágenes de la zona
        source_range.Copy(target_first)
        target_range = target_sheet.Range(
            target_first,
            target_sheet.Cells(
                zone.Row + rows - 1, zone.Column + source_range.Columns.Count - 1
            ),
        )
        # Solo valores: sin fórmulas ni vínculos al libro de origen u otros libros
        target_range.Value = source_range.Value
        for offset in range(rows):
            target_sheet.Rows(zone.Row + offset).RowHeight = source_sheet.Rows(
                layout.description_first_row + offset
            ).RowHeight

    @staticmethod
    def _write_factoring(
        book: Any, sheet: Any, layout: SourceLayout, factoring: str | None
    ) -> None:
        """
        Writes the factoring (credit assignment) text at the end of the description block,
        across all its columns, wrapped and with the row height it needs.
        """
        text = (factoring or "").strip()
        if not text:
            return
        zone = book.Names(DESCRIPTION_ZONE).RefersToRange
        gap = FACTORING_GAP_ROWS if layout.description_rows else 0
        row = zone.Row + layout.description_rows + gap
        last_row = zone.Row + zone.Rows.Count - 1
        if row > last_row:
            # Sin sitio en la zona: se insertan filas en su última fila para que la zona (y el SUM) crezcan
            missing = row - last_row
            sheet.Rows(f"{last_row}:{last_row + missing - 1}").Insert()
        first_column, last_column = zone.Column, zone.Column + zone.Columns.Count - 1
        area = sheet.Range(
            sheet.Cells(row, first_column), sheet.Cells(row, last_column)
        )
        area.UnMerge()
        area.Merge()
        area.Value = text
        area.WrapText = True
        area.HorizontalAlignment = XL_LEFT
        area.VerticalAlignment = XL_TOP
        area.Font.Bold = False
        area.Font.Size = FACTORING_FONT_SIZE
        width = sum(
            sheet.Columns(column).ColumnWidth
            for column in range(first_column, last_column + 1)
        )
        sheet.Rows(row).RowHeight = wrapped_row_height(
            text, width, FACTORING_FONT_SIZE, 0
        )

    @staticmethod
    def _write_tax_rate(book: Any, layout: SourceLayout) -> None:
        """Writes the tax rate of the captured workbook as a percentage."""
        cell = book.Names(TAX_RATE_CELL).RefersToRange
        cell.Value = layout.tax_rate
        cell.NumberFormat = "0%"

    @staticmethod
    def _write_totals(book: Any, sheet: Any, invoice: OutgoingInvoice) -> None:
        """Writes SUBTOTAL, IMPUESTOS and TOTAL with the amounts of the database (without sign)."""
        tax_cell = book.Names(TAX_RATE_CELL).RefersToRange
        amounts = {
            "base": absolute(invoice.base_imponible_total),
            "iva": absolute(invoice.total_iva),
            "total": absolute(invoice.importe_total),
        }
        grid = read_grid(sheet)
        for row, _column, value in grid.cells():
            kind = TOTAL_LABELS.get(normalize_label(value))
            if kind and row >= tax_cell.Row - 1:
                sheet.Cells(row, tax_cell.Column).Value = amounts[kind]

    @staticmethod
    def _fill_placeholders(sheet: Any, values: dict[str, str]) -> None:
        """Replaces the {placeholders}; texts longer than their cell are wrapped and their row enlarged."""
        for row, column, value in read_grid(sheet).cells():
            if not isinstance(value, str) or "{" not in value:
                continue
            text = fill(value, values)
            cell = sheet.Cells(row, column)
            cell.Value = text
            area = cell.MergeArea
            width = sum(
                sheet.Columns(area.Column + offset).ColumnWidth
                for offset in range(area.Columns.Count)
            )
            if text and len(text) > width:
                area.WrapText = True
                sheet.Rows(row).RowHeight = wrapped_row_height(
                    text, width, float(cell.Font.Size), float(sheet.Rows(row).RowHeight)
                )

    @staticmethod
    def _check_amounts(
        invoice: OutgoingInvoice, layout: SourceLayout, result: AssemblyResult
    ) -> None:
        """Warns when the copied lines do not add up to the taxable base of the database."""
        expected = absolute(invoice.base_imponible_total)
        if abs(abs(layout.description_amount) - expected) > AMOUNT_TOLERANCE:
            result.warnings.append(
                f"las líneas del Excel suman {layout.description_amount:.2f} y la base imponible es {expected:.2f}"
            )


def read_grid(sheet: Any) -> Grid:
    """
    Args:
        sheet (Any): COM worksheet.

    Returns:
        Grid: Values of its used range (one COM call).
    """
    used = sheet.UsedRange
    return Grid.from_block(used.Value, used.Row, used.Column)
