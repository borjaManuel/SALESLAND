"""
Builds the Kodak Info Input import XML of an extracted invoice: one batch with
one document, its index field values, the REPARTO properties and the Excel page.
"""

from __future__ import annotations

import uuid
from xml.etree import ElementTree

from extraction.model import ExtractedInvoice
from export.kodak_job import (
    MULTI_VALUE_SEPARATOR,
    OUTGOING_INVOICES_JOB,
    PEP_AMOUNT_PROPERTY,
    PEP_PROPERTY,
    KodakJob,
)
from export.kodak_values import flag, kodak_date, money, text

NAMESPACE = "http://imagetrust.com/xmlschema/v1.0"
SCHEMA_VERSION = "1.0"


def _tag(name: str) -> str:
    """
    Returns:
        str: The element name qualified with the Kodak namespace.
    """
    return f"{{{NAMESPACE}}}{name}"


class KodakXmlBuilder:
    """Turns an ExtractedInvoice into the XML read by the Kodak XML File Import."""

    def __init__(self, job: KodakJob = OUTGOING_INVOICES_JOB) -> None:
        """
        Args:
            job (KodakJob): Job, document class and fields to fill.
        """
        self._job = job
        # El prefijo "tc" es el que usan los XML de Kodak
        ElementTree.register_namespace("tc", NAMESPACE)

    def build(self, invoice: ExtractedInvoice, page_file_name: str, batch_name: str) -> bytes:
        """
        Args:
            invoice (ExtractedInvoice): Extracted invoice.
            page_file_name (str): Name of the Excel file, next to the XML (e.g. "RETOCADO.xlsx").
            batch_name (str): Name of the Kodak batch.

        Returns:
            bytes: UTF-8 XML document. Fields without value are not sent, so Kodak
            leaves them empty.
        """
        root = ElementTree.Element(_tag("ImageTrust"), {"version": SCHEMA_VERSION})
        self._add_definitions(root)

        batch = ElementTree.SubElement(root, _tag("Batch"), {"jobName": self._job.job_name, "name": batch_name})
        document = ElementTree.SubElement(batch, _tag("Document"), {"formTypeName": self._job.form_type})

        for name, value in self._field_values(invoice, page_file_name).items():
            if value is not None:
                ElementTree.SubElement(document, _tag("FieldValue"), {"fieldName": name, "value": value})

        for name, value in self._properties(invoice).items():
            ElementTree.SubElement(document, _tag("Property"), {"name": name, "value": value})

        # eDoc="false": Kodak rasteriza el Excel al importarlo y lo muestra como imagen
        ElementTree.SubElement(
            document,
            _tag("Page"),
            {"uuid": str(uuid.uuid4()), "fileName": page_file_name, "eDoc": "false"},
        )

        ElementTree.indent(root, space="  ")
        return ElementTree.tostring(root, encoding="UTF-8", xml_declaration=True)

    def _add_definitions(self, root: ElementTree.Element) -> None:
        """
        Adds the field types, the document class (only the fields sent) and the job.
        """
        for field_type in self._job.field_types:
            attributes = {
                "name": field_type.name,
                "dataType": field_type.data_type,
                "length": str(field_type.length),
                "list": "false",
            }
            if field_type.date_time_pattern:
                attributes["dateTimePattern"] = field_type.date_time_pattern
            ElementTree.SubElement(root, _tag("FieldType"), attributes)

        document_class = ElementTree.SubElement(root, _tag("DocumentClass"), {"name": self._job.document_class})
        for name, type_name in self._job.fields.items():
            ElementTree.SubElement(document_class, _tag("Field"), {"name": name, "fieldTypeName": type_name})
        ElementTree.SubElement(document_class, _tag("FormType"), {"name": self._job.form_type})

        job = ElementTree.SubElement(
            root,
            _tag("Job"),
            {"name": self._job.job_name, "useFolderLevel": "false", "supportEDocs": "true"},
        )
        ElementTree.SubElement(job, _tag("DocumentClassRef"), {"name": self._job.document_class})

    @staticmethod
    def _field_values(invoice: ExtractedInvoice, page_file_name: str) -> dict[str, str | None]:
        """
        Returns:
            dict[str, str | None]: Job field -> value to send (None = not sent).
        """
        # La referencia es el nombre del Excel sin extensión (la página rasterizada lo pierde)
        reference = page_file_name.rsplit(".", 1)[0]
        return {
            "Referencia": reference,
            "FechaFactura": kodak_date(invoice.invoice_date.value),
            "AutoFactura": flag(bool(invoice.is_self_billing.value)),
            "Nombre_Cliente": text(invoice.client.value),
            "CIF_Cliente": text(invoice.tax_id.value),
            "ImporteTotal": money(invoice.total.value),
            "BaseImponibleTotal": money(invoice.subtotal.value),
            # Varias direcciones van separadas por ";"
            "Email_Envio": text(invoice.email.value),
        }

    @staticmethod
    def _properties(invoice: ExtractedInvoice) -> dict[str, str]:
        """
        Returns:
            dict[str, str]: REPARTO as "multi" properties, or nothing when there is none.
        """
        if not invoice.distribution:
            return {}
        return {
            PEP_PROPERTY: MULTI_VALUE_SEPARATOR.join(line.pep.value or "" for line in invoice.distribution),
            PEP_AMOUNT_PROPERTY: MULTI_VALUE_SEPARATOR.join(
                money(line.amount.value) or "" for line in invoice.distribution
            ),
        }
