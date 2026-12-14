"""
Input scenarios and outcome serialisation shared by the tests and by
generate_golden.py (so both always use exactly the same inputs).
"""

import contextlib

import numpy as np
import pandas as pd

from loaders.clase_facturas_emitidas_loader import ClaseFacturasEmitidasLoader
from loaders.contrapartida_clientes_loader import ContrapartidaClientesLoader
from loaders.contrapartida_proveedores_loader import ContrapartidaProveedoresLoader
from loaders.emitidas_iban_vto_factoring_loader import EmitidasIbanVTOFactoringLoader
from loaders.indicador_impuesto_loader import IndicadorImpuestoLoader
from loaders.indicadores_iva_loader import IndicadorIvaLoader
from loaders.kna1_loader import Kna1Loader
from loaders.visa_loader import VisaLoader
from mappings.visa_mapping import VISA_MAPPING
from services.import_catalog import SAP_IMPORTS


class FakeConnection:
    """Connection that records every execute() call instead of running it."""

    def __init__(self, calls, fail):
        self.calls = calls
        self.fail = fail

    def execute(self, statement, parameters=None):
        # Se guarda el SQL y los parámetros; con fail=True simula una caída de la base de datos
        self.calls.append((str(statement), parameters))
        if self.fail:
            raise RuntimeError("database unavailable")


class FakeEngine:
    """Engine whose begin() yields a FakeConnection."""

    def __init__(self, calls, fail):
        self.calls = calls
        self.fail = fail

    @contextlib.contextmanager
    def begin(self):
        yield FakeConnection(self.calls, self.fail)


class FakeDatabase:
    """Stand-in for database.connection.Database: no PostgreSQL needed."""

    def __init__(self, fail=False):
        self.calls = []
        self.engine = FakeEngine(self.calls, fail)


def serialise_value(value):
    """
    Returns:
        list: [type name, repr] of a value sent to the database.
    """
    return [type(value).__name__, repr(value)]


def run_load(loader_class, dataframe, *args, fail=False):
    """
    Runs loader.load() against a FakeDatabase.

    Returns:
        dict: {"error": "<Type>: <message>"} or {"records": [...]} with the
              parameters sent to the database, each value as [type, repr].
    """
    database = FakeDatabase(fail=fail)
    loader = loader_class(database)
    try:
        loader.load(dataframe.copy(), *args)
    except Exception as error:  # noqa: BLE001 - el resultado esperado puede ser cualquier excepción
        return {"error": f"{type(error).__name__}: {error}"}
    records = []
    for _, parameters in database.calls:
        for record in parameters:
            records.append({key: serialise_value(value) for key, value in record.items()})
    return {"records": records}


# ----------------------------------------------------------------------------
# Tablas de SAP: mismo DataFrame con distintos formatos de fecha
# ----------------------------------------------------------------------------

DATE_SETS = {
    "iso": ["2024-03-15", "2023-12-01", "", None],
    "iso_hora": ["2024-03-15 00:00:00", "2021-01-31 00:00:00", None, "2020-02-29 00:00:00"],
    "dia_mes": ["15/03/2024", "03/04/2024", "31/12/2023", None],
    "mezcla": ["03/04/2024", "abc", "", "2024-03-15"],
    "otros": ["20240315", "2024.03.15", None, "1/2/2024"],
}

DATE_COLUMNS = ("erdat", "plfaz", "plsez")

# Claves: nunca vacías, para que la carga no falle por la validación
KEY_COLUMNS = {
    "kunnr", "lifnr", "bukrs", "anln1", "anln2", "pspid", "ktopl", "saknr",
    "kalsm", "mwskz", "land1", "witht", "wt_withcd", "blart",
}


