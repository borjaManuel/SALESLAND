"""
Handles one Excel that arrives in the input folder: waits until it is fully
copied, runs the pipeline and moves the original to processed/ or error/.
"""

from __future__ import annotations

import logging
import time
import traceback
from pathlib import Path
from typing import Callable

from pipeline.file_moves import move_to_folder
from pipeline.invoice_pipeline import InvoicePipeline

LOGGER = logging.getLogger("invoice_excel.processor")

EXCEL_SUFFIXES = {".xlsx", ".xlsm"}


class IncomingInvoiceProcessor:
    """Processes the Excel files of the input folder, one at a time."""

    PROCESSED_FOLDER = "processed"
    ERROR_FOLDER = "error"

    def __init__(
        self,
        input_folder: Path,
        pipeline: InvoicePipeline,
        stable_checks: int = 3,
        check_interval: float = 1.0,
        max_wait_checks: int = 120,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        """
        Args:
            input_folder (Path): Folder where the Excel files arrive.
            pipeline (InvoicePipeline): Full processing of one workbook.
            stable_checks (int): Consecutive checks with the same size and date
                needed to consider a file fully copied.
            check_interval (float): Seconds between checks.
            max_wait_checks (int): Checks before giving up on a file still being copied.
            sleep (Callable[[float], None]): Waiting function (replaceable in tests).
        """
        self._input_folder = input_folder
        self._pipeline = pipeline
        self._stable_checks = stable_checks
        self._check_interval = check_interval
        self._max_wait_checks = max_wait_checks
        self._sleep = sleep

    @property
    def processed_folder(self) -> Path:
        """
        Returns:
            Path: Folder for the originals processed correctly.
        """
        return self._input_folder / self.PROCESSED_FOLDER

    @property
    def error_folder(self) -> Path:
        """
        Returns:
            Path: Folder for the originals that could not be processed.
        """
        return self._input_folder / self.ERROR_FOLDER

    def is_candidate(self, path: Path) -> bool:
        """
        Returns:
            bool: True for an Excel placed directly in the input folder (not in its
            subfolders and not an Excel lock file "~$...").
        """
        return (
            path.suffix.lower() in EXCEL_SUFFIXES
            and not path.name.startswith("~$")
            and path.parent.resolve() == self._input_folder.resolve()
        )

    def handle(self, path: Path) -> bool:
        """
        Args:
            path (Path): File that appeared in the input folder.

        Returns:
            bool: True when the workbook was published for Kodak.
        """
        if not self.is_candidate(path) or not path.exists():
            return False

        if not self._wait_until_copied(path):
            # Sigue copiándose: se reintentará en el siguiente arranque o evento
            LOGGER.warning("El fichero no termina de copiarse, se deja para más tarde: %s", path)
            return False

        LOGGER.info("Procesando Excel: %s", path.name)
        try:
            published = self._pipeline.process(path)
        except Exception:  # noqa: BLE001 - cualquier fallo lleva el Excel a error/
            self._move_to_error(path, traceback.format_exc())
            return False

        destination = move_to_folder(path, self.processed_folder)
        LOGGER.info(
            "Excel procesado (%s factura/s): %s -> %s",
            len(published),
            path.name,
            destination,
        )
        return True

    def _wait_until_copied(self, path: Path) -> bool:
        """
        Returns:
            bool: True when size and modification date stay the same for
            stable_checks consecutive checks.
        """
        previous = None
        stable = 0
        for _ in range(self._max_wait_checks):
            try:
                stat = path.stat()
                current = (stat.st_size, stat.st_mtime_ns)
            except OSError:
                current = None

            if current is not None and current[0] > 0 and current == previous:
                stable += 1
                if stable >= self._stable_checks:
                    return True
            else:
                stable = 0
            previous = current
            self._sleep(self._check_interval)
        return False

    def _move_to_error(self, path: Path, details: str) -> None:
        """
        Moves the Excel to error/ and writes next to it a "<name>.error.txt" with the reason.
        """
        LOGGER.error("Error procesando %s:\n%s", path.name, details)
        try:
            destination = move_to_folder(path, self.error_folder)
            report = destination.with_name(f"{destination.name}.error.txt")
            report.write_text(details, encoding="utf-8")
            LOGGER.info("Excel movido a error: %s", destination)
        except Exception:  # noqa: BLE001 - si ni siquiera se puede mover, queda en la entrada
            LOGGER.exception("No se pudo mover el Excel a la carpeta de error: %s", path)
