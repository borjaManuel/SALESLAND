"""Tests of the SheetGrid built from a worksheet."""

from datetime import datetime

from openpyxl import Workbook

from extraction.grid import Area, SheetGridReader


def build_sheet():
    """
    Returns:
        Worksheet: Small invoice-like sheet with a print area, a merged label,
        a hidden column and helper data outside the print area.
    """
    sheet = Workbook().active
    sheet.title = "FACTURA"
    sheet["B11"] = "N.º DE FACTURA"
    sheet.merge_cells("B11:C11")
    sheet["D11"] = "FECHA"
    sheet["B12"] = "PF2604000654"
    sheet["D12"] = datetime(2026, 10, 8)
    sheet["E12"] = "\t\t"
    sheet["F12"] = "oculto"
    sheet.column_dimensions["F"].hidden = True
    sheet["I21"] = 6259
    sheet["M7"] = "fuera del área de impresión"
    sheet.print_area = "A1:J65"
    return sheet


def test_reads_only_the_print_area_and_visible_non_empty_cells():
    grid = SheetGridReader().read(build_sheet())

    # Área de impresión A1:J65 limitada al rango usado (B7:M21)
    assert grid.area == Area(7, 2, 21, 10)
    references = [cell.reference for cell in grid.cells()]
    assert references == ["B11", "D11", "B12", "D12", "I21"]


def test_keeps_typed_values_and_folded_text():
    grid = SheetGridReader().read(build_sheet())

    label = grid.cell(11, 2)
    assert label.folded == "N DE FACTURA"
    assert grid.cell(12, 4).is_date
    assert grid.cell(21, 9).is_number
    assert not grid.cell(12, 2).is_number


def test_merged_area_of_a_cell():
    grid = SheetGridReader().read(build_sheet())

    assert grid.merged_area(grid.cell(11, 2)).reference == "B11:C11"
    assert grid.merged_area(grid.cell(11, 4)).reference == "D11"


def test_without_print_area_uses_the_used_range():
    sheet = build_sheet()
    sheet.print_area = None

    grid = SheetGridReader().read(sheet)

    assert grid.cell(7, 13).text == "fuera del área de impresión"


def test_detects_formulas_without_cached_value():
    values = build_sheet()
    formulas = build_sheet()
    formulas["I51"] = "=SUM(I14:I49)"
    # En un Excel real la celda existe en ambas lecturas; aquí sin valor calculado
    values["I51"].value = None

    grid = SheetGridReader().read(values, formulas)

    # En la hoja de valores I51 está vacía: la fórmula no se calculó
    assert grid.uncomputed_formulas == ("I51",)
