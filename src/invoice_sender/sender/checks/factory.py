"""
Composition root of the checks.
"""

from __future__ import annotations

from sender.checks.check import Check
from sender.checks.database_check import DatabaseCheck, create_database_engine
from sender.checks.filesystem_check import FileCheck, FolderCheck
from sender.checks.imap_check import ImapCheck
from sender.checks.libreoffice_check import LibreOfficeCheck
from sender.checks.smtp_check import SmtpCheck
from sender.checks.sample_email import SampleEmailCheck
from sender.settings import Settings


def build_checks(settings: Settings, test_recipient: str | None = None) -> list[Check]:
    """
    Args:
        settings (Settings): Validated configuration.
        test_recipient (str | None): Address for an optional test e-mail.

    Returns:
        list[Check]: Checks in execution order (local first, then network).
    """
    timeout = settings.network_timeout_seconds
    checks: list[Check] = [
        FolderCheck("PENDING_TO_SEND_FOLDER", settings.pending_to_send_folder, writable=True),
        FolderCheck("PDF_OUTPUT_FOLDER", settings.pdf_output_folder, writable=True),
        FileCheck("INVOICE_TEMPLATE", settings.invoice_template),
        LibreOfficeCheck(settings.libreoffice_path, timeout),
        DatabaseCheck(settings.database, lambda: create_database_engine(settings.database, timeout)),
        SmtpCheck(settings.smtp, timeout),
        ImapCheck(settings.imap, timeout),
    ]
    if test_recipient:
        checks.append(SampleEmailCheck(settings.smtp, test_recipient, timeout))
    return checks
