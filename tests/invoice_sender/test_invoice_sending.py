"""Tests of the sending of the outgoing invoices (no Excel, network or database)."""

import logging
import smtplib
from datetime import date
from decimal import Decimal
from email.message import EmailMessage
from pathlib import Path

import pytest

from sender.assembly.invoice_document_builder import InvoiceDocumentBuilder, InvoiceDocuments
from sender.assembly.source_layout import LayoutError
from sender.excel.session import ExcelTimeoutError
from sender.invoices.outgoing_invoice import OutgoingInvoice
from sender.sending.failures import is_temporary
from sender.sending.invoice_sending_service import InvoiceFolders, InvoiceSendingService
from sender.sending.mail_composer import InvalidRecipientError, InvoiceMailComposer, parse_recipients
from sender.sending.mail_transport import ImapSentCopy, SmtpMailer
from sender.sending.file_archive import DatedFolderArchive, GroupedFolderArchive
from sender.sending.service_loop import ServiceLoop
from sender.settings import MailSettings, SmtpSettings, load_settings

QUIET = logging.getLogger("invoice_sending_tests")
QUIET.addHandler(logging.NullHandler())
QUIET.propagate = False

SMTP = SmtpSettings("smtp.example.com", 465, "ssl", "facturas@example.com", "x", "facturas@example.com", "SALESLAND")
MAIL = MailSettings("Factura {referencia} - SALESLAND", "Factura {referencia} de {cliente}, fecha {fecha_factura}. {otro}")


def invoice(**changes) -> OutgoingInvoice:
    """
    Returns:
        OutgoingInvoice: Sample invoice (fictitious data) with the given fields changed.
    """
    values = dict(
        id=7, documento_id="DOC7", version=1, referencia="PF2612000001", fecha_factura=date(2026, 10, 13),
        nombre_cliente="CLIENTE DE PRUEBA", original_filename="FACTURA_20261215_111944",
        email_envio="cliente@example.com", path_adjunto=None, iban=None, vencimiento="45", factoring=None,
        base_imponible_total=Decimal("-100"), total_iva=Decimal("21"), importe_total=Decimal("121"),
    )
    values.update(changes)
    return OutgoingInvoice(**values)


# ---------------------------------------------------------------- destinatarios y correo

def test_recipients_are_split_and_validated():
    assert parse_recipients(" a@example.com; b@example.com , a@example.com ") == ["a@example.com", "b@example.com"]
    with pytest.raises(InvalidRecipientError, match="no tiene"):
        parse_recipients("  ")
    with pytest.raises(InvalidRecipientError, match="no válida: sin-arroba"):
        parse_recipients("a@example.com; sin-arroba")


def test_mail_carries_the_pdf_and_the_texts(tmp_path: Path):
    pdf = tmp_path / "PF2612000001 - CLIENTE DE PRUEBA.pdf"
    pdf.write_bytes(b"%PDF-1.7")
    message = InvoiceMailComposer(SMTP, MAIL).compose(invoice(email_envio="a@example.com;b@example.com"), [pdf])
    assert message["To"] == "a@example.com, b@example.com"
    assert message["Subject"] == "Factura PF2612000001 - SALESLAND"
    assert message["From"] == "SALESLAND <facturas@example.com>"
    body = message.get_body(("plain",)).get_content()
    # Los campos desconocidos se dejan tal cual
    assert "Factura PF2612000001 de CLIENTE DE PRUEBA, fecha 13/10/2026. {otro}" in body
    attachments = list(message.iter_attachments())
    assert [part.get_filename() for part in attachments] == [pdf.name]
    assert attachments[0].get_content_type() == "application/pdf"


def test_mail_body_newlines_come_from_the_env():
    settings = load_settings({
        "DB_HOST": "h", "DB_NAME": "d", "DB_USER": "u", "DB_PASSWORD": "p",
        "PENDING_TO_SEND_FOLDER": "C:/x/PENDING_TO_SEND", "PDF_OUTPUT_FOLDER": "C:/x/PDF",
        "SMTP_SERVER": "s", "SMTP_USER": "f@example.com", "SMTP_PASSWORD": "x", "MAIL_BODY": "Hola\\n\\nAdiós",
    })
    assert settings.mail.body == "Hola\n\nAdiós"
    assert settings.mail.subject == "Factura {referencia} - SALESLAND"
    assert settings.output_folder == Path("C:/x/SALIDA")
    assert settings.processed_folder == Path("C:/x/PROCESADAS")
    assert settings.poll_seconds == 60
    assert settings.max_send_attempts == 3


