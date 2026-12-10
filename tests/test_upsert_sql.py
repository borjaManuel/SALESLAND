"""Upsert statements and loader configuration: same as the reference and coherent."""

import pytest

import golden

LOADER_IDS = [loader.__name__ for loader in golden.ALL_LOADERS]


@pytest.mark.parametrize("loader", golden.ALL_LOADERS, ids=LOADER_IDS)
def test_upsert_sql_matches_reference(loader):
    assert loader(None).upsert_sql() == golden.read(golden.UPSERT_FILE)[loader.__name__]


@pytest.mark.parametrize("loader", golden.ALL_LOADERS, ids=LOADER_IDS)
def test_loader_configuration_matches_reference(loader):
    # Tabla, columnas, clave, longitudes máximas (valor y orden) y fechas
    assert golden.current_config()[loader.__name__] == golden.read(golden.CONFIG_FILE)[loader.__name__]


@pytest.mark.parametrize("loader", golden.ALL_LOADERS, ids=LOADER_IDS)
def test_loader_configuration_is_coherent(loader):
    columns = set(loader.UPSERT_COLUMNS)
    # La clave y los campos con límite o fecha deben ser columnas del INSERT
    assert set(loader.CONFLICT_KEY) <= columns
    assert set(loader.MAX_LENGTHS) <= columns
    assert set(loader.DATE_COLUMNS) <= columns
    # Sin columnas repetidas
    assert len(loader.UPSERT_COLUMNS) == len(columns)
