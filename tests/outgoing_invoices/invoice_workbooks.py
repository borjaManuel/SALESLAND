"""Builders of small invoice workbooks used by the workbook tests."""

from pathlib import Path

from openpyxl import Workbook
from openpyxl.chart import BarChart, Reference
from openpyxl.workbook.defined_name import DefinedName


def fill_invoice(sheet, client: str, amount: float) -> None:
    """
    Writes a minimal invoice: client block, detail header, one line and totals.
    """
    sheet["G6"] = "Datos cliente"
    sheet.merge_cells("G6:I6")
    sheet["G7"] = client
    sheet["B15"] = "DESCRIPCIÓN"
    sheet["G15"] = "CANT."
    sheet["H15"] = "PRECIO UNITARIO"
    sheet["I15"] = "IMPORTE"
    sheet["B21"] = "Servicio"
    sheet["G21"] = 1
    sheet["H21"] = amount
    sheet["I21"] = amount
    sheet["G51"] = "SUBTOTAL"
    sheet["I51"] = amount
    sheet.print_area = "A1:J65"


def build_three_invoices(path: Path) -> Path:
    """
    Writes a workbook with the sheets:
    GOOGLE (invoice), Hoja vacía (empty), CEPSA (invoice with a chart and a
    formula pointing to GOOGLE) and Oculta (hidden invoice).

    Returns:
        Path: The file written.
    """
    workbook = Workbook()
    google = workbook.active
    google.title = "GOOGLE"
    fill_invoice(google, "GOOGLE SPAIN, S.L.", 6259)

    workbook.create_sheet("Hoja vacía")

    cepsa = workbook.create_sheet("CEPSA")
    fill_invoice(cepsa, "MOEVE PRO SERVICES SAU", 56603.29)
    cepsa["I30"] = "=GOOGLE!I21"
    chart = BarChart()
    chart.add_data(Reference(cepsa, min_col=9, min_row=21, max_row=21))
    cepsa.add_chart(chart, "L20")

    hidden = workbook.create_sheet("Oculta")
    fill_invoice(hidden, "NO DEBE SALIR", 1)
    hidden.sheet_state = "hidden"

    workbook.defined_names["IVA"] = DefinedName("IVA", attr_text="0.21")
    workbook.save(path)
    return path


def build_single_invoice(path: Path) -> Path:
    """
    Writes a workbook with one invoice sheet followed by empty sheets.

    Returns:
        Path: The file written.
    """
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "TOMA DE DATOS"
    fill_invoice(sheet, "SONY PICTURES ENTERT. IBERIA SLU", 1044.28)
    for index in range(1, 4):
        workbook.create_sheet(f"Hoja{index}")
    workbook.save(path)
    return path
