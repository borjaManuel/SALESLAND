"""
Real conversion of the invoice template to PDF, to prove that the converter works in this environment.
"""

from __future__ import annotations

from pathlib import Path

from sender.conversion.pdf_converter import PdfConverter


class PdfConversionCheck:
    """Converts a sample workbook into PDF_OUTPUT_FOLDER and deletes the result."""

    name = "Conversión a PDF"

    # Nombre del PDF temporal de la comprobación (se borra al terminar)
    OUTPUT_NAME = "_comprobacion_conversion.pdf"

    def __init__(self, converter_name: str, converter: PdfConverter, sample: Path, output_folder: Path):
        """
        Args:
            converter_name (str): Configured converter (PDF_CONVERTER), shown in the result.
            converter (PdfConverter): Converter to test.
            sample (Path): Workbook to convert (the invoice template).
            output_folder (Path): Folder where the PDFs are written (PDF_OUTPUT_FOLDER).
        """
        self.converter_name = converter_name
        self.converter = converter
        self.sample = sample
        self.output_folder = output_folder

    def run(self) -> str:
        """
        Returns:
            str: Converter, sample workbook and size of the PDF produced.
        """
        target = self.output_folder / self.OUTPUT_NAME
        try:
            pdf = self.converter.convert(self.sample, target)
            return f"{self.converter_name}: {self.sample.name} → PDF de {pdf.stat().st_size} bytes"
        finally:
            target.unlink(missing_ok=True)
