"""Import catalog: SAP and periodic imports are disjoint and point to created tables."""

from database.schemas.catalog import DEFAULT_SCHEMAS
from database.schemas.table_schema import TableSchema
from services.import_catalog import PERIODIC_IMPORTS, SAP_IMPORTS


def test_sap_and_periodic_imports_do_not_overlap():
    sap = {source.file for source in SAP_IMPORTS}
    periodic = {source.file for source in PERIODIC_IMPORTS}
    assert not sap & periodic


def test_every_imported_table_is_created_by_the_initializer():
    created = {schema.name for schema in DEFAULT_SCHEMAS if isinstance(schema, TableSchema)}
    for source in SAP_IMPORTS + PERIODIC_IMPORTS:
        assert source.loader.TABLE_NAME in created, source.file
