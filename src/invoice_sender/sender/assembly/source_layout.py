"""
Location of the zones of a captured invoice workbook, found by their labels (their cells vary).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from sender.assembly.grid import Grid, clean_text, is_empty, normalize_label

# Etiquetas que delimitan las zonas del Excel de captura (ya normalizadas)
CLIENT_LABEL = "DATOS CLIENTE"
DESCRIPTION_LABEL = "DESCRIPCION"
AMOUNT_LABEL = "IMPORTE"
SUBTOTAL_LABEL = "SUBTOTAL"
TAX_RATE_LABEL = "TIPO IMPOSITIVO"
SWIFT_PREFIX = "SWIFT"

# Columnas de "Datos cliente": la de la etiqueta y las dos siguientes (G:I)
CLIENT_COLUMNS = 3


class LayoutError(ValueError):
    """The captured workbook lacks a label needed to assemble the invoice."""


@dataclass(frozen=True)
class SourceLayout:
    """Zones of the captured workbook."""

    # Filas de "Datos cliente" con algún valor (ya sin espacios ni tabuladores sobrantes)
    client_rows: tuple[tuple[Any, ...], ...]
    # Bloque de descripción: filas y columnas (1-based, inclusivas)
    description_first_row: int
    description_last_row: int
    description_first_column: int
    description_last_column: int
    tax_rate: float
    # Importe total de las líneas de la descripción (columna IMPORTE)
    description_amount: float
    swift: str

    @property
    def description_rows(self) -> int:
        """
        Returns:
            int: Number of rows of the description block (0 when empty).
        """
        return max(0, self.description_last_row - self.description_first_row + 1)


def locate(grid: Grid) -> SourceLayout:
    """
    Args:
        grid (Grid): Values of the first worksheet of the captured workbook.

    Returns:
        SourceLayout: Zones found.

    Raises:
        LayoutError: When a required label is missing.
    """
    client = _required(grid, CLIENT_LABEL)
    header = _required(grid, DESCRIPTION_LABEL, after_row=client[0])
    amount = grid.find(AMOUNT_LABEL, after_row=header[0] - 1)
    if amount is None or amount[0] != header[0]:
        raise LayoutError(f"no se encuentra la columna '{AMOUNT_LABEL}' en la cabecera de la descripción")
    subtotal = _required(grid, SUBTOTAL_LABEL, after_row=header[0])
    tax_label = _required(grid, TAX_RATE_LABEL, after_row=subtotal[0] - 1)

    first_row, last_row = header[0] + 1, subtotal[0] - 1
    return SourceLayout(
        client_rows=_client_rows(grid, client, header[0]),
        description_first_row=first_row,
        description_last_row=last_row,
        description_first_column=header[1],
        description_last_column=amount[1],
        tax_rate=_tax_rate(grid, tax_label),
        description_amount=sum(
            value for row in range(first_row, last_row + 1)
            if isinstance(value := grid.value(row, amount[1]), (int, float)) and not isinstance(value, bool)
        ),
        swift=_swift(grid, after_row=subtotal[0]),
    )


def _required(grid: Grid, label: str, after_row: int = 0) -> tuple[int, int]:
    """
    Returns:
        tuple[int, int]: Position of the label.

    Raises:
        LayoutError: When it is not found.
    """
    position = grid.find(label, after_row=after_row)
    if position is None:
        raise LayoutError(f"no se encuentra la etiqueta '{label}' en el Excel de origen")
    return position


def _client_rows(grid: Grid, label: tuple[int, int], header_row: int) -> tuple[tuple[Any, ...], ...]:
    """
    Returns:
        tuple: Rows between "Datos cliente" and the description header with any value in its columns.
    """
    rows = []
    for row in range(label[0] + 1, header_row):
        values = tuple(clean_text(grid.value(row, label[1] + offset)) for offset in range(CLIENT_COLUMNS))
        if not all(is_empty(value) for value in values):
            rows.append(values)
    return tuple(rows)


def _tax_rate(grid: Grid, label: tuple[int, int]) -> float:
    """
    Returns:
        float: First number to the right of the "TIPO IMPOSITIVO" label.

    Raises:
        LayoutError: When there is no number in that row.
    """
    for row, column, value in grid.cells():
        if row == label[0] and column > label[1] and isinstance(value, (int, float)) and not isinstance(value, bool):
            return float(value)
    raise LayoutError(f"no hay ningún valor numérico junto a '{TAX_RATE_LABEL}'")


def _swift(grid: Grid, after_row: int) -> str:
    """
    Returns:
        str: SWIFT/BIC written below the totals ("SWIFT XXXX" or "SWIFT" + next cell), "" when absent.
    """
    for row, column, value in grid.cells():
        label = normalize_label(value)
        if row <= after_row or not label.startswith(SWIFT_PREFIX):
            continue
        code = str(value).strip()[len(SWIFT_PREFIX):].strip(" :")
        if code:
            return code
        following = clean_text(grid.value(row, column + 1))
        return "" if is_empty(following) else str(following)
    return ""
