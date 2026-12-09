"""
Manual tables, loaded by periodic_import.py (PERIODIC_IMPORTS and VISA batches).
"""

from database.schemas.table_schema import TableSchema

EXCELL_VISA = TableSchema(
    "excell_visa",
    """
    id SERIAL PRIMARY KEY,
    factura VARCHAR(50) NOT NULL,
    cuenta_contable VARCHAR(20) NOT NULL,
    pep VARCHAR(20) NOT NULL,
    numero_lote BIGINT NOT NULL,
    UNIQUE (factura, numero_lote)
""",
)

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
