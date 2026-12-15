"""Tests of the PDF converters, the Excel session and the conversion check (no Excel or LibreOffice needed)."""

import subprocess
from contextlib import contextmanager
from pathlib import Path

import pytest

from sender.checks.factory import build_checks
from sender.checks.pdf_conversion_check import PdfConversionCheck
from sender.conversion.excel_pdf_converter import XL_TYPE_PDF, ExcelPdfConverter
from sender.conversion.factory import create_pdf_converter
from sender.conversion.libreoffice_pdf_converter import LibreOfficePdfConverter
from sender.conversion.pdf_converter import PdfConversionError, ensure_pdf
from sender.excel.session import ExcelSession, ExcelTimeoutError, ExcelUnavailableError
from sender.settings import SettingsError, load_settings

PDF_BYTES = b"%PDF-1.7\n% prueba\n"


BASE_ENV = {
    "DB_HOST": "localhost", "DB_NAME": "db", "DB_USER": "u", "DB_PASSWORD": "p",
    "PENDING_TO_SEND_FOLDER": "C:/pending", "PDF_OUTPUT_FOLDER": "C:/pdf",
    "SMTP_SERVER": "smtp.example.com", "SMTP_USER": "facturas@example.com", "SMTP_PASSWORD": "secret",
}


def settings_with(**changes):
    """
    Returns:
        Settings: Configuration from BASE_ENV with the given variables changed.
    """
    return load_settings({**BASE_ENV, **changes})


# ---------------------------------------------------------------- dobles de Excel

class FakeWorkbook:
    """Workbook whose export writes a small PDF (or fails)."""

    def __init__(self, application, path, fail=False):
        self.application = application
        self.path = path
        self.fail = fail
        self.closed_with = None

    def ExportAsFixedFormat(self, kind, filename):
        if self.fail:
            raise RuntimeError("COM error")
        self.application.exported.append((kind, filename))
        Path(filename).write_bytes(PDF_BYTES)

    def Close(self, save_changes):
        self.closed_with = save_changes
        self.application.open_books.remove(self)


class FakeWorkbooks:
    """Workbooks collection of the fake application."""

    def __init__(self, application):
        self.application = application

    @property
    def Count(self):
        return len(self.application.open_books)

    def __call__(self, index):
        return self.application.open_books[index - 1]

    def Open(self, filename, update_links, read_only):
        self.application.opened.append((filename, update_links, read_only))
        book = FakeWorkbook(self.application, filename, self.application.fail_export)
        self.application.open_books.append(book)
        return book


class FakeExcel:
    """Excel.Application double."""

    def __init__(self, fail_export=False):
        self.fail_export = fail_export
        self.open_books = []
        self.opened = []
        self.exported = []
        self.quit_called = False
        self.Workbooks = FakeWorkbooks(self)

    def Quit(self):
        self.quit_called = True


class ManualTimer:
    """threading.Timer double that only fires when the test says so."""

    def __init__(self, interval, callback):
        self.interval = interval
        self.callback = callback
        self.daemon = False
        self.started = False
        self.cancelled = False

    def start(self):
        self.started = True

    def cancel(self):
        self.cancelled = True

    def fire(self):
        self.callback()


def make_session(excel, killed, timers, starter=None):
    """
    Returns:
        ExcelSession: Session over the fake application, recording killed pids and created timers.
    """
    def timer_factory(interval, callback):
        timer = ManualTimer(interval, callback)
        timers.append(timer)
        return timer

    return ExcelSession(30, starter=starter or (lambda: excel), process_id_reader=lambda app: 4321,
                        terminator=killed.append, timer_factory=timer_factory)


# ---------------------------------------------------------------- sesión de Excel

def test_session_configures_an_invisible_excel_and_closes_it():
    excel, killed, timers = FakeExcel(), [], []
    with make_session(excel, killed, timers) as application:
        assert application is excel
        assert (excel.Visible, excel.DisplayAlerts, excel.AskToUpdateLinks) == (False, False, False)
        assert timers[0].started and timers[0].daemon and timers[0].interval == 30
        application.Workbooks.Open("libro.xlsx", 0, True)
    assert excel.open_books == [] and excel.quit_called
    assert timers[0].cancelled
    # Siempre se asegura el cierre de su propio proceso
    assert killed == [4321]


def test_session_closes_excel_when_the_work_fails():
    excel, killed, timers = FakeExcel(), [], []
    with pytest.raises(ValueError):
        with make_session(excel, killed, timers):
            raise ValueError("fallo")
    assert excel.quit_called and killed == [4321]


def test_session_timeout_terminates_only_its_process():
    excel, killed, timers = FakeExcel(), [], []
    with pytest.raises(ExcelTimeoutError, match="30 s"):
        with make_session(excel, killed, timers):
            timers[0].fire()
    assert 4321 in killed
    # Tras el vencimiento no se habla más con el Excel colgado
    assert not excel.quit_called


def test_session_reports_that_excel_cannot_start():
    def broken():
        raise OSError("clase no registrada")

    with pytest.raises(ExcelUnavailableError, match="no se puede iniciar Excel"):
        with make_session(None, [], [], starter=broken):
            pass


def test_session_ignores_a_process_that_already_exited():
    def gone(pid):
        raise OSError("no existe")

    excel = FakeExcel()
    session = ExcelSession(30, starter=lambda: excel, process_id_reader=lambda app: 1,
                           terminator=gone, timer_factory=ManualTimer)
    with session:
        pass
    assert excel.quit_called


# ---------------------------------------------------------------- conversor Excel

def converter_over(excel):
    """
    Returns:
        ExcelPdfConverter: Converter whose sessions yield the fake application.
    """
    @contextmanager
    def session():
        yield excel

    return ExcelPdfConverter(session)


