"""Tests of the subfolders that bring one Excel and the PDF to attach to its e-mail."""

from pathlib import Path
from xml.etree import ElementTree

import pytest

from export.kodak_xml_builder import NAMESPACE
from invoice_workbooks import build_single_invoice, build_three_invoices
from pipeline.attachment_store import AttachmentStore
from pipeline.folder_quiet_waiter import FolderQuietWaiter
from pipeline.folder_watcher import FolderWatcher, PendingEntries, entry_for
from pipeline.incoming_invoice_processor import IncomingInvoiceProcessor
from pipeline.invoice_pipeline import InvoicePipeline
from pipeline.submission import InvalidSubmissionError, SubmissionInspector
from pipeline.submission_processor import SubmissionFolderProcessor

TC = f"{{{NAMESPACE}}}"
PDF = b"%PDF-1.4 adjunto"


def no_wait(seconds: float) -> None:
    """Sleep replacement that does not really wait."""


def path_adjunto(xml: Path) -> str | None:
    """
    Returns:
        str | None: Value sent in the PathAdjunto field of an import XML.
    """
    for field in ElementTree.parse(xml).getroot().iter(f"{TC}FieldValue"):
        if field.get("fieldName") == "PathAdjunto":
            return field.get("value")
    return None


def submission(input_folder: Path, name: str = "ENVIO_SONY", excel: str = "FACTURA.xlsx") -> Path:
    """
    Returns:
        Path: Subfolder of the input folder with one invoice Excel and one PDF.
    """
    folder = input_folder / name
    folder.mkdir(parents=True)
    build_single_invoice(folder / excel)
    (folder / "factura.pdf").write_bytes(PDF)
    return folder


def processor_for(tmp_path: Path, pipeline: InvoicePipeline | None = None) -> SubmissionFolderProcessor:
    """
    Returns:
        SubmissionFolderProcessor: Processor over tmp_path/entrada that keeps the
        attachments in tmp_path/adjuntos, publishes in tmp_path/kodak and does not wait.
    """
    (tmp_path / "entrada").mkdir(exist_ok=True)
    return SubmissionFolderProcessor(
        tmp_path / "entrada",
        pipeline or InvoicePipeline(tmp_path / "kodak"),
        AttachmentStore(tmp_path / "adjuntos"),
        FolderQuietWaiter(quiet_seconds=1, sleep=no_wait),
    )


# ---------------------------------------------------------------- contenido de la subcarpeta


def test_inspector_accepts_one_excel_and_one_pdf(tmp_path):
    folder = submission(tmp_path)
    (folder / "~$FACTURA.xlsx").write_bytes(b"lock")
    (folder / "Thumbs.db").write_bytes(b"x")

    found = SubmissionInspector().inspect(folder)

    assert (found.excel.name, found.attachment.name) == ("FACTURA.xlsx", "factura.pdf")


@pytest.mark.parametrize(
    "extra, expected",
    [
        ({"otro.pdf": b"x"}, "contiene 2 ficheros donde se espera un PDF"),
        ({"OTRA.xlsm": b"x"}, "contiene 2 ficheros donde se espera un Excel"),
        ({"notas.txt": b"x"}, "ficheros no admitidos: notas.txt"),
    ],
)
def test_inspector_rejects_extra_files(tmp_path, extra, expected):
    folder = submission(tmp_path)
    for name, content in extra.items():
        (folder / name).write_bytes(content)

    with pytest.raises(InvalidSubmissionError, match=expected):
        SubmissionInspector().inspect(folder)


def test_inspector_lists_every_reason(tmp_path):
    folder = tmp_path / "ENVIO"
    (folder / "anidada").mkdir(parents=True)

    with pytest.raises(InvalidSubmissionError) as error:
        SubmissionInspector().inspect(folder)

    message = str(error.value)
    assert "no contiene un Excel" in message
    assert "no contiene un PDF" in message
    assert "subcarpetas, que no se admiten: anidada" in message


# ---------------------------------------------------------------- espera hasta que está completa


def test_waiter_accepts_a_folder_that_stops_changing(tmp_path):
    folder = submission(tmp_path)
    sleeps = []

    assert FolderQuietWaiter(quiet_seconds=3, sleep=sleeps.append).wait(folder) is True
    # Una primera huella y tres comprobaciones iguales
    assert len(sleeps) == 3


