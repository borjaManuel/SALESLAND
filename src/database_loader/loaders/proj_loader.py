from datetime import date, datetime

from database.connection import Database
from loaders.base_loader import BaseLoader
from logger.logger import Logger
from mappings.proj_mapping import PROJ_MAPPING
from sqlalchemy import text

LOGGER = Logger.get_logger(__name__)


class ProjLoader(BaseLoader):
    # Tabla destino del upsert (upsert_sql de BaseLoader)
    TABLE_NAME = "proj"
    # Columnas del INSERT, en orden
    UPSERT_COLUMNS = (
        "pspid",
        "post1",
        "vbukr",
        "waers",
        "plfaz",
        "plsez",
        "profl",
    )
    # Clave del ON CONFLICT: el resto de columnas se actualiza
    CONFLICT_KEY = ("pspid",)

    # Longitud máxima de cada campo (validate_lengths de BaseLoader)
    MAX_LENGTHS = {
        "pspid": 24,
        "post1": 40,
        "vbukr": 4,
        "waers": 5,
        "profl": 7,
    }

    # Columnas de fecha (transform_dates de BaseLoader)
    DATE_COLUMNS = ("plfaz", "plsez")
    # Solo la fecha, sin hora
    DATES_AS_DATE = True

    def __init__(self, database: Database):
        self.database = database

    def load(self, dataframe):

        dataframe = self.transform(dataframe, PROJ_MAPPING)

        dataframe = self.transform_dates(dataframe)

        dataframe = self.nulls_to_none(dataframe)

        self.validate_lengths(dataframe)

        records = dataframe.to_dict(orient="records")

        LOGGER.info("Preparing PROJ insertion. Records: %s", len(records))

        sql = self.upsert_sql()

        with self.database.engine.begin() as connection:
            connection.execute(text(sql), records)

        LOGGER.info("PROJ insertion completed successfully")
