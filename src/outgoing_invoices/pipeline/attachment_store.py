"""
Keeps the PDF attachments in their own folder, where they stay for the e-mail
sent later; their path is the one written in the Kodak field PathAdjunto.
"""

from __future__ import annotations

import os
import shutil
from pathlib import Path

from pipeline.file_moves import unique_destination


class AttachmentStore:
    """Copies each attachment to "<attachments folder>/<submission>/<pdf>" without overwriting anything."""

    def __init__(self, folder: Path) -> None:
        """
        Args:
            folder (Path): Folder where the attachments are kept.
        """
        self._folder = folder

    def store(self, pdf: Path, submission_name: str) -> Path:
        """
        Args:
            pdf (Path): PDF of the submission (it is copied, never moved).
            submission_name (str): Name of the subfolder it came in.

        Returns:
            Path: Absolute path of the stored copy.
        """
        self._folder.mkdir(parents=True, exist_ok=True)
        # Una carpeta por envío; si el nombre ya existe se le añade la fecha
        target_folder = unique_destination(self._folder, submission_name)
        target_folder.mkdir()
        target = target_folder / pdf.name
        temporary = target.with_name(f"{target.name}.tmp")
        try:
            shutil.copy2(pdf, temporary)
            os.replace(temporary, target)
        finally:
            temporary.unlink(missing_ok=True)
        return target.absolute()

    def discard(self, stored: Path) -> None:
        """
        Removes a stored attachment whose invoices were finally not published,
        and its submission folder when it is left empty.

        Args:
            stored (Path): Path returned by store.
        """
        stored.unlink(missing_ok=True)
        try:
            stored.parent.rmdir()
        except OSError:
            # No está vacía o ya no existe: se deja como está
            pass
