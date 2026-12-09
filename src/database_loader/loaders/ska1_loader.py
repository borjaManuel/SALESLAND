from database.connection import Database
from loaders.base_loader import BaseLoader
from logger.logger import Logger
from mappings.ska1_mapping import SKA1_MAPPING
from sqlalchemy import text

LOGGER = Logger.get_logger(__name__)


class Ska1Loader(BaseLoader):
    # Tabla destino del upsert (upsert_sql de BaseLoader)
    TABLE_NAME = "ska1"
    # Columnas del INSERT, en orden
    UPSERT_COLUMNS = (
        "ktopl",
        "saknr",
        "xbilk",
        "erdat",
        "ernam",
        "gvtyp",
        "ktoks",
        "xloev",
        "xspea",
        "xspeb",
        "xspec",
        "txt50",
    )
    # Clave del ON CONFLICT: el resto de columnas se actualiza
    CONFLICT_KEY = ("ktopl", "saknr")

    # Longitud máxima de cada campo (validate_lengths de BaseLoader)
    MAX_LENGTHS = {
        "ktopl": 4,
        "saknr": 10,
        "xbilk": 1,
        "ernam": 12,
        "gvtyp": 2,
        "ktoks": 4,
        "xloev": 1,
        "xspea": 1,
        "xspeb": 1,
        "xspec": 1,
        "txt50": 50,
    }

    # Columnas de fecha (transform_dates de BaseLoader)
    DATE_COLUMNS = ("erdat",)
    # Solo la fecha, sin hora
    DATES_AS_DATE = True

    def __init__(self, database: Database):
        self.database = database

    def load(self, dataframe):

        dataframe = self.transform(dataframe, SKA1_MAPPING)
        dataframe = self.transform_dates(dataframe)

        dataframe = self.nulls_to_none(dataframe)

        self.validate_lengths(dataframe)

        records = dataframe.to_dict(orient="records")

        LOGGER.info("Preparing SKA1 insertion. Records: %s", len(records))

        sql = self.upsert_sql()

        with self.database.engine.begin() as connection:
            connection.execute(text(sql), records)

        LOGGER.info("SKA1 insertion completed successfully")
