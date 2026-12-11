"""
Contract of the components that process an entry of the input folder.
"""

from __future__ import annotations

from pathlib import Path
from typing import Protocol


class InputHandler(Protocol):
    """Processes one kind of entry (a file or a subfolder) of the input folder."""

    def is_candidate(self, path: Path) -> bool:
        """
        Args:
            path (Path): Entry directly inside the input folder.

        Returns:
            bool: True when this handler is the one that processes the entry.
        """
        ...

    def handle(self, path: Path) -> bool:
        """
        Args:
            path (Path): Entry accepted by is_candidate.

        Returns:
            bool: True when the entry was published for Kodak.
        """
        ...
