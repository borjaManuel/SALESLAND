"""
Outgoing invoices sender.

    uv run src/invoice_sender/main.py --check
    uv run src/invoice_sender/main.py --check --send-test-email destinatario@dominio.com
"""

import argparse
import sys

from sender.checks.check import CheckRunner
from sender.checks.factory import build_checks
from sender.logger import Logger
from sender.settings import SettingsError, load_settings

LOGGER = Logger.get_logger(__name__)


def main() -> int:
    """
    Returns:
        int: Exit code (0 = everything OK, 1 = configuration or check errors).
    """
    parser = argparse.ArgumentParser(description="Envío de facturas emitidas")
    parser.add_argument("--check", action="store_true",
                        help="Comprueba configuración, carpetas, LibreOffice, PostgreSQL, SMTP e IMAP")
    parser.add_argument("--send-test-email", metavar="DIRECCION",
                        help="Con --check: envía además un correo de prueba a esa dirección")
    args = parser.parse_args()

    if args.send_test_email and not args.check:
        parser.error("--send-test-email solo se puede usar junto con --check")
    if not args.check:
        # El proceso de generación y envío se añadirá en el siguiente paso
        LOGGER.error("Por ahora solo está disponible la comprobación: usa --check")
        return 1

    LOGGER.info("Comprobando configuración...")
    try:
        settings = load_settings()
    except SettingsError as error:
        LOGGER.error("✗ %s", error)
        return 1
    LOGGER.info("✓ Configuración cargada")
    results = CheckRunner(build_checks(settings, args.send_test_email), LOGGER).run()
    return 1 if any(result.failed for result in results) else 0


if __name__ == "__main__":
    sys.exit(main())
