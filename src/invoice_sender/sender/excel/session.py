"""
Dedicated, invisible Excel instance driven through COM (Windows only).

Every session starts its own EXCEL.EXE (DispatchEx), so it never touches the workbooks of an
Excel the user may have open, and only that process is terminated when something goes wrong.
"""

from __future__ import annotations

import os
import signal
import threading
from collections.abc import Callable
from typing import Any


class ExcelUnavailableError(RuntimeError):
    """Excel could not be started (not installed, pywin32 missing, no COM access...)."""


class ExcelTimeoutError(TimeoutError):
    """The session exceeded its maximum time and its Excel process was terminated."""


def start_excel() -> Any:
    """
    Returns:
        Any: New Excel.Application COM object in its own process.
    """
    # Importación diferida: pywin32 solo existe en Windows (los tests no lo necesitan)
    import win32com.client

    return win32com.client.DispatchEx("Excel.Application")


def excel_process_id(application: Any) -> int:
    """
    Returns:
        int: Process id of the EXCEL.EXE behind the application object.
    """
    import win32process

    return win32process.GetWindowThreadProcessId(application.Hwnd)[1]


def terminate_process(process_id: int) -> None:
    """
    Terminates a process (on Windows os.kill maps to TerminateProcess).

    Args:
        process_id (int): Process to terminate.
    """
    os.kill(process_id, signal.SIGTERM)


class ExcelSession:
    """
    Context manager that yields an invisible Excel without alerts and guarantees it is closed.

        with ExcelSession(timeout_seconds=120) as excel:
            workbook = excel.Workbooks.Open(...)
    """

    def __init__(self, timeout_seconds: float,
                 starter: Callable[[], Any] = start_excel,
                 process_id_reader: Callable[[Any], int] = excel_process_id,
                 terminator: Callable[[int], None] = terminate_process,
                 timer_factory: Callable[[float, Callable[[], None]], Any] = threading.Timer):
        """
        Args:
            timeout_seconds (float): Maximum life of the session; then Excel is terminated.
            starter (Callable): Creates the Excel application (replaced in tests).
            process_id_reader (Callable): Reads the EXCEL.EXE process id (replaced in tests).
            terminator (Callable): Terminates a process (replaced in tests).
            timer_factory (Callable): Creates the watchdog timer (replaced in tests).
        """
        self.timeout_seconds = timeout_seconds
        self._starter = starter
        self._process_id_reader = process_id_reader
        self._terminator = terminator
        self._timer_factory = timer_factory
        self._application: Any = None
        self._process_id: int | None = None
        self._timer: Any = None
        self._expired = False

    def __enter__(self) -> Any:
        """
        Returns:
            Any: Excel.Application COM object.

        Raises:
            ExcelUnavailableError: When Excel cannot be started.
        """
        try:
            self._application = self._starter()
        except Exception as error:  # noqa: BLE001 - cualquier fallo al arrancar se informa igual
            raise ExcelUnavailableError(f"no se puede iniciar Excel: {error}") from error
        try:
            self._process_id = self._process_id_reader(self._application)
            self._configure(self._application)
        except Exception:
            self._close()
            raise
        # Vigilante: si la sesión se cuelga (p. ej. un diálogo invisible), se mata su EXCEL.EXE
        self._timer = self._timer_factory(self.timeout_seconds, self._expire)
        self._timer.daemon = True
        self._timer.start()
        return self._application

    def __exit__(self, exc_type, exc, traceback) -> bool:
        """
        Closes every workbook without saving, quits Excel and terminates its process if needed.

        Raises:
            ExcelTimeoutError: When the watchdog had to terminate Excel.
        """
        if self._timer is not None:
            self._timer.cancel()
        self._close()
        if self._expired:
            raise ExcelTimeoutError(
                f"Excel no terminó en {self.timeout_seconds:g} s y se ha cerrado su proceso") from exc
        return False

    @staticmethod
    def _configure(application: Any) -> None:
        """Invisible Excel that never stops on a dialog."""
        application.Visible = False
        application.DisplayAlerts = False
        application.ScreenUpdating = False
        application.AskToUpdateLinks = False
        application.EnableEvents = False

    def _expire(self) -> None:
        """Watchdog callback: terminates the Excel process of this session."""
        self._expired = True
        self._terminate()

    def _close(self) -> None:
        """Closes the workbooks without saving and quits; the own process is terminated afterwards."""
        application, self._application = self._application, None
        if application is not None and not self._expired:
            try:
                while application.Workbooks.Count:
                    application.Workbooks(1).Close(False)
                application.Quit()
            except Exception:  # noqa: BLE001 - si Excel no responde, se termina el proceso abajo
                pass
        # Si Quit no ha bastado, se termina el proceso propio (nunca otros EXCEL.EXE)
        self._terminate()

    def _terminate(self) -> None:
        """Terminates the own Excel process, ignoring that it has already exited."""
        if self._process_id is None:
            return
        try:
            self._terminator(self._process_id)
        except OSError:
            pass
