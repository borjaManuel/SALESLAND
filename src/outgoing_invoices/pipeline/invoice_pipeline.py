"""
Full processing of one incoming workbook: split it into one Excel per invoice,
extract every invoice and publish each Excel with its Kodak import XML.
"""

from __future__ import annotations

import logging
import os
import shutil
import uuid
from dataclasses import dataclass
from pathlib import Path

from export.atomic_file import write_atomically
from export.kodak_values import money
from export.kodak_xml_builder import KodakXmlBuilder
from extraction.invoice_extractor import InvoiceExtractor
from extraction.model import ExtractedInvoice
from pipeline.published_names import KeepNames, PublishedNamer
from workbook.workbook_segmenter import WorkbookSegmenter

LOGGER = logging.getLogger("invoice_excel.pipeline")


@dataclass(frozen=True)
class PublishedInvoice:
    """An invoice ready for Kodak: its Excel, its import XML and what was extracted."""

    excel: Path
    xml: Path
    invoice: ExtractedInvoice


class InvoicePipeline:
    """
    Processes a workbook in a private staging folder and only publishes the
    results in the Kodak import folder when every invoice was extracted, so
    Kodak never sees half of a workbook.
    """

    STAGING_FOLDER = ".staging"

    def __init__(
        self,
        output_folder: Path,
        segmenter: WorkbookSegmenter | None = None,
        extractor: InvoiceExtractor | None = None,
        xml_builder: KodakXmlBuilder | None = None,
        namer: PublishedNamer | None = None,
    ) -> None:
        """
        Args:
            output_folder (Path): Folder watched by the Kodak XML File Import.
            segmenter (WorkbookSegmenter | None): Splits the workbook into invoices.
            extractor (InvoiceExtractor | None): Extracts each invoice.
            xml_builder (KodakXmlBuilder | None): Builds the Kodak import XML.
            namer (PublishedNamer | None): Names of the published invoices (default: unchanged).
        """
        self._output_folder = output_folder
        self._segmenter = segmenter or WorkbookSegmenter()
        self._extractor = extractor or InvoiceExtractor()
        self._xml_builder = xml_builder or KodakXmlBuilder()
        self._namer = namer or KeepNames()

    def process(self, source: Path, attachment: Path | None = None) -> list[PublishedInvoice]:
        """
        Args:
            source (Path): Incoming workbook (it is only read, never changed).
            attachment (Path | None): PDF attached to the e-mail of every invoice of
                the workbook (sent as PathAdjunto), if any.

        Returns:
            list[PublishedInvoice]: The invoices published, in sheet order.

        Raises:
            NoInvoiceSheetError: When no worksheet holds an invoice.
            FileExistsError: When an Excel or XML with the same name is already
                waiting in the output folder (nothing is published).
        """
        # Carpeta de trabajo propia: Kodak solo vigila los .xml de la carpeta de salida
        staging = self._output_folder / self.STAGING_FOLDER / f"{source.stem}_{uuid.uuid4().hex[:8]}"
        try:
            prepared = []
            documents = self._segmenter.segment(source, staging)
            names = self._namer.names([document.path for document in documents])
            for document, name in zip(documents, names):
                # El nombre publicado (Excel, XML, lote y OriginalFilename) se fija antes de generar el XML
                path = document.path.rename(document.path.with_name(name)) if name != document.path.name else document.path
                invoice = self._extractor.extract(path, document.sheet_name)
                xml = self._xml_builder.build(invoice, path.name, path.stem, attachment)
                prepared.append((path, xml, invoice))

            self._check_free_names([path for path, _, _ in prepared])
            return [self._publish(path, xml, invoice) for path, xml, invoice in prepared]
        finally:
            shutil.rmtree(staging, ignore_errors=True)

    def _check_free_names(self, excel_files: list[Path]) -> None:
        """
        Raises:
            FileExistsError: When any Excel or XML to publish already exists.
        """
        taken = [
            str(target)
            for path in excel_files
            for target in (self._output_folder / path.name, self._output_folder / f"{path.stem}.xml")
            if target.exists()
        ]
        if taken:
            raise FileExistsError(f"Files already waiting for Kodak: {', '.join(taken)}")

    def _publish(self, excel: Path, xml: bytes, invoice: ExtractedInvoice) -> PublishedInvoice:
        """
        Moves the Excel to the output folder and then writes its XML: the XML is
        always the last file, so Kodak never reads an XML whose Excel is missing.
        """
        excel_target = self._output_folder / excel.name
        os.replace(excel, excel_target)
        xml_target = write_atomically(self._output_folder / f"{excel.stem}.xml", xml)
        LOGGER.info(
            "Publicado %s (hoja '%s'): factura=%s cliente=%s CIF=%s total=%s líneas=%s reparto=%s",
            excel_target.name,
            invoice.sheet_name,
            invoice.invoice_number.value,
            invoice.client.value,
            invoice.tax_id.value,
            money(invoice.total.value),
            len(invoice.lines),
            len(invoice.distribution),
        )
        return PublishedInvoice(excel_target, xml_target, invoice)
