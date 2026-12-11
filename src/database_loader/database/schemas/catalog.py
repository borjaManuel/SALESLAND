"""
Every schema created by DatabaseInitializer, in creation order.
"""

from database.schemas.manual_tables import (
    EXCELL_VISA,
    EXCELL_VISA_NUMERO_LOTE_MIGRATION,
    EXCELL_VISA_TEXTO_MIGRATION,
    MANUAL_TABLES,
)
from database.schemas.outgoing_invoices import OutgoingInvoicesSchema
from database.schemas.received_invoices import ReceivedInvoicesSchema
from database.schemas.sap_tables import SAP_TABLES

# Orden de creación: VISA (y sus migraciones), tablas de SAP, tablas manuales y salida de Kodak (recibidas y emitidas)
DEFAULT_SCHEMAS = (
    EXCELL_VISA,
    EXCELL_VISA_NUMERO_LOTE_MIGRATION,
    EXCELL_VISA_TEXTO_MIGRATION,
    *SAP_TABLES,
    *MANUAL_TABLES,
    ReceivedInvoicesSchema(),
    OutgoingInvoicesSchema(),
)
