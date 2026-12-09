from loaders.manual_table_loader import ManualTableLoader


class ContrapartidaProveedoresLoader(ManualTableLoader):
    """
    Loader responsible for importing supplier invoice counterpart data
    into the contrapartida_proveedores PostgreSQL table.

    The loader transforms the Excel column names into the database column
    names and performs an upsert based on the supplier number.
    """

    # Nombre en los mensajes y del Excel (CONTRAPARTIDA_PROVEEDORES.xlsx)
    LABEL = "CONTRAPARTIDA_PROVEEDORES"
    # Columnas del Excel -> columnas de la tabla
    COLUMN_MAP = {
        "NUMERO": "numero",
        "PROVEEDOR": "proveedor",
        "CUENTA DE GASTO": "cuenta_gasto",
        "CLASE DE DOCUMENTO": "clase_documento",
        "PEP": "pep",
    }

    # Tabla destino del upsert (upsert_sql de BaseLoader)
    TABLE_NAME = "contrapartida_proveedores"
    # Columnas del INSERT, en orden
    UPSERT_COLUMNS = (
        "numero",
        "proveedor",
        "cuenta_gasto",
        "clase_documento",
        "pep",
    )
    # Clave del ON CONFLICT: el resto de columnas se actualiza
    CONFLICT_KEY = ("numero",)

    # Longitud máxima de cada campo (validate_lengths de BaseLoader)
    MAX_LENGTHS = {
        "numero": 10,
        "proveedor": 100,
        "cuenta_gasto": 20,
        "clase_documento": 10,
        "pep": 20,
    }

    def transform(self, dataframe):
        """
        Transforms Excel column names into database column names.

        Args:
            dataframe: Input Excel DataFrame.

        Returns:
            Transformed DataFrame.
        """
        # Normalize Excel column names
        dataframe = self.normalize_column_names(dataframe)

        dataframe = self.select_columns(dataframe)

        # Normalize values
        return self.strip_text(
            dataframe,
            ["numero", "proveedor", "cuenta_gasto", "clase_documento", "pep"],
        )

    def validate(self, dataframe):
        """
        Validates the transformed CONTRAPARTIDA_PROVEEDORES data.

        Args:
            dataframe: Transformed DataFrame.

        Raises:
            ValueError: If invalid data is detected.
        """
        self.require_records(dataframe)

        # CLASE DE DOCUMENTO puede estar vacía: no se valida como obligatorio
        self.require_values(dataframe, ["numero", "proveedor", "cuenta_gasto"])

        # Validar longitudes máximas
        self.validate_lengths(dataframe)

        # Validar que no existan números de proveedor duplicados
        self.require_unique(dataframe, "numero")
