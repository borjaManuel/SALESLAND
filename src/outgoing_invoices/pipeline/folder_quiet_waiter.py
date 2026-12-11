"""
Waits until a subfolder stops changing, so that it is not processed while its
files are still being copied into it.
"""

from __future__ import annotations

import math
import time
from pathlib import Path
from typing import Callable

# Huella de una carpeta: (ruta relativa, tamaño, fecha de modificación) de cada fichero
Snapshot = tuple[tuple[str, int, int], ...]


class FolderQuietWaiter:
    """Considers a folder complete when its files stay unchanged during a quiet period."""

    def __init__(
        self,
        quiet_seconds: float,
        check_interval: float = 1.0,
        max_wait_seconds: float = 600.0,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        """
        Args:
            quiet_seconds (float): Seconds without any change needed to consider the folder complete.
            check_interval (float): Seconds between checks.
            max_wait_seconds (float): Seconds before giving up on a folder that keeps changing.
            sleep (Callable[[float], None]): Waiting function (replaceable in tests).
        """
        self._quiet_checks = max(1, math.ceil(quiet_seconds / check_interval))
        self._max_checks = max(self._quiet_checks + 1, math.ceil(max_wait_seconds / check_interval))
        self._check_interval = check_interval
        self._sleep = sleep

    def wait(self, folder: Path) -> bool:
        """
        Args:
            folder (Path): Folder to watch.

        Returns:
            bool: True when the folder holds files and none of them changed during
            the quiet period; False when it disappeared or kept changing (or stayed
            empty) until the maximum wait.
        """
        previous: Snapshot | None = None
        quiet = 0
        for _ in range(self._max_checks):
            if not folder.is_dir():
                # Se ha movido o renombrado mientras se esperaba: llegará como entrada nueva
                return False
            current = self._snapshot(folder)
            if current and current == previous:
                quiet += 1
                if quiet >= self._quiet_checks:
                    return True
            else:
                quiet = 0
            previous = current
            self._sleep(self._check_interval)
        return False

    @staticmethod
    def _snapshot(folder: Path) -> Snapshot:
        """
        Returns:
            Snapshot: Relative path, size and modification date of every file of the
            folder (empty when it has no files or cannot be read right now).
        """
        try:
            entries = []
            for path in folder.rglob("*"):
                if path.is_file():
                    stat = path.stat()
                    entries.append((path.relative_to(folder).as_posix(), stat.st_size, stat.st_mtime_ns))
            return tuple(sorted(entries))
        except OSError:
            # Un fichero que desaparece o está bloqueado a mitad de copia cuenta como cambio
            return ()