# ---------------------------------------------------------------- SMTP e IMAP

class FakeSmtpSession:
    def __init__(self, refused=None):
        self.refused = refused or {}
        self.sent = []
        self.quit_called = False

    def send_message(self, message):
        self.sent.append(message)
        return self.refused

    def quit(self):
        self.quit_called = True


def test_smtp_mailer_reports_refused_recipients():
    session = FakeSmtpSession(refused={"b@example.com": (550, b"no")})
    refused = SmtpMailer(SMTP, 5, opener=lambda settings, timeout: session).send(EmailMessage())
    assert refused == ["b@example.com"] and session.quit_called


class FakeImapSession:
    def __init__(self, status="OK"):
        self.status = status
        self.appended = None
        self.logged_out = False

    def append(self, folder, flags, when, data):
        self.appended = (folder, flags)
        return self.status, [b"done"]

    def logout(self):
        self.logged_out = True


def imap_settings():
    from sender.settings import ImapSettings
    return ImapSettings("imap.example.com", 993, "u", "p", "Elementos enviados")


def test_imap_copy_is_saved_as_read_in_the_sent_folder():
    session = FakeImapSession()
    assert ImapSentCopy(imap_settings(), 5, opener=lambda s, t: session).save(EmailMessage())
    assert session.appended == ('"Elementos enviados"', "\\Seen") and session.logged_out


def test_imap_copy_is_skipped_or_reported():
    assert ImapSentCopy(None, 5).save(EmailMessage()) is False
    with pytest.raises(RuntimeError, match="no ha guardado"):
        ImapSentCopy(imap_settings(), 5, opener=lambda s, t: FakeImapSession("NO")).save(EmailMessage())


# ---------------------------------------------------------------- carpetas de salida

def test_dated_archive_moves_the_files_by_year_and_month(tmp_path: Path):
    files = [tmp_path / "a.xlsx", tmp_path / "a.xml", tmp_path / "no_existe.pdf"]
    for file in files[:2]:
        file.write_text("x")
    archive = DatedFolderArchive(tmp_path / "PROCESADAS")
    old = archive.folder_for(date(2026, 3, 5))
    old.mkdir(parents=True)
    (old / "a.xml").write_text("procesamiento anterior")

    moved = archive.archive(files, date(2026, 3, 5))

    assert moved == {files[0]: old / "a.xlsx", files[1]: old / "a.xml"}
    assert (old / "a.xml").read_text() == "x" and not files[0].exists()
    assert archive.find("a.xlsx") == old / "a.xlsx"
    assert archive.find("otro.xlsx") is None


def test_archived_file_moved_again_stays_in_place(tmp_path: Path):
    archive = DatedFolderArchive(tmp_path)
    folder = archive.folder_for(date(2026, 1, 1))
    folder.mkdir(parents=True)
    (folder / "a.xlsx").write_text("x")
    assert archive.archive([folder / "a.xlsx"], date(2026, 1, 1)) == {folder / "a.xlsx": folder / "a.xlsx"}
    assert (folder / "a.xlsx").read_text() == "x"


def test_grouped_archive_keeps_each_invoice_in_its_folder(tmp_path: Path):
    file = tmp_path / "a.xlsx"
    file.write_text("x")
    errors = GroupedFolderArchive(tmp_path / "SALIDA" / "ERROR")
    moved = errors.archive([file, tmp_path / "no_existe.xml"], "PF2612000004 - CLIENTE")
    assert moved == {file: tmp_path / "SALIDA" / "ERROR" / "PF2612000004 - CLIENTE" / "a.xlsx"}
    assert errors.find("a.xlsx") == moved[file]
    # Sin ficheros no se crea la carpeta
    errors.archive([tmp_path / "nada.pdf"], "VACIA")
    assert not (tmp_path / "SALIDA" / "ERROR" / "VACIA").exists()


def test_invoice_processed_again_takes_its_workbook_from_the_error_folder(tmp_path: Path):
    in_error = tmp_path / "SALIDA" / "ERROR" / "PF2612000001 - CLIENTE DE PRUEBA" / "FACTURA_20261215_111944.xlsx"
    in_error.parent.mkdir(parents=True)
    in_error.write_text("x")
    processed, errors = DatedFolderArchive(tmp_path / "PROCESADAS"), GroupedFolderArchive(tmp_path / "SALIDA" / "ERROR")
    builder = InvoiceDocumentBuilder(tmp_path / "PENDING", None, None,
                                     lambda name: processed.find(name) or errors.find(name))
    assert builder.source_of(invoice()) == in_error


