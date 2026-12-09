import pandas as pd
from loaders.manual_table_loader import ManualTableLoader
from logger.logger import Logger

LOGGER = Logger.get_logger(__name__)


class EmitidasIbanVTOFactoringLoader(ManualTableLoader):
    """
    Loader responsible for importing issued invoice IBAN and factoring data
    into the emitidas_iban_vto_factoring PostgreSQL table.

    The loader transforms the Excel column names into the database column
    names and performs an upsert based on the customer code.
    """

    # Nombre en los mensajes y del Excel (EMITIDAS_IBAN_VTO_FACTORING.xlsx)
    LABEL = "EMITIDAS_IBAN_VTO_FACTORING"
    # Columnas del Excel -> columnas de la tabla
    COLUMN_MAP = {
        "CODIGO": "codigo",
        "CLIENTE": "cliente",
        "VENCIMIENTO": "vencimiento",
        "IBAN": "iban",
        "FACTORING": "factoring",
    }

    # Tabla destino del upsert (upsert_sql de BaseLoader)
    TABLE_NAME = "emitidas_iban_vto_factoring"
    # Columnas del INSERT, en orden
    UPSERT_COLUMNS = (
        "codigo",
        "cliente",
        "vencimiento",
        "iban",
        "factoring",
    )
    # Clave del ON CONFLICT: el resto de columnas se actualiza
    CONFLICT_KEY = ("codigo",)

    # Longitud máxima de cada campo (validate_lengths de BaseLoader)
    MAX_LENGTHS = {
        "cliente": 150,
        "vencimiento": 50,
        "iban": 34,
    }

    def transform(self, dataframe):
        """
        Transforms Excel column names into database column names.

        Args:
            dataframe: Input Excel DataFrame.

        Returns:
            Transformed DataFrame.
        """
        # Nombres de columna sin espacios de no separación ni espacios en los extremos
        dataframe.columns = dataframe.columns.str.replace(
            " ", " ", regex=False
        ).str.strip()

        dataframe = self.select_columns(dataframe)

        # Normalizamos espacios y valores vacíos
        for column in ["cliente", "vencimiento", "iban", "factoring"]:
            dataframe[column] = (
                dataframe[column].astype("string").str.strip().replace("", pd.NA)
            )

        return dataframe

    def validate(self, dataframe):
        """
        Validates the transformed EMITIDAS_IBAN_VTO_FACTORING data.

        Args:
            dataframe: Transformed DataFrame.

        Raises:
            ValueError: If invalid data is detected.
        """
        self.require_records(dataframe)

        # Validar códigos y clientes: solo valores ausentes (el texto ya viene normalizado)
        self.require_values(dataframe, ["codigo", "cliente"], blank_is_empty=False)

        # Validar códigos duplicados
        duplicated_codes = dataframe[dataframe["codigo"].duplicated(keep=False)]

        if not duplicated_codes.empty:
            LOGGER.error(
                "Duplicated codigo values found: %s",
                duplicated_codes.to_dict(),
            )

            raise ValueError("codigo cannot contain duplicate values")

        # Validar longitudes máximas
        self.validate_lengths(dataframe)
