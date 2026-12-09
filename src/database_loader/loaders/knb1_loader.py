import pandas as pd
from config.database import DB_SCHEMA
from database.connection import Database
from loaders.base_loader import BaseLoader
from logger.logger import Logger
from mappings.knb1_mapping import KNB1_MAPPING
from sqlalchemy import text

LOGGER = Logger.get_logger(__name__)


class Knb1Loader(BaseLoader):
    """
    Loader responsible for importing KNB1 master data into PostgreSQL.

    This loader transforms Excel data according to the KNB1 field mapping
    and inserts the resulting records into the target database table.
    """

    # Longitud máxima de cada campo (validate_lengths de BaseLoader)
    MAX_LENGTHS = {
        "kunnr": 10,
        "bukrs": 4,
        "akont": 10,
        "zwels": 10,
        "zterm": 4,
        "ernam": 12,
        "sperr": 1,
        "loevm": 1,
    }

    # Columnas de fecha (transform_dates de BaseLoader)
    DATE_COLUMNS = ("erdat",)
    # Fechas día/mes/año
    DATE_DAYFIRST = True

    def __init__(self, database: Database):
        self.database = database

    def load(self, dataframe: pd.DataFrame):
        """
        Loads KNB1 records into the PostgreSQL database.
        """

        dataframe = self.transform(dataframe, KNB1_MAPPING)
        dataframe = self.transform_dates(dataframe)

        # Convert NaN / NaT to None for PostgreSQL
        dataframe = self.nulls_to_none(dataframe)

        self.validate_lengths(dataframe)

        records = dataframe.to_dict(orient="records")

        LOGGER.info("Preparing KNB1 insertion. Records: %s", len(records))

        sql = f"""
            INSERT INTO {DB_SCHEMA}.knb1 (
                kunnr,
                bukrs,
                akont,
                zwels,
                zterm,
                ernam,
                sperr,
                loevm,
                erdat
            )
            VALUES (
                :kunnr,
                :bukrs,
                :akont,
                :zwels,
                :zterm,
                :ernam,
                :sperr,
                :loevm,
                :erdat
            )
            ON CONFLICT (kunnr, bukrs) DO UPDATE SET
                akont = EXCLUDED.akont,
                zwels = EXCLUDED.zwels,
                zterm = EXCLUDED.zterm,
                ernam = EXCLUDED.ernam,
                sperr = EXCLUDED.sperr,
                loevm = EXCLUDED.loevm,
                erdat = EXCLUDED.erdat
        """

        with self.database.engine.begin() as connection:
            connection.execute(text(sql), records)

        LOGGER.info("KNB1 insertion completed successfully")