def test_resend_takes_the_processed_capture_workbook(tmp_path: Path):
    archived = tmp_path / "PROCESADAS" / "2026" / "10" / "FACTURA_20261215_111944.xlsx"
    archived.parent.mkdir(parents=True)
    archived.write_text("x")
    builder = InvoiceDocumentBuilder(tmp_path / "PENDING", None, None, DatedFolderArchive(tmp_path / "PROCESADAS").find)
    assert builder.source_of(invoice()) == archived
    # Sin archivo en ningún sitio: la ruta pendiente (el error dirá dónde se esperaba)
    assert builder.source_of(invoice(original_filename="OTRA")) == tmp_path / "PENDING" / "OTRA.xlsx"


# ---------------------------------------------------------------- clasificación de fallos

def test_failure_classification():
    assert is_temporary(ConnectionRefusedError())
    assert is_temporary(ExcelTimeoutError("lento"))
    assert is_temporary(PermissionError("fichero abierto"))
    assert is_temporary(smtplib.SMTPDataError(451, b"intentelo mas tarde"))
    assert not is_temporary(smtplib.SMTPDataError(554, b"rechazado"))
    assert not is_temporary(FileNotFoundError("no existe"))
    assert not is_temporary(LayoutError("sin SUBTOTAL"))
    assert not is_temporary(InvalidRecipientError("mal"))
    assert not is_temporary(ValueError("desconocido"))


# ---------------------------------------------------------------- servicio de envío

class FakeStore:
    def __init__(self, invoices):
        self.invoices = invoices
        self.calls = []

    def pending(self):
        return self.invoices

    def mark_sent(self, invoice_id, pdf_path, message):
        self.calls.append(("ENVIADO", invoice_id, pdf_path, message))

    def mark_not_applicable(self, invoice_id, pdf_path, message):
        self.calls.append(("NO_APLICA", invoice_id, pdf_path, message))

    def mark_error(self, invoice_id, message):
        self.calls.append(("ERROR", invoice_id, message))

    def note_retry(self, invoice_id, message):
        self.calls.append(("REINTENTO", invoice_id, message))


class FakeBuilder:
    """Writes the four files of an invoice in the work folder (or fails)."""

    def __init__(self, pending: Path, error=None, warnings=()):
        self.pending = pending
        self.error = error
        self.warnings = warnings
        self.built = 0

    def planned_files(self, invoice, output_folder):
        source = self.pending / f"{invoice.original_filename}.xlsx"
        workbook = output_folder / "PF2612000001 - CLIENTE DE PRUEBA.xlsx"
        return [source, source.with_suffix(".xml"), workbook, workbook.with_suffix(".pdf")]

    def build(self, invoice, output_folder):
        self.built += 1
        if self.error:
            raise self.error
        source = self.pending / f"{invoice.original_filename}.xlsx"
        source.write_text("captura")
        source.with_suffix(".xml").write_text("<xml/>")
        output_folder.mkdir(parents=True, exist_ok=True)
        workbook = output_folder / "PF2612000001 - CLIENTE DE PRUEBA.xlsx"
        pdf = workbook.with_suffix(".pdf")
        workbook.write_text("montado")
        pdf.write_bytes(b"%PDF-1.7")
        return InvoiceDocuments(source, workbook, pdf, tuple(self.warnings))


class FakeMailer:
    def __init__(self, error=None, refused=()):
        self.error = error
        self.refused = list(refused)
        self.sent = []

    def send(self, message):
        if self.error:
            raise self.error
        self.sent.append(message)
        return self.refused


class FakeCopy:
    def __init__(self, error=None):
        self.error = error

    def save(self, message):
        if self.error:
            raise self.error
        return True


def make_service(tmp_path, store, builder=None, mailer=None, copy=None):
    """
    Returns:
        InvoiceSendingService: Service over fakes and real temporary folders.
    """
    pending = tmp_path / "PENDING"
    pending.mkdir(exist_ok=True)
    return InvoiceSendingService(
        store=store, builder=builder or FakeBuilder(pending), composer=InvoiceMailComposer(SMTP, MAIL),
        mailer=mailer or FakeMailer(), sent_copy=copy or FakeCopy(),
        folders=InvoiceFolders(output=DatedFolderArchive(tmp_path / "SALIDA"),
                               processed=DatedFolderArchive(tmp_path / "PROCESADAS"),
                               errors=GroupedFolderArchive(tmp_path / "SALIDA" / "ERROR")),
        work_folder=tmp_path / "PDF", logger=QUIET, today=lambda: date(2026, 12, 15))


