from database.connection import Database
from loaders.base_loader import BaseLoader
from logger.logger import Logger
from mappings.t003_mapping import T003_MAPPING
from sqlalchemy import text

LOGGER = Logger.get_logger(__name__)


class T003Loader(BaseLoader):
    """
    Loader responsible for importing the SAP document types (T003)
    into the t003 PostgreSQL table.
    """

    # Tabla destino del upsert (upsert_sql de BaseLoader)
    TABLE_NAME = "t003"
    # Columnas del INSERT, en orden
    UPSERT_COLUMNS = (
        "blart",
        "ltext",
        "numkr",
        "koars",
        "stbla",
        "xnetb",
        "xrvup",
        "xgsub",
        "xmges",
        "brgru",
        "xmref",
        "xkoaa",
        "xkoad",
        "xkoak",
        "xkoam",
        "xkoas",
        "xnmrl",
        "xausg",
        "xdtch",
        "blkls",
    )
    # Clave del ON CONFLICT: el resto de columnas se actualiza
    CONFLICT_KEY = ("blart",)

    # Longitud máxima de cada campo (validate_lengths de BaseLoader)
    MAX_LENGTHS = {
        "blart": 2,
        "ltext": 20,
        "numkr": 2,
        "koars": 5,
        "stbla": 2,
        "xnetb": 1,
        "xrvup": 1,
        "xgsub": 1,
        "xmges": 1,
        "brgru": 4,
        "xmref": 1,
        "xkoaa": 1,
        "xkoad": 1,
        "xkoak": 1,
        "xkoam": 1,
        "xkoas": 1,
        "xnmrl": 1,
        "xausg": 1,
        "xdtch": 1,
        "blkls": 1,
    }

    def __init__(self, database: Database):
        self.database = database

    def load(self, dataframe):
        """
        Transforms, validates and upserts the T003 records.

        Args:
            dataframe: Input Excel DataFrame.
        """
        dataframe = self.transform(dataframe, T003_MAPPING)

        dataframe = self.nulls_to_none(dataframe)

        self.validate_lengths(dataframe)

        records = dataframe.to_dict(orient="records")

        LOGGER.info("Preparing T003 insertion. Records: %s", len(records))

        sql = self.upsert_sql()

        with self.database.engine.begin() as connection:
            connection.execute(text(sql), records)

        LOGGER.info("T003 insertion completed successfully")
