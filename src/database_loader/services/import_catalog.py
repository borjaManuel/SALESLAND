"""
Catalog of the Excel imports: which file is loaded by which loader.

- SAP_IMPORTS: SAP master data, loaded by main.py from DATA_DIR.
- PERIODIC_IMPORTS: manual tables, loaded by periodic_import.py from
  PERIODIC_DATA_DIR and moved to history once imported.
"""

from dataclasses import dataclass

from loaders.anla_loader import AnlaLoader
from loaders.clase_facturas_emitidas_loader import ClaseFacturasEmitidasLoader
from loaders.contrapartida_clientes_loader import ContrapartidaClientesLoader
from loaders.contrapartida_proveedores_loader import ContrapartidaProveedoresLoader
from loaders.emitidas_iban_vto_factoring_loader import EmitidasIbanVTOFactoringLoader
from loaders.indicador_impuesto_loader import IndicadorImpuestoLoader
from loaders.indicadores_iva_loader import IndicadorIvaLoader
from loaders.kna1_loader import Kna1Loader
from loaders.knb1_loader import Knb1Loader
from loaders.lfa1_loader import Lfa1Loader
from loaders.lfb1_loader import Lfb1Loader
from loaders.lfbw_loader import LfbwLoader
from loaders.proj_loader import ProjLoader
from loaders.ska1_loader import Ska1Loader
from loaders.t003_loader import T003Loader
from loaders.t007a_loader import T007aLoader
from loaders.t059z_loader import T059zLoader


@dataclass(frozen=True)
class ImportSource:
    """
    An Excel file and the loader that imports it.

    Attributes:
        file (str): Excel file name.
        loader (type): Loader class, built with the Database instance.
    """

    file: str
    loader: type


# Maestros de SAP: los carga main.py desde DATA_DIR, en este orden
SAP_IMPORTS = (
    ImportSource("KNA1.xlsx", Kna1Loader),
    ImportSource("ANLA.xlsx", AnlaLoader),
    ImportSource("KNB1.xlsx", Knb1Loader),
    ImportSource("LFA1.xlsx", Lfa1Loader),
    ImportSource("LFB1.xlsx", Lfb1Loader),
    ImportSource("LFBW.xlsx", LfbwLoader),
    ImportSource("PROJ.xlsx", ProjLoader),
    ImportSource("SKA1.xlsx", Ska1Loader),
    ImportSource("T007A.xlsx", T007aLoader),
    ImportSource("T059Z.xlsx", T059zLoader),
    # Al final: si falta su Excel, el resto de maestros ya se ha cargado
    ImportSource("T003.xlsx", T003Loader),
)

# Tablas manuales: las carga periodic_import.py desde PERIODIC_DATA_DIR, en este orden
# (los ficheros VISA tienen su propio tratamiento en PeriodicImportService)
PERIODIC_IMPORTS = (
    ImportSource("CONTRAPARTIDA_CLIENTES.xlsx", ContrapartidaClientesLoader),
    ImportSource("CONTRAPARTIDA_PROVEEDORES.xlsx", ContrapartidaProveedoresLoader),
    ImportSource("INDICADOR_IMPUESTO.xlsx", IndicadorImpuestoLoader),
    ImportSource("INDICADOR_IVA.xlsx", IndicadorIvaLoader),
    ImportSource("CLASE_FACTURAS_EMITIDAS.xlsx", ClaseFacturasEmitidasLoader),
    ImportSource("EMITIDA_IBAN_VTO_FACTORING.xlsx", EmitidasIbanVTOFactoringLoader),
)
