"""Tests of the text and value normalization helpers."""

from datetime import date, datetime
from decimal import Decimal

import pytest

from extraction.text import clean_text, fold_text, parse_amount, parse_date, parse_rate, to_money


@pytest.mark.parametrize(
    "value, expected",
    [
        (None, ""),
        ("  C.I.F: B82764796\t\t\t", "C.I.F: B82764796"),
        ("\xa07.292,40 € \xa0 \xa0112809", "7.292,40 € 112809"),
        (6259, "6259"),
    ],
)
def test_clean_text(value, expected):
    assert clean_text(value) == expected


@pytest.mark.parametrize(
    "value, expected",
    [
        ("N.º DE FACTURA", "N DE FACTURA"),
        ("Nº Factura:", "N FACTURA"),
        ("Número de factura", "NUMERO DE FACTURA"),
        ("DESCRIPCIÓN", "DESCRIPCION"),
        ("CANT.", "CANT"),
        ("IMPUESTOS ", "IMPUESTOS"),
        ("MAIL DE ENVÍO", "MAIL DE ENVIO"),
        ("IVA %", "IVA %"),
    ],
)
def test_fold_text(value, expected):
    assert fold_text(value) == expected


@pytest.mark.parametrize(
    "value, expected",
    [
        (6259, Decimal("6259")),
        (56603.29000000001, Decimal("56603.29000000001")),
        ("23.208,99 €", Decimal("23208.99")),
        ("1,234.50", Decimal("1234.50")),
        ("1.234", Decimal("1234")),
        ("12,5", Decimal("12.5")),
        ("-500", Decimal("-500")),
        ("174201", Decimal("174201")),
        ("PF2604000654", None),
        ("Horas Trabajadas Operadores", None),
        ("", None),
        (None, None),
        (True, None),
    ],
)
def test_parse_amount(value, expected):
    assert parse_amount(value) == expected


def test_to_money_rounds_half_up():
    assert to_money(Decimal("2276.6982")) == Decimal("2276.70")
    assert to_money(Decimal("0.005")) == Decimal("0.01")
    assert str(to_money(Decimal("6259"))) == "6259.00"


@pytest.mark.parametrize(
    "value, expected",
    [(0.21, Decimal("0.21")), (21, Decimal("0.21")), ("21%", Decimal("0.21")), ("10 %", Decimal("0.1")), (0, Decimal("0")), ("x", None)],
)
def test_parse_rate(value, expected):
    assert parse_rate(value) == expected


@pytest.mark.parametrize(
    "value, expected",
    [
        (datetime(2026, 10, 8), date(2026, 10, 8)),
        (date(2026, 10, 8), date(2026, 10, 8)),
        ("08/10/2026", date(2026, 10, 8)),
        ("8-10-26", date(2026, 10, 8)),
        ("2026-10-08", date(2026, 10, 8)),
        ("31/02/2026", None),
        ("PF2604000654", None),
    ],
)
def test_parse_date(value, expected):
    assert parse_date(value) == expected
