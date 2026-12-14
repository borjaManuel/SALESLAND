"""
IMAP connection, authentication and access to the sent folder.
"""

from __future__ import annotations

import imaplib
import ssl

from sender.checks.check import CheckSkipped
from sender.settings import ImapSettings


def open_imap(settings: ImapSettings, timeout_seconds: float) -> imaplib.IMAP4_SSL:
    """
    Returns:
        imaplib.IMAP4_SSL: Logged-in session over SSL (the caller must log out).
    """
    session = imaplib.IMAP4_SSL(settings.server, settings.port, ssl_context=ssl.create_default_context(),
                                timeout=timeout_seconds)
    try:
        session.login(settings.user, settings.password)
    except Exception:
        session.shutdown()
        raise
    return session


class ImapCheck:
    """Logs in and opens the sent folder read-only (where the copy of each e-mail will be saved)."""

    name = "IMAP"

    def __init__(self, settings: ImapSettings | None, timeout_seconds: float, opener=open_imap):
        """
        Args:
            settings (ImapSettings | None): IMAP configuration (None: not configured).
            timeout_seconds (float): Network timeout.
            opener: Opens the session (replaced in tests).
        """
        self.settings = settings
        self.timeout_seconds = timeout_seconds
        self.opener = opener

    def run(self) -> str:
        """
        Returns:
            str: Server, user and folder checked.

        Raises:
            CheckSkipped: When IMAP_SERVER is not configured.
        """
        if self.settings is None:
            raise CheckSkipped("IMAP_SERVER no configurado: no se guardará copia en enviados")
        session = self.opener(self.settings, self.timeout_seconds)
        try:
            # Las carpetas con espacios ("Elementos enviados") van entre comillas
            status, _ = session.select(f'"{self.settings.sent_folder}"', readonly=True)
            if status != "OK":
                raise RuntimeError(f"no se puede abrir la carpeta '{self.settings.sent_folder}'")
        finally:
            session.logout()
        return (f"{self.settings.server}:{self.settings.port}, autenticado como {self.settings.user}, "
                f"carpeta '{self.settings.sent_folder}' accesible")
