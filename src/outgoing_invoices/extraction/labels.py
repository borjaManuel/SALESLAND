"""
Invoice field labels, and how to find them and their values in a SheetGrid.

Labels are matched on the folded text of a cell (uppercase, no accents, no
punctuation), so "N.º DE FACTURA", "Nº Factura:" and "Número de factura"
are the same label.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from enum import Enum
from typing import Any, Callable, Iterable, Sequence

from extraction.grid import Area, GridCell, SheetGrid
from extraction.text import fold_text

ValueCheck = Callable[[Any], bool]


@dataclass(frozen=True)
class Label:
    """Field label recognised by regular expressions applied to folded text."""

    name: str
    patterns: tuple[re.Pattern[str], ...]

    @classmethod
    def of(cls, name: str, *patterns: str) -> Label:
        """
        Args:
            name (str): Field name the label belongs to.
            *patterns (str): Regular expressions that must match the whole folded text.

        Returns:
            Label: The label.
        """
        return cls(name, tuple(re.compile(pattern) for pattern in patterns))

    def matches(self, folded_text: str) -> bool:
        """
        Returns:
            bool: True when one of the patterns matches the whole folded text.
        """
        return any(pattern.fullmatch(folded_text) for pattern in self.patterns)


class InvoiceLabels:
    """Catalogue of the labels used in outgoing invoice Excels."""

    # Sinónimos sobre texto normalizado: sin tildes, sin "º" y sin puntuación
    INVOICE_NUMBER = Label.of(
        "invoice_number",
        r"(N|NO|NUM|NRO|NUMERO) (DE )?FACTURA",
        r"FACTURA (N|NO|NUM|NRO|NUMERO)",
        r"INVOICE (N|NO|NUMBER)",
    )
    INVOICE_DATE = Label.of(
        "invoice_date",
        r"FECHA( (DE )?(FACTURA|EMISION|EXPEDICION))?",
        r"(INVOICE )?DATE",
    )
    CLIENT = Label.of("client", r"DATOS (DEL )?CLIENTE", r"CLIENTE", r"FACTURAR A", r"BILL TO")
    TAX_ID = Label.of("tax_id", r"C ?I ?F", r"N ?I ?F", r"N ?I ?E", r"NIF IVA", r"VAT( NUMBER)?")
    DESCRIPTION = Label.of("description", r"DESCRIPCION", r"CONCEPTO", r"DETALLE")
    QUANTITY = Label.of("quantity", r"CANT", r"CANTIDAD", r"UDS", r"UNID(ADES)?")
    UNIT_PRICE = Label.of("unit_price", r"PRECIO( UNITARIO| UNIDAD| UD)?", r"P UNIT(ARIO)?", r"PVP")
    AMOUNT = Label.of("amount", r"IMPORTE( TOTAL)?", r"TOTAL LINEA")
    SUBTOTAL = Label.of("subtotal", r"SUBTOTAL", r"BASE( IMPONIBLE)?", r"TOTAL BASE")
    TAX_RATE = Label.of("tax_rate", r"TIPO( IMPOSITIVO| DE IVA| IVA)", r"(IVA )?%( IVA)?")
    TAXES = Label.of("taxes", r"IMPUESTOS?", r"(CUOTA|IMPORTE)( DE)? IVA", r"IVA")
    TOTAL = Label.of("total", r"TOTAL( FACTURA| A PAGAR)?")
    SELF_BILLING = Label.of("self_billing", r"AUTOFACTURA(CION)?")
    DISTRIBUTION = Label.of("distribution", r"REPARTO( PEP)?")
    EMAIL = Label.of("email", r"(E )?MAIL( DE ENVIO)?", r"CORREO( ELECTRONICO)?( DE ENVIO)?")

    ALL: tuple[Label, ...] = (
        INVOICE_NUMBER,
        INVOICE_DATE,
        CLIENT,
        TAX_ID,
        DESCRIPTION,
        QUANTITY,
        UNIT_PRICE,
        AMOUNT,
        SUBTOTAL,
        TAX_RATE,
        TAXES,
        TOTAL,
        SELF_BILLING,
        DISTRIBUTION,
        EMAIL,
    )


class Direction(Enum):
    """Where the value of a label can be written."""

    INLINE = "inline"
    RIGHT = "right"
    BELOW = "below"


@dataclass(frozen=True)
class LabelMatch:
    """A cell holding a label, plus the value written after it in the same cell, if any."""

    cell: GridCell
    inline_value: str = ""


@dataclass(frozen=True)
class LocatedValue:
    """A value found for a field and the cell it comes from."""

    value: Any
    text: str
    reference: str


class LabelLocator:
    """Finds labels in a SheetGrid and the value that belongs to each one."""

    def __init__(self, grid: SheetGrid, known_labels: Sequence[Label] = InvoiceLabels.ALL) -> None:
        """
        Args:
            grid (SheetGrid): Cells to search.
            known_labels (Sequence[Label]): Labels that can never be a value; the
                search for a value stops when it reaches one of them.
        """
        self._grid = grid
        self._known_labels = tuple(known_labels)

    def find_all(self, label: Label, within: Area | None = None) -> list[LabelMatch]:
        """
        Args:
            label (Label): Label to look for.
            within (Area | None): Optional block to restrict the search to.

        Returns:
            list[LabelMatch]: Every match, in reading order.
        """
        return [match for cell in self._grid.cells(within) if (match := self._match(label, cell))]

    def find_first(self, label: Label, within: Area | None = None) -> LabelMatch | None:
        """
        Returns:
            LabelMatch | None: The first match in reading order, or None.
        """
        return next(
            (match for cell in self._grid.cells(within) if (match := self._match(label, cell))),
            None,
        )

    def is_label(self, cell: GridCell) -> bool:
        """
        Returns:
            bool: True when the cell holds one of the known labels (with no inline value).
        """
        return any(label.matches(cell.folded) for label in self._known_labels)

    def value_for(
        self,
        match: LabelMatch,
        accept: ValueCheck = lambda value: True,
        directions: Iterable[Direction] = (Direction.INLINE, Direction.RIGHT, Direction.BELOW),
        max_distance: int = 4,
    ) -> LocatedValue | None:
        """
        Finds the value of a label, trying each direction in order.

        Args:
            match (LabelMatch): The label found.
            accept (ValueCheck): Check a candidate value must pass (type, format...).
            directions (Iterable[Direction]): Where to look, in order of preference.
            max_distance (int): Maximum number of columns (right) or rows (below) to look at.

        Returns:
            LocatedValue | None: The first accepted value, or None.
        """
        for direction in directions:
            if direction is Direction.INLINE:
                if match.inline_value and accept(match.inline_value):
                    return LocatedValue(match.inline_value, match.inline_value, match.cell.reference)
                continue

            candidates = (
                self._cells_right(match.cell, max_distance)
                if direction is Direction.RIGHT
                else self._cells_below(match.cell, max_distance)
            )
            for cell in candidates:
                # Otra etiqueta corta la búsqueda en esa dirección
                if self.is_label(cell):
                    break
                if accept(cell.value):
                    return LocatedValue(cell.value, cell.text, cell.reference)

        return None

    def _cells_right(self, cell: GridCell, max_distance: int) -> list[GridCell]:
        """
        Returns:
            list[GridCell]: Non-empty cells to the right of the label (after its merged
            range), on the same row, within max_distance columns.
        """
        merged = self._grid.merged_area(cell)
        first = merged.max_column + 1
        last = min(self._grid.area.max_column, merged.max_column + max_distance)
        return self._grid.row(cell.row, first, last)

    def _cells_below(self, cell: GridCell, max_distance: int) -> list[GridCell]:
        """
        Returns:
            list[GridCell]: Non-empty cells under the label (within the columns of its
            merged range), within max_distance rows.
        """
        merged = self._grid.merged_area(cell)
        last_row = min(self._grid.area.max_row, merged.max_row + max_distance)
        return [
            found
            for row in range(merged.max_row + 1, last_row + 1)
            for found in self._grid.row(row, merged.min_column, merged.max_column)
        ]

    @staticmethod
    def _match(label: Label, cell: GridCell) -> LabelMatch | None:
        """
        Returns:
            LabelMatch | None: The match when the cell is the label alone, or the label
            followed by ":" and its value ("C.I.F: B82764796").
        """
        if not isinstance(cell.value, str):
            return None

        if label.matches(cell.folded):
            return LabelMatch(cell)

        # Etiqueta y valor en la misma celda, separados por dos puntos
        head, separator, tail = cell.text.partition(":")
        if separator and tail.strip() and label.matches(fold_text(head)):
            return LabelMatch(cell, tail.strip())

        return None
