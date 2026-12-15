"""Tests of the full processing of incoming workbooks."""

from datetime import datetime
from pathlib import Path
from xml.etree import ElementTree

import pytest
from openpyxl import Workbook

from export.kodak_xml_builder import NAMESPACE
from invoice_workbooks import build_single_invoice, build_three_invoices
from pipeline.file_moves import move_to_folder, unique_destination
from pipeline.incoming_invoice_processor import IncomingInvoiceProcessor
from pipeline.invoice_pipeline import InvoicePipeline
from pipeline.published_names import TimestampSuffixNamer
from workbook.workbook_segmenter import NoInvoiceSheetError

TC = f"{{{NAMESPACE}}}"


def names(folder: Path) -> list[str]:
    """
    Returns:
        list[str]: Sorted names of the files in the folder (subfolders excluded).
    """
    return sorted(path.name for path in folder.iterdir() if path.is_file())


def processor_for(tmp_path: Path) -> IncomingInvoiceProcessor:
    """
    Returns:
        IncomingInvoiceProcessor: Processor over tmp_path/entrada that publishes in
        tmp_path/kodak and does not really wait between checks.
    """
    (tmp_path / "entrada").mkdir()
    return IncomingInvoiceProcessor(
        tmp_path / "entrada",
        InvoicePipeline(tmp_path / "kodak"),
        stable_checks=1,
        sleep=lambda seconds: None,
    )


def test_pipeline_publishes_each_invoice_with_its_xml(tmp_path):
    source = build_three_invoices(tmp_path / "FACTURA-IMAGEN.xlsx")
    original = source.read_bytes()

    published = InvoicePipeline(tmp_path / "kodak").process(source)

    assert [item.excel.name for item in published] == ["FACTURA-IMAGEN_1.xlsx", "FACTURA-IMAGEN_3.xlsx"]
    assert names(tmp_path / "kodak") == [
        "FACTURA-IMAGEN_1.xlsx", "FACTURA-IMAGEN_1.xml", "FACTURA-IMAGEN_3.xlsx", "FACTURA-IMAGEN_3.xml",
    ]
    # El XML apunta a su propio Excel y lleva sus datos
    root = ElementTree.parse(published[1].xml).getroot()
    assert root.find(f"{TC}Batch/{TC}Document/{TC}Page").get("fileName") == "FACTURA-IMAGEN_3.xlsx"
    assert published[1].invoice.client.value == "MOEVE PRO SERVICES SAU"
    # El original no se toca y la carpeta de trabajo queda vacía
    assert source.read_bytes() == original
    assert list((tmp_path / "kodak" / ".staging").iterdir()) == []


def test_timestamp_suffix_namer():
    namer = TimestampSuffixNamer(clock=lambda: datetime(2026, 12, 15, 10, 15, 30))
    paths = [Path("FACTURA-IMAGEN_1.xlsx"), Path("FACTURA-IMAGEN_3.xlsx")]
    # Todas las facturas de un mismo Excel comparten el sufijo
    assert namer.names(paths) == ["FACTURA-IMAGEN_1_20261215_101530.xlsx", "FACTURA-IMAGEN_3_20261215_101530.xlsx"]


def test_pipeline_publishes_with_unique_names(tmp_path):
    source = build_three_invoices(tmp_path / "FACTURA-IMAGEN.xlsx")
    namer = TimestampSuffixNamer(clock=lambda: datetime(2026, 12, 15, 10, 15, 30))

    published = InvoicePipeline(tmp_path / "kodak", namer=namer).process(source)

    assert names(tmp_path / "kodak") == [
        "FACTURA-IMAGEN_1_20261215_101530.xlsx", "FACTURA-IMAGEN_1_20261215_101530.xml",
        "FACTURA-IMAGEN_3_20261215_101530.xlsx", "FACTURA-IMAGEN_3_20261215_101530.xml",
    ]
    # El XML usa el nombre único: Excel de la página, nombre del lote y OriginalFilename
    root = ElementTree.parse(published[1].xml).getroot()
    assert root.find(f"{TC}Batch/{TC}Document/{TC}Page").get("fileName") == "FACTURA-IMAGEN_3_20261215_101530.xlsx"
    assert root.find(f"{TC}Batch").get("name") == "FACTURA-IMAGEN_3_20261215_101530"
    values = {v.get("fieldName"): v.get("value") for v in root.iter(f"{TC}FieldValue")}
    assert values["OriginalFilename"] == "FACTURA-IMAGEN_3_20261215_101530"
    # Mismos datos extraídos que sin sufijo
    assert published[1].invoice.client.value == "MOEVE PRO SERVICES SAU"
    assert list((tmp_path / "kodak" / ".staging").iterdir()) == []


