"""
Turns an incoming workbook into one Excel file per invoice.
"""

from __future__ import annotations

import os
import shutil
from dataclasses import dataclass
from pathlib import Path

from openpyxl import load_workbook
from openpyxl.worksheet.worksheet import Worksheet

from workbook.invoice_sheet_detector import InvoiceSheetDetector
from workbook.sheet_splitter import SheetSplitter


class NoInvoiceSheetError(ValueError):
    """Raised when no worksheet of the workbook holds an invoice."""


@dataclass(frozen=True)
class InvoiceDocument:
    """An Excel file holding a single invoice, ready to be extracted."""

    path: Path
    sheet_name: str


class WorkbookSegmenter:
    """
    Writes one Excel file per invoice into the output folder:

    - one invoice: an exact copy of the workbook, with the same name;
    - several invoices: one workbook per invoice sheet, named
      "<name>_<position>.xlsx", where position is the 1-based position of the
      sheet in the original workbook.
    """

    def __init__(
        self,
        detector: InvoiceSheetDetector | None = None,
        splitter: SheetSplitter | None = None,
    ) -> None:
        """
        Args:
            detector (InvoiceSheetDetector | None): Decides which sheets are invoices.
            splitter (SheetSplitter | None): Writes single-sheet copies.
        """
        self._detector = detector or InvoiceSheetDetector()
        self._splitter = splitter or SheetSplitter()

    def segment(self, source: Path, output_folder: Path) -> list[InvoiceDocument]:
        """
        Args:
            source (Path): Incoming .xlsx file.
            output_folder (Path): Folder where the invoice workbooks are written.

        Returns:
            list[InvoiceDocument]: The invoice workbooks written, in sheet order.

        Raises:
            NoInvoiceSheetError: When no visible worksheet holds an invoice.
            FileExistsError: When one of the files to write already exists (nothing
                is written in that case).
        """
        invoice_names = self._invoice_sheet_names(source)
        invoice_sheets = [
            sheet for sheet in self._splitter.sheets(source) if sheet.visible and sheet.name in invoice_names
        ]

        if not invoice_sheets:
            raise NoInvoiceSheetError(f"No worksheet with an invoice in {source.name}")

        if len(invoice_sheets) == 1:
            targets = [(invoice_sheets[0], output_folder / source.name)]
        else:
            targets = [
                (sheet, output_folder / f"{source.stem}_{sheet.position + 1}{source.suffix}")
                for sheet in invoice_sheets
            ]

        # Se comprueba todo antes de escribir nada, para no dejar salidas a medias
        existing = [str(path) for _, path in targets if path.exists()]
        if existing:
            raise FileExistsError(f"Output files already exist: {', '.join(existing)}")

        output_folder.mkdir(parents=True, exist_ok=True)

        if len(targets) == 1:
            sheet, destination = targets[0]
            self._copy(source, destination)
            return [InvoiceDocument(destination, sheet.name)]

        documents = []
        for sheet, destination in targets:
            self._splitter.split(source, sheet.position, destination)
            documents.append(InvoiceDocument(destination, sheet.name))
        return documents

    def _invoice_sheet_names(self, source: Path) -> set[str]:
        """
        Returns:
            set[str]: Names of the worksheets that hold an invoice.
        """
        workbook = load_workbook(source, data_only=True)
        try:
            return {
                worksheet.title
                for worksheet in workbook.worksheets
                if isinstance(worksheet, Worksheet) and self._detector.is_invoice(worksheet)
            }
        finally:
            workbook.close()

    @staticmethod
    def _copy(source: Path, destination: Path) -> None:
        """
        Copies the file byte for byte, atomically (temporary file, then renamed).
        """
        temporary = destination.with_name(f"{destination.name}.tmp")
        try:
            shutil.copyfile(source, temporary)
            os.replace(temporary, destination)
        finally:
            temporary.unlink(missing_ok=True)
