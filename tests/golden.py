"""
Access to the reference results (tests/golden/*.json) and to the values
they are compared with.
"""

import json
from pathlib import Path

from database.schemas.catalog import DEFAULT_SCHEMAS
from loaders.visa_loader import VisaLoader
from services.import_catalog import PERIODIC_IMPORTS, SAP_IMPORTS

GOLDEN_DIR = Path(__file__).resolve().parent / "golden"
DDL_FILE = GOLDEN_DIR / "ddl.json"
UPSERT_FILE = GOLDEN_DIR / "upsert_sql.json"
LOAD_FILE = GOLDEN_DIR / "load_outcomes.json"
CONFIG_FILE = GOLDEN_DIR / "loader_config.json"

# Todos los loaders con upsert: SAP, manuales y VISA
ALL_LOADERS = tuple(source.loader for source in SAP_IMPORTS + PERIODIC_IMPORTS) + (VisaLoader,)


def read(path):
    """
    Returns:
        dict | list: Content of a golden file.
    """
    return json.loads(path.read_text(encoding="utf-8"))


def current_ddl():
    """
    Returns:
        list[str]: Every statement run by DatabaseInitializer, in order.
    """
    return [statement for schema in DEFAULT_SCHEMAS for statement in schema.statements()]


def current_upserts():
    """
    Returns:
        dict[str, str]: Upsert statement of every loader, by class name.
    """
    return {loader.__name__: loader(None).upsert_sql() for loader in ALL_LOADERS}


def current_config():
    """
    Returns:
        dict[str, dict]: Declared configuration of every loader (table, columns, key,
        length limits and date settings), by class name.
    """
    return {
        loader.__name__: {
            "TABLE_NAME": loader.TABLE_NAME,
            "UPSERT_COLUMNS": list(loader.UPSERT_COLUMNS),
            "CONFLICT_KEY": list(loader.CONFLICT_KEY),
            # Lista de pares: conserva el orden, que decide qué error salta primero
            "MAX_LENGTHS": [[field, size] for field, size in loader.MAX_LENGTHS.items()],
            "DATE_COLUMNS": list(loader.DATE_COLUMNS),
            "DATE_DAYFIRST": loader.DATE_DAYFIRST,
            "DATES_AS_DATE": loader.DATES_AS_DATE,
        }
        for loader in ALL_LOADERS
    }
