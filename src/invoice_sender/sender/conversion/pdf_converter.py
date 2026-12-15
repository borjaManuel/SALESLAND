"""
Contract of a workbook-to-PDF converter.
"""

from __future__ import annotations

from pathlib import Path
from typing import Protocol


class PdfConversionError(RuntimeError):
    """The workbook could not be converted to PDF."""


class PdfConverter(Protocol):
    """Converts a workbook into a PDF file."""

    def convert(self, source: Path, target: Path) -> Path:
        """
        Args:
            source (Path): Workbook (.xlsx) to convert.
            target (Path): PDF to create (replaced when it already exists).

        Returns:
            Path: The created PDF.

        Raises:
            PdfConversionError: When the PDF could not be produced.
        """


def ensure_pdf(target: Path) -> Path:
    """
    Args:
        target (Path): File that should be a PDF.

    Returns:
        Path: The same path.

    Raises:
        PdfConversionError: When it does not exist or is not a PDF.
    """
    if not target.is_file() or target.stat().st_size == 0:
        raise PdfConversionError(f"no se ha generado el PDF {target}")
    with target.open("rb") as handle:
        if handle.read(5) != b"%PDF-":
            raise PdfConversionError(f"el fichero generado no es un PDF: {target}")
    return target