def test_waiter_gives_up_on_a_folder_that_keeps_changing(tmp_path):
    folder = submission(tmp_path)
    sizes = iter(range(1, 1000))

    def growing(seconds):
        # Cada comprobación el PDF ha crecido: la subcarpeta nunca se da por completa
        (folder / "factura.pdf").write_bytes(b"x" * next(sizes))

    waiter = FolderQuietWaiter(quiet_seconds=2, max_wait_seconds=10, sleep=growing)

    assert waiter.wait(folder) is False


def test_waiter_does_not_accept_an_empty_folder(tmp_path):
    folder = tmp_path / "VACIA"
    folder.mkdir()

    assert FolderQuietWaiter(quiet_seconds=1, max_wait_seconds=5, sleep=no_wait).wait(folder) is False


def test_waiter_stops_when_the_folder_disappears(tmp_path):
    assert FolderQuietWaiter(quiet_seconds=1, sleep=no_wait).wait(tmp_path / "NO_EXISTE") is False


# ---------------------------------------------------------------- carpeta de adjuntos


def test_store_copies_the_pdf_into_its_own_folder(tmp_path):
    pdf = tmp_path / "factura.pdf"
    pdf.write_bytes(PDF)
    store = AttachmentStore(tmp_path / "adjuntos")

    first = store.store(pdf, "ENVIO")
    second = store.store(pdf, "ENVIO")

    assert first == (tmp_path / "adjuntos" / "ENVIO" / "factura.pdf").absolute()
    # El mismo nombre de envío nunca pisa el adjunto anterior
    assert second != first and second.parent.name.startswith("ENVIO_")
    assert first.read_bytes() == second.read_bytes() == PDF
    assert pdf.exists()
    assert not list((tmp_path / "adjuntos").rglob("*.tmp"))


def test_discard_removes_the_pdf_and_its_empty_folder(tmp_path):
    pdf = tmp_path / "factura.pdf"
    pdf.write_bytes(PDF)
    store = AttachmentStore(tmp_path / "adjuntos")
    stored = store.store(pdf, "ENVIO")

    store.discard(stored)

    assert list((tmp_path / "adjuntos").iterdir()) == []


# ---------------------------------------------------------------- proceso completo de la subcarpeta


def test_processor_publishes_the_invoice_with_its_attachment(tmp_path):
    processor = processor_for(tmp_path)
    folder = submission(tmp_path / "entrada")

    assert processor.handle(folder) is True

    stored = (tmp_path / "adjuntos" / "ENVIO_SONY" / "factura.pdf").absolute()
    assert stored.read_bytes() == PDF
    assert path_adjunto(tmp_path / "kodak" / "FACTURA.xml") == str(stored)
    assert (tmp_path / "kodak" / "FACTURA.xlsx").exists()
    # La subcarpeta original (Excel y PDF) queda en processed/
    assert sorted(p.name for p in (processor.processed_folder / "ENVIO_SONY").iterdir()) == [
        "FACTURA.xlsx", "factura.pdf",
    ]
    assert not folder.exists()


def test_every_invoice_of_the_excel_gets_the_same_attachment(tmp_path):
    processor = processor_for(tmp_path)
    folder = tmp_path / "entrada" / "ENVIO_VARIAS"
    folder.mkdir(parents=True)
    build_three_invoices(folder / "FACTURA-IMAGEN.xlsx")
    (folder / "factura.pdf").write_bytes(PDF)

    assert processor.handle(folder) is True

    stored = str((tmp_path / "adjuntos" / "ENVIO_VARIAS" / "factura.pdf").absolute())
    assert path_adjunto(tmp_path / "kodak" / "FACTURA-IMAGEN_1.xml") == stored
    assert path_adjunto(tmp_path / "kodak" / "FACTURA-IMAGEN_3.xml") == stored


def test_processor_moves_an_invalid_subfolder_to_error_with_the_reason(tmp_path):
    processor = processor_for(tmp_path)
    folder = submission(tmp_path / "entrada")
    (folder / "otro.pdf").write_bytes(PDF)

    assert processor.handle(folder) is False

    report = (processor.error_folder / "ENVIO_SONY.error.txt").read_text(encoding="utf-8")
    assert "debe contener exactamente un Excel y un PDF" in report
    assert (processor.error_folder / "ENVIO_SONY" / "otro.pdf").exists()
    assert not (tmp_path / "adjuntos").exists()
    assert not (tmp_path / "kodak").exists()