def test_excel_converter_exports_the_workbook_read_only(tmp_path: Path):
    source = tmp_path / "factura.xlsx"
    source.write_bytes(b"xlsx")
    target = tmp_path / "pdf" / "factura.pdf"
    excel = FakeExcel()

    result = converter_over(excel).convert(source, target)

    assert result == target.resolve() and target.read_bytes() == PDF_BYTES
    assert excel.opened == [(str(source.resolve()), 0, True)]
    assert excel.exported == [(XL_TYPE_PDF, str(target.resolve()))]
    assert excel.open_books == []


def test_excel_converter_replaces_an_old_pdf(tmp_path: Path):
    source = tmp_path / "factura.xlsx"
    source.write_bytes(b"xlsx")
    target = tmp_path / "factura.pdf"
    target.write_bytes(b"antiguo")
    converter_over(FakeExcel()).convert(source, target)
    assert target.read_bytes() == PDF_BYTES


def test_excel_converter_translates_the_export_error(tmp_path: Path):
    source = tmp_path / "factura.xlsx"
    source.write_bytes(b"xlsx")
    excel = FakeExcel(fail_export=True)
    with pytest.raises(PdfConversionError, match="factura.xlsx"):
        converter_over(excel).convert(source, tmp_path / "factura.pdf")
    assert excel.open_books == []


def test_excel_converter_requires_the_workbook(tmp_path: Path):
    with pytest.raises(FileNotFoundError):
        converter_over(FakeExcel()).convert(tmp_path / "no_existe.xlsx", tmp_path / "x.pdf")


def test_ensure_pdf_rejects_a_file_that_is_not_a_pdf(tmp_path: Path):
    fake = tmp_path / "falso.pdf"
    fake.write_bytes(b"<html>")
    with pytest.raises(PdfConversionError, match="no es un PDF"):
        ensure_pdf(fake)
    with pytest.raises(PdfConversionError, match="no se ha generado"):
        ensure_pdf(tmp_path / "vacio.pdf")


# ---------------------------------------------------------------- conversor LibreOffice

def test_libreoffice_converter_moves_the_pdf_to_the_target(tmp_path: Path):
    source = tmp_path / "factura.xlsx"
    source.write_bytes(b"xlsx")
    calls = []

    def runner(command, **kwargs):
        calls.append(command)
        outdir = Path(command[command.index("--outdir") + 1])
        (outdir / "factura.pdf").write_bytes(PDF_BYTES)
        return subprocess.CompletedProcess(command, 0, "", "")

    target = tmp_path / "salida" / "PF2612000001 - CLIENTE.pdf"
    LibreOfficePdfConverter("soffice", 60, runner).convert(source, target)
    assert target.read_bytes() == PDF_BYTES
    assert calls[0][:4] == ["soffice", "--headless", "--convert-to", "pdf"]


def test_libreoffice_converter_reports_a_failed_conversion(tmp_path: Path):
    source = tmp_path / "factura.xlsx"
    source.write_bytes(b"xlsx")

    def runner(command, **kwargs):
        return subprocess.CompletedProcess(command, 1, "", "error")

    with pytest.raises(PdfConversionError, match="código 1"):
        LibreOfficePdfConverter("soffice", 60, runner).convert(source, tmp_path / "f.pdf")


def test_libreoffice_converter_reports_a_timeout(tmp_path: Path):
    source = tmp_path / "factura.xlsx"
    source.write_bytes(b"xlsx")

    def runner(command, **kwargs):
        raise subprocess.TimeoutExpired(command, 60)

    with pytest.raises(PdfConversionError, match="60 s"):
        LibreOfficePdfConverter("soffice", 60, runner).convert(source, tmp_path / "f.pdf")


# ---------------------------------------------------------------- configuración y comprobación

def test_excel_is_the_default_converter():
    settings = settings_with()
    assert settings.pdf_converter == "excel"
    assert settings.conversion_timeout_seconds == 120
    assert isinstance(create_pdf_converter(settings), ExcelPdfConverter)


def test_libreoffice_converter_can_be_configured():
    settings = settings_with(PDF_CONVERTER="LibreOffice", CONVERSION_TIMEOUT_SECONDS="45")
    converter = create_pdf_converter(settings)
    assert isinstance(converter, LibreOfficePdfConverter) and converter.timeout_seconds == 45


def test_unknown_converter_is_rejected():
    with pytest.raises(SettingsError, match="PDF_CONVERTER"):
        load_settings({**BASE_ENV, "PDF_CONVERTER": "word"})


def test_conversion_check_converts_and_deletes_the_sample(tmp_path: Path):
    sample = tmp_path / "PLANTILLA.xlsx"
    sample.write_bytes(b"xlsx")
    check = PdfConversionCheck("excel", converter_over(FakeExcel()), sample, tmp_path)
    detail = check.run()
    assert detail.startswith("excel: PLANTILLA.xlsx → PDF de ")
    assert not (tmp_path / PdfConversionCheck.OUTPUT_NAME).exists()


def test_conversion_check_fails_when_the_converter_fails(tmp_path: Path):
    sample = tmp_path / "PLANTILLA.xlsx"
    sample.write_bytes(b"xlsx")
    check = PdfConversionCheck("excel", converter_over(FakeExcel(fail_export=True)), sample, tmp_path)
    with pytest.raises(PdfConversionError):
        check.run()


def test_libreoffice_version_check_only_with_libreoffice():
    names = [check.name for check in build_checks(settings_with())]
    assert "LibreOffice" not in names and "Conversión a PDF" in names
    names = [check.name for check in build_checks(settings_with(PDF_CONVERTER="libreoffice"))]
    assert names.index("LibreOffice") < names.index("Conversión a PDF")
