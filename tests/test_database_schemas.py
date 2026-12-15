"""DatabaseInitializer statements: same SQL as the reference and always in DB_SCHEMA."""

import re

import golden
from config.database import DB_SCHEMA
from database.schemas.catalog import DEFAULT_SCHEMAS
from database.schemas.table_schema import TableSchema


def test_ddl_matches_reference():
    assert golden.current_ddl() == golden.read(golden.DDL_FILE)


def test_every_table_is_created_in_the_schema():
    for statement in golden.current_ddl():
        names = re.findall(r"(?:TABLE IF NOT EXISTS|VIEW|ON|FROM)\s+([\w.]+)", statement)
        # Toda tabla o vista de la aplicación debe llevar el esquema explícito
        names = [name for name in names if not name.startswith("information_schema.")]
        assert all(name.startswith(f"{DB_SCHEMA}.") for name in names), statement


def test_table_names_are_unique():
    names = [schema.name for schema in DEFAULT_SCHEMAS if isinstance(schema, TableSchema)]
    assert len(names) == len(set(names))


def test_outgoing_invoices_share_the_status_model_of_received_invoices():
    # Emitidas y recibidas las lee el mismo proceso de carga en SAP: mismos estados
    from database.schemas.outgoing_invoices import OutgoingInvoicesSchema
    from database.schemas.received_invoices import ReceivedInvoicesSchema

    assert OutgoingInvoicesSchema.STATUSES == ReceivedInvoicesSchema.STATUSES


def test_outgoing_invoices_have_the_send_status_columns():
    # El invoice_sender necesita su propio estado, independiente del de la carga en SAP
    from database.schemas.outgoing_invoices import OutgoingInvoicesSchema

    schema = OutgoingInvoicesSchema()
    create, migrations = schema.statements()[0], "\n".join(schema.statements()[1:])
    assert OutgoingInvoicesSchema.SEND_STATUSES == ("PENDIENTE", "ENVIADO", "NO_APLICA", "ERROR")
    for name, definition in OutgoingInvoicesSchema.SEND_COLUMNS:
        # En la tabla nueva y como migración idempotente de la tabla existente
        assert f"{name:<21} {definition}" in create
        assert f"ADD COLUMN IF NOT EXISTS {name} {definition};" in migrations
    check = "ck_facturas_emitidas_estado_envio CHECK (estado_envio IN ('PENDIENTE', 'ENVIADO', 'NO_APLICA', 'ERROR'))"
    assert check in create
    # Una tabla con la restricción anterior (sin NO_APLICA) la rehace
    assert "check_clause LIKE '%''NO_APLICA''%'" in migrations and f"ADD CONSTRAINT {check}" in migrations
    assert "WHERE estado_envio = 'PENDIENTE'" in migrations


def test_outgoing_invoices_factoring_holds_the_whole_assignment_text():
    # El texto de cesión del maestro emitidas_iban_vto_factoring supera con creces 50 caracteres
    from database.schemas.outgoing_invoices import OutgoingInvoicesSchema

    statements = OutgoingInvoicesSchema().statements()
    assert "factoring             TEXT," in statements[0]
    assert any("ALTER COLUMN factoring TYPE TEXT" in statement for statement in statements[1:])
