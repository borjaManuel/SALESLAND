import os
from dataclasses import dataclass
from pathlib import Path

from config.paths import SRC_DIR
from dotenv import load_dotenv

load_dotenv(SRC_DIR / "outgoing_invoices" / ".env")

# Valores que activan el sondeo de la carpeta (útil en carpetas de red)
_TRUE_VALUES = {"1", "true", "yes", "si", "sí"}


@dataclass(frozen=True)
class Settings:
    """Configuration of the outgoing invoices process."""

    excel_input_folder: Path
    kodak_import_folder: Path
    use_polling: bool = False


def load_settings() -> Settings:
    """
    Loads the application configuration from the .env file and validates
    that all required environment variables are present.

    Returns:
        Settings: The application configuration.

    Raises:
        RuntimeError: If any required environment variable is missing.
    """
    required = ["EXCEL_INPUT_FOLDER", "KODAK_IMPORT_FOLDER"]

    missing = [x for x in required if not os.getenv(x)]

    if missing:
        raise RuntimeError(f"Faltan las variables: {', '.join(missing)}")

    return Settings(
        excel_input_folder=Path(os.environ["EXCEL_INPUT_FOLDER"].strip()),
        kodak_import_folder=Path(os.environ["KODAK_IMPORT_FOLDER"].strip()),
        use_polling=os.getenv("WATCH_USE_POLLING", "false").strip().lower() in _TRUE_VALUES,
    )
