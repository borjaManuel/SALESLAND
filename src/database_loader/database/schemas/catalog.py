"""
Every schema created by DatabaseInitializer, in creation order.
"""

from database.schemas.manual_tables import EXCELL_VISA, MANUAL_TABLES
from database.schemas.received_invoices import ReceivedInvoicesSchema
from database.schemas.sap_tables import SAP_TABLES

# Mismo orden que el inicializador original: VISA, tablas de SAP, tablas manuales y salida de Kodak
DEFAULT_SCHEMAS = (
    EXCELL_VISA,
    *SAP_TABLES,
    *MANUAL_TABLES,
    ReceivedInvoicesSchema(),
)
