"""
Workbook-to-PDF conversion with LibreOffice (alternative when Excel is not available).
"""

from __future__ import annotations

import shutil
import subprocess
import tempfile
from collections.abc import Callable
from pathlib import Path

from sender.conversion.pdf_converter import PdfConversionError, ensure_pdf


class LibreOfficePdfConverter:
    """Runs `soffice --headless --convert-to pdf` in a temporary folder and moves the result."""

    def __init__(self, executable: str, timeout_seconds: float, runner: Callable = subprocess.run):
        """
        Args:
            executable (str): soffice path or command (LIBREOFFICE_PATH).
            timeout_seconds (float): Maximum time of the conversion.
            runner (Callable): subprocess.run (replaced in tests).
        """
        self.executable = executable
        self.timeout_seconds = timeout_seconds
        self.runner = runner

    def convert(self, source: Path, target: Path) -> Path:
        """
        Args:
            source (Path): Workbook (.xlsx) to convert.
            target (Path): PDF to create.

        Returns:
            Path: The created PDF.
        """
        source, target = Path(source).resolve(), Path(target).resolve()
        if not source.is_file():
            raise FileNotFoundError(f"no existe el libro {source}")
        with tempfile.TemporaryDirectory() as folder:
            try:
                completed = self.runner(
                    [self.executable, "--headless", "--convert-to", "pdf", "--outdir", folder, str(source)],
                    capture_output=True, text=True, timeout=self.timeout_seconds, check=False)
            except FileNotFoundError as error:
                raise PdfConversionError(f"no se encuentra '{self.executable}' (revisa LIBREOFFICE_PATH)") from error
            except subprocess.TimeoutExpired as error:
                raise PdfConversionError(f"LibreOffice no terminó en {self.timeout_seconds:g} s") from error
            produced = Path(folder) / f"{source.stem}.pdf"
            if completed.returncode != 0 or not produced.is_file():
                raise PdfConversionError(
                    f"LibreOffice no ha convertido {source.name} (código {completed.returncode})")
            target.parent.mkdir(parents=True, exist_ok=True)
            target.unlink(missing_ok=True)
            shutil.move(str(produced), str(target))
        return ensure_pdf(target)
