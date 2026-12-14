"""
Contract of a check and the runner that executes them all.
"""

from __future__ import annotations

import logging
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol


class CheckSkipped(Exception):
    """Raised by a check that does not apply to the current configuration (e.g. IMAP not configured)."""


class Check(Protocol):
    """A single verification of the environment."""

    # Nombre que se muestra al operador
    name: str

    def run(self) -> str:
        """
        Returns:
            str: Short detail of what was verified (shown when it succeeds).

        Raises:
            CheckSkipped: When the check does not apply.
            Exception: Any error means the check failed.
        """


@dataclass(frozen=True)
class CheckResult:
    """Outcome of one check."""

    name: str
    status: str  # OK | ERROR | OMITIDO
    detail: str

    @property
    def failed(self) -> bool:
        """
        Returns:
            bool: True when the check failed.
        """
        return self.status == "ERROR"


class CheckRunner:
    """Runs every check (a failure does not stop the next ones) and logs one line per check."""

    def __init__(self, checks: Sequence[Check], logger: logging.Logger):
        """
        Args:
            checks (Sequence[Check]): Checks in execution order.
            logger (logging.Logger): Logger.
        """
        self.checks = checks
        self.logger = logger

    def run(self) -> list[CheckResult]:
        """
        Returns:
            list[CheckResult]: One result per check, in order.
        """
        results = []
        for check in self.checks:
            try:
                result = CheckResult(check.name, "OK", check.run())
                self.logger.info("✓ %s: %s", result.name, result.detail)
            except CheckSkipped as skipped:
                result = CheckResult(check.name, "OMITIDO", str(skipped))
                self.logger.info("- %s: omitido (%s)", result.name, result.detail)
            except Exception as error:  # noqa: BLE001 - cualquier fallo se informa y se sigue con el resto
                result = CheckResult(check.name, "ERROR", f"{type(error).__name__}: {error}")
                self.logger.error("✗ %s: %s", result.name, result.detail)
            results.append(result)
        failed = [r.name for r in results if r.failed]
        if failed:
            self.logger.error("Comprobación con errores: %s", ", ".join(failed))
        else:
            self.logger.info("Todo correcto.")
        return results
