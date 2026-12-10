"""
Read-only view of the cells that make up an invoice in a worksheet.

Only the usable area is kept (the print area when the sheet defines one), so
helper columns and notes written outside the printed invoice are ignored.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Any, Iterator

from openpyxl.utils import column_index_from_string, get_column_letter, range_boundaries
from openpyxl.worksheet.worksheet import Worksheet

from extraction.text import clean_text, fold_text


@dataclass(frozen=True)
class Area:
    """Rectangular block of cells with 1-based, inclusive bounds."""

    min_row: int
    min_column: int
    max_row: int
    max_column: int

    @classmethod
    def from_reference(cls, reference: str) -> Area:
        """
        Args:
            reference (str): Range such as "A1:J65" or "$A$1:$J$65".

        Returns:
            Area: The block covered by the range.
        """
        min_column, min_row, max_column, max_row = range_boundaries(reference.replace("$", ""))
        return cls(min_row, min_column, max_row, max_column)

    def contains(self, row: int, column: int) -> bool:
        """
        Returns:
            bool: True when the cell (row, column) lies inside the block.
        """
        return self.min_row <= row <= self.max_row and self.min_column <= column <= self.max_column

    def intersection(self, other: Area) -> Area | None:
        """
        Returns:
            Area | None: The common block of both areas, or None if they do not overlap.
        """
        area = Area(
            max(self.min_row, other.min_row),
            max(self.min_column, other.min_column),
            min(self.max_row, other.max_row),
            min(self.max_column, other.max_column),
        )
        if area.min_row > area.max_row or area.min_column > area.max_column:
            return None
        return area

    @property
    def reference(self) -> str:
        """
        Returns:
            str: Excel reference of the block ("B11:C11").
        """
        start = f"{get_column_letter(self.min_column)}{self.min_row}"
        end = f"{get_column_letter(self.max_column)}{self.max_row}"
        return start if start == end else f"{start}:{end}"


@dataclass(frozen=True)
class GridCell:
    """A non-empty cell: its typed value plus its clean and folded texts."""

    row: int
    column: int
    value: Any
    text: str
    folded: str

    @property
    def reference(self) -> str:
        """
        Returns:
            str: Excel reference of the cell ("I21").
        """
        return f"{get_column_letter(self.column)}{self.row}"

    @property
    def is_number(self) -> bool:
        """
        Returns:
            bool: True when Excel stores the cell as a number (not as text).
        """
        return isinstance(self.value, (int, float, Decimal)) and not isinstance(self.value, bool)

    @property
    def is_date(self) -> bool:
        """
        Returns:
            bool: True when Excel stores the cell as a date.
        """
        return isinstance(self.value, date)


class SheetGrid:
    """Non-empty cells of the usable area of a worksheet, with its merged ranges."""

    def __init__(
        self,
        title: str,
        area: Area,
        cells: dict[tuple[int, int], GridCell],
        merged: tuple[Area, ...] = (),
        uncomputed_formulas: tuple[str, ...] = (),
    ) -> None:
        """
        Args:
            title (str): Worksheet name.
            area (Area): Usable area the cells were read from.
            cells (dict[tuple[int, int], GridCell]): Non-empty cells by (row, column).
            merged (tuple[Area, ...]): Merged ranges of the worksheet.
            uncomputed_formulas (tuple[str, ...]): Formula cells without a cached value.
        """
        self.title = title
        self.area = area
        self._cells = cells
        self._merged = merged
        self.uncomputed_formulas = uncomputed_formulas

    def __len__(self) -> int:
        return len(self._cells)

    def cell(self, row: int, column: int) -> GridCell | None:
        """
        Returns:
            GridCell | None: The cell at (row, column), or None if it is empty.
        """
        return self._cells.get((row, column))

    def cells(self, within: Area | None = None) -> Iterator[GridCell]:
        """
        Iterates the non-empty cells in reading order (row by row, left to right).

        Args:
            within (Area | None): Optional block to restrict the iteration to.

        Yields:
            GridCell: Each non-empty cell.
        """
        for key in sorted(self._cells):
            cell = self._cells[key]
            if within is None or within.contains(cell.row, cell.column):
                yield cell

    def row(self, row: int, min_column: int | None = None, max_column: int | None = None) -> list[GridCell]:
        """
        Args:
            row (int): Row number.
            min_column (int | None): First column to include.
            max_column (int | None): Last column to include.

        Returns:
            list[GridCell]: Non-empty cells of the row, left to right.
        """
        first = self.area.min_column if min_column is None else min_column
        last = self.area.max_column if max_column is None else max_column
        return [cell for column in range(first, last + 1) if (cell := self.cell(row, column))]

    def merged_area(self, cell: GridCell) -> Area:
        """
        Returns:
            Area: The merged range that contains the cell, or the cell itself.
        """
        for area in self._merged:
            if area.contains(cell.row, cell.column):
                return area
        return Area(cell.row, cell.column, cell.row, cell.column)


class SheetGridReader:
    """Builds a SheetGrid from a worksheet loaded with data_only=True."""

    def read(self, values_sheet: Worksheet, formulas_sheet: Worksheet | None = None) -> SheetGrid:
        """
        Args:
            values_sheet (Worksheet): Worksheet with cached values (data_only=True).
            formulas_sheet (Worksheet | None): Same worksheet with formulas (data_only=False),
                used to detect formulas whose value was never calculated.

        Returns:
            SheetGrid: The usable area of the worksheet.
        """
        area = self._usable_area(values_sheet)
        hidden_rows = self._hidden_rows(values_sheet)
        hidden_columns = self._hidden_columns(values_sheet)

        cells: dict[tuple[int, int], GridCell] = {}
        uncomputed: list[str] = []

        for sheet_row in values_sheet.iter_rows(
            min_row=area.min_row,
            max_row=area.max_row,
            min_col=area.min_column,
            max_col=area.max_column,
        ):
            for sheet_cell in sheet_row:
                if sheet_cell.row in hidden_rows or sheet_cell.column in hidden_columns:
                    continue

                value = sheet_cell.value

                if value is None:
                    # Una fórmula sin valor guardado: el Excel no se llegó a calcular
                    if formulas_sheet is not None and self._is_formula(
                        formulas_sheet.cell(sheet_cell.row, sheet_cell.column).value
                    ):
                        uncomputed.append(sheet_cell.coordinate)
                    continue

                text = clean_text(value)
                if not text:
                    continue

                cells[(sheet_cell.row, sheet_cell.column)] = GridCell(
                    row=sheet_cell.row,
                    column=sheet_cell.column,
                    value=value,
                    text=text,
                    folded=fold_text(value),
                )

        merged = tuple(
            Area(merged.min_row, merged.min_col, merged.max_row, merged.max_col)
            for merged in values_sheet.merged_cells.ranges
        )

        return SheetGrid(values_sheet.title, area, cells, merged, tuple(uncomputed))

    @staticmethod
    def _usable_area(sheet: Worksheet) -> Area:
        """
        Returns:
            Area: The print area (bounding box of all its ranges) limited to the used
            range, or the used range when the sheet has no print area.
        """
        used = Area(sheet.min_row, sheet.min_column, sheet.max_row, sheet.max_column)
        print_area = sheet.print_area

        if not print_area:
            return used

        # El área de impresión puede tener varios rangos: "'Hoja'!$A$1:$J$65,'Hoja'!$L$1:$M$5"
        ranges = [
            Area.from_reference(part.split("!")[-1])
            for part in str(print_area).split(",")
            if part.strip()
        ]
        bounding = Area(
            min(area.min_row for area in ranges),
            min(area.min_column for area in ranges),
            max(area.max_row for area in ranges),
            max(area.max_column for area in ranges),
        )
        return bounding.intersection(used) or used

    @staticmethod
    def _hidden_rows(sheet: Worksheet) -> set[int]:
        """
        Returns:
            set[int]: Numbers of the hidden rows.
        """
        return {index for index, dimension in sheet.row_dimensions.items() if dimension.hidden}

    @staticmethod
    def _hidden_columns(sheet: Worksheet) -> set[int]:
        """
        Returns:
            set[int]: Numbers of the hidden columns (a dimension can cover several).
        """
        hidden: set[int] = set()
        for letter, dimension in sheet.column_dimensions.items():
            if not dimension.hidden:
                continue
            # Si la dimensión no trae su rango (min/max), se usa la letra de la columna
            first = dimension.min or column_index_from_string(letter)
            last = dimension.max or first
            hidden.update(range(first, last + 1))
        return hidden

    @staticmethod
    def _is_formula(value: Any) -> bool:
        """
        Returns:
            bool: True when the raw cell content is a formula.
        """
        return isinstance(value, str) and value.startswith("=")
