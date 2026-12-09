from database.connection import Database
from loaders.base_loader import BaseLoader
from logger.logger import Logger
from mappings.t007a_mapping import T007A_MAPPING
from sqlalchemy import text

LOGGER = Logger.get_logger(__name__)


class T007aLoader(BaseLoader):
    # Tabla destino del upsert (upsert_sql de BaseLoader)
    TABLE_NAME = "t007a"
    # Columnas del INSERT, en orden
    UPSERT_COLUMNS = (
        "kalsm",
        "mwskz",
        "mwskt",
        "egbld",
        "text1",
    )
    # Clave del ON CONFLICT: el resto de columnas se actualiza
    CONFLICT_KEY = ("kalsm", "mwskz")

    # Longitud máxima de cada campo (validate_lengths de BaseLoader)
    MAX_LENGTHS = {
        "kalsm": 6,
        "mwskz": 2,
        "mwskt": 1,
        "egbld": 1,
        "text1": 50,
    }

    def __init__(self, database: Database):
        self.database = database

    def load(self, dataframe):

        dataframe = self.transform(dataframe, T007A_MAPPING)

        dataframe = self.nulls_to_none(dataframe)

        self.validate_lengths(dataframe)

        records = dataframe.to_dict(orient="records")

        LOGGER.info("Preparing T007A insertion. Records: %s", len(records))

        sql = self.upsert_sql()

        with self.database.engine.begin() as connection:
            connection.execute(text(sql), records)

        LOGGER.info("T007A insertion completed successfully")
