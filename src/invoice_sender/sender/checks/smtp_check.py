"""
SMTP connection, encryption and authentication (no e-mail is sent).
"""

from __future__ import annotations

import smtplib
import ssl

from sender.settings import SmtpSettings


def open_smtp(settings: SmtpSettings, timeout_seconds: float) -> smtplib.SMTP:
    """
    Opens an authenticated SMTP session with the configured encryption.

    Args:
        settings (SmtpSettings): SMTP configuration.
        timeout_seconds (float): Network timeout.

    Returns:
        smtplib.SMTP: Logged-in session (the caller must quit it).
    """
    context = ssl.create_default_context()
    if settings.security == "ssl":
        session = smtplib.SMTP_SSL(settings.server, settings.port, timeout=timeout_seconds, context=context)
    else:
        session = smtplib.SMTP(settings.server, settings.port, timeout=timeout_seconds)
        if settings.security == "starttls":
            session.starttls(context=context)
    try:
        session.login(settings.user, settings.password)
    except Exception:
        # Si falla el login no queda la conexión abierta
        session.close()
        raise
    return session


class SmtpCheck:
    """Connects to the SMTP server, negotiates the encryption and logs in."""

    name = "SMTP"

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

    def run(self) -> str:
        """
        Returns:
            str: Server, encryption and user checked.
        """
        session = self.opener(self.settings, self.timeout_seconds)
        try:
            session.noop()
        finally:
            session.quit()
        return (f"{self.settings.server}:{self.settings.port} ({self.settings.security}), "
                f"autenticado como {self.settings.user}")
