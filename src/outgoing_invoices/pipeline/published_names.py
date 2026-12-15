"""
Names of the invoices published for Kodak.

The name of every published invoice (Excel, XML, Kodak batch and OriginalFilename)
links it with its row in facturas_emitidas and with its files in PENDING_TO_SEND,
so it must be unique in time: a timestamp suffix is added to every name.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from datetime import datetime
from pathlib import Path
from typing import Protocol


class PublishedNamer(Protocol):
    """Decides the file names of the invoices of one workbook."""

    def names(self, paths: Sequence[Path]) -> list[str]:
        """
        Args:
            paths (Sequence[Path]): One Excel per invoice of the workbook, in sheet order.

        Returns:
            list[str]: File name (with extension) to publish each one with, in the same order.
        """


class KeepNames:
    """Publishes every invoice with the name given by the segmenter."""

    def names(self, paths: Sequence[Path]) -> list[str]:
        """
        Returns:
            list[str]: The current names.
        """
        return [path.name for path in paths]


class TimestampSuffixNamer:
    """
    Adds the processing date and time to every name: "RETOCADO.xlsx" -> "RETOCADO_20261215_101530.xlsx".
    All the invoices of a workbook share the same suffix.
    """

    FORMAT = "%Y%m%d_%H%M%S"

    def __init__(self, clock: Callable[[], datetime] = datetime.now) -> None:
        """
        Args:
            clock (Callable[[], datetime]): Returns the processing moment (replaced in tests).
        """
        self._clock = clock

    def names(self, paths: Sequence[Path]) -> list[str]:
        """
        Returns:
            list[str]: "<stem>_<YYYYMMDD>_<HHMMSS><suffix>" for every path.
        """
        stamp = self._clock().strftime(self.FORMAT)
        return [f"{path.stem}_{stamp}{path.suffix}" for path in paths]
