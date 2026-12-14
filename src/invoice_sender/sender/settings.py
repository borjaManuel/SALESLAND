"""
Configuration of the invoice sender, read from src/invoice_sender/.env.
"""

from __future__ import annotations

import os
import re
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

from sender.paths import DEFAULT_TEMPLATE, SERVICE_DIR

# Cifrados SMTP admitidos: ssl (puerto 465), starttls (puerto 587) o none (sin cifrar, solo pruebas)
SMTP_SECURITY_MODES = ("ssl", "starttls", "none")


@dataclass(frozen=True)
class DatabaseSettings:
    """PostgreSQL connection (same database as the database_loader)."""

    host: str
    port: int
    name: str
    user: str
    password: str
    schema: str

    @property
    def outgoing_invoices_table(self) -> str:
        """
        Returns:
            str: Qualified name of the outgoing invoices table (e.g. "exchange.facturas_emitidas").
        """
        return f"{self.schema}.facturas_emitidas"


@dataclass(frozen=True)
class SmtpSettings:
    """SMTP server used to send the invoices."""

    server: str
    port: int
    security: str
    user: str
    password: str
    sender: str
    sender_name: str


@dataclass(frozen=True)
class ImapSettings:
    """IMAP server used to keep a copy of every sent e-mail in the sent folder."""

    server: str
    port: int
    user: str
    password: str
    sent_folder: str


@dataclass(frozen=True)
class Settings:
    """Whole configuration of the service."""

    database: DatabaseSettings
    smtp: SmtpSettings
    # None: no se guarda copia en el buzón (IMAP_SERVER vacío)
    imap: ImapSettings | None
    pending_to_send_folder: Path
    pdf_output_folder: Path
    invoice_template: Path
    libreoffice_path: str
    network_timeout_seconds: float


class SettingsError(RuntimeError):
    """The configuration is missing or not valid (message in Spanish, shown to the operator)."""


class _Env:
    """Typed access to the environment variables, collecting every problem before failing."""

    def __init__(self, values: Mapping[str, str]):
        """
        Args:
            values (Mapping[str, str]): Environment variables.
        """
        self.values = values
        self.problems: list[str] = []

    def text(self, name: str, default: str | None = None) -> str:
        """
        Returns:
            str: Trimmed value; the default (or "" with a recorded problem) when it is missing.
        """
        value = (self.values.get(name) or "").strip()
        if value:
            return value
        if default is None:
            self.problems.append(f"falta la variable {name}")
            return ""
        return default

    def integer(self, name: str, default: int | None = None) -> int:
        """
        Returns:
            int: Positive integer value (0 with a recorded problem when it is not valid).
        """
        raw = self.text(name, None if default is None else str(default))
        if not raw:
            return 0
        if not raw.isdigit() or int(raw) <= 0:
            self.problems.append(f"{name} debe ser un número entero positivo: {raw}")
            return 0
        return int(raw)

    def positive(self, name: str, default: float) -> float:
        """
        Returns:
            float: Positive number (the default with a recorded problem when it is not valid).
        """
        raw = self.text(name, str(default))
        try:
            value = float(raw)
        except ValueError:
            value = -1
        if value <= 0:
            self.problems.append(f"{name} debe ser un número positivo: {raw}")
            return default
        return value


def load_settings(environ: Mapping[str, str] | None = None) -> Settings:
    """
    Loads and validates the configuration.

    Args:
        environ (Mapping[str, str] | None): Variables to use; by default src/invoice_sender/.env
            loaded over the process environment.

    Returns:
        Settings: Validated configuration.

    Raises:
        SettingsError: With every problem found, so the operator can fix them all at once.
    """
    if environ is None:
        load_dotenv(SERVICE_DIR / ".env")
        environ = os.environ
    env = _Env(environ)

    schema = env.text("DB_SCHEMA", "exchange")
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", schema):
        env.problems.append(f"DB_SCHEMA no es un nombre de esquema válido: {schema}")
    database = DatabaseSettings(
        host=env.text("DB_HOST"),
        port=env.integer("DB_PORT", 5432),
        name=env.text("DB_NAME"),
        user=env.text("DB_USER"),
        password=env.text("DB_PASSWORD"),
        schema=schema,
    )

    security = env.text("SMTP_SECURITY", "starttls").lower()
    if security not in SMTP_SECURITY_MODES:
        env.problems.append(f"SMTP_SECURITY debe ser uno de {', '.join(SMTP_SECURITY_MODES)}: {security}")
    smtp_user = env.text("SMTP_USER")
    smtp = SmtpSettings(
        server=env.text("SMTP_SERVER"),
        port=env.integer("SMTP_PORT", 465 if security == "ssl" else 587),
        security=security,
        user=smtp_user,
        password=env.text("SMTP_PASSWORD"),
        # Remitente: por defecto el propio usuario SMTP
        sender=env.text("MAIL_FROM", smtp_user or ""),
        sender_name=env.text("MAIL_FROM_NAME", ""),
    )

    imap = None
    if env.text("IMAP_SERVER", ""):
        imap = ImapSettings(
            server=env.text("IMAP_SERVER"),
            port=env.integer("IMAP_PORT", 993),
            # Por defecto, las mismas credenciales que el SMTP
            user=env.text("IMAP_USER", smtp.user),
            password=env.text("IMAP_PASSWORD", smtp.password),
            sent_folder=env.text("IMAP_SENT_FOLDER", "Sent"),
        )

    settings = Settings(
        database=database,
        smtp=smtp,
        imap=imap,
        pending_to_send_folder=Path(env.text("PENDING_TO_SEND_FOLDER")),
        pdf_output_folder=Path(env.text("PDF_OUTPUT_FOLDER")),
        invoice_template=Path(env.text("INVOICE_TEMPLATE", str(DEFAULT_TEMPLATE))),
        libreoffice_path=env.text("LIBREOFFICE_PATH", "soffice"),
        network_timeout_seconds=env.positive("NETWORK_TIMEOUT_SECONDS", 20.0),
    )
    if env.problems:
        raise SettingsError("Configuración no válida: " + "; ".join(env.problems))
    return settings
