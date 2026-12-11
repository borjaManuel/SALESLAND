"""
Final place of every original of the input folder: processed/ when it was
published for Kodak, error/ (with a report of the reason) when it was not.
"""

from __future__ import annotations

import logging
from pathlib import Path

from pipeline.file_moves import move_to_folder

LOGGER = logging.getLogger("invoice_excel.processor")


class OutcomeArchive:
    """Moves the originals (files or subfolders) to processed/ or error/ inside the input folder."""

    PROCESSED_FOLDER = "processed"
    ERROR_FOLDER = "error"

    def __init__(self, input_folder: Path) -> None:
        """
        Args:
            input_folder (Path): Folder where the originals arrive.
        """
        self._input_folder = input_folder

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

    def is_reserved(self, path: Path) -> bool:
        """
        Returns:
            bool: True for processed/ and error/, which are never processed as input.
        """
        return path.name in (self.PROCESSED_FOLDER, self.ERROR_FOLDER)

    def archive_success(self, path: Path) -> Path:
        """
        Moves a processed original to processed/ (renamed if the name is taken).

        Returns:
            Path: Its new location.
        """
        return move_to_folder(path, self.processed_folder)

    def archive_failure(self, path: Path, details: str) -> Path | None:
        """
        Moves an original to error/ and writes next to it a "<name>.error.txt" with the reason.

        Returns:
            Path | None: Its new location, or None when it could not even be moved.
        """
        LOGGER.error("Error procesando %s:\n%s", path.name, details)
        try:
            destination = move_to_folder(path, self.error_folder)
            report = destination.with_name(f"{destination.name}.error.txt")
            report.write_text(details, encoding="utf-8")
            LOGGER.info("Movido a error: %s", destination)
            return destination
        except Exception:  # noqa: BLE001 - si ni siquiera se puede mover, queda en la entrada
            LOGGER.exception("No se pudo mover a la carpeta de error: %s", path)
            return None
