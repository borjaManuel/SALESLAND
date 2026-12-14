"""
Optional test e-mail sent with `main.py --check --send-test-email <address>`.
"""

from __future__ import annotations

from email.message import EmailMessage
from email.utils import formataddr, make_msgid

from sender.checks.smtp_check import open_smtp
from sender.settings import SmtpSettings


class SampleEmailCheck:
    """Sends a short test e-mail to a given address with the configured SMTP account."""

    name = "Correo de prueba"

    def __init__(self, settings: SmtpSettings, recipient: str, timeout_seconds: float, opener=open_smtp):
        """
        Args:
            settings (SmtpSettings): SMTP configuration.
            recipient (str): Address that receives the test e-mail.
            timeout_seconds (float): Network timeout.
            opener: Opens the SMTP session (replaced in tests).
        """
        self.settings = settings
        self.recipient = recipient
        self.timeout_seconds = timeout_seconds
        self.opener = opener

    def build(self) -> EmailMessage:
        """
        Returns:
            EmailMessage: Test e-mail.
        """
        message = EmailMessage()
        message["From"] = formataddr((self.settings.sender_name, self.settings.sender))
        message["To"] = self.recipient
        message["Subject"] = "SALESLAND - prueba de envío de facturas emitidas"
        message["Message-ID"] = make_msgid()
        message.set_content("Correo de prueba del proceso de envío de facturas emitidas. No es necesario responder.")
        return message

    def run(self) -> str:
        """
        Returns:
            str: Recipient of the test e-mail.
        """
        session = self.opener(self.settings, self.timeout_seconds)
        try:
            session.send_message(self.build())
        finally:
            session.quit()
        return f"enviado a {self.recipient} desde {self.settings.sender}"
