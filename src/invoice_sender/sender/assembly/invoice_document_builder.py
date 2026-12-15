"""
Builds the files of an outgoing invoice: assembled workbook + PDF.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from sender.assembly.excel_invoice_assembler import AssemblyResult
from sender.assembly.file_names import invoice_base_name
from sender.conversion.pdf_converter import PdfConverter
from sender.invoices.outgoing_invoice import OutgoingInvoice


class InvoiceAssembler(Protocol):
    """Builds the invoice workbook."""

    def assemble(self, invoice: OutgoingInvoice, source: Path, target: Path) -> AssemblyResult:
        """
        Returns:
            AssemblyResult: Created workbook, SWIFT found and warnings.
        """


@dataclass(frozen=True)
class InvoiceDocuments:
    """Files built for one invoice."""

    source: Path
    workbook: Path
    pdf: Path
    warnings: tuple[str, ...]


class InvoiceDocumentBuilder:
    """Assembles the workbook of an invoice and converts it to PDF."""

    def __init__(self, source_folder: Path, assembler: InvoiceAssembler, converter: PdfConverter,
                 source_fallback: Callable[[str], Path | None] | None = None):
        """
        Args:
            source_folder (Path): Folder of the captured workbooks (PENDING_TO_SEND_FOLDER).
            assembler (InvoiceAssembler): Workbook assembler.
            converter (PdfConverter): Workbook-to-PDF converter.
            source_fallback (Callable | None): Finds a captured workbook that is no longer pending
                (e.g. already archived after a previous send), by file name.
        """
        self.source_folder = Path(source_folder)
        self.assembler = assembler
        self.converter = converter
        self.source_fallback = source_fallback

    def source_of(self, invoice: OutgoingInvoice) -> Path:
        """
        Returns:
            Path: Captured workbook of the invoice (<original_filename>.xlsx): the pending one or,
                for a new version of an invoice already sent, the archived one.
        """
        name = f"{invoice.original_filename}.xlsx"
        pending = self.source_folder / name
        if pending.is_file() or self.source_fallback is None:
            return pending
        return self.source_fallback(name) or pending

    def planned_files(self, invoice: OutgoingInvoice, output_folder: Path) -> list[Path]:
        """
        Args:
            invoice (OutgoingInvoice): Invoice.
            output_folder (Path): Folder of the assembled workbook and the PDF.

        Returns:
            list[Path]: Captured workbook, its XML, assembled workbook and PDF (they may not exist yet).
        """
        source = self.source_of(invoice)
        # Sin with_suffix en el nombre de la factura: "… S.L" perdería ".L" como si fuera una extensión
        base_name = invoice_base_name(invoice)
        folder = Path(output_folder)
        return [source, source.with_suffix(".xml"), folder / f"{base_name}.xlsx", folder / f"{base_name}.pdf"]

    def build(self, invoice: OutgoingInvoice, output_folder: Path) -> InvoiceDocuments:
        """
        Args:
            invoice (OutgoingInvoice): Invoice.
            output_folder (Path): Folder of the assembled workbook and the PDF.

        Returns:
            InvoiceDocuments: Paths of the files and assembly warnings.
        """
        source, _xml, workbook, pdf_target = self.planned_files(invoice, output_folder)
        assembled = self.assembler.assemble(invoice, source, workbook)
        pdf = self.converter.convert(assembled.workbook, pdf_target)
        return InvoiceDocuments(source, assembled.workbook, pdf, tuple(assembled.warnings))
