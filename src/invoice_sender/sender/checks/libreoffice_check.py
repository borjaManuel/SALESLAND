"""
LibreOffice availability (used to convert the invoice workbook to PDF).
"""

from __future__ import annotations

import subprocess
from collections.abc import Callable


class LibreOfficeCheck:
    """Runs `soffice --version` to check that LibreOffice is installed and can be started."""

    name = "LibreOffice"

    def __init__(self, executable: str, timeout_seconds: float, runner: Callable = subprocess.run):
        """
        Args:
            executable (str): soffice path or command (LIBREOFFICE_PATH).
            timeout_seconds (float): Maximum time to wait.
            runner (Callable): subprocess.run (replaced in tests).
        """
        self.executable = executable
        self.timeout_seconds = timeout_seconds
        self.runner = runner

    def run(self) -> str:
        """
        Returns:
            str: Version reported by LibreOffice.
        """
        try:
            completed = self.runner([self.executable, "--version"], capture_output=True, text=True,
                                    timeout=self.timeout_seconds, check=False)
        except FileNotFoundError as error:
            raise FileNotFoundError(
                f"no se encuentra '{self.executable}' (instala LibreOffice o revisa LIBREOFFICE_PATH)") from error
        version = (completed.stdout or "").strip()
        if completed.returncode != 0 or not version:
            raise RuntimeError(f"'{self.executable} --version' terminó con código {completed.returncode}")
        return version.splitlines()[0]
