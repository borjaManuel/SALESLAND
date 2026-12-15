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

    # Estados del envío por correo al cliente (los gestiona el invoice_sender, independientes de la carga en SAP):
    # PENDIENTE (por procesar), ENVIADO, NO_APLICA (sin correo: se genera el PDF pero no se envía) y ERROR
    SEND_STATUSES = ("PENDIENTE", "ENVIADO", "NO_APLICA", "ERROR")

    # Columnas del envío por correo (nombre, tipo SQL) añadidas también a las tablas ya existentes
    SEND_COLUMNS = (
        ("estado_envio", "VARCHAR(20) NOT NULL DEFAULT 'PENDIENTE'"),
        ("fecha_envio", "TIMESTAMP"),
        ("mensaje_envio", "VARCHAR(1000)"),
        ("ruta_pdf", "VARCHAR(500)"),
        # Intentos de envío realizados (al llegar al máximo configurado, la factura pasa a ERROR)
        ("intentos_envio", "INTEGER NOT NULL DEFAULT 0"),
    )

    # Columnas jsonb con las tablas del documento de Kodak (todas deben ser arrays)
    JSON_ARRAY_COLUMNS = ("lineas", "impuestos", "items", "detalle_irpf")

    # Columnas renombradas al nombre del campo de Kodak (nombre anterior -> nombre actual)
    RENAMED_COLUMNS = (
        ("fichero_original", "original_filename"),
        ("autofactura", "auto_factura"),
        ("cuenta", "codigo_cliente"),
    )

    # Columnas ampliadas a TEXT en tablas ya existentes (factoring: texto legal de cesión, de cientos de caracteres)
    WIDENED_TEXT_COLUMNS = ("factoring",)

    # Columnas eliminadas de tablas creadas con definiciones anteriores
    # (base_imponible_irpf / irpf_detail: DetalleIRPF se guarda completo en detalle_irpf)
    DROPPED_COLUMNS = ("clase_cuenta", "base_imponible_irpf", "irpf_detail")

    def statements(self) -> Sequence[str]:
        """
        Returns the DDL statements in execution order.

        Returns:
            Sequence[str]: Table and indexes statements.
        """
        # Solo la tabla y sus índices: las tablas del documento se consultan directamente del JSON
        return (
            self._create_table(),
            self._drop_removed_columns(),
            self._rename_columns_to_kodak_fields(),
            self._add_missing_json_columns(),
            self._add_missing_send_columns(),
            self._widen_text_columns(),
            self._create_document_index(),
            self._create_pending_index(),
            self._create_pending_to_send_index(),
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
        send_columns = ",\n            ".join(f"{name:<21} {definition}" for name, definition in self.SEND_COLUMNS)
        # Cada columna de datos se llama como su campo de la clase EMITIDAS de Kodak, en snake_case
        return f"""
        CREATE TABLE IF NOT EXISTS {self.TABLE} (
            id                    BIGSERIAL     PRIMARY KEY,
            documento_id          VARCHAR(50)   NOT NULL,
            version               INTEGER       NOT NULL,
            lote_id               VARCHAR(50),
            lote_nombre           VARCHAR(255),
            original_filename     VARCHAR(255),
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
            auto_factura          BOOLEAN,
            codigo_cliente        VARCHAR(20),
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
            condicion_pago        VARCHAR(50),
            vencimiento           VARCHAR(50),
            iban                  VARCHAR(34),
            factoring             TEXT,
            estado                VARCHAR(20)   NOT NULL DEFAULT 'PENDIENTE',
            fecha_estado          TIMESTAMP     NOT NULL DEFAULT now(),
            mensaje_estado        VARCHAR(1000),
            lineas                JSONB         NOT NULL DEFAULT '[]'::jsonb,
            impuestos             JSONB         NOT NULL DEFAULT '[]'::jsonb,
            items                 JSONB         NOT NULL DEFAULT '[]'::jsonb,
            detalle_irpf          JSONB         NOT NULL DEFAULT '[]'::jsonb,
            {send_columns},
            CONSTRAINT uq_facturas_emitidas_documento_version UNIQUE (documento_id, version),
            {array_checks},
            CONSTRAINT ck_facturas_emitidas_estado CHECK (estado IN ({statuses})),
            {self._send_status_check()}
        );
        """

    def _drop_removed_columns(self) -> str:
        """
        Returns:
            str: Migration that removes the DROPPED_COLUMNS from a table created before they were dropped.
        """
        drops = ", ".join(
            f"DROP COLUMN IF EXISTS {column}" for column in self.DROPPED_COLUMNS
        )
        # Idempotente: no hace nada si las columnas ya no existen (tablas creadas con la definición actual)
        return f"""
        ALTER TABLE {self.TABLE} {drops};
        """

    def _rename_columns_to_kodak_fields(self) -> str:
        """
        Returns:
            str: Migration that renames the columns of a table created with the previous names.
        """
        schema, table = self.TABLE.split(".")
        renames = "\n".join(f"""
            IF EXISTS (SELECT 1 FROM information_schema.columns
                        WHERE table_schema = '{schema}' AND table_name = '{table}' AND column_name = '{old}')
               AND NOT EXISTS (SELECT 1 FROM information_schema.columns
                        WHERE table_schema = '{schema}' AND table_name = '{table}' AND column_name = '{new}') THEN
                ALTER TABLE {self.TABLE} RENAME COLUMN {old} TO {new};
            END IF;""" for old, new in self.RENAMED_COLUMNS)
        # Idempotente: solo renombra si existe el nombre anterior y aún no existe el nuevo
        return f"""
        DO $migracion$
        BEGIN{renames}
        END
        $migracion$;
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

    def _send_status_check(self) -> str:
        """
        Returns:
            str: CHECK constraint of the send status.
        """
        statuses = ", ".join(f"'{status}'" for status in self.SEND_STATUSES)
        return f"CONSTRAINT ck_facturas_emitidas_estado_envio CHECK (estado_envio IN ({statuses}))"

    def _add_missing_send_columns(self) -> str:
        """
        Returns:
            str: Migration that adds the SEND_COLUMNS (and the send status check) missing in an existing table.
        """
        schema = self.TABLE.split(".")[0]
        additions = "\n".join(
            f"            ALTER TABLE {self.TABLE} ADD COLUMN IF NOT EXISTS {name} {definition};"
            for name, definition in self.SEND_COLUMNS
        )
        statuses_present = " ".join(f"AND check_clause LIKE '%''{status}''%'" for status in self.SEND_STATUSES)
        # Idempotente; las filas existentes quedan con estado_envio = PENDIENTE (se procesarían).
        # La restricción se rehace solo si le falta algún estado de SEND_STATUSES (p. ej. NO_APLICA)
        return f"""
        DO $migracion$
        BEGIN
{additions}
            IF NOT EXISTS (SELECT 1 FROM information_schema.check_constraints
                            WHERE constraint_schema = '{schema}'
                                AND constraint_name = 'ck_facturas_emitidas_estado_envio'
                                {statuses_present}) THEN
                ALTER TABLE {self.TABLE} DROP CONSTRAINT IF EXISTS ck_facturas_emitidas_estado_envio;
                ALTER TABLE {self.TABLE} ADD {self._send_status_check()};
            END IF;
        END
        $migracion$;
        """

    def _widen_text_columns(self) -> str:
        """
        Returns:
            str: Migration that turns the WIDENED_TEXT_COLUMNS into TEXT (no data is lost or rewritten).
        """
        alters = ", ".join(f"ALTER COLUMN {column} TYPE TEXT" for column in self.WIDENED_TEXT_COLUMNS)
        # Idempotente: de VARCHAR a TEXT no reescribe la tabla y sobre TEXT no hace nada
        return f"""
        ALTER TABLE {self.TABLE} {alters};
        """

    def _create_pending_to_send_index(self) -> str:
        """
        Returns:
            str: Partial index used by the invoice sender to read the invoices pending to be e-mailed.
        """
        return f"""
        CREATE INDEX IF NOT EXISTS ix_facturas_emitidas_pendientes_envio
            ON {self.TABLE} (id) WHERE estado_envio = 'PENDIENTE';
        """

    def _add_missing_json_columns(self) -> str:
        """
        Returns:
            str: Migration that adds the JSON_ARRAY_COLUMNS (and their array check) missing in an existing table.
        """
        schema, table = self.TABLE.split(".")
        additions = "\n".join(f"""
            ALTER TABLE {self.TABLE} ADD COLUMN IF NOT EXISTS {column} JSONB NOT NULL DEFAULT '[]'::jsonb;
            IF NOT EXISTS (SELECT 1 FROM information_schema.table_constraints
                            WHERE constraint_schema = '{schema}' AND table_name = '{table}'
                                AND constraint_name = 'ck_facturas_emitidas_{column}_array') THEN
                ALTER TABLE {self.TABLE} ADD CONSTRAINT ck_facturas_emitidas_{column}_array
                    CHECK (jsonb_typeof({column}) = 'array');
            END IF;""" for column in self.JSON_ARRAY_COLUMNS)
        # Idempotente: las columnas y restricciones que ya existen no se tocan
        return f"""
        DO $migracion$
        BEGIN{additions}
        END
        $migracion$;
        """