BASE = "PF2612000001 - CLIENTE DE PRUEBA"
CAPTURE = "FACTURA_20261215_111944"


def names(folder: Path) -> list[str]:
    """
    Returns:
        list[str]: Sorted names of the files of a folder.
    """
    return sorted(path.name for path in folder.iterdir())


def test_invoice_is_sent_and_left_in_the_output_folders(tmp_path: Path):
    store, mailer = FakeStore([invoice()]), FakeMailer()
    summary = make_service(tmp_path, store, mailer=mailer).run_once()

    assert (summary.sent, summary.not_applicable, summary.errors, summary.retries) == (1, 0, 0, 0)
    # Salida: solo el Excel montado y el PDF; procesadas: el Excel de captura y su XML
    assert names(tmp_path / "SALIDA" / "2026" / "10") == [f"{BASE}.pdf", f"{BASE}.xlsx"]
    assert names(tmp_path / "PROCESADAS" / "2026" / "10") == [f"{CAPTURE}.xlsx", f"{CAPTURE}.xml"]
    assert list((tmp_path / "PENDING").iterdir()) == [] and list((tmp_path / "PDF").iterdir()) == []
    assert store.calls == [("ENVIADO", 7, str(tmp_path / "SALIDA" / "2026" / "10" / f"{BASE}.pdf"), None)]
    assert mailer.sent[0]["To"] == "cliente@example.com"


def test_invoice_without_address_is_generated_but_not_sent(tmp_path: Path):
    store, mailer = FakeStore([invoice(email_envio="  ")]), FakeMailer()
    summary = make_service(tmp_path, store, mailer=mailer).run_once()

    assert (summary.sent, summary.not_applicable) == (0, 1)
    assert mailer.sent == []
    assert names(tmp_path / "SALIDA" / "2026" / "10") == [f"{BASE}.pdf", f"{BASE}.xlsx"]
    assert names(tmp_path / "PROCESADAS" / "2026" / "10") == [f"{CAPTURE}.xlsx", f"{CAPTURE}.xml"]
    assert store.calls == [("NO_APLICA", 7, str(tmp_path / "SALIDA" / "2026" / "10" / f"{BASE}.pdf"), None)]


def test_invoice_without_date_goes_to_the_current_month(tmp_path: Path):
    make_service(tmp_path, FakeStore([invoice(fecha_factura=None)])).run_once()
    assert (tmp_path / "SALIDA" / "2026" / "12").is_dir() and (tmp_path / "PROCESADAS" / "2026" / "12").is_dir()


def test_temporary_failure_keeps_it_pending_and_files_in_place(tmp_path: Path):
    store = FakeStore([invoice()])
    summary = make_service(tmp_path, store, mailer=FakeMailer(error=ConnectionRefusedError("sin red"))).run_once()
    assert summary.retries == 1
    assert store.calls == [("REINTENTO", 7, "intento 1 de 3: ConnectionRefusedError: sin red")]
    assert (tmp_path / "PENDING" / f"{CAPTURE}.xlsx").exists()
    assert not (tmp_path / "SALIDA").exists() and not (tmp_path / "PROCESADAS").exists()


def test_temporary_failure_is_an_error_at_the_last_attempt(tmp_path: Path):
    store = FakeStore([invoice(intentos_envio=1), invoice(id=8, intentos_envio=2, original_filename="OTRA")])
    summary = make_service(tmp_path, store, mailer=FakeMailer(error=smtplib.SMTPServerDisconnected("caído"))).run_once()
    assert (summary.retries, summary.errors) == (1, 1)
    assert store.calls == [("REINTENTO", 7, "intento 2 de 3: SMTPServerDisconnected: caído"),
                           ("ERROR", 8, "intento 3 de 3: SMTPServerDisconnected: caído")]
    # La que se reintenta sigue pendiente; la que pasa a ERROR deja todos sus ficheros juntos en su carpeta
    assert (tmp_path / "PENDING" / f"{CAPTURE}.xlsx").exists()
    assert names(tmp_path / "SALIDA" / "ERROR" / BASE) == ["OTRA.xlsx", "OTRA.xml", f"{BASE}.pdf", f"{BASE}.xlsx"]
    assert not (tmp_path / "PENDING" / "OTRA.xlsx").exists()


