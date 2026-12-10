from database.connection import Database
from loaders.base_loader import BaseLoader
from logger.logger import Logger
from mappings.visa_mapping import VISA_MAPPING, VISA_OPTIONAL_COLUMNS
from sqlalchemy import text

LOGGER = Logger.get_logger(__name__)


class VisaLoader(BaseLoader):
    """
    Loader responsible for importing Visa data.
    """

    # Tabla destino del upsert (upsert_sql de BaseLoader)
    TABLE_NAME = "excell_visa"
    # Columnas del INSERT, en orden
    UPSERT_COLUMNS = (
        "factura",
        "cuenta_contable",
        "pep",
        "numero_lote",
        "texto",
    )
    # Clave del ON CONFLICT: el resto de columnas se actualiza
    CONFLICT_KEY = ("factura", "numero_lote")

    def __init__(self, database: Database):
        self.database = database

    def load(self, dataframe, numero_lote):

        # Columnas opcionales que no trae el Excel: se cargan vacías
        missing = [column for column in VISA_OPTIONAL_COLUMNS if column not in dataframe.columns]
        if missing:
            LOGGER.info("VISA Excel without optional columns %s: loaded empty", missing)
            dataframe = dataframe.assign(**{column: None for column in missing})

        dataframe = self.transform(dataframe, VISA_MAPPING)

        if dataframe.empty:
            raise ValueError("VISA Excel does not contain any records")

        numero_lote = str(numero_lote or "").strip()

        if not numero_lote:
            raise ValueError("numero_lote cannot be empty")

        if len(numero_lote) > 30:
            raise ValueError("numero_lote exceeds maximum length 30")

        for column in ("factura", "cuenta_contable", "pep"):
            dataframe[column] = dataframe[column].astype("string").str.strip()
            if dataframe[column].isna().any() or dataframe[column].eq("").any():
                raise ValueError(f"{column} cannot be empty")

        # TEXTO es opcional: sin valor (o solo espacios) se guarda NULL
        texto = dataframe["texto"].astype("string").str.strip()
        dataframe["texto"] = texto.mask(texto.eq(""))

        self.validate_lengths(dataframe)

        sql = self.upsert_sql()

        with self.database.engine.begin() as connection:
            dataframe["numero_lote"] = numero_lote
            dataframe = self.nulls_to_none(dataframe)
            records = dataframe.to_dict(orient="records")

            LOGGER.info(
                "Preparing VISA insertion. Records: %s, batch: %s",
                len(records),
                numero_lote,
            )
            connection.execute(text(sql), records)

        LOGGER.info("VISA insertion completed successfully for batch %s", numero_lote)

    def validate_lengths(self, dataframe):
        limits = {
            "factura": 50,
            "cuenta_contable": 20,
            "pep": 20,
            "texto": 50,
        }

        for field, size in limits.items():
            # Los valores vacíos (texto opcional) no se comprueban
            invalid = dataframe[field].str.len().fillna(0) > size
            if invalid.any():
                raise ValueError(f"{field} exceeds maximum length {size}")
