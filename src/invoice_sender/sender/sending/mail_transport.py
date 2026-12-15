"""
Delivery of the e-mail (SMTP) and copy in the sent folder of the mailbox (IMAP).
"""

from __future__ import annotations

import imaplib
import time
from email.message import EmailMessage

from sender.checks.imap_check import open_imap
from sender.checks.smtp_check import open_smtp
from sender.settings import ImapSettings, SmtpSettings


class SmtpMailer:
    """Sends an e-mail through the configured SMTP account (one connection per e-mail)."""

    def __init__(self, settings: SmtpSettings, timeout_seconds: float, opener=open_smtp):
        """
        Args:
            settings (SmtpSettings): SMTP configuration.
            timeout_seconds (float): Network timeout.
            opener: Opens the session (replaced in tests).
        """
        self.settings = settings
        self.timeout_seconds = timeout_seconds
        self.opener = opener

    def send(self, message: EmailMessage) -> list[str]:
        """
        Args:
            message (EmailMessage): E-mail to send.

        Returns:
            list[str]: Recipients refused by the server (the rest received it).

        Raises:
            smtplib.SMTPException / OSError: When nobody received it.
        """
        session = self.opener(self.settings, self.timeout_seconds)
        try:
            refused = session.send_message(message)
        finally:
            session.quit()
        return sorted(refused or {})


class ImapSentCopy:
    """Saves a copy of each sent e-mail in the sent folder of the mailbox (when IMAP is configured)."""

    def __init__(self, settings: ImapSettings | None, timeout_seconds: float, opener=open_imap):
        """
        Args:
            settings (ImapSettings | None): IMAP configuration (None: no copy is saved).
            timeout_seconds (float): Network timeout.
            opener: Opens the session (replaced in tests).
        """
        self.settings = settings
        self.timeout_seconds = timeout_seconds
        self.opener = opener

    def save(self, message: EmailMessage) -> bool:
        """
        Args:
            message (EmailMessage): E-mail already sent.

        Returns:
            bool: True when the copy was saved, False when IMAP is not configured.

        Raises:
            RuntimeError: When the server rejects the copy.
        """
        if self.settings is None:
            return False
        session = self.opener(self.settings, self.timeout_seconds)
        try:
            # Se guarda como leído y con la fecha actual
            status, detail = session.append(f'"{self.settings.sent_folder}"', "\\Seen",
                                            imaplib.Time2Internaldate(time.time()), message.as_bytes())
        finally:
            session.logout()
        if status != "OK":
            raise RuntimeError(f"el servidor IMAP no ha guardado la copia: {detail}")
        return True
