"""
An invoice worksheet ready to be read by the section extractors.
"""

from __future__ import annotations

from dataclasses import dataclass

from extraction.grid import Area, SheetGrid
from extraction.labels import InvoiceLabels, LabelLocator


@dataclass(frozen=True)
class DetailHeader:
    """Row and columns of the detail table header (DESCRIPCIÓN / CANT. / PRECIO / IMPORTE)."""

    row: int
    description: Area
    amount_column: int
    quantity_column: int | None = None
    unit_price_column: int | None = None


@dataclass(frozen=True)
class InvoiceSheet:
    """Grid of the worksheet, its label locator and its detail header (if found)."""

    grid: SheetGrid
    locator: LabelLocator
    header: DetailHeader | None

    @classmethod
    def from_grid(cls, grid: SheetGrid) -> InvoiceSheet:
        """
        Args:
            grid (SheetGrid): Usable area of the worksheet.

        Returns:
            InvoiceSheet: The worksheet with its detail header located.
        """
        locator = LabelLocator(grid)
        return cls(grid, locator, cls._find_header(grid, locator))

    @staticmethod
    def _find_header(grid: SheetGrid, locator: LabelLocator) -> DetailHeader | None:
        """
        Returns:
            DetailHeader | None: The first row holding both a description and an
            amount heading, with the columns of every heading found in it.
        """
        amounts = {match.cell.row: match for match in locator.find_all(InvoiceLabels.AMOUNT)}

        for description in locator.find_all(InvoiceLabels.DESCRIPTION):
            row = description.cell.row
            if row not in amounts:
                continue

            def column_of(label) -> int | None:
                match = next((found for found in locator.find_all(label) if found.cell.row == row), None)
                return match.cell.column if match else None

            quantity_column = column_of(InvoiceLabels.QUANTITY)
            unit_price_column = column_of(InvoiceLabels.UNIT_PRICE)
            amount_column = amounts[row].cell.column

            # La descripción va desde su columna hasta la anterior a la primera columna numérica
            first = description.cell.column
            numeric_columns = [
                column for column in (quantity_column, unit_price_column, amount_column)
                if column is not None and column > first
            ]
            last = min(numeric_columns) - 1 if numeric_columns else grid.merged_area(description.cell).max_column
            return DetailHeader(
                row=row,
                description=Area(row, first, row, max(first, last)),
                amount_column=amount_column,
                quantity_column=quantity_column,
                unit_price_column=unit_price_column,
            )
        return None
