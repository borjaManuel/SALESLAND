"""Tests of the single-sheet copies of a workbook."""

import zipfile

import pytest
from openpyxl import load_workbook

from invoice_workbooks import build_three_invoices
from workbook.sheet_splitter import SheetSplitter


def sheet_part(path, sheet_name):
    """
    Returns:
        bytes: Raw XML of the worksheet, located through workbook.xml and its relationships.
    """
    from workbook.xlsx_package import XlsxPackage

    package = XlsxPackage.open(path)
    entry = next(sheet for sheet in SheetSplitter().sheets(path) if sheet.name == sheet_name)
    target = next(
        relationship.target
        for relationship in package.relationships("xl/workbook.xml")
        if relationship.id == entry.relationship_id
    )
    return package.read(target)


def test_lists_sheets_in_workbook_order(tmp_path):
    sheets = SheetSplitter().sheets(build_three_invoices(tmp_path / "libro.xlsx"))

    assert [(sheet.position, sheet.name, sheet.visible) for sheet in sheets] == [
        (0, "GOOGLE", True),
        (1, "Hoja vacía", True),
        (2, "CEPSA", True),
        (3, "Oculta", False),
    ]


def test_copy_keeps_only_the_sheet_byte_for_byte(tmp_path):
    source = build_three_invoices(tmp_path / "libro.xlsx")
    destination = tmp_path / "libro_1.xlsx"

    kept = SheetSplitter().split(source, 0, destination)

    assert kept.name == "GOOGLE"
    assert sheet_part(destination, "GOOGLE") == sheet_part(source, "GOOGLE")

    workbook = load_workbook(destination)
    assert workbook.sheetnames == ["GOOGLE"]
    assert workbook["GOOGLE"]["G7"].value == "GOOGLE SPAIN, S.L."
    assert workbook["GOOGLE"].print_area == "'GOOGLE'!$A$1:$J$65"
    # Los nombres globales que no dependen de otras hojas se conservan
    assert "IVA" in workbook.defined_names


def test_parts_of_other_sheets_are_removed(tmp_path):
    source = build_three_invoices(tmp_path / "libro.xlsx")

    SheetSplitter().split(source, 0, tmp_path / "google.xlsx")
    SheetSplitter().split(source, 2, tmp_path / "cepsa.xlsx")

    with zipfile.ZipFile(tmp_path / "google.xlsx") as google, zipfile.ZipFile(tmp_path / "cepsa.xlsx") as cepsa:
        # El gráfico solo pertenece a CEPSA
        assert not any(name.startswith("xl/charts/") for name in google.namelist())
        assert any(name.startswith("xl/charts/") for name in cepsa.namelist())
        assert len([name for name in google.namelist() if name.startswith("xl/worksheets/sheet")]) == 1


def test_formula_to_a_removed_sheet_is_detached(tmp_path):
    source = build_three_invoices(tmp_path / "libro.xlsx")
    destination = tmp_path / "cepsa.xlsx"

    SheetSplitter().split(source, 2, destination)

    # =GOOGLE!I21 ya no tiene hoja a la que apuntar: se queda su valor
    assert load_workbook(destination)["CEPSA"]["I30"].value is None
    assert load_workbook(destination)["CEPSA"]["I21"].value == 56603.29


def test_hidden_sheet_cannot_be_split(tmp_path):
    source = build_three_invoices(tmp_path / "libro.xlsx")

    with pytest.raises(ValueError):
        SheetSplitter().split(source, 3, tmp_path / "oculta.xlsx")


def test_position_out_of_range(tmp_path):
    source = build_three_invoices(tmp_path / "libro.xlsx")

    with pytest.raises(IndexError):
        SheetSplitter().split(source, 9, tmp_path / "nada.xlsx")
