"""
Names of the files produced for an outgoing invoice.
"""

from __future__ import annotations

import re

from sender.invoices.outgoing_invoice import OutgoingInvoice

# Caracteres no permitidos en nombres de fichero de Windows
INVALID_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')

MAX_LENGTH = 150


def invoice_base_name(invoice: OutgoingInvoice) -> str:
    """
    Args:
        invoice (OutgoingInvoice): Invoice.

    Returns:
        str: "<Referencia> - <Cliente>" valid as a Windows file name (without extension).
    """
    name = f"{invoice.referencia} - {invoice.nombre_cliente}" if invoice.nombre_cliente else invoice.referencia
    name = re.sub(r"\s+", " ", INVALID_CHARS.sub(" ", name)).strip()
    # Windows no admite nombres terminados en punto o espacio
    return name[:MAX_LENGTH].rstrip(". ") or invoice.documento_id
