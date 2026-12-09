from loaders.manual_table_loader import ManualTableLoader


class ClaseFacturasEmitidasLoader(ManualTableLoader):
    """
    Loader responsible for importing issued invoice class data
    into the clase_facturas_emitidas PostgreSQL table.

    The loader transforms the Excel column names into the database column
    names and performs an upsert based on the PEP.
    """

    # Nombre en los mensajes y del Excel (CLASE_FACTURAS_EMITIDAS.xlsx)
    LABEL = "CLASE_FACTURAS_EMITIDAS"
    # Columnas del Excel -> columnas de la tabla
    COLUMN_MAP = {
        "PEP": "pep",
        "CLASE DE FACTURA": "clase_factura",
    }

    # Tabla destino del upsert (upsert_sql de BaseLoader)
    TABLE_NAME = "clase_facturas_emitidas"
    # Columnas del INSERT, en orden
    UPSERT_COLUMNS = (
        "pep",
        "clase_factura",
    )
    # Clave del ON CONFLICT: el resto de columnas se actualiza
    CONFLICT_KEY = ("pep",)

    # Longitud máxima de cada campo (validate_lengths de BaseLoader)
    MAX_LENGTHS = {
        "pep": 50,
        "clase_factura": 50,
    }

    def transform(self, dataframe):
        """
        Transforms Excel column names into database column names.

        Args:
            dataframe: Input Excel DataFrame.

        Returns:
            Transformed DataFrame.
        """
        dataframe = self.select_columns(dataframe)

        # Normalizamos espacios y valores vacíos
        return self.strip_text(dataframe, ["pep", "clase_factura"])

    def validate(self, dataframe):
        """
        Validates the transformed CLASE_FACTURAS_EMITIDAS data.

        Args:
            dataframe: Transformed DataFrame.

        Raises:
            ValueError: If invalid data is detected.
        """
        self.require_records(dataframe)

        # Validar valores vacíos
        self.require_values(dataframe, ["pep", "clase_factura"])

        # Validar longitudes máximas
        self.validate_lengths(dataframe)