def test_same_workbook_processed_twice_gets_different_names(tmp_path):
    moments = iter([datetime(2026, 12, 15, 10, 15, 30), datetime(2026, 12, 15, 10, 16, 2)])
    pipeline = InvoicePipeline(tmp_path / "kodak", namer=TimestampSuffixNamer(clock=lambda: next(moments)))

    # Dos Excel distintos con el mismo nombre (p.ej. el mismo fichero enviado dos meses seguidos)
    for folder in ("a", "b"):
        (tmp_path / folder).mkdir()
        pipeline.process(build_single_invoice(tmp_path / folder / "RETOCADO.xlsx"))

    assert names(tmp_path / "kodak") == [
        "RETOCADO_20261215_101530.xlsx", "RETOCADO_20261215_101530.xml",
        "RETOCADO_20261215_101602.xlsx", "RETOCADO_20261215_101602.xml",
    ]


def test_pipeline_publishes_nothing_when_a_name_is_taken(tmp_path):
    source = build_three_invoices(tmp_path / "FACTURA-IMAGEN.xlsx")
    kodak = tmp_path / "kodak"
    kodak.mkdir()
    (kodak / "FACTURA-IMAGEN_3.xml").write_text("pendiente de Kodak")

    with pytest.raises(FileExistsError):
        InvoicePipeline(kodak).process(source)

    assert names(kodak) == ["FACTURA-IMAGEN_3.xml"]
    assert (kodak / "FACTURA-IMAGEN_3.xml").read_text() == "pendiente de Kodak"


def test_pipeline_without_invoices(tmp_path):
    source = tmp_path / "VACIO.xlsx"
    Workbook().save(source)

    with pytest.raises(NoInvoiceSheetError):
        InvoicePipeline(tmp_path / "kodak").process(source)

    # No se publica nada: ni siquiera aparecen ficheros en la carpeta de Kodak
    assert not (tmp_path / "kodak").exists() or names(tmp_path / "kodak") == []


def test_processor_moves_the_original_to_processed(tmp_path):
    processor = processor_for(tmp_path)
    source = build_single_invoice(tmp_path / "entrada" / "EMITIDA - TOMA DE DATOS.xlsx")

    assert processor.handle(source) is True

    assert names(tmp_path / "kodak") == ["EMITIDA - TOMA DE DATOS.xlsx", "EMITIDA - TOMA DE DATOS.xml"]
    assert names(processor.processed_folder) == ["EMITIDA - TOMA DE DATOS.xlsx"]
    assert not source.exists()


def test_processor_moves_failures_to_error_with_the_reason(tmp_path):
    processor = processor_for(tmp_path)
    source = tmp_path / "entrada" / "VACIO.xlsx"
    Workbook().save(source)

    assert processor.handle(source) is False

    assert names(processor.error_folder) == ["VACIO.xlsx", "VACIO.xlsx.error.txt"]
    assert "NoInvoiceSheetError" in (processor.error_folder / "VACIO.xlsx.error.txt").read_text(encoding="utf-8")
    assert not (tmp_path / "kodak").exists() or names(tmp_path / "kodak") == []


@pytest.mark.parametrize("name", ["~$RETOCADO.xlsx", "notas.txt", "RETOCADO.csv"])
def test_processor_ignores_other_files(tmp_path, name):
    processor = processor_for(tmp_path)
    path = tmp_path / "entrada" / name
    path.write_bytes(b"x")

    assert processor.handle(path) is False
    assert path.exists()


def test_processor_ignores_files_in_subfolders(tmp_path):
    processor = processor_for(tmp_path)
    processor.processed_folder.mkdir()
    source = build_single_invoice(processor.processed_folder / "YA_PROCESADO.xlsx")

    assert processor.handle(source) is False
    assert source.exists()


def test_processor_gives_up_on_a_file_still_being_copied(tmp_path):
    (tmp_path / "entrada").mkdir()
    source = build_single_invoice(tmp_path / "entrada" / "COPIANDO.xlsx")
    sizes = iter(range(1, 1000))

    def growing(seconds):
        # Cada comprobación el fichero ha crecido: nunca se da por copiado
        source.write_bytes(b"x" * next(sizes))

    processor = IncomingInvoiceProcessor(
        tmp_path / "entrada", InvoicePipeline(tmp_path / "kodak"), stable_checks=2, max_wait_checks=5, sleep=growing
    )

    assert processor.handle(source) is False
    assert source.exists()


def test_unique_destination_never_overwrites(tmp_path):
    (tmp_path / "RETOCADO.xlsx").write_text("anterior")

    first = unique_destination(tmp_path, "RETOCADO.xlsx")
    assert first.name.startswith("RETOCADO_") and first.suffix == ".xlsx"

    first.write_text("segundo")
    second = unique_destination(tmp_path, "RETOCADO.xlsx")
    assert second not in (tmp_path / "RETOCADO.xlsx", first)


def test_move_to_folder_creates_the_folder(tmp_path):
    path = tmp_path / "RETOCADO.xlsx"
    path.write_text("x")

    destination = move_to_folder(path, tmp_path / "processed")

    assert destination == tmp_path / "processed" / "RETOCADO.xlsx"
    assert destination.read_text() == "x" and not path.exists()
