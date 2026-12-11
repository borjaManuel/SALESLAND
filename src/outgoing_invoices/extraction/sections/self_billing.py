"""
Self-billing mark (AUTOFACTURA).
"""

from __future__ import annotations

from openpyxl.utils import get_column_letter

from extraction.labels import InvoiceLabels
from extraction.model import ExtractedInvoice, FieldValue
from extraction.sheet import InvoiceSheet

_MARKS = {"X", "SI", "S", "TRUE", "1", "✓", "✔"}


class SelfBillingExtractor:
    """The invoice is self-billed when the box right after the AUTOFACTURA label is marked."""

    def extract(self, sheet: InvoiceSheet, invoice: ExtractedInvoice) -> None:
        """
        Args:
            sheet (InvoiceSheet): Worksheet to read.
            invoice (ExtractedInvoice): Invoice to fill.
        """
        label = sheet.locator.find_first(InvoiceLabels.SELF_BILLING)
        if label is None:
            return

        # La casilla es la celda inmediatamente a la derecha de la etiqueta (tras su rango combinado)
        row = label.cell.row
        column = sheet.grid.merged_area(label.cell).max_column + 1
        box = sheet.grid.cell(row, column)
        marked = box is not None and (box.folded in _MARKS or box.text in _MARKS)

        # Aunque esté vacía, se informa la posición de la casilla
        invoice.is_self_billing = FieldValue(marked, f"{get_column_letter(column)}{row}")
