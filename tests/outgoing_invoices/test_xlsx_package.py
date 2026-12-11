"""Tests of the low-level .xlsx package access."""

import zipfile

from invoice_workbooks import build_three_invoices
from workbook.xlsx_package import XlsxPackage


def test_save_keeps_every_part_byte_for_byte(tmp_path):
    source = build_three_invoices(tmp_path / "libro.xlsx")
    copy = tmp_path / "copia.xlsx"

    XlsxPackage.open(source).save(copy)

    with zipfile.ZipFile(source) as original, zipfile.ZipFile(copy) as written:
        assert original.namelist() == written.namelist()
        assert all(original.read(name) == written.read(name) for name in original.namelist())
    # No queda el temporal de la escritura atómica
    assert not (tmp_path / "copia.xlsx.tmp").exists()


def test_relationships_resolve_targets_to_part_names(tmp_path):
    package = XlsxPackage.open(build_three_invoices(tmp_path / "libro.xlsx"))

    targets = {relationship.target for relationship in package.relationships("xl/workbook.xml")}

    assert "xl/worksheets/sheet1.xml" in targets
    assert "xl/styles.xml" in targets


def test_reachable_parts_follow_the_relationship_graph(tmp_path):
    package = XlsxPackage.open(build_three_invoices(tmp_path / "libro.xlsx"))

    reachable = package.reachable_parts()

    # El gráfico de CEPSA se alcanza: hoja -> dibujo -> gráfico
    assert any(name.startswith("xl/charts/") for name in reachable)
    assert set(package.part_names) == reachable
