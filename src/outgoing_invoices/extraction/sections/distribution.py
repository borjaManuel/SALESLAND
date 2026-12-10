"""
REPARTO block: amount assigned to each PEP code.
"""

from __future__ import annotations

from decimal import Decimal

from extraction.grid import GridCell
from extraction.labels import InvoiceLabels
from extraction.model import DistributionLine, ExtractedInvoice, FieldValue
from extraction.sheet import InvoiceSheet
from extraction.text import parse_amount


class DistributionExtractor:
    """
    Reads the rows under the REPARTO label: the PEP code in the label's column and
    the amount in the first numeric cell to its right.
    """

    MAX_EMPTY_ROWS = 2
    MAX_AMOUNT_DISTANCE = 3

    def extract(self, sheet: InvoiceSheet, invoice: ExtractedInvoice) -> None:
        """
        Args:
            sheet (InvoiceSheet): Worksheet to read.
            invoice (ExtractedInvoice): Invoice to fill.
        """
        label = sheet.locator.find_first(InvoiceLabels.DISTRIBUTION)
        if label is None:
            return

        merged = sheet.grid.merged_area(label.cell)
        pep_column = merged.min_column
        empty_rows = 0

        for row in range(merged.max_row + 1, sheet.grid.area.max_row + 1):
            pep_cell = sheet.grid.cell(row, pep_column)

            if pep_cell is None:
                empty_rows += 1
                if empty_rows >= self.MAX_EMPTY_ROWS and invoice.distribution:
                    break
                continue
            empty_rows = 0

            if sheet.locator.is_label(pep_cell):
                break

            amount_cell = self._amount_cell(sheet, row, pep_column)
            if amount_cell is None:
                continue

            invoice.distribution.append(
                DistributionLine(
                    pep=FieldValue(self._pep_text(pep_cell), pep_cell.reference),
                    amount=FieldValue(parse_amount(amount_cell.value), amount_cell.reference),
                )
            )

    def _amount_cell(self, sheet: InvoiceSheet, row: int, pep_column: int) -> GridCell | None:
        """
        Returns:
            GridCell | None: First numeric cell to the right of the PEP code.
        """
        for cell in sheet.grid.row(row, pep_column + 1, pep_column + self.MAX_AMOUNT_DISTANCE):
            if parse_amount(cell.value) is not None:
                return cell
        return None

    @staticmethod
    def _pep_text(cell: GridCell) -> str:
        """
        Returns:
            str: The PEP code as text; codes stored as numbers lose the ".0".
        """
        if cell.is_number:
            number = Decimal(str(cell.value))
            if number == number.to_integral_value():
                return str(int(number))
        return cell.text
