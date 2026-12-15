"""
Outgoing invoices sender.

    uv run src/invoice_sender/main.py              (servicio continuo: revisa la base de datos cada POLL_SECONDS)
    uv run src/invoice_sender/main.py --once       (una sola ronda)
    uv run src/invoice_sender/main.py --check
    uv run src/invoice_sender/main.py --check --send-test-email destinatario@dominio.com
    uv run src/invoice_sender/main.py --preview DOCUMENTO_ID
"""

import argparse
import sys

from sender.assembly.factory import create_document_builder
from sender.checks.check import CheckRunner
from sender.checks.database_check import create_database_engine
from sender.checks.factory import build_checks
from sender.logger import Logger
from sender.invoices.repository import OutgoingInvoiceRepository
from sender.sending.factory import create_sending_service
from sender.sending.service_loop import ServiceLoop
from sender.settings import Settings, SettingsError, load_settings

LOGGER = Logger.get_logger(__name__)


def main() -> int:
    """
    Returns:
        int: Exit code (0 = everything OK, 1 = configuration or check errors).
    """
    parser = argparse.ArgumentParser(description="Envío de facturas emitidas")
    parser.add_argument("--check", action="store_true",
                        help="Comprueba configuración, carpetas, conversión a PDF, PostgreSQL, SMTP e IMAP")
    parser.add_argument("--send-test-email", metavar="DIRECCION",
                        help="Con --check: envía además un correo de prueba a esa dirección")
    parser.add_argument("--once", action="store_true",
                        help="Procesa las facturas pendientes una sola vez y termina")
    parser.add_argument("--preview", metavar="DOCUMENTO_ID",
                        help="Genera el Excel montado y el PDF de una factura en PDF_OUTPUT_FOLDER, sin enviar "
                             "ni modificar la base de datos")
    args = parser.parse_args()

    if args.send_test_email and not args.check:
        parser.error("--send-test-email solo se puede usar junto con --check")
    if sum(bool(option) for option in (args.check, args.preview, args.once)) > 1:
        parser.error("--check, --preview y --once no se pueden combinar")

    LOGGER.info("Comprobando configuración...")
    try:
        settings = load_settings()
    except SettingsError as error:
        LOGGER.error("✗ %s", error)
        return 1
    LOGGER.info("✓ Configuración cargada")
    if args.preview:
        return preview(settings, args.preview)
    if args.check:
        results = CheckRunner(build_checks(settings, args.send_test_email), LOGGER).run()
        return 1 if any(result.failed for result in results) else 0
    return send(settings, once=args.once)


def send(settings: Settings, once: bool) -> int:
    """
    Processes the pending invoices: one round (--once) or continuously every POLL_SECONDS.

    Args:
        settings (Settings): Validated configuration.
        once (bool): Run a single round.

    Returns:
        int: Exit code (0; the failures of each invoice are recorded in facturas_emitidas and in the log).
    """
    engine = create_database_engine(settings.database, settings.network_timeout_seconds)
    service = create_sending_service(settings, engine, LOGGER)
    if once:
        LOGGER.info("Proceso de facturas emitidas: una ronda")
    else:
        LOGGER.info("Servicio de facturas emitidas iniciado (cada %g s). Ctrl+C para detener.",
                    settings.poll_seconds)
    try:
        ServiceLoop(service.run_once, settings.poll_seconds, LOGGER).run(rounds=1 if once else None)
    except KeyboardInterrupt:
        LOGGER.info("Servicio detenido.")
    finally:
        engine.dispose()
    return 0


def preview(settings: Settings, documento_id: str) -> int:
    """
    Builds the assembled workbook and the PDF of one invoice into PDF_OUTPUT_FOLDER (nothing is sent).

    Args:
        settings (Settings): Validated configuration.
        documento_id (str): Kodak document id of the invoice.

    Returns:
        int: Exit code (0 = files built).
    """
    engine = create_database_engine(settings.database, settings.network_timeout_seconds)
    try:
        invoice = OutgoingInvoiceRepository(engine, settings.database.outgoing_invoices_table) \
            .find_by_document(documento_id)
    finally:
        engine.dispose()
    if invoice is None:
        LOGGER.error("✗ No hay ninguna factura %s (que no esté SUSTITUIDA)", documento_id)
        return 1
    try:
        documents = create_document_builder(settings).build(invoice, settings.pdf_output_folder)
    except Exception as error:  # noqa: BLE001 - se informa cualquier fallo del montaje o la conversión
        LOGGER.error("✗ %s: %s: %s", documento_id, type(error).__name__, error)
        return 1
    for warning in documents.warnings:
        LOGGER.warning("! %s: %s", documento_id, warning)
    LOGGER.info("✓ %s (%s): %s", documento_id, invoice.referencia, documents.source.name)
    LOGGER.info("  Excel montado: %s", documents.workbook)
    LOGGER.info("  PDF: %s", documents.pdf)
    return 0


if __name__ == "__main__":
    sys.exit(main())
