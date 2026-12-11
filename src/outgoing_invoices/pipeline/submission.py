"""
A submission is a subfolder of the input folder with exactly one Excel to extract
and one PDF to attach to the e-mail that is sent later.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from pipeline.file_types import EXCEL_SUFFIXES, PDF_SUFFIX

# Ficheros que crea el sistema o Excel y que no forman parte del envío
_IGNORED_NAMES = frozenset({"thumbs.db", "desktop.ini", ".ds_store"})


@dataclass(frozen=True)
class Submission:
    """A valid subfolder: its Excel and its PDF attachment."""

    folder: Path
    excel: Path
    attachment: Path


class InvalidSubmissionError(Exception):
    """The subfolder does not hold exactly one Excel and one PDF."""


class SubmissionInspector:
    """Checks the content of a subfolder and returns its Excel and its PDF."""

    def inspect(self, folder: Path) -> Submission:
        """
        Args:
            folder (Path): Subfolder of the input folder.

        Returns:
            Submission: Its Excel and its PDF.

        Raises:
            InvalidSubmissionError: When it does not hold exactly one Excel and one
                PDF, or holds subfolders or other files (every reason is listed).
        """
        excels: list[Path] = []
        pdfs: list[Path] = []
        others: list[str] = []
        subfolders: list[str] = []

        for path in sorted(folder.iterdir()):
            if path.is_dir():
                subfolders.append(path.name)
            elif self._is_ignored(path):
                continue
            elif path.suffix.lower() in EXCEL_SUFFIXES:
                excels.append(path)
            elif path.suffix.lower() == PDF_SUFFIX:
                pdfs.append(path)
            else:
                others.append(path.name)

        reasons = []
        if len(excels) != 1:
            reasons.append(self._count_reason("un Excel (.xlsx/.xlsm)", excels))
        if len(pdfs) != 1:
            reasons.append(self._count_reason("un PDF", pdfs))
        if subfolders:
            reasons.append(f"contiene subcarpetas, que no se admiten: {', '.join(subfolders)}")
        if others:
            reasons.append(f"contiene ficheros no admitidos: {', '.join(others)}")
        if reasons:
            # Mensaje para quien revise la carpeta de error: todos los motivos a la vez
            raise InvalidSubmissionError(
                f"La subcarpeta '{folder.name}' debe contener exactamente un Excel y un PDF: " + "; ".join(reasons)
            )
        return Submission(folder, excels[0], pdfs[0])

    @staticmethod
    def _is_ignored(path: Path) -> bool:
        """
        Returns:
            bool: True for Excel lock files ("~$...") and system files (Thumbs.db, desktop.ini).
        """
        return path.name.startswith("~$") or path.name.lower() in _IGNORED_NAMES

    @staticmethod
    def _count_reason(expected: str, found: list[Path]) -> str:
        """
        Returns:
            str: Reason saying how many files of a kind were found instead of one.
        """
        if not found:
            return f"no contiene {expected}"
        return f"contiene {len(found)} ficheros donde se espera {expected}: {', '.join(p.name for p in found)}"
