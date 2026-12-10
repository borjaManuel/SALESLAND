"""
Client block: name, tax id and address.
"""

from __future__ import annotations

import re

from extraction.grid import Area, GridCell
from extraction.labels import InvoiceLabels
from extraction.model import ExtractedInvoice, FieldValue
from extraction.sheet import InvoiceSheet
from extraction.text import fold_text

# NIF, CIF y NIE españoles, admitiendo un espacio tras la letra inicial ("B 82738675")
_TAX_ID = re.compile(r"\b([A-Z]\s?\d{7}[A-Z0-9]|\d{8}\s?[A-Z])\b", re.IGNORECASE)
_ATTENTION = re.compile(r"^(ATT?|A LA ATENCION( DE)?|ATENCION)\b")


class ClientExtractor:
    """
    Reads the block under the client heading ("Datos cliente"), limited to the
    columns of the heading: first line is the name, the tax id line gives the
    tax id, attention lines are skipped and the rest is the address.
    """

    MAX_EMPTY_ROWS = 2

    def extract(self, sheet: InvoiceSheet, invoice: ExtractedInvoice) -> None:
        """
        Args:
            sheet (InvoiceSheet): Worksheet to read.
            invoice (ExtractedInvoice): Invoice to fill.
        """
        heading = sheet.locator.find_first(InvoiceLabels.CLIENT)
        if heading is None:
            return

        for cell in self._block_cells(sheet, sheet.grid.merged_area(heading.cell)):
            tax_id = self._tax_id(sheet, cell)
            if tax_id is not None:
                if invoice.tax_id.value is None:
                    invoice.tax_id = FieldValue(tax_id, cell.reference)
                continue

            if _ATTENTION.match(cell.folded):
                continue

            if invoice.client.value is None:
                invoice.client = FieldValue(cell.text, cell.reference)
            else:
                invoice.address.append(FieldValue(cell.text, cell.reference))

    def _block_cells(self, sheet: InvoiceSheet, heading: Area) -> list[GridCell]:
        """
        Returns:
            list[GridCell]: First non-empty cell of each row under the heading, within
            its columns, until another label, the detail header or two empty rows.
        """
        last_row = sheet.header.row - 1 if sheet.header is not None else sheet.grid.area.max_row
        cells: list[GridCell] = []
        empty_rows = 0

        for row in range(heading.max_row + 1, last_row + 1):
            row_cells = sheet.grid.row(row, heading.min_column, heading.max_column)
            if not row_cells:
                empty_rows += 1
                if empty_rows >= self.MAX_EMPTY_ROWS and cells:
                    break
                continue
            empty_rows = 0

            cell = row_cells[0]
            # Otra etiqueta dentro de las columnas del bloque indica que el bloque terminó
            if sheet.locator.is_label(cell) and not self._is_tax_id_label(cell):
                break
            cells.append(cell)

        return cells

    @staticmethod
    def _is_tax_id_label(cell: GridCell) -> bool:
        """
        Returns:
            bool: True when the cell is a tax id label ("C.I.F:" alone).
        """
        return InvoiceLabels.TAX_ID.matches(cell.folded)

    @staticmethod
    def _tax_id(sheet: InvoiceSheet, cell: GridCell) -> str | None:
        """
        Returns:
            str | None: The tax id written in the cell ("C.I.F: B82764796" or just
            "B82764796"), without spaces and in uppercase, or None.
        """
        label = sheet.locator.find_first(InvoiceLabels.TAX_ID, within=Area(cell.row, cell.column, cell.row, cell.column))
        text = label.inline_value if label is not None and label.inline_value else cell.text
        match = _TAX_ID.search(text)
        if match is None:
            return None
        return re.sub(r"\s", "", match.group(1)).upper()
