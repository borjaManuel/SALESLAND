import pandas as pd
from loaders.manual_table_loader import ManualTableLoader


class IndicadorIvaLoader(ManualTableLoader):
    """
    Loader responsible for importing VAT indicator data
    into the indicador_iva PostgreSQL table.

    The loader transforms the Excel column names into the database
    column names and performs an upsert based on the VAT indicator.
    """

    # Nombre en los mensajes y del Excel (INDICADOR_IVA.xlsx)
    LABEL = "INDICADOR_IVA"
    # Columnas del Excel -> columnas de la tabla
    COLUMN_MAP = {
        "INDICADORES IVA": "indicadores_iva",
        "TASA": "tasa",
        "TIPO": "tipo",
        "PRORRATA": "prorrata",
    }

    # Tabla destino del upsert (upsert_sql de BaseLoader)
    TABLE_NAME = "indicador_iva"
    # Columnas del INSERT, en orden
    UPSERT_COLUMNS = (
        "indicadores_iva",
        "tasa",
        "tipo",
        "prorrata",
    )
    # Clave del ON CONFLICT: el resto de columnas se actualiza
    CONFLICT_KEY = ("indicadores_iva",)

    # Longitud máxima de cada campo (validate_lengths de BaseLoader)
    MAX_LENGTHS = {
        "indicadores_iva": 10,
        "tasa": 10,
        "tipo": 100,
        "prorrata": 10,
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

        dataframe = self.strip_text(dataframe, ["indicadores_iva"])

        dataframe["tasa"] = dataframe["tasa"].apply(self.format_percentage)

        dataframe = self.strip_text(dataframe, ["tipo"])

        dataframe["prorrata"] = dataframe["prorrata"].apply(self.format_percentage)

        return dataframe

    def format_percentage(self, value):
        """
        Converts a decimal percentage value into a percentage string.

        Examples:
            0     -> "0%"
            0.04  -> "4%"
            0.10  -> "10%"
            0.21  -> "21%"
            0.05  -> "5%"
        """

        if pd.isna(value):
            return None

        value = str(value).strip()

        if value == "":
            return None

        try:
            numeric_value = float(value)

            percentage = numeric_value * 100

            if percentage.is_integer():
                return f"{int(percentage)}%"

            return f"{percentage:g}%"

        except ValueError:

            if value.endswith("%"):
                return value

            raise ValueError(f"Invalid percentage value: {value}")

    def validate(self, dataframe):
        """
        Validates the transformed INDICADOR_IVA data.

        Args:
            dataframe: Transformed DataFrame.

        Raises:
            ValueError: If invalid data is detected.
        """
        self.require_records(dataframe)

        # PRORRATA can be empty.
        self.require_values(dataframe, ["indicadores_iva", "tasa", "tipo"])

        # Validate maximum lengths
        self.validate_lengths(dataframe)

        # Validate duplicate VAT indicators
        self.require_unique(dataframe, "indicadores_iva")
