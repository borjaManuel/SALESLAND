"""
DDL of the outgoing invoices table written by the Kodak Info Input export
(job SALESLAND_FACTURAS_EMITIDAS) and read by the customer's SAP loading process.
"""

from typing import Sequence

from config.database import DB_SCHEMA


class OutgoingInvoicesSchema:
    """
    Provides the DDL statements of the outgoing invoices output table.

    Same design as the received invoices table (facturas_recibidas): one row per
    export of a Kodak document (versioned), the table fields of the document
    stored as JSONB arrays, and the SAP loading status managed by the customer's process.
    All statements are idempotent, so they can run on every start-up.
    """

    TABLE = f"{DB_SCHEMA}.facturas_emitidas"

    # Estados: Kodak inserta PENDIENTE y marca SUSTITUIDA; OK / KO / EN_PROCESO los pone la carga en SAP
    STATUSES = ("PENDIENTE", "EN_PROCESO", "OK", "KO", "SUSTITUIDA")

    # Columnas jsonb con las tablas del documento de Kodak (todas deben ser arrays)
    JSON_ARRAY_COLUMNS = ("lineas", "impuestos", "items")

    def statements(self) -> Sequence[str]:
        """
        Returns the DDL statements in execution order.

        Returns:
            Sequence[str]: Table and indexes statements.
        """
        # Solo la tabla y sus índices: las tablas del documento se consultan directamente del JSON
        return (
            self._create_table(),
            self._drop_account_class_column(),
            self._create_document_index(),
            self._create_pending_index(),
        )

    def _create_table(self) -> str:
        """
        Returns:
            str: CREATE TABLE statement of the outgoing invoices table.
        """
        statuses = ", ".join(f"'{status}'" for status in self.STATUSES)
        array_checks = ",\n            ".join(
            f"CONSTRAINT ck_facturas_emitidas_{column}_array CHECK (jsonb_typeof({column}) = 'array')"
            for column in self.JSON_ARRAY_COLUMNS
        )
        # Mismas columnas comunes que facturas_recibidas; las propias de emitidas van agrupadas
        return f"""
        CREATE TABLE IF NOT EXISTS {self.TABLE} (
            id                    BIGSERIAL     PRIMARY KEY,
            documento_id          VARCHAR(50)   NOT NULL,
            version               INTEGER       NOT NULL,
            lote_id               VARCHAR(50),
            lote_nombre           VARCHAR(255),
            fichero_original      VARCHAR(255),
            path_adjunto          VARCHAR(500),
            fecha_exportacion     TIMESTAMP     NOT NULL DEFAULT now(),
            fecha_factura         DATE,
            fecha_contable        DATE,
            sociedad              VARCHAR(10),
            moneda                VARCHAR(5),
            factura_abono         VARCHAR(20),
            clase_factura         VARCHAR(50),
            clase_factura_codigo  VARCHAR(20),
            referencia            VARCHAR(100),
            texto_cabecera        VARCHAR(255),
            autofactura           BOOLEAN,
            cuenta                VARCHAR(20),
            cif_cliente           VARCHAR(30),
            nombre_cliente        VARCHAR(255),
            codigo_pais           VARCHAR(5),
            pep_cliente           VARCHAR(50),
            email_envio           VARCHAR(255),
            importe_total         NUMERIC(15,2),
            base_imponible_total  NUMERIC(15,2),
            total_iva             NUMERIC(15,2),
            total_irpf            NUMERIC(15,2),
            indicador_retencion   VARCHAR(10),
            base_imponible_irpf   NUMERIC(15,2),
            irpf_detail           NUMERIC(15,2),
            condicion_pago        VARCHAR(50),
            vencimiento           VARCHAR(50),
            iban                  VARCHAR(34),
            factoring             VARCHAR(50),
            estado                VARCHAR(20)   NOT NULL DEFAULT 'PENDIENTE',
            fecha_estado          TIMESTAMP     NOT NULL DEFAULT now(),
            mensaje_estado        VARCHAR(1000),
            lineas                JSONB         NOT NULL DEFAULT '[]'::jsonb,
            impuestos             JSONB         NOT NULL DEFAULT '[]'::jsonb,
            items                 JSONB         NOT NULL DEFAULT '[]'::jsonb,
            CONSTRAINT uq_facturas_emitidas_documento_version UNIQUE (documento_id, version),
            {array_checks},
            CONSTRAINT ck_facturas_emitidas_estado CHECK (estado IN ({statuses}))
        );
        """

    def _drop_account_class_column(self) -> str:
        """
        Returns:
            str: Migration that removes clase_cuenta from a table created before it was dropped.
        """
        # Idempotente: no hace nada si la columna ya no existe (tablas creadas con la definición actual)
        return f"""
        ALTER TABLE {self.TABLE} DROP COLUMN IF EXISTS clase_cuenta;
        """

    def _create_document_index(self) -> str:
        """
        Returns:
            str: Index used to find the versions of a document.
        """
        return f"""
        CREATE INDEX IF NOT EXISTS ix_facturas_emitidas_documento
            ON {self.TABLE} (documento_id);
        """

    def _create_pending_index(self) -> str:
        """
        Returns:
            str: Partial index used by the SAP loading process to read pending invoices.
        """
        return f"""
        CREATE INDEX IF NOT EXISTS ix_facturas_emitidas_pendientes
            ON {self.TABLE} (id) WHERE estado = 'PENDIENTE';
        """
