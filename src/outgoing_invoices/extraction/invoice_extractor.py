"""
Extracts an invoice from an Excel worksheet by running every section extractor.
"""

from __future__ import annotations

from pathlib import Path
from typing import Sequence

from openpyxl import load_workbook

from extraction.grid import SheetGridReader
from extraction.model import ExtractedInvoice
from extraction.sections.base import SectionExtractor
from extraction.sections.client import ClientExtractor
from extraction.sections.distribution import DistributionExtractor
from extraction.sections.email import EmailExtractor
from extraction.sections.header import HeaderExtractor
from extraction.sections.lines import LinesExtractor
from extraction.sections.self_billing import SelfBillingExtractor
from extraction.sections.totals import TotalsExtractor
from extraction.sheet import InvoiceSheet


def default_sections() -> list[SectionExtractor]:
    """
    Returns:
        list[SectionExtractor]: Every section of an outgoing invoice.
    """
    return [
        HeaderExtractor(),
        ClientExtractor(),
        SelfBillingExtractor(),
        LinesExtractor(),
        TotalsExtractor(),
        DistributionExtractor(),
        EmailExtractor(),
    ]


class InvoiceExtractor:
    """Reads one worksheet of an Excel file and returns the invoice it holds."""

    def __init__(
        self,
        sections: Sequence[SectionExtractor] | None = None,
        reader: SheetGridReader | None = None,
    ) -> None:
        """
        Args:
            sections (Sequence[SectionExtractor] | None): Section extractors to run, in order.
            reader (SheetGridReader | None): Builds the grid of the worksheet.
        """
        self._sections = list(sections) if sections is not None else default_sections()
        self._reader = reader or SheetGridReader()

    def extract(self, path: Path, sheet_name: str | None = None) -> ExtractedInvoice:
        """
        Args:
            path (Path): Excel file.
            sheet_name (str | None): Worksheet holding the invoice; the active one if None.

        Returns:
            ExtractedInvoice: The data found; what is missing stays empty.

        Raises:
            KeyError: When the workbook has no worksheet with that name.
        """
        workbook = load_workbook(path, data_only=True)
        try:
            worksheet = workbook[sheet_name] if sheet_name is not None else workbook.active
            sheet = InvoiceSheet.from_grid(self._reader.read(worksheet))
            invoice = ExtractedInvoice(sheet_name=worksheet.title)
            for section in self._sections:
                section.extract(sheet, invoice)
            return invoice
        finally:
            workbook.close()
