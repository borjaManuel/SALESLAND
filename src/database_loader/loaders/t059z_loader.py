import pandas as pd
from database.connection import Database
from loaders.base_loader import BaseLoader
from logger.logger import Logger
from mappings.t059z_mapping import T059Z_MAPPING
from sqlalchemy import text

LOGGER = Logger.get_logger(__name__)


class T059zLoader(BaseLoader):
    # Tabla destino del upsert (upsert_sql de BaseLoader)
    TABLE_NAME = "t059z"
    # Columnas del INSERT, en orden
    UPSERT_COLUMNS = (
        "land1",
        "witht",
        "wt_withcd",
        "text40",
        "wt_qsbase",
        "wt_wtreci",
    )
    # Clave del ON CONFLICT: el resto de columnas se actualiza
    CONFLICT_KEY = ("land1", "witht", "wt_withcd")

    # Longitud máxima de cada campo (validate_lengths de BaseLoader)
    MAX_LENGTHS = {
        "land1": 3,
        "witht": 2,
        "wt_withcd": 2,
        "text40": 40,
        "wt_qsbase": 3,
    }

    def __init__(self, database: Database):
        self.database = database

    def load(self, dataframe):

        dataframe = self.transform(dataframe, T059Z_MAPPING)

        dataframe = self.nulls_to_none(dataframe)
        dataframe["wt_wtreci"] = dataframe["wt_wtreci"].apply(self.normalize_decimal)

        self.validate_lengths(dataframe)

        records = dataframe.to_dict(orient="records")

        LOGGER.info("Preparing T059Z insertion. Records: %s", len(records))

        sql = self.upsert_sql()

        with self.database.engine.begin() as connection:
            connection.execute(text(sql), records)

        LOGGER.info("T059Z insertion completed successfully")

    def normalize_decimal(self, value):

        if pd.isna(value):
            return None

        value = str(value).replace(",", ".")

        return round(float(value), 2)
