import os
from dataclasses import dataclass
from pathlib import Path

from config.paths import SRC_DIR
from dotenv import load_dotenv

load_dotenv(SRC_DIR / "outgoing_invoices" / ".env")

# Valores que activan el sondeo de la carpeta (útil en carpetas de red)
_TRUE_VALUES = {"1", "true", "yes", "si", "sí"}

# Segundos sin cambios para dar por completa una subcarpeta si no se indica otro valor
DEFAULT_SUBMISSION_QUIET_SECONDS = 10.0


@dataclass(frozen=True)
class Settings:
    """Configuration of the outgoing invoices process."""

    excel_input_folder: Path
    kodak_import_folder: Path
    attachments_folder: Path
    use_polling: bool = False
    submission_quiet_seconds: float = DEFAULT_SUBMISSION_QUIET_SECONDS


def load_settings() -> Settings:
    """
    Loads the application configuration from the .env file and validates
    that all required environment variables are present.

    Returns:
        Settings: The application configuration.

    Raises:
        RuntimeError: If any required environment variable is missing or a value is not valid.
    """
    required = ["EXCEL_INPUT_FOLDER", "KODAK_IMPORT_FOLDER", "ATTACHMENTS_FOLDER"]

    missing = [x for x in required if not os.getenv(x)]

    if missing:
        raise RuntimeError(f"Faltan las variables: {', '.join(missing)}")

    return Settings(
        excel_input_folder=Path(os.environ["EXCEL_INPUT_FOLDER"].strip()),
        kodak_import_folder=Path(os.environ["KODAK_IMPORT_FOLDER"].strip()),
        attachments_folder=Path(os.environ["ATTACHMENTS_FOLDER"].strip()),
        use_polling=os.getenv("WATCH_USE_POLLING", "false").strip().lower() in _TRUE_VALUES,
        submission_quiet_seconds=_positive_seconds("SUBMISSION_QUIET_SECONDS", DEFAULT_SUBMISSION_QUIET_SECONDS),
    )


def _positive_seconds(name: str, default: float) -> float:
    """
    Args:
        name (str): Environment variable with a number of seconds.
        default (float): Value used when the variable is not set.

    Returns:
        float: The number of seconds.

    Raises:
        RuntimeError: If the value is not a number greater than zero.
    """
    raw = os.getenv(name, "").strip()
    if not raw:
        return default
    try:
        seconds = float(raw.replace(",", "."))
    except ValueError:
        seconds = 0.0
    if seconds <= 0:
        raise RuntimeError(f"{name} debe ser un número de segundos mayor que 0: {raw}")
    return seconds
