"""
Outgoing invoices process: watches the input folder and, for every Excel that
arrives, publishes one Excel per invoice and its Kodak import XML in the folder
watched by the Kodak XML File Import.
"""

import time

from config.settings import load_settings
from logger.logger import InvoiceExcelLogger
from pipeline.folder_watcher import FolderWatcher
from pipeline.incoming_invoice_processor import IncomingInvoiceProcessor
from pipeline.invoice_pipeline import InvoicePipeline


def main() -> None:
    """Starts the folder watcher until the process is stopped (Ctrl+C)."""
    # Configura el log en consola y en logs/invoice_excel.log
    logger = InvoiceExcelLogger.get_logger("main")
    settings = load_settings()

    pipeline = InvoicePipeline(settings.kodak_import_folder)
    processor = IncomingInvoiceProcessor(settings.excel_input_folder, pipeline)
    watcher = FolderWatcher(settings.excel_input_folder, processor, settings.use_polling)

    logger.info("Carpeta de entrada: %s", settings.excel_input_folder)
    logger.info("Carpeta de importación de Kodak: %s", settings.kodak_import_folder)
    watcher.start()
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        logger.info("Deteniendo monitorización de facturas.")
    finally:
        watcher.stop()


if __name__ == "__main__":
    main()
