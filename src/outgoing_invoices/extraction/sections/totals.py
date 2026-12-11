"""
Subtotal, tax rate, taxes and total.
"""

from __future__ import annotations

from extraction.grid import Area
from extraction.labels import Direction, InvoiceLabels, Label
from extraction.model import ExtractedInvoice, FieldValue
from extraction.sheet import InvoiceSheet
from extraction.text import parse_amount, parse_rate


class TotalsExtractor:
    """Reads the totals block: the value is the first number to the right of each label."""

    def extract(self, sheet: InvoiceSheet, invoice: ExtractedInvoice) -> None:
        """
        Args:
            sheet (InvoiceSheet): Worksheet to read.
            invoice (ExtractedInvoice): Invoice to fill.
        """
        # Los totales van debajo de la cabecera de detalle, si la hay
        area = sheet.grid.area
        if sheet.header is not None:
            area = Area(sheet.header.row + 1, area.min_column, area.max_row, area.max_column)

        invoice.subtotal = self._amount(sheet, InvoiceLabels.SUBTOTAL, area)
        invoice.taxes = self._amount(sheet, InvoiceLabels.TAXES, area)
        invoice.total = self._amount(sheet, InvoiceLabels.TOTAL, area)

        rate = self._amount(sheet, InvoiceLabels.TAX_RATE, area, parse=parse_rate)
        invoice.tax_rate = rate

    @staticmethod
    def _amount(sheet: InvoiceSheet, label: Label, area: Area, parse=parse_amount) -> FieldValue:
        """
        Returns:
            FieldValue: The parsed number to the right of the first occurrence of the
            label that has one, or an empty value.
        """
        for match in sheet.locator.find_all(label, within=area):
            found = sheet.locator.value_for(
                match,
                accept=lambda value: parse(value) is not None,
                directions=(Direction.INLINE, Direction.RIGHT),
                max_distance=4,
            )
            if found is not None:
                return FieldValue(parse(found.value), found.reference)
        return FieldValue()
