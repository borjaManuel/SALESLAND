"""Settings: every required variable is validated with a clear message."""

import pytest

from config import settings

REQUIRED = {
    "DB_HOST": "localhost",
    "DB_PORT": "5432",
    "DB_NAME": "db",
    "DB_USER": "user",
    "DB_PASSWORD": "secret",
    "PERIODIC_DATA_DIR": "periodic",
}


@pytest.fixture
def environment(monkeypatch):
    # Entorno controlado: no depende del .env real
    for name, value in REQUIRED.items():
        monkeypatch.setenv(name, value)
    return monkeypatch


def test_load_settings_with_every_variable(environment):
    loaded = settings.load_settings()
    assert loaded.db_port == 5432
    assert str(loaded.periodic_data_dir) == "periodic"


@pytest.mark.parametrize("missing", sorted(REQUIRED))
def test_missing_variable_is_reported(environment, missing):
    environment.delenv(missing)
    with pytest.raises(RuntimeError, match=missing):
        settings.load_settings()
