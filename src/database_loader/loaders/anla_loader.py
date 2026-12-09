import pandas as pd
from config.database import DB_SCHEMA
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

    # Longitud máxima de cada campo (validate_lengths de BaseLoader)
    MAX_LENGTHS = {
        "bukrs": 4,
        "anln1": 12,
        "anln2": 4,
        "anlkl": 8,
        "txt50": 50,
    }

    def __init__(self, database: Database):
        self.database = database

    def load(self, dataframe):

        dataframe = self.transform(dataframe, ANLA_MAPPING)

        dataframe = self.transform_dates(dataframe)

        dataframe = dataframe.astype(object).where(pd.notnull(dataframe), None)

        records = dataframe.to_dict(orient="records")

        self.validate_lengths(dataframe)

        LOGGER.info("Preparing ANLA insertion. Records: %s", len(records))

        sql = f"""

        INSERT INTO {DB_SCHEMA}.anla (
            bukrs,
            anln1,
            anln2,
            anlkl,
            txt50,
            erdat
        )
        VALUES (
            :bukrs,
            :anln1,
            :anln2,
            :anlkl,
            :txt50,
            :erdat
        )
        ON CONFLICT (anln1, anln2) DO UPDATE SET
            bukrs = EXCLUDED.bukrs,
            anlkl = EXCLUDED.anlkl,
            txt50 = EXCLUDED.txt50,
            erdat = EXCLUDED.erdat
        """

        with self.database.engine.begin() as connection:

            connection.execute(text(sql), records)

        LOGGER.info("ANLA insertion completed successfully")

    def transform_dates(self, dataframe):

        dataframe["erdat"] = pd.to_datetime(dataframe["erdat"], errors="coerce")

        dataframe["erdat"] = dataframe["erdat"].where(dataframe["erdat"].notna(), None)

        return dataframe
