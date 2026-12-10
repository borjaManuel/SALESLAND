"""
Invoice number and invoice date.
"""

from __future__ import annotations

import re
from typing import Any

from extraction.labels import InvoiceLabels
from extraction.model import ExtractedInvoice, FieldValue
from extraction.sheet import InvoiceSheet
from extraction.text import clean_text, parse_date

_HAS_DIGIT = re.compile(r"\d")


def _looks_like_invoice_number(value: Any) -> bool:
    """
    Returns:
        bool: True for a text or a number with at least one digit that is not a date.
    """
    if parse_date(value) is not None:
        return False
    return bool(_HAS_DIGIT.search(clean_text(value)))


class HeaderExtractor:
    """Reads the invoice number and the invoice date next to their labels."""

    def extract(self, sheet: InvoiceSheet, invoice: ExtractedInvoice) -> None:
        """
        Args:
            sheet (InvoiceSheet): Worksheet to read.
            invoice (ExtractedInvoice): Invoice to fill.
        """
        number = self._value(sheet, InvoiceLabels.INVOICE_NUMBER, _looks_like_invoice_number)
        if number is not None:
            invoice.invoice_number = FieldValue(clean_text(number.value), number.reference)

        date = self._value(sheet, InvoiceLabels.INVOICE_DATE, lambda value: parse_date(value) is not None)
        if date is not None:
            invoice.invoice_date = FieldValue(parse_date(date.value), date.reference)

    @staticmethod
    def _value(sheet: InvoiceSheet, label, accept):
        """
        Returns:
            LocatedValue | None: The first accepted value of any occurrence of the label
            (inline, to its right or below it).
        """
        for match in sheet.locator.find_all(label):
            found = sheet.locator.value_for(match, accept=accept, max_distance=3)
            if found is not None:
                return found
        return None
