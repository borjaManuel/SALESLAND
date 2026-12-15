"""
Continuous execution of the sending service (Task Scheduler).
"""

from __future__ import annotations

import logging
import time
from collections.abc import Callable


class ServiceLoop:
    """Runs a round, waits POLL_SECONDS and starts again; a failed round does not stop the service."""

    def __init__(self, run_once: Callable[[], object], poll_seconds: float, logger: logging.Logger,
                 sleep: Callable[[float], None] = time.sleep):
        """
        Args:
            run_once (Callable): One round of the service.
            poll_seconds (float): Seconds between rounds.
            logger (logging.Logger): Logger.
            sleep (Callable): time.sleep (replaced in tests).
        """
        self.run_once = run_once
        self.poll_seconds = poll_seconds
        self.logger = logger
        self.sleep = sleep

    def run(self, rounds: int | None = None) -> None:
        """
        Args:
            rounds (int | None): Number of rounds (None: forever, until Ctrl+C or the task is stopped).
        """
        done = 0
        while rounds is None or done < rounds:
            try:
                self.run_once()
            except Exception as error:  # noqa: BLE001 - p. ej. base de datos caída: se reintenta en la siguiente
                self.logger.error("✗ Ronda fallida: %s: %s", type(error).__name__, error)
            done += 1
            if rounds is None or done < rounds:
                self.sleep(self.poll_seconds)
