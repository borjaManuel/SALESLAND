"""
Classification of the failures of a send: temporary (retried) or permanent (marked as ERROR).
"""

from __future__ import annotations

import smtplib

from sender.assembly.source_layout import LayoutError
from sender.conversion.pdf_converter import PdfConversionError
from sender.excel.session import ExcelTimeoutError, ExcelUnavailableError
from sender.sending.mail_composer import InvalidRecipientError

# Fallos que dependen del contenido de la factura: reintentar no los arregla
PERMANENT = (LayoutError, InvalidRecipientError, FileNotFoundError, PdfConversionError,
             smtplib.SMTPRecipientsRefused, smtplib.SMTPSenderRefused, smtplib.SMTPDataError)

# Fallos del entorno (red, servidor de correo, Excel ocupado, fichero bloqueado): se reintentan
TEMPORARY = (ExcelTimeoutError, ExcelUnavailableError, PermissionError, ConnectionError, TimeoutError,
             smtplib.SMTPServerDisconnected, smtplib.SMTPConnectError, smtplib.SMTPAuthenticationError,
             OSError)


def is_temporary(error: BaseException) -> bool:
    """
    Args:
        error (BaseException): Failure of a send.

    Returns:
        bool: True when it is worth retrying it later (the invoice stays PENDIENTE).
    """
    if isinstance(error, smtplib.SMTPResponseException) and 400 <= error.smtp_code < 500:
        # Respuestas 4xx del servidor SMTP: error transitorio
        return True
    if isinstance(error, PERMANENT):
        return False
    return isinstance(error, TEMPORARY)
