"""
Decides which worksheets of a workbook hold an invoice.
"""

from __future__ import annotations

from openpyxl.worksheet.worksheet import Worksheet

from extraction.grid import SheetGridReader
from extraction.labels import InvoiceLabels, LabelLocator


class InvoiceSheetDetector:
    """A worksheet holds an invoice when it has the detail header (description and amount)."""

    def __init__(self, reader: SheetGridReader | None = None) -> None:
        """
        Args:
            reader (SheetGridReader | None): Builds the grid of each worksheet.
        """
        self._reader = reader or SheetGridReader()

    def is_invoice(self, worksheet: Worksheet) -> bool:
        """
        Args:
            worksheet (Worksheet): Worksheet loaded with openpyxl.

        Returns:
            bool: True when a row of its usable area holds both a description and
            an amount heading ("DESCRIPCIÓN" ... "IMPORTE").
        """
        locator = LabelLocator(self._reader.read(worksheet))
        description_rows = {match.cell.row for match in locator.find_all(InvoiceLabels.DESCRIPTION)}
        amount_rows = {match.cell.row for match in locator.find_all(InvoiceLabels.AMOUNT)}
        return bool(description_rows & amount_rows)
