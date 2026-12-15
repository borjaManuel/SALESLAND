"""
Composition root of the PDF converter.
"""

from __future__ import annotations

from sender.conversion.excel_pdf_converter import ExcelPdfConverter
from sender.conversion.libreoffice_pdf_converter import LibreOfficePdfConverter
from sender.conversion.pdf_converter import PdfConverter
from sender.excel.session import ExcelSession
from sender.settings import Settings


def create_pdf_converter(settings: Settings) -> PdfConverter:
    """
    Args:
        settings (Settings): Validated configuration (PDF_CONVERTER).

    Returns:
        PdfConverter: Excel (default) or LibreOffice converter.
    """
    timeout = settings.conversion_timeout_seconds
    if settings.pdf_converter == "libreoffice":
        return LibreOfficePdfConverter(settings.libreoffice_path, timeout)
    return ExcelPdfConverter(lambda: ExcelSession(timeout))