def test_wrong_address_fails_before_opening_excel(tmp_path: Path):
    store = FakeStore([invoice(email_envio="sin-arroba")])
    builder = FakeBuilder(tmp_path / "PENDING")
    service = make_service(tmp_path, store, builder=builder)
    (tmp_path / "PENDING" / f"{CAPTURE}.xlsx").write_text("captura")
    (tmp_path / "PENDING" / f"{CAPTURE}.xml").write_text("<xml/>")
    summary = service.run_once()
    assert summary.errors == 1 and builder.built == 0
    assert store.calls == [("ERROR", 7, "intento 1 de 3: InvalidRecipientError: dirección de correo no válida: sin-arroba")]
    assert names(tmp_path / "SALIDA" / "ERROR" / BASE) == [f"{CAPTURE}.xlsx", f"{CAPTURE}.xml"]


def test_layout_error_moves_the_capture_to_its_error_folder(tmp_path: Path):
    store = FakeStore([invoice()])
    builder = FakeBuilder(tmp_path / "PENDING", error=LayoutError("no se encuentra la etiqueta 'SUBTOTAL'"))
    service = make_service(tmp_path, store, builder=builder)
    (tmp_path / "PENDING" / f"{CAPTURE}.xlsx").write_text("captura")
    (tmp_path / "PENDING" / f"{CAPTURE}.xml").write_text("<xml/>")
    service.run_once()
    assert store.calls == [("ERROR", 7, "intento 1 de 3: LayoutError: no se encuentra la etiqueta 'SUBTOTAL'")]
    assert names(tmp_path / "SALIDA" / "ERROR" / BASE) == [f"{CAPTURE}.xlsx", f"{CAPTURE}.xml"]
    assert list((tmp_path / "PENDING").iterdir()) == []


def test_missing_detected_attachment_is_an_error(tmp_path: Path):
    store = FakeStore([invoice(path_adjunto=str(tmp_path / "no_existe.pdf"))])
    mailer = FakeMailer()
    make_service(tmp_path, store, mailer=mailer).run_once()
    assert store.calls[0][0] == "ERROR" and "no existe el adjunto" in store.calls[0][2]
    assert mailer.sent == []


def test_detected_attachment_is_sent_after_the_pdf(tmp_path: Path):
    attachment = tmp_path / "anexo.pdf"
    attachment.write_bytes(b"%PDF-1.7")
    mailer = FakeMailer()
    make_service(tmp_path, FakeStore([invoice(path_adjunto=str(attachment))]), mailer=mailer).run_once()
    assert [part.get_filename() for part in mailer.sent[0].iter_attachments()] == [f"{BASE}.pdf", "anexo.pdf"]
    # El adjunto no se mueve ni va a la carpeta de salida
    assert attachment.exists()
    assert names(tmp_path / "SALIDA" / "2026" / "10") == [f"{BASE}.pdf", f"{BASE}.xlsx"]


def test_invoice_without_address_ignores_the_attachment(tmp_path: Path):
    store = FakeStore([invoice(email_envio=None, path_adjunto=str(tmp_path / "no_existe.pdf"))])
    make_service(tmp_path, store).run_once()
    assert store.calls[0][0] == "NO_APLICA"


def test_problems_after_sending_do_not_resend(tmp_path: Path):
    store = FakeStore([invoice()])
    service = make_service(tmp_path, store, mailer=FakeMailer(refused=["b@example.com"]),
                           copy=FakeCopy(error=OSError("imap caído")),
                           builder=FakeBuilder(tmp_path / "PENDING", warnings=["las líneas no cuadran"]))
    summary = service.run_once()
    status, _id, _pdf, message = store.calls[0]
    assert summary.sent == 1 and status == "ENVIADO"
    assert message == ("las líneas no cuadran; direcciones rechazadas: b@example.com; "
                       "no se ha guardado la copia en enviados: OSError: imap caído")


# ---------------------------------------------------------------- bucle continuo

def test_loop_survives_a_failed_round():
    calls, sleeps = [], []

    def round_():
        calls.append(1)
        if len(calls) == 1:
            raise ConnectionError("base de datos caída")

    ServiceLoop(round_, 30, QUIET, sleep=sleeps.append).run(rounds=3)
    assert len(calls) == 3 and sleeps == [30, 30]
