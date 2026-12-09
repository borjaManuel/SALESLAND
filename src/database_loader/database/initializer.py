from database.connection import Database
from database.schemas.catalog import DEFAULT_SCHEMAS
from logger.logger import Logger
from sqlalchemy import text

LOGGER = Logger.get_logger(__name__)


class DatabaseInitializer:
    """
    Responsible for initializing the database structure.

    Creates required tables if they do not already exist.
    """

    def __init__(self, database: Database, schemas=None):
        """
        Args:
            database (Database): Database connection.
            schemas (Sequence, optional): Schemas exposing statements(), in creation order.
                Defaults to every table of the application (DEFAULT_SCHEMAS).
        """
        self.database = database
        # Tablas, índices y vistas de la aplicación: por defecto, todas las del catálogo
        self.schemas = schemas if schemas is not None else DEFAULT_SCHEMAS

    def create_tables(self) -> None:
        """
        Creates application database tables.

        The method ensures that required tables exist before
        starting the data import process.
        """

        with self.database.engine.begin() as connection:
            for schema in self.schemas:
                for statement in schema.statements():
                    connection.execute(text(statement))
        LOGGER.info("Database tables initialized successfully")
