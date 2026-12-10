"""
Manual tables, loaded by periodic_import.py (PERIODIC_IMPORTS and VISA batches).
"""

from collections.abc import Sequence

from config.database import DB_SCHEMA
from database.schemas.table_schema import TableSchema

EXCELL_VISA = TableSchema(
    "excell_visa",
    """
    id SERIAL PRIMARY KEY,
    factura VARCHAR(50) NOT NULL,
    cuenta_contable VARCHAR(20) NOT NULL,
    pep VARCHAR(20) NOT NULL,
    numero_lote VARCHAR(30) NOT NULL,
    texto VARCHAR(50),
    UNIQUE (factura, numero_lote)
""",
)



class ExcellVisaNumeroLoteMigration:
    """
    VISA batches used to be numeric; they are now identified by the batch folder
    name (DD-MM-YYYY[_N]). Converts numero_lote of an existing excell_visa table
    to VARCHAR(30). Idempotent: does nothing once the column is already text.
    """

    def statements(self) -> Sequence[str]:
        """
        Returns:
            Sequence[str]: DO block that migrates numero_lote when needed.
        """
        return (
            f"""
        DO $$
        BEGIN
            IF EXISTS (
                SELECT 1
                FROM information_schema.columns
                WHERE table_schema = '{DB_SCHEMA}'
                  AND table_name = 'excell_visa'
                  AND column_name = 'numero_lote'
                  AND data_type <> 'character varying'
            ) THEN
                ALTER TABLE {DB_SCHEMA}.excell_visa
                    ALTER COLUMN numero_lote TYPE VARCHAR(30)
                    USING CAST(numero_lote AS VARCHAR(30));
            END IF;
        END $$;
        """,
        )


# Migración de numero_lote: se ejecuta justo después de crear excell_visa
EXCELL_VISA_NUMERO_LOTE_MIGRATION = ExcellVisaNumeroLoteMigration()


class ExcellVisaTextoMigration:
    """
    Adds the texto column (TEXTO column of the VISA batch Excel) to an excell_visa
    table created before it existed. Idempotent: does nothing once the column exists.
    """

    def statements(self) -> Sequence[str]:
        """
        Returns:
            Sequence[str]: ALTER TABLE that adds texto when it is missing.
        """
        return (
            f"ALTER TABLE {DB_SCHEMA}.excell_visa ADD COLUMN IF NOT EXISTS texto VARCHAR(50);",
        )


# Migración de texto: se ejecuta después de crear excell_visa
EXCELL_VISA_TEXTO_MIGRATION = ExcellVisaTextoMigration()

CONTRAPARTIDA_CLIENTES = TableSchema(
    "contrapartida_clientes",
    """
    clase_factura VARCHAR(50) PRIMARY KEY,
    cuenta_contable VARCHAR(20) NOT NULL
""",
)

CONTRAPARTIDA_PROVEEDORES = TableSchema(
    "contrapartida_proveedores",
    """
    numero VARCHAR(10) PRIMARY KEY,
    proveedor VARCHAR(100),
    cuenta_gasto VARCHAR(20),
    clase_documento VARCHAR(10),
    pep VARCHAR(20)
""",
)

INDICADOR_IMPUESTO = TableSchema(
    "indicador_impuesto",
    """
    pep VARCHAR(10) PRIMARY KEY,
    literal VARCHAR(100),
    financiero VARCHAR(2)
""",
)

INDICADOR_IVA = TableSchema(
    "indicador_iva",
    """
    indicadores_iva VARCHAR(10) PRIMARY KEY,
    tasa VARCHAR(10),
    tipo VARCHAR(100),
    prorrata VARCHAR(10)
""",
)

CLASE_FACTURAS_EMITIDAS = TableSchema(
    "clase_facturas_emitidas",
    """
    pep VARCHAR(20) PRIMARY KEY,
    clase_factura VARCHAR(50) NOT NULL
""",
)

EMITIDAS_IBAN_VTO_FACTORING = TableSchema(
    "emitidas_iban_vto_factoring",
    """
    codigo INTEGER PRIMARY KEY,
    cliente VARCHAR(150) NOT NULL,
    vencimiento VARCHAR(50),
    iban VARCHAR(34),
    factoring TEXT
""",
)

# Tablas manuales en el orden de creación (excell_visa se crea aparte, la primera)
MANUAL_TABLES = (
    CONTRAPARTIDA_CLIENTES,
    CONTRAPARTIDA_PROVEEDORES,
    INDICADOR_IMPUESTO,
    INDICADOR_IVA,
    CLASE_FACTURAS_EMITIDAS,
    EMITIDAS_IBAN_VTO_FACTORING,
)
