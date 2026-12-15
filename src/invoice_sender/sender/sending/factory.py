"""
Composition root of the sending service.
"""

from __future__ import annotations

import logging

from sqlalchemy.engine import Engine

from sender.assembly.factory import create_document_builder
from sender.invoices.repository import OutgoingInvoiceRepository
from sender.sending.file_archive import DatedFolderArchive, GroupedFolderArchive
from sender.sending.invoice_sending_service import InvoiceFolders, InvoiceSendingService
from sender.sending.mail_composer import InvoiceMailComposer
from sender.sending.mail_transport import ImapSentCopy, SmtpMailer
from sender.settings import Settings

# Subcarpeta de la carpeta de salida con los ficheros de las facturas que han fallado
ERROR_SUBFOLDER = "ERROR"


def create_sending_service(settings: Settings, engine: Engine, logger: logging.Logger) -> InvoiceSendingService:
    """
    Args:
        settings (Settings): Validated configuration.
        engine (Engine): Database engine.
        logger (logging.Logger): Logger.

    Returns:
        InvoiceSendingService: Service with its real collaborators.
    """
    timeout = settings.network_timeout_seconds
    folders = InvoiceFolders(
        output=DatedFolderArchive(settings.output_folder),
        processed=DatedFolderArchive(settings.processed_folder),
        errors=GroupedFolderArchive(settings.output_folder / ERROR_SUBFOLDER),
    )
    # Una factura que se vuelve a procesar (nueva versión, o ERROR vuelto a PENDIENTE) toma su Excel de captura
    # de donde quedó: PROCESADAS o la carpeta de error
    builder = create_document_builder(
        settings, source_fallback=lambda name: folders.processed.find(name) or folders.errors.find(name))
    return InvoiceSendingService(
        store=OutgoingInvoiceRepository(engine, settings.database.outgoing_invoices_table),
        builder=builder,
        composer=InvoiceMailComposer(settings.smtp, settings.mail),
        mailer=SmtpMailer(settings.smtp, timeout),
        sent_copy=ImapSentCopy(settings.imap, timeout),
        folders=folders,
        work_folder=settings.pdf_output_folder,
        logger=logger,
        max_attempts=settings.max_send_attempts,
    )
