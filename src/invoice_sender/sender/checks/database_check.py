"""
PostgreSQL connection and access to the outgoing invoices table.
"""

from __future__ import annotations

from collections.abc import Callable

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine

from sender.settings import DatabaseSettings


def create_database_engine(settings: DatabaseSettings, timeout_seconds: float) -> Engine:
    """
    Returns:
        Engine: SQLAlchemy engine for the configured database.
    """
    return create_engine(
        f"postgresql+psycopg2://{settings.user}:{settings.password}@{settings.host}:{settings.port}/{settings.name}",
        pool_pre_ping=True,
        connect_args={"connect_timeout": int(timeout_seconds)},
    )


class DatabaseCheck:
    """Connects to PostgreSQL and checks that facturas_emitidas exists and can be read."""

    name = "PostgreSQL"

    def __init__(self, settings: DatabaseSettings, engine_factory: Callable[[], Engine]):
        """
        Args:
            settings (DatabaseSettings): Database configuration.
            engine_factory (Callable[[], Engine]): Creates the engine (replaced in tests).
        """
        self.settings = settings
        self.engine_factory = engine_factory

    def run(self) -> str:
        """
        Returns:
            str: Server, database and table checked.
        """
        engine = self.engine_factory()
        table = self.settings.outgoing_invoices_table
        try:
            with engine.connect() as connection:
                # to_regclass devuelve NULL si la tabla no existe (sin lanzar error)
                exists = connection.execute(text("SELECT to_regclass(:table)"), {"table": table}).scalar()
                if exists is None:
                    raise RuntimeError(f"no existe la tabla {table} (arranca el database_loader para crearla)")
                pending = connection.execute(
                    text(f"SELECT count(*) FROM {table} WHERE estado = 'PENDIENTE'")
                ).scalar()
        finally:
            engine.dispose()
        return (f"{self.settings.host}:{self.settings.port}/{self.settings.name}, "
                f"tabla {table} accesible ({pending} facturas en PENDIENTE)")
