from loaders.manual_table_loader import ManualTableLoader
from logger.logger import Logger

LOGGER = Logger.get_logger(__name__)


class IndicadorImpuestoLoader(ManualTableLoader):
    """
    Loader responsible for importing tax indicator data
    into the indicador_impuesto PostgreSQL table.

    The loader transforms the Excel column names into the database
    column names and performs an upsert based on the PEP value.
    """

    # Nombre en los mensajes y del Excel (INDICADOR_IMPUESTO.xlsx)
    LABEL = "INDICADOR_IMPUESTO"
    # Columnas del Excel -> columnas de la tabla
    COLUMN_MAP = {
        "PEP": "pep",
        "LITERAL": "literal",
        "FINANCIERO": "financiero",
    }

    # Valores permitidos de FINANCIERO
    FINANCIAL_VALUES = {"SI", "NO"}

    # Tabla destino del upsert (upsert_sql de BaseLoader)
    TABLE_NAME = "indicador_impuesto"
    # Columnas del INSERT, en orden
    UPSERT_COLUMNS = (
        "pep",
        "literal",
        "financiero",
    )
    # Clave del ON CONFLICT: el resto de columnas se actualiza
    CONFLICT_KEY = ("pep",)

    # Longitud máxima de cada campo (validate_lengths de BaseLoader)
    MAX_LENGTHS = {
        "pep": 10,
        "literal": 100,
        "financiero": 2,
    }

    def transform(self, dataframe):
        """
        Transforms Excel column names into database column names.

        Args:
            dataframe: Input Excel DataFrame.

        Returns:
            Transformed DataFrame.
        """
        # Normalize Excel column names (leading/trailing and non-breaking spaces)
        dataframe = self.normalize_column_names(dataframe)

        dataframe = self.select_columns(dataframe)

        # PEP must remain a string because it can contain leading zeros.
        return self.strip_text(dataframe, ["pep", "literal", "financiero"])

    def validate(self, dataframe):
        """
        Validates the transformed INDICADOR_IMPUESTO data.

        Args:
            dataframe: Transformed DataFrame.

        Raises:
            ValueError: If invalid data is detected.
        """
        self.require_records(dataframe)

        self.require_values(dataframe, ["pep", "literal", "financiero"])

        # Validate maximum lengths
        self.validate_lengths(dataframe)

        # Validate duplicate PEP values in the Excel file.
        self.require_unique(dataframe, "pep")

        # Validate allowed FINANCIERO values.
        invalid_values = dataframe[~dataframe["financiero"].isin(self.FINANCIAL_VALUES)]

        if not invalid_values.empty:
            LOGGER.error(
                "Invalid financiero values found: %s",
                invalid_values[["financiero"]].to_dict(),
            )

            raise ValueError("financiero must contain SI or NO")
