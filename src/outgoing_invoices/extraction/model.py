"""
Data extracted from an invoice worksheet, with the cell each value comes from.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class FieldValue:
    """A value read from the worksheet and the cell it comes from ("" if none)."""

    value: Any = None
    reference: str = ""


@dataclass(frozen=True)
class InvoiceLine:
    """A detail line: a row of the detail table that has an amount."""

    description: FieldValue
    quantity: FieldValue
    unit_price: FieldValue
    amount: FieldValue


@dataclass(frozen=True)
class DistributionLine:
    """A row of the REPARTO block: a PEP code and the amount assigned to it."""

    pep: FieldValue
    amount: FieldValue


@dataclass
class ExtractedInvoice:
    """Everything extracted from one invoice worksheet. Missing data stays empty."""

    sheet_name: str
    invoice_number: FieldValue = field(default_factory=FieldValue)
    invoice_date: FieldValue = field(default_factory=FieldValue)
    client: FieldValue = field(default_factory=FieldValue)
    tax_id: FieldValue = field(default_factory=FieldValue)
    address: list[FieldValue] = field(default_factory=list)
    is_self_billing: FieldValue = field(default_factory=lambda: FieldValue(False))
    email: FieldValue = field(default_factory=FieldValue)
    lines: list[InvoiceLine] = field(default_factory=list)
    distribution: list[DistributionLine] = field(default_factory=list)
    subtotal: FieldValue = field(default_factory=FieldValue)
    tax_rate: FieldValue = field(default_factory=FieldValue)
    taxes: FieldValue = field(default_factory=FieldValue)
    total: FieldValue = field(default_factory=FieldValue)
