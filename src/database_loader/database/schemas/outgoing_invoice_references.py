"""
DDL of the reference numbering of the outgoing invoices (job SALESLAND_FACTURAS_EMITIDAS).

Reference format: <series><YY><MM><6-digit number>, e.g. PF2604000528.
- Series: two letters of the invoice class (configured in the Kodak Global Script).
- YY / MM: year and month in which the definitive number is confirmed.
- Number: correlative within the series and month, with no gaps.

The indexing step reserves a provisional number for the open document (so two documents of
the same series opened at the same time show different numbers) and a server step confirms
the definitive number in confirmation order.
"""

from typing import Sequence

from config.database import DB_SCHEMA


class OutgoingInvoiceReferencesSchema:
    """
    Provides the control table of the outgoing invoice references and its functions.

    Only one table: the next definitive number is the highest one confirmed in the series and
    month plus one, computed under a transaction lock of that series, so no counter table is
    needed and confirmed rows (never deleted) guarantee there are no gaps.
    All statements are idempotent, so they can run on every start-up.
    """

    TABLE = f"{DB_SCHEMA}.referencias_facturas_emitidas"
    FORMAT_FUNCTION = f"{DB_SCHEMA}.formatear_referencia_factura_emitida"
    RESERVE_FUNCTION = f"{DB_SCHEMA}.reservar_referencia_factura_emitida"
    CONFIRM_FUNCTION = f"{DB_SCHEMA}.confirmar_referencia_factura_emitida"
    RELEASE_FUNCTION = f"{DB_SCHEMA}.liberar_referencia_factura_emitida"

    # Zona horaria de la fecha de procesamiento (año y mes de la referencia)
    TIME_ZONE = "Europe/Madrid"
    # Dígitos del número correlativo (PF2604 + 000528)
    NUMBER_DIGITS = 6
    # Una reserva sin confirmar deja de contar pasado este tiempo (documento abandonado o borrado)
    RESERVATION_TTL = "8 hours"

    def statements(self) -> Sequence[str]:
        """
        Returns the DDL statements in execution order.

        Returns:
            Sequence[str]: Table, index and functions statements.
        """
        return (
            self._create_table(),
            self._create_pending_reservations_index(),
            self._create_format_function(),
            self._create_reserve_function(),
            self._create_confirm_function(),
            self._create_release_function(),
        )

    def _create_table(self) -> str:
        """
        Returns:
            str: CREATE TABLE of the reference of every document (provisional and definitive).
        """
        return f"""
        CREATE TABLE IF NOT EXISTS {self.TABLE} (
            documento_id            VARCHAR(50)  PRIMARY KEY,
            serie                   VARCHAR(2)   NOT NULL,
            anio                    SMALLINT     NOT NULL,
            mes                     SMALLINT     NOT NULL,
            numero_provisional      INTEGER,
            referencia_provisional  VARCHAR(12),
            fecha_reserva           TIMESTAMP,
            numero_definitivo       INTEGER,
            referencia_definitiva   VARCHAR(12),
            fecha_confirmacion      TIMESTAMP,
            CONSTRAINT ck_referencias_facturas_emitidas_serie CHECK (serie ~ '^[A-Z]{{2}}$'),
            CONSTRAINT ck_referencias_facturas_emitidas_mes CHECK (mes BETWEEN 1 AND 12),
            CONSTRAINT ck_referencias_facturas_emitidas_confirmada
                CHECK ((numero_definitivo IS NULL) = (referencia_definitiva IS NULL)),
            CONSTRAINT uq_referencias_facturas_emitidas_numero
                UNIQUE (serie, anio, mes, numero_definitivo),
            CONSTRAINT uq_referencias_facturas_emitidas_referencia UNIQUE (referencia_definitiva)
        );
        """

    def _create_pending_reservations_index(self) -> str:
        """
        Returns:
            str: Partial index of the reservations not confirmed yet (used to compute provisional numbers).
        """
        return f"""
        CREATE INDEX IF NOT EXISTS ix_referencias_facturas_emitidas_reservas
            ON {self.TABLE} (serie, anio, mes) WHERE numero_definitivo IS NULL;
        """

    def _create_format_function(self) -> str:
        """
        Returns:
            str: Function that formats a reference ('PF', 2026, 4, 528 -> 'PF2604000528').
        """
        digits = self.NUMBER_DIGITS
        return f"""
        CREATE OR REPLACE FUNCTION {self.FORMAT_FUNCTION}(
            p_serie VARCHAR, p_anio SMALLINT, p_mes SMALLINT, p_numero INTEGER)
        RETURNS VARCHAR
        LANGUAGE plpgsql IMMUTABLE
        AS $funcion$
        BEGIN
            -- El número no puede desbordar sus dígitos: se cortaría la referencia
            IF p_numero > {10 ** digits - 1} THEN
                RAISE EXCEPTION 'Numeracion agotada en la serie % % %: %', p_serie, p_anio, p_mes, p_numero;
            END IF;
            RETURN p_serie || right(p_anio::text, 2) || lpad(p_mes::text, 2, '0') || lpad(p_numero::text, {digits}, '0');
        END;
        $funcion$;
        """

    def _period_declarations(self) -> str:
        """
        Returns:
            str: PL/pgSQL declarations of the series (validated later), year and month of processing.
        """
        return f"""
            v_serie  VARCHAR   := upper(btrim(coalesce(p_serie, '')));
            v_ahora  TIMESTAMP := now() AT TIME ZONE '{self.TIME_ZONE}';
            v_anio   SMALLINT  := date_part('year', v_ahora);
            v_mes    SMALLINT  := date_part('month', v_ahora);"""

    def _validate_and_lock(self) -> str:
        """
        Returns:
            str: PL/pgSQL that validates the series and locks it for the rest of the transaction.
        """
        # Bloqueo por serie, año y mes: las reservas y confirmaciones de una serie se hacen de una en una
        return f"""
            IF v_serie !~ '^[A-Z]{{2}}$' THEN
                RAISE EXCEPTION 'Serie de factura no valida: [%]', p_serie;
            END IF;
            PERFORM pg_advisory_xact_lock(hashtext('{self.TABLE}'), hashtext(v_serie || v_anio || '-' || v_mes));"""

    def _create_reserve_function(self) -> str:
        """
        Returns:
            str: Function called when a document is opened for indexing; returns its provisional reference
                (or the definitive one when the document is already confirmed).
        """
        return f"""
        CREATE OR REPLACE FUNCTION {self.RESERVE_FUNCTION}(p_documento_id VARCHAR, p_serie VARCHAR)
        RETURNS VARCHAR
        LANGUAGE plpgsql
        AS $funcion$
        DECLARE{self._period_declarations()}
            v_fila        {self.TABLE}%ROWTYPE;
            v_ultimo      INTEGER;
            v_numero      INTEGER;
            v_referencia  VARCHAR;
        BEGIN
            -- Documento ya confirmado: su referencia es la definitiva
            SELECT * INTO v_fila FROM {self.TABLE} WHERE documento_id = p_documento_id;
            IF FOUND AND v_fila.referencia_definitiva IS NOT NULL THEN
                RETURN v_fila.referencia_definitiva;
            END IF;
{self._validate_and_lock()}

            -- Reservas abandonadas (documentos borrados o sin terminar): dejan de contar y se eliminan
            DELETE FROM {self.TABLE}
             WHERE numero_definitivo IS NULL AND fecha_reserva < now() - INTERVAL '{self.RESERVATION_TTL}';

            SELECT coalesce(max(numero_definitivo), 0) INTO v_ultimo FROM {self.TABLE}
             WHERE serie = v_serie AND anio = v_anio AND mes = v_mes;

            -- Al reabrir el documento se conserva su reserva si sigue siendo válida
            SELECT * INTO v_fila FROM {self.TABLE} WHERE documento_id = p_documento_id;
            IF FOUND AND v_fila.serie = v_serie AND v_fila.anio = v_anio AND v_fila.mes = v_mes
               AND v_fila.numero_provisional > v_ultimo THEN
                UPDATE {self.TABLE} SET fecha_reserva = now() WHERE documento_id = p_documento_id;
                RETURN v_fila.referencia_provisional;
            END IF;

            -- Siguiente número libre: tras el último confirmado y tras las reservas vigentes de otros documentos
            SELECT greatest(v_ultimo, coalesce(max(numero_provisional), 0)) + 1 INTO v_numero
              FROM {self.TABLE}
             WHERE serie = v_serie AND anio = v_anio AND mes = v_mes
               AND numero_definitivo IS NULL AND documento_id <> p_documento_id;
            v_referencia := {self.FORMAT_FUNCTION}(v_serie, v_anio, v_mes, v_numero);

            UPDATE {self.TABLE}
               SET serie = v_serie, anio = v_anio, mes = v_mes, numero_provisional = v_numero,
                   referencia_provisional = v_referencia, fecha_reserva = now()
             WHERE documento_id = p_documento_id;
            IF NOT FOUND THEN
                INSERT INTO {self.TABLE} (documento_id, serie, anio, mes, numero_provisional,
                                          referencia_provisional, fecha_reserva)
                VALUES (p_documento_id, v_serie, v_anio, v_mes, v_numero, v_referencia, now());
            END IF;
            RETURN v_referencia;
        END;
        $funcion$;
        """

    def _create_confirm_function(self) -> str:
        """
        Returns:
            str: Function called by the server step; returns the definitive reference of the document.
        """
        return f"""
        CREATE OR REPLACE FUNCTION {self.CONFIRM_FUNCTION}(p_documento_id VARCHAR, p_serie VARCHAR)
        RETURNS VARCHAR
        LANGUAGE plpgsql
        AS $funcion$
        DECLARE{self._period_declarations()}
            v_numero      INTEGER;
            v_referencia  VARCHAR;
        BEGIN
            -- Idempotente: si la etapa se repite, se devuelve la misma referencia sin consumir otro número
            SELECT referencia_definitiva INTO v_referencia FROM {self.TABLE}
             WHERE documento_id = p_documento_id AND referencia_definitiva IS NOT NULL;
            IF FOUND THEN
                RETURN v_referencia;
            END IF;
{self._validate_and_lock()}

            -- Siguiente número en orden de confirmación: sin huecos (las filas confirmadas nunca se borran)
            SELECT coalesce(max(numero_definitivo), 0) + 1 INTO v_numero FROM {self.TABLE}
             WHERE serie = v_serie AND anio = v_anio AND mes = v_mes;
            v_referencia := {self.FORMAT_FUNCTION}(v_serie, v_anio, v_mes, v_numero);

            -- La reserva (número provisional que vio el usuario) se conserva como constancia
            UPDATE {self.TABLE}
               SET serie = v_serie, anio = v_anio, mes = v_mes, numero_definitivo = v_numero,
                   referencia_definitiva = v_referencia, fecha_confirmacion = now()
             WHERE documento_id = p_documento_id;
            IF NOT FOUND THEN
                INSERT INTO {self.TABLE} (documento_id, serie, anio, mes, numero_definitivo,
                                          referencia_definitiva, fecha_confirmacion)
                VALUES (p_documento_id, v_serie, v_anio, v_mes, v_numero, v_referencia, now());
            END IF;
            RETURN v_referencia;
        END;
        $funcion$;
        """

    def _create_release_function(self) -> str:
        """
        Returns:
            str: Function called when a batch is suspended; frees the provisional number of the document.
        """
        return f"""
        CREATE OR REPLACE FUNCTION {self.RELEASE_FUNCTION}(p_documento_id VARCHAR)
        RETURNS BOOLEAN
        LANGUAGE plpgsql
        AS $funcion$
        BEGIN
            -- Solo reservas sin confirmar: una referencia definitiva nunca se libera
            DELETE FROM {self.TABLE} WHERE documento_id = p_documento_id AND numero_definitivo IS NULL;
            RETURN FOUND;
        END;
        $funcion$;
        """
