"""
Text representation of the values sent to Kodak in the import XML.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any

from extraction.text import to_money

# xs:dateTime sin zona horaria, como lo admite el esquema de importación de Kodak
DATE_FORMAT = "%Y-%m-%dT00:00:00"


def money(value: Any) -> str | None:
    """
    Returns:
        str | None: The amount with two decimals and a decimal point ("13118.12"),
        or None when missing.
    """
    if value is None or value == "":
        return None
    return str(to_money(Decimal(str(value))))


def kodak_date(value: date | None) -> str | None:
    """
    Returns:
        str | None: The date as xs:dateTime ("2026-10-13T00:00:00"), or None.
    """
    return value.strftime(DATE_FORMAT) if value is not None else None


def percentage(value: Any) -> str | None:
    """
    Returns:
        str | None: A rate stored as a fraction written as a percentage without
        the "%" sign (0.21 -> "21", 0.105 -> "10.5"), or None when missing.
    """
    if value is None or value == "":
        return None
    # normalize() quita ceros sobrantes y format(..., "f") evita la notación científica
    return format((Decimal(str(value)) * 100).normalize(), "f")


def flag(value: bool) -> str:
    """
    Returns:
        str: "1" for True and "0" for False (integer field in Kodak).
    """
    return "1" if value else "0"


def text(value: Any) -> str | None:
    """
    Returns:
        str | None: The value as text, or None when missing or blank.
    """
    if value is None:
        return None
    result = str(value).strip()
    return result or None
