from loaders.manual_table_loader import ManualTableLoader


class ContrapartidaClientesLoader(ManualTableLoader):
    """
    Loader responsible for importing customer invoice counterpart data
    into the contrapartida_clientes PostgreSQL table.

    The loader transforms the Excel column names into the database column
    names and performs an upsert based on the invoice class.
    """

    # Nombre en los mensajes y del Excel (CONTRAPARTIDA_CLIENTES.xlsx)
    LABEL = "CONTRAPARTIDA_CLIENTES"
    # Columnas del Excel -> columnas de la tabla
    COLUMN_MAP = {
        "CLASE DE FACTURA": "clase_factura",
        "CUENTA CONTABLE": "cuenta_contable",
    }

    # Tabla destino del upsert (upsert_sql de BaseLoader)
    TABLE_NAME = "contrapartida_clientes"
    # Columnas del INSERT, en orden
    UPSERT_COLUMNS = (
        "clase_factura",
        "cuenta_contable",
    )
    # Clave del ON CONFLICT: el resto de columnas se actualiza
    CONFLICT_KEY = ("clase_factura",)

    # Longitud máxima de cada campo (validate_lengths de BaseLoader)
    MAX_LENGTHS = {
        "clase_factura": 50,
        "cuenta_contable": 20,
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
        return self.strip_text(dataframe, ["clase_factura", "cuenta_contable"])

    def validate(self, dataframe):
        """
        Validates the transformed CONTRAPARTIDA_CLIENTES data.

        Args:
            dataframe: Transformed DataFrame.

        Raises:
            ValueError: If invalid data is detected.
        """
        self.require_records(dataframe)

        # Validar valores vacíos
        self.require_values(dataframe, ["clase_factura", "cuenta_contable"])

        # Validar longitudes máximas
        self.validate_lengths(dataframe)
