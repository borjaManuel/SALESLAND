"""
Workbook-to-PDF conversion with Microsoft Excel (COM).
"""

from __future__ import annotations

from collections.abc import Callable
from contextlib import AbstractContextManager
from pathlib import Path
from typing import Any

from sender.conversion.pdf_converter import PdfConversionError, ensure_pdf

# Constantes de la API de Excel
XL_TYPE_PDF = 0
DONT_UPDATE_LINKS = 0


class ExcelPdfConverter:
    """Opens the workbook read-only in a dedicated Excel session and exports it as PDF."""

    def __init__(self, session_factory: Callable[[], AbstractContextManager[Any]]):
        """
        Args:
            session_factory (Callable): Creates an ExcelSession (replaced in tests).
        """
        self._session_factory = session_factory

    def convert(self, source: Path, target: Path) -> Path:
        """
        Args:
            source (Path): Workbook (.xlsx) to convert.
            target (Path): PDF to create.

        Returns:
            Path: The created PDF.
        """
        # Excel necesita rutas absolutas
        source, target = Path(source).resolve(), Path(target).resolve()
        if not source.is_file():
            raise FileNotFoundError(f"no existe el libro {source}")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.unlink(missing_ok=True)
        with self._session_factory() as excel:
            workbook = excel.Workbooks.Open(str(source), DONT_UPDATE_LINKS, True)
            try:
                workbook.ExportAsFixedFormat(XL_TYPE_PDF, str(target))
            except Exception as error:  # noqa: BLE001 - el error COM se traduce a un mensaje claro
                raise PdfConversionError(f"Excel no ha podido exportar {source.name} a PDF: {error}") from error
            finally:
                workbook.Close(False)
        return ensure_pdf(target)