def test_processor_discards_the_attachment_when_nothing_is_published(tmp_path):
    processor = processor_for(tmp_path)
    folder = submission(tmp_path / "entrada")
    # Ya hay en Kodak un Excel con el mismo nombre: no se publica nada
    (tmp_path / "kodak").mkdir()
    (tmp_path / "kodak" / "FACTURA.xlsx").write_bytes(b"anterior")

    assert processor.handle(folder) is False

    assert "FileExistsError" in (processor.error_folder / "ENVIO_SONY.error.txt").read_text(encoding="utf-8")
    assert list((tmp_path / "adjuntos").iterdir()) == []
    assert not (tmp_path / "kodak" / "FACTURA.xml").exists()


def test_processor_leaves_an_unfinished_subfolder_for_later(tmp_path):
    (tmp_path / "entrada").mkdir()
    folder = tmp_path / "entrada" / "COPIANDO"
    folder.mkdir()
    processor = SubmissionFolderProcessor(
        tmp_path / "entrada",
        InvoicePipeline(tmp_path / "kodak"),
        AttachmentStore(tmp_path / "adjuntos"),
        FolderQuietWaiter(quiet_seconds=1, max_wait_seconds=3, sleep=no_wait),
    )

    assert processor.handle(folder) is False
    assert folder.exists() and not processor.error_folder.exists()


@pytest.mark.parametrize("name", ["processed", "error", ".staging"])
def test_processor_ignores_reserved_and_hidden_folders(tmp_path, name):
    processor = processor_for(tmp_path)
    folder = submission(tmp_path / "entrada", name)

    assert processor.is_candidate(folder) is False
    assert processor.handle(folder) is False


def test_processor_ignores_files(tmp_path):
    processor = processor_for(tmp_path)
    excel = build_single_invoice(tmp_path / "entrada" / "SUELTO.xlsx")

    assert processor.is_candidate(excel) is False


# ---------------------------------------------------------------- vigilancia de la carpeta


def test_entry_for_maps_any_path_to_its_top_level_entry(tmp_path):
    entrada = tmp_path / "entrada"

    assert entry_for(entrada, entrada / "FACTURA.xlsx") == entrada / "FACTURA.xlsx"
    assert entry_for(entrada, entrada / "ENVIO" / "factura.pdf") == entrada / "ENVIO"
    assert entry_for(entrada, entrada / "ENVIO" / "a" / "b.pdf") == entrada / "ENVIO"
    assert entry_for(entrada, entrada) is None
    assert entry_for(entrada, tmp_path / "otra" / "x.xlsx") is None


def test_pending_entries_hold_each_entry_once_while_waiting(tmp_path):
    entries = PendingEntries()
    entries.put(tmp_path / "ENVIO")
    entries.put(tmp_path / "ENVIO")
    entries.put(tmp_path / "OTRO.xlsx")

    assert entries.get(timeout=0.1) == tmp_path / "ENVIO"
    # Una vez sacada, puede volver a encolarse (p. ej. si cambia mientras se procesa)
    entries.put(tmp_path / "ENVIO")
    assert entries.get(timeout=0.1) == tmp_path / "OTRO.xlsx"
    assert entries.get(timeout=0.1) == tmp_path / "ENVIO"


def test_watcher_sends_files_and_subfolders_to_their_processor(tmp_path):
    pipeline = InvoicePipeline(tmp_path / "kodak")
    excels = IncomingInvoiceProcessor(tmp_path / "entrada", pipeline, stable_checks=1, sleep=no_wait)
    subfolders = processor_for(tmp_path, pipeline)
    watcher = FolderWatcher(tmp_path / "entrada", [excels, subfolders])
    suelto = build_single_invoice(tmp_path / "entrada" / "SUELTO.xlsx")
    folder = submission(tmp_path / "entrada")

    assert watcher.dispatch(suelto) is True
    assert watcher.dispatch(folder) is True
    assert watcher.dispatch(tmp_path / "entrada" / "processed") is False
    assert watcher.dispatch(folder) is False

    # El Excel suelto no lleva adjunto; el de la subcarpeta sí
    assert path_adjunto(tmp_path / "kodak" / "SUELTO.xml") is None
    assert path_adjunto(tmp_path / "kodak" / "FACTURA.xml") is not None
