"""
Contract shared by every section extractor.
"""

from __future__ import annotations

from typing import Protocol

from extraction.model import ExtractedInvoice
from extraction.sheet import InvoiceSheet


class SectionExtractor(Protocol):
    """Reads one section of the invoice worksheet and fills its fields."""

    def extract(self, sheet: InvoiceSheet, invoice: ExtractedInvoice) -> None:
        """
        Args:
            sheet (InvoiceSheet): Worksheet to read.
            invoice (ExtractedInvoice): Invoice to fill; fields not found stay empty.
        """
