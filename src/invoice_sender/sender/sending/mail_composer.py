"""
E-mail that carries an outgoing invoice.
"""

from __future__ import annotations

import mimetypes
import re
from collections.abc import Sequence
from email.message import EmailMessage
from email.utils import formataddr, make_msgid
from pathlib import Path

from sender.invoices.outgoing_invoice import OutgoingInvoice
from sender.settings import MailSettings, SmtpSettings

# Separadores admitidos entre varias direcciones del campo EmailEnvio
ADDRESS_SEPARATORS = re.compile(r"[;,\s]+")
ADDRESS = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class InvalidRecipientError(ValueError):
    """The e-mail address of the invoice is not valid (permanent error)."""


def parse_recipients(email_envio: str | None) -> list[str]:
    """
    Args:
        email_envio (str | None): One or more addresses separated by ";", "," or spaces.

    Returns:
        list[str]: Addresses, without duplicates and in their order.

    Raises:
        InvalidRecipientError: When there is no address or one of them is not valid.
    """
    addresses = list(dict.fromkeys(part for part in ADDRESS_SEPARATORS.split(email_envio or "") if part))
    if not addresses:
        raise InvalidRecipientError("la factura no tiene dirección de correo")
    invalid = [address for address in addresses if not ADDRESS.match(address)]
    if invalid:
        raise InvalidRecipientError(f"dirección de correo no válida: {', '.join(invalid)}")
    return addresses


class _Fields(dict):
    """Values of the subject and body; an unknown {field} is kept as it is."""

    def __missing__(self, key: str) -> str:
        return "{" + key + "}"


class InvoiceMailComposer:
    """Builds the e-mail of an invoice with its PDF (and the Kodak attachment, if any)."""

    def __init__(self, smtp: SmtpSettings, mail: MailSettings):
        """
        Args:
            smtp (SmtpSettings): Sender address and name.
            mail (MailSettings): Subject and body templates.
        """
        self.smtp = smtp
        self.mail = mail

    def compose(self, invoice: OutgoingInvoice, attachments: Sequence[Path]) -> EmailMessage:
        """
        Args:
            invoice (OutgoingInvoice): Invoice.
            attachments (Sequence[Path]): Files to attach (the PDF first).

        Returns:
            EmailMessage: E-mail ready to be sent.
        """
        fields = _Fields(
            referencia=invoice.referencia,
            cliente=invoice.nombre_cliente,
            fecha_factura=invoice.fecha_factura.strftime("%d/%m/%Y") if invoice.fecha_factura else "",
        )
        message = EmailMessage()
        message["From"] = formataddr((self.smtp.sender_name, self.smtp.sender))
        message["To"] = ", ".join(parse_recipients(invoice.email_envio))
        message["Subject"] = self.mail.subject.format_map(fields)
        message["Message-ID"] = make_msgid()
        message.set_content(self.mail.body.format_map(fields))
        for attachment in attachments:
            mime, _ = mimetypes.guess_type(attachment.name)
            maintype, subtype = (mime or "application/octet-stream").split("/", 1)
            message.add_attachment(attachment.read_bytes(), maintype=maintype, subtype=subtype,
                                   filename=attachment.name)
        return message
