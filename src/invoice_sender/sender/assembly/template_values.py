"""
Texts written into the {placeholders} of the invoice template.
"""

from __future__ import annotations

import math
import re
from collections.abc import Mapping
from decimal import Decimal

from sender.invoices.outgoing_invoice import OutgoingInvoice

PLACEHOLDER = re.compile(r"\{(\w+)\}")

# Texto que acompaña a un vencimiento en días (fecha factura)
DAYS_SUFFIX = "días ff"


def placeholder_values(invoice: OutgoingInvoice, swift: str) -> dict[str, str]:
    """
    Args:
        invoice (OutgoingInvoice): Invoice being assembled.
        swift (str): SWIFT read from the captured workbook ("" when absent).

    Returns:
        dict[str, str]: Text of every placeholder ("" when there is no value).
    """
    return {
        "referencia": invoice.referencia,
        "fecha_factura": invoice.fecha_factura.strftime("%d/%m/%Y") if invoice.fecha_factura else "",
        "iban": (invoice.iban or "").strip(),
        "swift": swift.strip(),
        "vencimiento": format_due(invoice.vencimiento),
    }


def format_due(vencimiento: str | None) -> str:
    """
    Args:
        vencimiento (str | None): Value of the customer master ("30", "60", "CONTADO"...).

    Returns:
        str: "30 días ff" for a number of days, the text itself otherwise, "" when empty.
    """
    value = (vencimiento or "").strip()
    return f"{value} {DAYS_SUFFIX}" if value.isdigit() else value


def fill(text: str, values: Mapping[str, str]) -> str:
    """
    Replaces the placeholders of a template text.

    A line whose placeholder has no value is left empty (e.g. "SWIFT {swift}" without SWIFT),
    so the invoice never shows a label without its data.

    Args:
        text (str): Template text.
        values (Mapping[str, str]): Placeholder values (unknown placeholders are kept).

    Returns:
        str: Filled text, or "" when any of its placeholders is empty.
    """
    names = [name for name in PLACEHOLDER.findall(text) if name in values]
    if any(not values[name] for name in names):
        return ""
    return PLACEHOLDER.sub(lambda match: values.get(match.group(1), match.group(0)), text)


def absolute(amount: Decimal | None) -> float:
    """
    Returns:
        float: Amount without sign (Kodak exports the base of a Factura as negative), 0 when missing.
    """
    return abs(float(amount)) if amount is not None else 0.0


def wrapped_row_height(text: str, width_chars: float, font_size: float, current_height: float) -> float:
    """
    Height needed to show a wrapped text entirely (Excel does not autofit merged cells).

    Args:
        text (str): Cell text.
        width_chars (float): Width of the cell (sum of its column widths, in characters).
        font_size (float): Font size in points.
        current_height (float): Current row height in points.

    Returns:
        float: New row height in points (never lower than the current one; Excel limit 409).
    """
    # Aproximación: a menor letra caben más caracteres por línea; 1,3 × tamaño de letra de alto por línea
    chars_per_line = max(1.0, width_chars * 11.0 / max(font_size, 1.0))
    lines = sum(max(1, math.ceil(len(part) / chars_per_line)) for part in text.splitlines() or [""])
    return min(409.0, max(current_height, lines * font_size * 1.3 + 2))
