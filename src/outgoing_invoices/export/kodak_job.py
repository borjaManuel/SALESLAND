"""
Kodak Info Input job that receives the outgoing invoices, and the index field
each extracted value goes to.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class KodakFieldType:
    """Field type declared in the import XML (same name and data type as in the job)."""

    name: str
    data_type: str
    length: int
    date_time_pattern: str | None = None


@dataclass(frozen=True)
class KodakJob:
    """Names of the job, document class and form type, and the index fields used."""

    job_name: str
    document_class: str
    form_type: str
    field_types: tuple[KodakFieldType, ...]
    # Campo del job -> nombre de su tipo
    fields: dict[str, str] = field(default_factory=dict)


STRING = KodakFieldType("String", "CHAR", 300)
INTEGER = KodakFieldType("Int", "INTEGER", 20)
DATE = KodakFieldType("Date", "DATE", 20, "d/M/yy")

# Job de facturas emitidas; el tipo de formulario lleva un espacio al final, como en Kodak
OUTGOING_INVOICES_JOB = KodakJob(
    job_name="SALESLAND_FACTURAS_EMITIDAS",
    document_class="EMITIDAS",
    form_type="Form Type ",
    field_types=(STRING, INTEGER, DATE),
    fields={
        "OriginalFilename": STRING.name,
        "FechaFactura": DATE.name,
        "AutoFactura": INTEGER.name,
        "Nombre_Cliente": STRING.name,
        "CIF_Cliente": STRING.name,
        "ImporteTotal": STRING.name,
        "BaseImponibleTotal": STRING.name,
        # Total de IVA de la factura (mismo importe que IVADetail, en el campo de cabecera)
        "Total_IVA": STRING.name,
        "Email_Envio": STRING.name,
        # Ruta del PDF adjunto del correo (solo en facturas que llegan en subcarpeta con su PDF)
        "PathAdjunto": STRING.name,
    },
)

# Las tablas del job viajan como propiedades "multi.<Columna>": valores separados por "|",
# una posición por fila (las reparte en filas el preProcess del job)
TABLE_PROPERTY_PREFIX = "multi."
MULTI_VALUE_SEPARATOR = "|"

# Columnas de cada tabla del job, en el orden en que se envían
CUENTA_PARTIDA_COLUMNS = ("PEP", "BaseImponible")
DETALLE_IMPUESTO_COLUMNS = ("BaseImponibleDetail", "Rate", "IVADetail")
ITEMS_COLUMNS = ("Descripcion", "Cantidad")
