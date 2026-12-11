"""
Handles a subfolder of the input folder that holds one Excel and its PDF
attachment: waits until it is complete, keeps the PDF in the attachments
folder, publishes the invoices with the path of the PDF (PathAdjunto) and
moves the subfolder to processed/ or error/.
"""

from __future__ import annotations

import logging
import traceback
from pathlib import Path

from pipeline.attachment_store import AttachmentStore
from pipeline.folder_quiet_waiter import FolderQuietWaiter
from pipeline.invoice_pipeline import InvoicePipeline
from pipeline.outcome_archive import OutcomeArchive
from pipeline.submission import InvalidSubmissionError, SubmissionInspector

LOGGER = logging.getLogger("invoice_excel.processor")


class SubmissionFolderProcessor:
    """Processes the subfolders (Excel + PDF) of the input folder, one at a time."""

    def __init__(
        self,
        input_folder: Path,
        pipeline: InvoicePipeline,
        attachments: AttachmentStore,
        waiter: FolderQuietWaiter,
        inspector: SubmissionInspector | None = None,
        archive: OutcomeArchive | None = None,
    ) -> None:
        """
        Args:
            input_folder (Path): Folder where the subfolders arrive.
            pipeline (InvoicePipeline): Full processing of the Excel.
            attachments (AttachmentStore): Where the PDF is kept.
            waiter (FolderQuietWaiter): Decides when the subfolder is complete.
            inspector (SubmissionInspector | None): Validates the content of the subfolder.
            archive (OutcomeArchive | None): Moves the subfolder to processed/ or error/.
        """
        self._input_folder = input_folder
        self._pipeline = pipeline
        self._attachments = attachments
        self._waiter = waiter
        self._inspector = inspector or SubmissionInspector()
        self._archive = archive or OutcomeArchive(input_folder)

    @property
    def processed_folder(self) -> Path:
        """
        Returns:
            Path: Folder for the subfolders processed correctly.
        """
        return self._archive.processed_folder

    @property
    def error_folder(self) -> Path:
        """
        Returns:
            Path: Folder for the subfolders that could not be processed.
        """
        return self._archive.error_folder

    def is_candidate(self, path: Path) -> bool:
        """
        Returns:
            bool: True for a subfolder placed directly in the input folder that is
            neither processed/, error/ nor hidden.
        """
        return (
            path.is_dir()
            and path.parent.resolve() == self._input_folder.resolve()
            and not path.name.startswith(".")
            and not self._archive.is_reserved(path)
        )

    def handle(self, path: Path) -> bool:
        """
        Args:
            path (Path): Subfolder that appeared (or changed) in the input folder.

        Returns:
            bool: True when its invoices were published for Kodak.
        """
        if not self.is_candidate(path):
            return False

        if not self._waiter.wait(path):
            # Sigue cambiando o está vacía: se reintentará con el siguiente evento o arranque
            LOGGER.warning("La subcarpeta no termina de completarse, se deja para más tarde: %s", path)
            return False

        LOGGER.info("Procesando subcarpeta: %s", path.name)
        try:
            submission = self._inspector.inspect(path)
        except InvalidSubmissionError as error:
            self._archive.archive_failure(path, str(error))
            return False

        stored = None
        try:
            # El PDF se guarda antes de publicar: Kodak nunca recibe una ruta que aún no existe
            stored = self._attachments.store(submission.attachment, path.name)
            published = self._pipeline.process(submission.excel, stored)
        except Exception:  # noqa: BLE001 - cualquier fallo lleva la subcarpeta a error/
            if stored is not None:
                self._attachments.discard(stored)
            self._archive.archive_failure(path, traceback.format_exc())
            return False

        destination = self._archive.archive_success(path)
        LOGGER.info(
            "Subcarpeta procesada (%s factura/s, adjunto %s): %s -> %s",
            len(published),
            stored,
            path.name,
            destination,
        )
        return True
