"""Tests of the invoice sender configuration and connection checks (no real network)."""

import logging
from pathlib import Path

import pytest

from sender.checks.check import CheckRunner, CheckSkipped
from sender.checks.filesystem_check import FileCheck, FolderCheck
from sender.checks.imap_check import ImapCheck
from sender.checks.libreoffice_check import LibreOfficeCheck
from sender.checks.sample_email import SampleEmailCheck
from sender.checks.smtp_check import SmtpCheck, open_smtp
from sender.settings import SettingsError, load_settings

QUIET = logging.getLogger("invoice_sender_tests")
QUIET.addHandler(logging.NullHandler())
QUIET.propagate = False

BASE_ENV = {
    "DB_HOST": "localhost", "DB_NAME": "db", "DB_USER": "u", "DB_PASSWORD": "p",
    "PENDING_TO_SEND_FOLDER": "C:/pending", "PDF_OUTPUT_FOLDER": "C:/pdf",
    "SMTP_SERVER": "smtp.example.com", "SMTP_USER": "facturas@example.com", "SMTP_PASSWORD": "secret",
}


def settings_with(**changes):
    """
    Returns:
        Settings: Configuration from BASE_ENV with the given variables changed (None removes one).
    """
    env = dict(BASE_ENV)
    for name, value in changes.items():
        if value is None:
            env.pop(name, None)
        else:
            env[name] = value
    return load_settings(env)


class FakeSmtp:
    """Records the calls of an SMTP session."""

    def __init__(self):
        self.calls = []
        self.sent = []

    def noop(self):
        self.calls.append("noop")

    def quit(self):
        self.calls.append("quit")

    def send_message(self, message):
        self.sent.append(message)


class FakeImap:
    """IMAP session whose select answers the given status."""

    def __init__(self, status="OK"):
        self.status = status
        self.selected = None
        self.logged_out = False

    def select(self, folder, readonly=False):
        self.selected = (folder, readonly)
        return self.status, [b"0"]

    def logout(self):
        self.logged_out = True


# ---------------------------------------------------------------- configuración

def test_settings_defaults():
    settings = settings_with()
    assert settings.database.port == 5432
    assert settings.database.outgoing_invoices_table == "exchange.facturas_emitidas"
    assert (settings.smtp.security, settings.smtp.port) == ("starttls", 587)
    # Remitente por defecto: el usuario SMTP
    assert settings.smtp.sender == "facturas@example.com"
    assert settings.imap is None
    assert settings.libreoffice_path == "soffice"
    assert settings.invoice_template.name == "PLANTILLA_FACTURA_EMITIDA.xlsx"


def test_ssl_uses_port_465_by_default():
    assert settings_with(SMTP_SECURITY="SSL").smtp.port == 465


def test_imap_reuses_smtp_credentials():
    imap = settings_with(IMAP_SERVER="imap.example.com").imap
    assert (imap.port, imap.user, imap.password, imap.sent_folder) == (993, "facturas@example.com", "secret", "Sent")


def test_every_problem_is_reported_at_once():
    with pytest.raises(SettingsError) as error:
        settings_with(DB_HOST=None, SMTP_PASSWORD=None, SMTP_PORT="abc", SMTP_SECURITY="tls")
    message = str(error.value)
    for expected in ("DB_HOST", "SMTP_PASSWORD", "SMTP_PORT", "SMTP_SECURITY"):
        assert expected in message


def test_invalid_schema_and_timeout_are_rejected():
    with pytest.raises(SettingsError, match="DB_SCHEMA.*NETWORK_TIMEOUT_SECONDS"):
        settings_with(DB_SCHEMA="exchange;drop", NETWORK_TIMEOUT_SECONDS="0")


# ---------------------------------------------------------------- ejecución de comprobaciones

class Named:
    def __init__(self, name, outcome):
        self.name = name
        self.outcome = outcome

    def run(self):
        if isinstance(self.outcome, BaseException):
            raise self.outcome
        return self.outcome


def test_runner_continues_after_a_failure():
    results = CheckRunner([Named("A", RuntimeError("caída")), Named("B", CheckSkipped("no aplica")),
                           Named("C", "bien")], QUIET).run()
    assert [(r.name, r.status) for r in results] == [("A", "ERROR"), ("B", "OMITIDO"), ("C", "OK")]
    assert results[0].detail == "RuntimeError: caída"
    assert [r.failed for r in results] == [True, False, False]