def sap_dataframe(mapping, dates):
    """
    Builds an Excel-like DataFrame (text values) for a SAP mapping.

    Args:
        mapping (dict): Excel column -> table column.
        dates (list): Values of the date columns, one per row.

    Returns:
        pd.DataFrame: Input DataFrame.
    """
    rows = []
    for index, date_value in enumerate(dates):
        row = {}
        for excel_column, column in mapping.items():
            if column in DATE_COLUMNS:
                row[excel_column] = date_value
            elif column == "wt_wtreci":
                row[excel_column] = ["21,5", "15", None, "7.25"][index % 4]
            elif index == 2 and column not in KEY_COLUMNS:
                row[excel_column] = None
            else:
                row[excel_column] = str(index)
        rows.append(row)
    return pd.DataFrame(rows, dtype=object)


def sap_cases():
    """
    Yields:
        tuple: (case id, loader class, DataFrame) for every SAP loader and date set.
    """
    import importlib

    for source in SAP_IMPORTS:
        module = importlib.import_module(source.loader.__module__)
        mapping_name = next(name for name in vars(module) if name.endswith("_MAPPING"))
        mapping = getattr(module, mapping_name)
        for date_set, dates in DATE_SETS.items():
            yield f"{source.loader.__name__}|{date_set}", source.loader, sap_dataframe(mapping, dates)


# ----------------------------------------------------------------------------
# Tablas manuales: fichero válido y variaciones de cada columna
# ----------------------------------------------------------------------------

MANUAL_SPECS = {
    ClaseFacturasEmitidasLoader: {"PEP": ["P1", "P2", "P3"], "CLASE DE FACTURA": ["A", "B", "C"]},
    ContrapartidaClientesLoader: {"CLASE DE FACTURA": ["A", "B", "C"], "CUENTA CONTABLE": ["700", "701", "702"]},
    ContrapartidaProveedoresLoader: {
        "NUMERO": ["1", "2", "3"], "PROVEEDOR": ["X", "Y", "Z"], "CUENTA DE GASTO": ["600", "601", "602"],
        "CLASE DE DOCUMENTO": ["KR", "KG", "AQ"], "PEP": ["911", "912", "913"],
    },
    EmitidasIbanVTOFactoringLoader: {
        "CODIGO": ["1", "2", "3"], "CLIENTE": ["C1", "C2", "C3"], "VENCIMIENTO": ["30", "60", "90"],
        "IBAN": ["ES1", "ES2", "ES3"], "FACTORING": ["SI", "NO", "SI"],
    },
    IndicadorImpuestoLoader: {"PEP": ["911", "912", "913"], "LITERAL": ["L1", "L2", "L3"], "FINANCIERO": ["SI", "NO", "SI"]},
    IndicadorIvaLoader: {
        "INDICADORES IVA": ["S1", "S2", "S3"], "TASA": ["0.21", "0.1", "21%"],
        "TIPO": ["T1", "T2", "T3"], "PRORRATA": ["0", "", None],
    },
}

# Longitud que supera el límite de cada columna
TOO_LONG = {
    "PEP": 60, "CLASE DE FACTURA": 60, "CUENTA CONTABLE": 30, "NUMERO": 12, "PROVEEDOR": 120,
    "CUENTA DE GASTO": 30, "CLASE DE DOCUMENTO": 12, "CODIGO": 5, "CLIENTE": 160, "VENCIMIENTO": 60,
    "IBAN": 40, "FACTORING": 300, "LITERAL": 120, "FINANCIERO": 3, "INDICADORES IVA": 12, "TASA": 12,
    "TIPO": 120, "PRORRATA": 12,
}

NBSP = "\u00a0"


