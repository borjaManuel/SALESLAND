"""
In-memory copy of the values of a worksheet, used to locate labels without many COM calls.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterator
from decimal import Decimal
from typing import Any


def normalize_label(value: Any) -> str:
    """
    Args:
        value (Any): Cell value.

    Returns:
        str: Upper case text without accents, extra spaces or trailing colon ("" for non text).
    """
    if not isinstance(value, str):
        return ""
    text = unicodedata.normalize("NFKD", value)
    text = "".join(char for char in text if not unicodedata.combining(char))
    return re.sub(r"\s+", " ", text).strip().rstrip(":").strip().upper()


def clean_text(value: Any) -> Any:
    """
    Args:
        value (Any): Cell value.

    Returns:
        Any: Text without surrounding spaces or tabs; other values unchanged.
    """
    return value.strip() if isinstance(value, str) else value


def is_empty(value: Any) -> bool:
    """
    Returns:
        bool: True for None and blank text.
    """
    return value is None or (isinstance(value, str) and not value.strip())


class Grid:
    """Values of a worksheet indexed by (row, column), both 1-based as in Excel."""

    def __init__(self, cells: dict[tuple[int, int], Any]):
        """
        Args:
            cells (dict): Non empty values by (row, column).
        """
        self._cells = {position: value for position, value in cells.items() if not is_empty(value)}

    @classmethod
    def from_block(cls, values: Any, first_row: int = 1, first_column: int = 1) -> Grid:
        """
        Args:
            values (Any): Range.Value of a COM range (tuple of tuples, or a single value).
            first_row (int): Row of the first value.
            first_column (int): Column of the first value.

        Returns:
            Grid: Grid with the values at their real positions.
        """
        if not isinstance(values, tuple):
            values = ((values,),)
        cells = {}
        for row_offset, row in enumerate(values):
            for column_offset, value in enumerate(row):
                # Excel devuelve como Decimal las celdas con formato de moneda: se leen como número normal
                if isinstance(value, Decimal):
                    value = float(value)
                cells[(first_row + row_offset, first_column + column_offset)] = value
        return cls(cells)

    def value(self, row: int, column: int) -> Any:
        """
        Returns:
            Any: Value of the cell (None when empty).
        """
        return self._cells.get((row, column))

    def cells(self) -> Iterator[tuple[int, int, Any]]:
        """
        Returns:
            Iterator: (row, column, value) of the non empty cells, by rows.
        """
        for (row, column), value in sorted(self._cells.items()):
            yield row, column, value

    def find(self, label: str, after_row: int = 0, column: int | None = None) -> tuple[int, int] | None:
        """
        Args:
            label (str): Normalized label to find (exact match).
            after_row (int): Only rows below this one.
            column (int | None): Only this column.

        Returns:
            tuple[int, int] | None: (row, column) of the first match, by rows.
        """
        for row, cell_column, value in self.cells():
            if row > after_row and (column is None or cell_column == column) and normalize_label(value) == label:
                return row, cell_column
        return None
