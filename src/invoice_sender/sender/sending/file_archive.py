"""
Folders where the files of a processed invoice are left: by year and month, or grouped by invoice (errors).
"""

from __future__ import annotations

import shutil
from collections.abc import Sequence
from datetime import date
from pathlib import Path


def move_files(files: Sequence[Path], folder: Path) -> dict[Path, Path]:
    """
    Args:
        files (Sequence[Path]): Files to move (the missing ones are skipped).
        folder (Path): Destination folder (created when needed).

    Returns:
        dict[Path, Path]: New path of every moved file, by its old path.
    """
    moved = {}
    for file in files:
        if not file.is_file():
            continue
        folder.mkdir(parents=True, exist_ok=True)
        target = folder / file.name
        if file.resolve() != target.resolve():
            # Un nuevo procesamiento de la misma factura sustituye a los ficheros anteriores
            target.unlink(missing_ok=True)
            shutil.move(str(file), str(target))
        moved[file] = target
    return moved


def find_latest(root: Path, name: str) -> Path | None:
    """
    Args:
        root (Path): Folder to search (with its subfolders).
        name (str): File name.

    Returns:
        Path | None: The most recent file with that name (used when an invoice is processed again).
    """
    if not root.is_dir():
        return None
    matches = sorted(root.rglob(name), key=lambda path: path.stat().st_mtime, reverse=True)
    return matches[0] if matches else None


class DatedFolderArchive:
    """Moves files to <root>/<AAAA>/<MM>/ by the invoice date (output and processed folders)."""

    def __init__(self, root: Path):
        """
        Args:
            root (Path): Folder (OUTPUT_FOLDER or PROCESSED_FOLDER).
        """
        self.root = Path(root)

    def folder_for(self, invoice_date: date) -> Path:
        """
        Returns:
            Path: Folder of the invoices of that year and month.
        """
        return self.root / f"{invoice_date:%Y}" / f"{invoice_date:%m}"

    def archive(self, files: Sequence[Path], invoice_date: date) -> dict[Path, Path]:
        """
        Args:
            files (Sequence[Path]): Files to move.
            invoice_date (date): Invoice date (decides the folder).

        Returns:
            dict[Path, Path]: New path of every moved file, by its old path.
        """
        return move_files(files, self.folder_for(invoice_date))

    def find(self, name: str) -> Path | None:
        """
        Returns:
            Path | None: The most recent archived file with that name.
        """
        return find_latest(self.root, name)


class GroupedFolderArchive:
    """Moves the files of one invoice to their own folder <root>/<group>/ (invoices with errors)."""

    def __init__(self, root: Path):
        """
        Args:
            root (Path): Folder (ERROR inside OUTPUT_FOLDER).
        """
        self.root = Path(root)

    def archive(self, files: Sequence[Path], group: str) -> dict[Path, Path]:
        """
        Args:
            files (Sequence[Path]): Files of the invoice.
            group (str): Name of its folder (e.g. "<Referencia> - <Cliente>").

        Returns:
            dict[Path, Path]: New path of every moved file, by its old path.
        """
        return move_files(files, self.root / group)

    def find(self, name: str) -> Path | None:
        """
        Returns:
            Path | None: The most recent file with that name in any invoice folder.
        """
        return find_latest(self.root, name)
