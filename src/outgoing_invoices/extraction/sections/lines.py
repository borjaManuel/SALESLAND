"""
Detail lines of the invoice.
"""

from __future__ import annotations

from extraction.grid import GridCell
from extraction.labels import InvoiceLabels
from extraction.model import ExtractedInvoice, FieldValue, InvoiceLine
from extraction.sheet import DetailHeader, InvoiceSheet
from extraction.text import parse_amount

# Etiquetas que marcan el final de la tabla de detalle
_END_LABELS = (
    InvoiceLabels.SUBTOTAL,
    InvoiceLabels.TAX_RATE,
    InvoiceLabels.TAXES,
    InvoiceLabels.TOTAL,
    InvoiceLabels.DISTRIBUTION,
    InvoiceLabels.EMAIL,
)


class LinesExtractor:
    """
    Reads the rows under the detail header using the columns of the header.
    A row is a line when it has an amount; rows with text only (month, project,
    notes) are group headings and are not lines.
    """

    def extract(self, sheet: InvoiceSheet, invoice: ExtractedInvoice) -> None:
        """
        Args:
            sheet (InvoiceSheet): Worksheet to read.
            invoice (ExtractedInvoice): Invoice to fill.
        """
        header = sheet.header
        if header is None:
            return

        for row in range(header.row + 1, sheet.grid.area.max_row + 1):
            if self._is_end(sheet, row):
                break

            amount_cell = sheet.grid.cell(row, header.amount_column)
            amount = parse_amount(amount_cell.value) if amount_cell is not None else None
            if amount is None:
                continue

            invoice.lines.append(
                InvoiceLine(
                    description=self._description(sheet, header, row),
                    quantity=self._number(sheet, row, header.quantity_column),
                    unit_price=self._number(sheet, row, header.unit_price_column),
                    amount=FieldValue(amount, amount_cell.reference),
                )
            )

    @staticmethod
    def _is_end(sheet: InvoiceSheet, row: int) -> bool:
        """
        Returns:
            bool: True when the row holds a totals, REPARTO or e-mail label.
        """
        return any(
            any(label.matches(cell.folded) for label in _END_LABELS) for cell in sheet.grid.row(row)
        )

    @staticmethod
    def _description(sheet: InvoiceSheet, header: DetailHeader, row: int) -> FieldValue:
        """
        Returns:
            FieldValue: Texts of the description columns of the row joined with a
            space (repeated texts only once), located at the first of them.
        """
        cells: list[GridCell] = sheet.grid.row(row, header.description.min_column, header.description.max_column)
        texts: list[str] = []
        for cell in cells:
            # Hay plantillas que repiten el mismo texto en dos columnas
            if cell.text not in texts:
                texts.append(cell.text)
        if not texts:
            return FieldValue()
        return FieldValue(" ".join(texts), cells[0].reference)

    @staticmethod
    def _number(sheet: InvoiceSheet, row: int, column: int | None) -> FieldValue:
        """
        Returns:
            FieldValue: The number in that column of the row, or an empty value.
        """
        if column is None:
            return FieldValue()
        cell = sheet.grid.cell(row, column)
        amount = parse_amount(cell.value) if cell is not None else None
        return FieldValue(amount, cell.reference) if amount is not None else FieldValue()
