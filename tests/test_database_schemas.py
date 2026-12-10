"""DatabaseInitializer statements: same SQL as the reference and always in DB_SCHEMA."""

import re

import golden
from config.database import DB_SCHEMA
from database.schemas.catalog import DEFAULT_SCHEMAS
from database.schemas.table_schema import TableSchema


def test_ddl_matches_reference():
    assert golden.current_ddl() == golden.read(golden.DDL_FILE)


def test_every_table_is_created_in_the_schema():
    for statement in golden.current_ddl():
        names = re.findall(r"(?:TABLE IF NOT EXISTS|VIEW|ON|FROM)\s+([\w.]+)", statement)
        # Toda tabla o vista de la aplicación debe llevar el esquema explícito
        names = [name for name in names if not name.startswith("information_schema.")]
        assert all(name.startswith(f"{DB_SCHEMA}.") for name in names), statement


def test_table_names_are_unique():
    names = [schema.name for schema in DEFAULT_SCHEMAS if isinstance(schema, TableSchema)]
    assert len(names) == len(set(names))
