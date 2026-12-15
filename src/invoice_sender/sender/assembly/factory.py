"""
Composition root of the invoice document builder.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from sender.assembly.excel_invoice_assembler import ExcelInvoiceAssembler
from sender.assembly.invoice_document_builder import InvoiceDocumentBuilder
from sender.conversion.factory import create_pdf_converter
from sender.excel.session import ExcelSession
from sender.settings import Settings


def create_document_builder(settings: Settings,
                            source_fallback: Callable[[str], Path | None] | None = None) -> InvoiceDocumentBuilder:
    """
    Args:
        settings (Settings): Validated configuration.
        source_fallback (Callable | None): Finds a captured workbook that is no longer pending (by file name).

    Returns:
        InvoiceDocumentBuilder: Excel assembler + configured PDF converter.
    """
    timeout = settings.conversion_timeout_seconds
    assembler = ExcelInvoiceAssembler(lambda: ExcelSession(timeout), settings.invoice_template)
    return InvoiceDocumentBuilder(settings.pending_to_send_folder, assembler, create_pdf_converter(settings),
                                  source_fallback)
