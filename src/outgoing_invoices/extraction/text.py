"""
Text and value normalization for semi-structured Excel invoices.

The same information can be written in many ways ("N.º DE FACTURA", "Nº Factura",
"Número de factura") or formats (1234.5, "1.234,50 €"). These helpers turn cell
values into comparable texts and typed values.
"""

from __future__ import annotations

import re
import unicodedata
from datetime import date, datetime
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Any

CENT = Decimal("0.01")

_WHITESPACE = re.compile(r"\s+")
_ORDINAL_SIGNS = re.compile(r"[ºª°]")
_NON_WORD = re.compile(r"[^A-Z0-9@%]+")
_THOUSANDS_ONLY = re.compile(r"^[+-]?\d{1,3}(?:\.\d{3})+$")
_PLAIN_NUMBER = re.compile(r"^[+-]?\d+(?:\.\d+)?$")
_DAY_FIRST_DATE = re.compile(r"^(\d{1,2})[/.-](\d{1,2})[/.-](\d{4}|\d{2})$")
_ISO_DATE = re.compile(r"^(\d{4})-(\d{1,2})-(\d{1,2})")


def clean_text(value: Any) -> str:
    """
    Collapses every kind of whitespace (tabs, line breaks, non-breaking spaces).

    Args:
        value (Any): Raw cell value.

    Returns:
        str: Text with single spaces and no leading or trailing blanks.
    """
    if value is None:
        return ""
    return _WHITESPACE.sub(" ", str(value)).strip()


def fold_text(value: Any) -> str:
    """
    Builds the comparison form of a text: uppercase, without accents, ordinal
    signs or punctuation ("N.º de Factura:" -> "N DE FACTURA").

    Args:
        value (Any): Raw cell value.

    Returns:
        str: Folded text, suitable for label matching.
    """
    # Los signos ordinales se quitan antes de NFKD, que convertiría "º" en "o"
    text = _ORDINAL_SIGNS.sub(" ", clean_text(value))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(char for char in text if not unicodedata.combining(char))
    return _WHITESPACE.sub(" ", _NON_WORD.sub(" ", text.upper())).strip()


def parse_amount(value: Any) -> Decimal | None:
    """
    Converts a numeric cell, or a number written as text in Spanish or English
    format ("23.208,99 €", "1,234.50", "-500"), into a Decimal.

    Args:
        value (Any): Raw cell value.

    Returns:
        Decimal | None: The number, or None when the value is not a number.
    """
    if value is None or isinstance(value, bool):
        return None

    if isinstance(value, (int, float, Decimal)):
        # str() evita arrastrar toda la representación binaria del float
        amount = Decimal(str(value))
        return amount if amount.is_finite() else None

    text = clean_text(value).replace("€", "").replace(" ", "")
    if not text:
        return None

    if "," in text and "." in text:
        # El último separador que aparece es el decimal
        if text.rfind(",") > text.rfind("."):
            text = text.replace(".", "").replace(",", ".")
        else:
            text = text.replace(",", "")
    elif "," in text:
        text = text.replace(",", ".")
    elif _THOUSANDS_ONLY.match(text):
        # "23.208" en formato español es un entero con separador de miles
        text = text.replace(".", "")

    if not _PLAIN_NUMBER.match(text):
        return None

    try:
        return Decimal(text)
    except InvalidOperation:
        return None


def to_money(amount: Decimal) -> Decimal:
    """
    Rounds an amount to cents (half up, as invoices do).

    Args:
        amount (Decimal): Amount to round.

    Returns:
        Decimal: Amount with exactly two decimals.
    """
    return amount.quantize(CENT, rounding=ROUND_HALF_UP)


def parse_rate(value: Any) -> Decimal | None:
    """
    Converts a tax rate into a fraction: 0.21, 21 and "21%" all return 0.21.

    Args:
        value (Any): Raw cell value.

    Returns:
        Decimal | None: The rate as a fraction, or None when it is not a number.
    """
    is_percentage_text = isinstance(value, str) and "%" in value
    amount = parse_amount(value.replace("%", "") if isinstance(value, str) else value)

    if amount is None:
        return None

    # Un tipo >= 1 solo tiene sentido expresado en porcentaje (21 -> 0,21)
    if is_percentage_text or abs(amount) >= 1:
        amount = amount / 100

    return amount


def parse_date(value: Any) -> date | None:
    """
    Converts a date cell, or a date written as text (dd/mm/yyyy, dd-mm-yy,
    yyyy-mm-dd), into a date.

    Args:
        value (Any): Raw cell value.

    Returns:
        date | None: The date, or None when the value is not a valid date.
    """
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value

    text = clean_text(value)

    match = _DAY_FIRST_DATE.match(text)
    if match:
        day, month, year = (int(part) for part in match.groups())
        # Años de dos cifras: se asumen del siglo XXI
        year = year + 2000 if year < 100 else year
    else:
        match = _ISO_DATE.match(text)
        if not match:
            return None
        year, month, day = (int(part) for part in match.groups())

    try:
        return date(year, month, day)
    except ValueError:
        return None
