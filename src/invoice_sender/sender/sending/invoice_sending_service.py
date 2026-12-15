"""
Processing of the pending outgoing invoices: assembly + PDF + e-mail (when it has an address) + output folders.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import date
from email.message import EmailMessage
from pathlib import Path
from typing import Protocol

from sender.assembly.file_names import invoice_base_name
from sender.assembly.invoice_document_builder import InvoiceDocumentBuilder, InvoiceDocuments
from sender.invoices.outgoing_invoice import OutgoingInvoice
from sender.sending.failures import is_temporary
from sender.sending.file_archive import DatedFolderArchive, GroupedFolderArchive
from sender.sending.mail_composer import InvoiceMailComposer, parse_recipients


class InvoiceStore(Protocol):
    """Reads the pending invoices and records the result of every one."""

    def pending(self) -> list[OutgoingInvoice]: ...

    def mark_sent(self, invoice_id: int, pdf_path: str, message: str | None) -> None: ...

    def mark_not_applicable(self, invoice_id: int, pdf_path: str, message: str | None) -> None: ...

    def mark_error(self, invoice_id: int, message: str) -> None: ...

    def note_retry(self, invoice_id: int, message: str) -> None: ...


class Mailer(Protocol):
    """Sends an e-mail and returns the refused recipients."""

    def send(self, message: EmailMessage) -> list[str]: ...


class SentCopy(Protocol):
    """Keeps a copy of a sent e-mail."""

    def save(self, message: EmailMessage) -> bool: ...


@dataclass(frozen=True)
class InvoiceFolders:
    """Where the files of a processed invoice are left."""

    # Excel montado y PDF de las facturas enviadas o sin correo (AAAA/MM)
    output: DatedFolderArchive
    # Excel de captura y XML de las facturas enviadas o sin correo (AAAA/MM)
    processed: DatedFolderArchive
    # Todos los ficheros de cada factura que ha fallado, en su propia carpeta
    errors: GroupedFolderArchive


@dataclass
class ProcessSummary:
    """Result of one round."""

    sent: int = 0
    not_applicable: int = 0
    errors: int = 0
    retries: int = 0

    @property
    def total(self) -> int:
        """
        Returns:
            int: Invoices processed in the round.
        """
        return self.sent + self.not_applicable + self.errors + self.retries


class InvoiceSendingService:
    """
    Processes every pending invoice (estado_envio PENDIENTE, not SUSTITUIDA):

    1. Checks its e-mail address (an invoice without address is not sent; a wrong one is an error).
    2. Builds the assembled workbook and its PDF in the work folder.
    3. With address: sends the e-mail with the PDF and the detected attachment (path_adjunto), if any,
       and saves a copy in the sent folder of the mailbox (IMAP).
    4. Leaves the assembled workbook and the PDF in OUTPUT/<AAAA>/<MM> and the captured workbook and its XML
       in PROCESSED/<AAAA>/<MM>, and marks it ENVIADO, or NO_APLICA when it has no address.

    When it fails:
    - a permanent failure (wrong workbook, address or attachment) marks it ERROR at once;
    - a temporary one (network, SMTP, Excel) keeps it PENDIENTE, with its files in place, to retry it in
      the next round, until it reaches max_attempts: then it is marked ERROR.
    All the files of an invoice marked ERROR are moved together to OUTPUT/ERROR/<Referencia> - <Cliente>.
    """

    def __init__(self, store: InvoiceStore, builder: InvoiceDocumentBuilder, composer: InvoiceMailComposer,
                 mailer: Mailer, sent_copy: SentCopy, folders: InvoiceFolders, work_folder: Path,
                 logger: logging.Logger, max_attempts: int = 3, today=date.today):
        """
        Args:
            store (InvoiceStore): Access to facturas_emitidas.
            builder (InvoiceDocumentBuilder): Builds the workbook and the PDF.
            composer (InvoiceMailComposer): Builds the e-mail.
            mailer (Mailer): Sends the e-mail.
            sent_copy (SentCopy): Copy of the e-mail in the sent folder.
            folders (InvoiceFolders): Output, processed and error folders.
            work_folder (Path): Folder where the workbook and the PDF are built (PDF_OUTPUT_FOLDER).
            logger (logging.Logger): Logger.
            max_attempts (int): Attempts of an invoice with temporary failures before it is marked ERROR.
            today (Callable): Current date (folder of invoices without date; replaced in tests).
        """
        self.store = store
        self.builder = builder
        self.composer = composer
        self.mailer = mailer
        self.sent_copy = sent_copy
        self.folders = folders
        self.work_folder = Path(work_folder)
        self.logger = logger
        self.max_attempts = max_attempts
        self.today = today

    def run_once(self) -> ProcessSummary:
        """
        Returns:
            ProcessSummary: How many invoices were sent, not sent (no address), failed or left for a retry.
        """
        summary = ProcessSummary()
        for invoice in self.store.pending():
            outcome = self.process(invoice)
            setattr(summary, outcome, getattr(summary, outcome) + 1)
        if summary.total:
            self.logger.info("Ronda terminada: %d enviadas, %d sin correo, %d con error, %d para reintentar",
                             summary.sent, summary.not_applicable, summary.errors, summary.retries)
        return summary

    def process(self, invoice: OutgoingInvoice) -> str:
        """
        Args:
            invoice (OutgoingInvoice): Pending invoice.

        Returns:
            str: "sent", "not_applicable", "errors" or "retries".
        """
        label = f"{invoice.referencia} ({invoice.documento_id} v{invoice.version})"
        has_address = bool((invoice.email_envio or "").strip())
        message = None
        try:
            if has_address:
                # La dirección se valida antes de abrir Excel: una dirección errónea falla al instante
                parse_recipients(invoice.email_envio)
            documents = self.builder.build(invoice, self.work_folder)
            if has_address:
                attachments = [documents.pdf] + self._detected_attachment(invoice)
                message = self.composer.compose(invoice, attachments)
                refused = self.mailer.send(message)
        except Exception as error:  # noqa: BLE001 - cada fallo se clasifica y la ronda sigue
            return self._failed(invoice, label, error)

        # A partir de aquí el correo (si lo hay) ya se ha enviado: nunca se reintenta (no se duplica el envío)
        remarks = list(documents.warnings)
        if message is not None:
            if refused:
                remarks.append(f"direcciones rechazadas: {', '.join(refused)}")
            remarks += self._save_copy(message)
        pdf_path, archive_remarks = self._leave_in_output(invoice, documents)
        remarks += archive_remarks
        remarks_text = "; ".join(remarks) or None
        if message is not None:
            self.store.mark_sent(invoice.id, str(pdf_path), remarks_text)
            self.logger.info("✓ %s enviada a %s", label, message["To"])
            outcome = "sent"
        else:
            self.store.mark_not_applicable(invoice.id, str(pdf_path), remarks_text)
            self.logger.info("✓ %s generada sin envío (no tiene correo)", label)
            outcome = "not_applicable"
        for remark in remarks:
            self.logger.warning("! %s: %s", label, remark)
        return outcome

    def _failed(self, invoice: OutgoingInvoice, label: str, error: Exception) -> str:
        """
        Records a failure: retried while it is temporary and attempts remain, ERROR otherwise.

        Returns:
            str: "retries" or "errors".
        """
        attempt = invoice.intentos_envio + 1
        reason = f"intento {attempt} de {self.max_attempts}: {type(error).__name__}: {error}"
        if is_temporary(error) and attempt < self.max_attempts:
            self.logger.warning("↻ %s: se reintentará (%s)", label, reason)
            self.store.note_retry(invoice.id, reason)
            return "retries"
        reason += self._move_to_error_folder(invoice)
        self.logger.error("✗ %s: %s", label, reason)
        self.store.mark_error(invoice.id, reason)
        return "errors"

    def _leave_in_output(self, invoice: OutgoingInvoice, documents: InvoiceDocuments) -> tuple[Path, list[str]]:
        """
        Moves the assembled workbook and the PDF to the output folder and the captured workbook and its XML
        to the processed folder.

        Returns:
            tuple[Path, list[str]]: Final path of the PDF and remarks when something could not be moved.
        """
        invoice_date = invoice.fecha_factura or self.today()
        try:
            moved = self.folders.output.archive([documents.workbook, documents.pdf], invoice_date)
            self.folders.processed.archive([documents.source, documents.source.with_suffix(".xml")], invoice_date)
        except OSError as error:
            return documents.pdf, [f"no se han podido mover los ficheros a las carpetas de salida: {error}"]
        return moved.get(documents.pdf, documents.pdf), []

    def _move_to_error_folder(self, invoice: OutgoingInvoice) -> str:
        """
        Moves every file of an invoice that failed (the ones that exist) to OUTPUT/ERROR/<Referencia> - <Cliente>.

        Returns:
            str: Remark to add to the error message ("" when they were moved).
        """
        try:
            files = self.builder.planned_files(invoice, self.work_folder)
            moved = self.folders.errors.archive(files, invoice_base_name(invoice))
        except OSError as error:
            return f" (no se han podido mover los ficheros a la carpeta de error: {error})"
        if moved:
            self.logger.info("  Ficheros movidos a %s", next(iter(moved.values())).parent)
        return ""

    @staticmethod
    def _detected_attachment(invoice: OutgoingInvoice) -> list[Path]:
        """
        Returns:
            list[Path]: The attachment detected by the extraction (PDF sent with the workbook, path_adjunto).

        Raises:
            FileNotFoundError: When path_adjunto points to a missing file.
        """
        if not (invoice.path_adjunto or "").strip():
            return []
        attachment = Path(invoice.path_adjunto.strip())
        if not attachment.is_file():
            raise FileNotFoundError(f"no existe el adjunto {attachment}")
        return [attachment]

    def _save_copy(self, message: EmailMessage) -> list[str]:
        """
        Returns:
            list[str]: Remark when the copy in the sent folder failed (the e-mail was already sent).
        """
        try:
            self.sent_copy.save(message)
        except Exception as error:  # noqa: BLE001 - la copia es secundaria: se anota y se sigue
            return [f"no se ha guardado la copia en enviados: {type(error).__name__}: {error}"]
        return []
