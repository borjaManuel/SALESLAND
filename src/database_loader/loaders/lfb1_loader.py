import pandas as pd
from database.connection import Database
from loaders.base_loader import BaseLoader
from logger.logger import Logger
from mappings.lfb1_mapping import LFB1_MAPPING
from sqlalchemy import text

LOGGER = Logger.get_logger(__name__)


class Lfb1Loader(BaseLoader):
    """
    Loader responsible for importing LFB1 master data into PostgreSQL.
    """

    # Tabla destino del upsert (upsert_sql de BaseLoader)
    TABLE_NAME = "lfb1"
    # Columnas del INSERT, en orden
    UPSERT_COLUMNS = (
        "lifnr",
        "bukrs",
        "pernr",
        "erdat",
        "ernam",
        "sperr",
        "loevm",
        "zuawa",
        "akont",
        "zwels",
        "zahls",
        "zterm",
        "qland",
        "qsskz",
    )
    # Clave del ON CONFLICT: el resto de columnas se actualiza
    CONFLICT_KEY = ("lifnr", "bukrs")

    # Longitud máxima de cada campo (validate_lengths de BaseLoader)
    MAX_LENGTHS = {
        "lifnr": 10,
        "bukrs": 4,
        "pernr": 8,
        "ernam": 12,
        "sperr": 1,
        "loevm": 1,
        "zuawa": 3,
        "akont": 10,
        "zwels": 10,
        "zahls": 1,
        "zterm": 4,
        "qland": 3,
        "qsskz": 3,
    }

    # Columnas de fecha (transform_dates de BaseLoader)
    DATE_COLUMNS = ("erdat",)

    def __init__(self, database: Database):
        self.database = database

    def load(self, dataframe: pd.DataFrame):

        dataframe = self.transform(dataframe, LFB1_MAPPING)
        dataframe = self.transform_dates(dataframe)

        dataframe = self.nulls_to_none(dataframe)

        self.validate_lengths(dataframe)

        records = dataframe.to_dict(orient="records")

        LOGGER.info("Preparing LFB1 insertion. Records: %s", len(records))

        sql = self.upsert_sql()

        with self.database.engine.begin() as connection:
            connection.execute(text(sql), records)

        LOGGER.info("LFB1 insertion completed successfully")