def manual_cases():
    """
    Yields:
        tuple: (case id, loader class, DataFrame) for every manual loader and variation.
    """
    for loader_class, spec in MANUAL_SPECS.items():
        base = pd.DataFrame(spec, dtype=object)
        cases = [
            ("valido", base),
            ("sin_registros", base.iloc[0:0]),
            ("columna_extra", base.assign(EXTRA="e")),
            ("espacios_en_valores", base.map(lambda v: f"  {v}  " if isinstance(v, str) else v)),
        ]
        headers = base.copy()
        headers.columns = [f" {column.replace(' ', NBSP)} " for column in base.columns]
        cases.append(("cabeceras_con_espacios", headers))
        for column in base.columns:
            cases.append((f"falta|{column}", base.drop(columns=[column])))
            for label, value in [
                ("nan", np.nan), ("none", None), ("blanco", "   "), ("vacio", ""),
                ("largo", "X" * TOO_LONG[column]), ("numerico", 7),
            ]:
                variant = base.copy()
                variant.loc[1, column] = value
                cases.append((f"{label}|{column}", variant))
            duplicated = base.copy()
            duplicated.loc[2, column] = duplicated.loc[0, column]
            cases.append((f"duplicado|{column}", duplicated))
        for name, dataframe in cases:
            yield f"{loader_class.__name__}|{name}", loader_class, dataframe


def kna1_dataframe():
    """
    Returns:
        pd.DataFrame: Two valid KNA1 rows (used with a failing database).
    """
    import importlib

    mapping = importlib.import_module(Kna1Loader.__module__).KNA1_MAPPING
    return pd.DataFrame([{column: str(index) for column in mapping} for index in range(2)], dtype=object)


def visa_dataframe(column=None, length=None):
    """
    Args:
        column (str, optional): Table column whose first value gets the given length.
        length (int, optional): Length of that value.

    Returns:
        pd.DataFrame: Three VISA rows (valid unless a length is given).
    """
    rows = []
    for index in range(3):
        rows.append({
            excel_column: (f"F{index}" if table_column == "factura" else "1")
            for excel_column, table_column in VISA_MAPPING.items()
        })
    if column is not None:
        excel_column = next(key for key, value in VISA_MAPPING.items() if value == column)
        rows[0][excel_column] = "X" * length
    return pd.DataFrame(rows, dtype=object)


# Límites propios de VISA: valor justo en el límite y un carácter más
VISA_LENGTH_CASES = [
    (column, length)
    for column, limit in (("factura", 50), ("cuenta_contable", 20), ("pep", 20), ("texto", 50))
    for length in (limit, limit + 1)
]


def visa_dataframe_without_texto():
    """
    Returns:
        pd.DataFrame: Three VISA rows of an Excel without the TEXTO column (older format).
    """
    return visa_dataframe().drop(columns=["TEXTO"])


def visa_dataframe_blank_texto():
    """
    Returns:
        pd.DataFrame: Three VISA rows whose TEXTO is empty, only blanks and padded text.
    """
    dataframe = visa_dataframe()
    dataframe["TEXTO"] = [None, "   ", "  LIQ.V.COMPRAS.BSCH.1  "]
    return dataframe


def all_cases():
    """
    Yields:
        tuple: (case id, loader class, DataFrame, extra load() arguments, failing database)
        for every scenario, with a working and a failing database.
    """
    for case_id, loader_class, dataframe in list(sap_cases()) + list(manual_cases()):
        for fail in (False, True):
            yield f"{case_id}|{'bd_caida' if fail else 'bd_ok'}", loader_class, dataframe, (), fail
    for fail in (False, True):
        yield f"Kna1Loader|registros_validos|{'bd_caida' if fail else 'bd_ok'}", Kna1Loader, kna1_dataframe(), (), fail
        yield f"VisaLoader|lote_5|{'bd_caida' if fail else 'bd_ok'}", VisaLoader, visa_dataframe(), (5,), fail
    for column, length in VISA_LENGTH_CASES:
        yield f"VisaLoader|longitud|{column}|{length}", VisaLoader, visa_dataframe(column, length), (5,), False
    yield "VisaLoader|sin_columna_texto", VisaLoader, visa_dataframe_without_texto(), (5,), False
    yield "VisaLoader|texto_vacio", VisaLoader, visa_dataframe_blank_texto(), (5,), False
