"""Tests of the segmentation of an incoming workbook into invoice workbooks."""

from openpyxl import Workbook, load_workbook
import pytest

from invoice_workbooks import build_single_invoice, build_three_invoices, fill_invoice
from workbook.workbook_segmenter import NoInvoiceSheetError, WorkbookSegmenter


def test_several_invoices_give_one_file_per_sheet_named_by_position(tmp_path):
    source = build_three_invoices(tmp_path / "FACTURA-IMAGEN.xlsx")
    output = tmp_path / "salida"

    documents = WorkbookSegmenter().segment(source, output)

    # GOOGLE es la hoja 1 y CEPSA la 3; la vacía y la oculta no generan fichero
    assert [(document.path.name, document.sheet_name) for document in documents] == [
        ("FACTURA-IMAGEN_1.xlsx", "GOOGLE"),
        ("FACTURA-IMAGEN_3.xlsx", "CEPSA"),
    ]
    assert load_workbook(output / "FACTURA-IMAGEN_3.xlsx").sheetnames == ["CEPSA"]


def test_single_invoice_is_copied_unchanged_with_the_same_name(tmp_path):
    source = build_single_invoice(tmp_path / "EMITIDA - TOMA DE DATOS.xlsx")
    output = tmp_path / "salida"

    documents = WorkbookSegmenter().segment(source, output)

    assert [document.path.name for document in documents] == ["EMITIDA - TOMA DE DATOS.xlsx"]
    assert documents[0].path.read_bytes() == source.read_bytes()


def test_workbook_without_invoices(tmp_path):
    source = tmp_path / "vacio.xlsx"
    Workbook().save(source)

    with pytest.raises(NoInvoiceSheetError):
        WorkbookSegmenter().segment(source, tmp_path / "salida")


def test_existing_output_stops_before_writing_anything(tmp_path):
    source = build_three_invoices(tmp_path / "FACTURA-IMAGEN.xlsx")
    output = tmp_path / "salida"
    output.mkdir()
    (output / "FACTURA-IMAGEN_3.xlsx").write_bytes(b"previo")

    with pytest.raises(FileExistsError):
        WorkbookSegmenter().segment(source, output)

    assert not (output / "FACTURA-IMAGEN_1.xlsx").exists()
    assert (output / "FACTURA-IMAGEN_3.xlsx").read_bytes() == b"previo"


def test_detail_header_split_across_rows_is_not_an_invoice(tmp_path):
    source = tmp_path / "raro.xlsx"
    workbook = Workbook()
    sheet = workbook.active
    sheet["B15"] = "DESCRIPCIÓN"
    sheet["I16"] = "IMPORTE"
    workbook.save(source)

    with pytest.raises(NoInvoiceSheetError):
        WorkbookSegmenter().segment(source, tmp_path / "salida")
