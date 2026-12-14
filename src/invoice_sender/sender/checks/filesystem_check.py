"""
Folders and files the service needs.
"""

from __future__ import annotations

import os
from pathlib import Path


class FolderCheck:
    """Checks that a folder exists and, when required, that files can be written in it."""

    def __init__(self, name: str, folder: Path, writable: bool):
        """
        Args:
            name (str): Name shown to the operator (usually the variable name).
            folder (Path): Folder to check.
            writable (bool): Whether the service writes in it.
        """
        self.name = name
        self.folder = folder
        self.writable = writable

    def run(self) -> str:
        """
        Returns:
            str: Folder checked and its access.
        """
        if not self.folder.is_dir():
            raise FileNotFoundError(f"no existe la carpeta {self.folder}")
        if not os.access(self.folder, os.R_OK):
            raise PermissionError(f"sin permiso de lectura en {self.folder}")
        if self.writable:
            probe = self.folder / ".invoice_sender_check.tmp"
            # Escritura real (os.access no es fiable en carpetas de red de Windows)
            probe.write_text("ok", encoding="utf-8")
            probe.unlink()
        return f"{self.folder} ({'lectura y escritura' if self.writable else 'lectura'})"


class FileCheck:
    """Checks that a required file exists."""

    def __init__(self, name: str, path: Path):
        """
        Args:
            name (str): Name shown to the operator.
            path (Path): File to check.
        """
        self.name = name
        self.path = path

    def run(self) -> str:
        """
        Returns:
            str: File checked.
        """
        if not self.path.is_file():
            raise FileNotFoundError(f"no existe el fichero {self.path}")
        return str(self.path)
