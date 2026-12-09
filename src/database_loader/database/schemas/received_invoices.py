"""
DDL of the received invoices table written by the Kodak Info Input export
(job SALESLAND_RECIBIDAS_V1) and read by the customer's SAP loading process.
"""

from typing import Sequence

from config.database import DB_SCHEMA


class ReceivedInvoicesSchema:
    """
    Provides the DDL statements of the received invoices output table.

    One row per export of a Kodak document (versioned), the posting lines
    (Cuenta Partida) stored as a JSONB array, and the SAP loading status
    managed by the customer's process.
    All statements are idempotent, so they can run on every start-up.
    """

    TABLE = f"{DB_SCHEMA}.facturas_recibidas"
    LINES_VIEW = f"{DB_SCHEMA}.facturas_recibidas_lineas_v"

    # Estados: Kodak inserta PENDIENTE y marca SUSTITUIDA; OK / KO / EN_PROCESO los pone la carga en SAP
    STATUSES = ("PENDIENTE", "EN_PROCESO", "OK", "KO", "SUSTITUIDA")

    def statements(self) -> Sequence[str]:
        """
        Returns the DDL statements in execution order.

        Returns:
            Sequence[str]: Table, indexes and lines view statements.
        """
        return (
            self._create_table(),
            self._create_document_index(),
            self._create_pending_index(),
            self._create_lines_view(),
        )

    def _create_table(self) -> str:
        """
        Returns:
            str: CREATE TABLE statement of the received invoices table.
        """
        statuses = ", ".join(f"'{status}'" for status in self.STATUSES)
        return f"""
        CREATE TABLE IF NOT EXISTS {self.TABLE} (
            id                   BIGSERIAL     PRIMARY KEY,
            documento_id         VARCHAR(50)   NOT NULL,
            version              INTEGER       NOT NULL,
            lote_id              VARCHAR(50),
            lote_nombre          VARCHAR(255),
            fichero_original     VARCHAR(255),
            fecha_exportacion    TIMESTAMP     NOT NULL DEFAULT now(),
            fecha_factura        DATE,
            fecha_contable       DATE,
            sociedad             VARCHAR(10),
            moneda               VARCHAR(5),
            clase_documento      VARCHAR(5),
            referencia           VARCHAR(100),
            texto_cabecera       VARCHAR(255),
            clase_cuenta         CHAR(1)       NOT NULL DEFAULT 'K',
            cuenta               VARCHAR(20),
            importe_total        NUMERIC(15,2),
            indicador_retencion  VARCHAR(10),
            base_imponible_irpf  NUMERIC(15,2),
            irpf_detail          NUMERIC(15,2),
            forma_pago           VARCHAR(50),
            estado               VARCHAR(20)   NOT NULL DEFAULT 'PENDIENTE',
            fecha_estado         TIMESTAMP     NOT NULL DEFAULT now(),
            mensaje_estado       VARCHAR(1000),
            lineas               JSONB         NOT NULL DEFAULT '[]'::jsonb,
            CONSTRAINT uq_facturas_recibidas_documento_version UNIQUE (documento_id, version),
            CONSTRAINT ck_facturas_recibidas_lineas_array CHECK (jsonb_typeof(lineas) = 'array'),
            CONSTRAINT ck_facturas_recibidas_estado CHECK (estado IN ({statuses}))
        );
        """

    def _create_document_index(self) -> str:
        """
        Returns:
            str: Index used to find the versions of a document.
        """
        return f"""
        CREATE INDEX IF NOT EXISTS ix_facturas_recibidas_documento
            ON {self.TABLE} (documento_id);
        """

    def _create_pending_index(self) -> str:
        """
        Returns:
            str: Partial index used by the SAP loading process to read pending invoices.
        """
        return f"""
        CREATE INDEX IF NOT EXISTS ix_facturas_recibidas_pendientes
            ON {self.TABLE} (id) WHERE estado = 'PENDIENTE';
        """

    def _create_lines_view(self) -> str:
        """
        Returns:
            str: View that exposes the JSON posting lines as rows.
        """
        # CREATE OR REPLACE: idempotente, como el resto de sentencias
        return f"""
        CREATE OR REPLACE VIEW {self.LINES_VIEW} AS
        SELECT c.id AS cabecera_id, c.documento_id, c.version, c.estado, l.*
        FROM {self.TABLE} c
        CROSS JOIN LATERAL jsonb_to_recordset(c.lineas) AS l(
            linea INTEGER, clase_cuenta CHAR(1), cuenta VARCHAR(20), base_imponible NUMERIC(15,2),
            indicador_impuesto VARCHAR(10), iva_lineas NUMERIC(15,2), pep VARCHAR(50));
        """
