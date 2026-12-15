"""
Read access to facturas_emitidas.
"""

from __future__ import annotations

from sqlalchemy import text
from sqlalchemy.engine import Engine

from sender.invoices.outgoing_invoice import OutgoingInvoice

# Columnas leídas, en el orden de los campos de OutgoingInvoice
COLUMNS = (
    "id", "documento_id", "version", "referencia", "fecha_factura", "nombre_cliente", "original_filename",
    "email_envio", "path_adjunto", "iban", "vencimiento", "factoring",
    "base_imponible_total", "total_iva", "importe_total", "intentos_envio",
)


class OutgoingInvoiceRepository:
    """Queries the outgoing invoices table."""

    def __init__(self, engine: Engine, table: str):
        """
        Args:
            engine (Engine): SQLAlchemy engine.
            table (str): Qualified table name (e.g. exchange.facturas_emitidas).
        """
        self.engine = engine
        self.table = table

    def pending(self) -> list[OutgoingInvoice]:
        """
        Returns:
            list[OutgoingInvoice]: Invoices pending to be processed (not replaced), with or without e-mail,
                oldest first.
        """
        query = text(
            f"SELECT {', '.join(COLUMNS)} FROM {self.table} "
            "WHERE estado_envio = 'PENDIENTE' AND estado <> 'SUSTITUIDA' "
            "ORDER BY id"
        )
        with self.engine.connect() as connection:
            return [to_invoice(row) for row in connection.execute(query).mappings()]

    def mark_sent(self, invoice_id: int, pdf_path: str, message: str | None) -> None:
        """
        Args:
            invoice_id (int): Row id.
            pdf_path (str): Final path of the PDF sent.
            message (str | None): Remarks (e.g. the IMAP copy failed), None when everything went fine.
        """
        self._update(invoice_id, "ENVIADO", message, pdf_path)

    def mark_not_applicable(self, invoice_id: int, pdf_path: str, message: str | None) -> None:
        """
        Marks an invoice without e-mail address: its PDF was generated but it is not sent.

        Args:
            invoice_id (int): Row id.
            pdf_path (str): Path of the PDF in the output folder.
            message (str | None): Remarks, None when everything went fine.
        """
        self._update(invoice_id, "NO_APLICA", message, pdf_path)

    def mark_error(self, invoice_id: int, message: str) -> None:
        """
        Marks a failed invoice: it is not retried until someone sets it back to PENDIENTE
        (and intentos_envio to 0).

        Args:
            invoice_id (int): Row id.
            message (str): Reason.
        """
        self._update(invoice_id, "ERROR", message, None)

    def note_retry(self, invoice_id: int, message: str) -> None:
        """
        Records a temporary failure; the invoice stays PENDIENTE and is retried in the next round.

        Args:
            invoice_id (int): Row id.
            message (str): Reason.
        """
        self._update(invoice_id, "PENDIENTE", message, None)

    def _update(self, invoice_id: int, status: str, message: str | None, pdf_path: str | None) -> None:
        """Writes the send status of one row and counts the attempt (fecha_envio only when it is sent)."""
        query = text(
            f"UPDATE {self.table} SET estado_envio = :status, mensaje_envio = :message, "
            "intentos_envio = intentos_envio + 1, "
            "fecha_envio = CASE WHEN :status = 'ENVIADO' THEN now() ELSE fecha_envio END, "
            "ruta_pdf = coalesce(:pdf_path, ruta_pdf) "
            "WHERE id = :id"
        )
        # El mensaje se recorta a la longitud de la columna (VARCHAR(1000))
        with self.engine.begin() as connection:
            connection.execute(query, {"status": status, "message": message[:1000] if message else None,
                                       "pdf_path": pdf_path, "id": invoice_id})

    def find_by_document(self, documento_id: str) -> OutgoingInvoice | None:
        """
        Args:
            documento_id (str): Kodak document id.

        Returns:
            OutgoingInvoice | None: Latest version not replaced, or None when there is none.
        """
        query = text(
            f"SELECT {', '.join(COLUMNS)} FROM {self.table} "
            "WHERE documento_id = :documento_id AND estado <> 'SUSTITUIDA' "
            "ORDER BY version DESC LIMIT 1"
        )
        with self.engine.connect() as connection:
            row = connection.execute(query, {"documento_id": documento_id}).mappings().first()
        return None if row is None else to_invoice(row)


def to_invoice(row) -> OutgoingInvoice:
    """
    Args:
        row (Mapping): Row with every column of COLUMNS.

    Returns:
        OutgoingInvoice: Invoice with the text columns trimmed.
    """
    values = {column: row[column] for column in COLUMNS}
    values["intentos_envio"] = values["intentos_envio"] or 0
    for column in ("referencia", "nombre_cliente", "original_filename"):
        values[column] = (values[column] or "").strip()
    return OutgoingInvoice(**values)
