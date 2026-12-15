"""
Outgoing invoice data needed to build and send its PDF.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal


@dataclass(frozen=True)
class OutgoingInvoice:
    """One row of facturas_emitidas (only the columns used by the sender)."""

    id: int
    documento_id: str
    version: int
    referencia: str
    fecha_factura: date | None
    nombre_cliente: str
    original_filename: str
    email_envio: str | None
    path_adjunto: str | None
    iban: str | None
    vencimiento: str | None
    factoring: str | None
    # Importes tal como los exporta Kodak (la base de una Factura llega en negativo)
    base_imponible_total: Decimal | None
    total_iva: Decimal | None
    importe_total: Decimal | None
    # Intentos de envío ya realizados
    intentos_envio: int = 0
