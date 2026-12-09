from database.connection import Database
from loaders.base_loader import BaseLoader
from logger.logger import Logger
from mappings.anla_mapping import ANLA_MAPPING
from sqlalchemy import text

LOGGER = Logger.get_logger(__name__)


class AnlaLoader(BaseLoader):
    """
    Loader responsible for importing ANLA fixed assets data.
    """

    # Tabla destino del upsert (upsert_sql de BaseLoader)
    TABLE_NAME = "anla"
    # Columnas del INSERT, en orden
    UPSERT_COLUMNS = (
        "bukrs",
        "anln1",
        "anln2",
        "anlkl",
        "txt50",
        "erdat",
    )
    # Clave del ON CONFLICT: el resto de columnas se actualiza
    CONFLICT_KEY = ("anln1", "anln2")

    # Longitud máxima de cada campo (validate_lengths de BaseLoader)
    MAX_LENGTHS = {
        "bukrs": 4,
        "anln1": 12,
        "anln2": 4,
        "anlkl": 8,
        "txt50": 50,
    }

    # Columnas de fecha (transform_dates de BaseLoader)
    DATE_COLUMNS = ("erdat",)

    def __init__(self, database: Database):
        self.database = database

    def load(self, dataframe):

        dataframe = self.transform(dataframe, ANLA_MAPPING)

        dataframe = self.transform_dates(dataframe)

        dataframe = self.nulls_to_none(dataframe)

        records = dataframe.to_dict(orient="records")

        self.validate_lengths(dataframe)

        LOGGER.info("Preparing ANLA insertion. Records: %s", len(records))

        sql = self.upsert_sql()

        with self.database.engine.begin() as connection:

            connection.execute(text(sql), records)

        LOGGER.info("ANLA insertion completed successfully")
