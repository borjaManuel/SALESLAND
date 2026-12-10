"""
Delivery e-mail address (MAIL DE ENVÍO).
"""

from __future__ import annotations

import re

from extraction.labels import InvoiceLabels
from extraction.model import ExtractedInvoice, FieldValue
from extraction.sheet import InvoiceSheet
from extraction.text import clean_text

_EMAIL = re.compile(r"[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}", re.IGNORECASE)


class EmailExtractor:
    """Reads the e-mail addresses written next to (or under) the e-mail label."""

    def extract(self, sheet: InvoiceSheet, invoice: ExtractedInvoice) -> None:
        """
        Args:
            sheet (InvoiceSheet): Worksheet to read.
            invoice (ExtractedInvoice): Invoice to fill; several addresses are joined with ";".
        """
        for match in sheet.locator.find_all(InvoiceLabels.EMAIL):
            found = sheet.locator.value_for(
                match,
                accept=lambda value: bool(_EMAIL.search(clean_text(value))),
                max_distance=4,
            )
            if found is not None:
                addresses = _EMAIL.findall(found.text)
                invoice.email = FieldValue(";".join(addresses), found.reference)
                return