# ---------------------------------------------------------------- SMTP / IMAP / correo de prueba

def test_smtp_check_logs_in_and_quits():
    session = FakeSmtp()
    detail = SmtpCheck(settings_with().smtp, 5, opener=lambda s, t: session).run()
    assert session.calls == ["noop", "quit"]
    assert "smtp.example.com:587 (starttls)" in detail


def test_open_smtp_negotiates_starttls(monkeypatch):
    events = []

    class Plain:
        def __init__(self, host, port, timeout):
            events.append(("connect", host, port))

        def starttls(self, context):
            events.append("starttls")

        def login(self, user, password):
            events.append(("login", user))

    monkeypatch.setattr("smtplib.SMTP", Plain)
    open_smtp(settings_with().smtp, 5)
    assert events == [("connect", "smtp.example.com", 587), "starttls", ("login", "facturas@example.com")]


def test_open_smtp_closes_the_connection_when_login_fails(monkeypatch):
    closed = []

    class Secure:
        def __init__(self, host, port, timeout, context):
            pass

        def login(self, user, password):
            raise PermissionError("535 credenciales")

        def close(self):
            closed.append(True)

    monkeypatch.setattr("smtplib.SMTP_SSL", Secure)
    with pytest.raises(PermissionError):
        open_smtp(settings_with(SMTP_SECURITY="ssl").smtp, 5)
    assert closed == [True]


def test_imap_check_is_skipped_without_server():
    with pytest.raises(CheckSkipped):
        ImapCheck(None, 5).run()


def test_imap_check_opens_the_sent_folder_read_only():
    session = FakeImap()
    settings = settings_with(IMAP_SERVER="imap.example.com", IMAP_SENT_FOLDER="Elementos enviados").imap
    detail = ImapCheck(settings, 5, opener=lambda s, t: session).run()
    assert session.selected == ('"Elementos enviados"', True)
    assert session.logged_out
    assert "Elementos enviados" in detail


def test_imap_check_fails_when_the_folder_does_not_exist():
    session = FakeImap(status="NO")
    settings = settings_with(IMAP_SERVER="imap.example.com").imap
    with pytest.raises(RuntimeError, match="Sent"):
        ImapCheck(settings, 5, opener=lambda s, t: session).run()
    assert session.logged_out


def test_sample_email_is_sent_from_the_configured_sender():
    session = FakeSmtp()
    settings = settings_with(MAIL_FROM="facturacion@example.com", MAIL_FROM_NAME="SALESLAND Facturación").smtp
    SampleEmailCheck(settings, "destino@example.com", 5, opener=lambda s, t: session).run()
    message = session.sent[0]
    assert message["To"] == "destino@example.com"
    assert "facturacion@example.com" in message["From"]
    assert session.calls == ["quit"]


# ---------------------------------------------------------------- carpetas, plantilla y LibreOffice

def test_folder_check(tmp_path: Path):
    assert "lectura y escritura" in FolderCheck("X", tmp_path, writable=True).run()
    assert list(tmp_path.iterdir()) == []  # el fichero de prueba se borra
    with pytest.raises(FileNotFoundError):
        FolderCheck("X", tmp_path / "no", writable=False).run()


def test_file_check(tmp_path: Path):
    template = tmp_path / "plantilla.xlsx"
    with pytest.raises(FileNotFoundError):
        FileCheck("INVOICE_TEMPLATE", template).run()
    template.write_bytes(b"x")
    assert FileCheck("INVOICE_TEMPLATE", template).run() == str(template)


class Completed:
    def __init__(self, returncode, stdout):
        self.returncode = returncode
        self.stdout = stdout


def test_libreoffice_check_reports_the_version():
    runner = lambda *a, **k: Completed(0, "LibreOffice 24.8.4.2 bb3cfa12\n")
    assert LibreOfficeCheck("soffice", 5, runner).run() == "LibreOffice 24.8.4.2 bb3cfa12"


def test_libreoffice_check_when_not_installed():
    def missing(*a, **k):
        raise FileNotFoundError("soffice")

    with pytest.raises(FileNotFoundError, match="LIBREOFFICE_PATH"):
        LibreOfficeCheck("soffice", 5, missing).run()
    with pytest.raises(RuntimeError, match="código 1"):
        LibreOfficeCheck("soffice", 5, lambda *a, **k: Completed(1, "")).run()
