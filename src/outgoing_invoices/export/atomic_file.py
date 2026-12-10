"""
Atomic file writing, so that the Kodak Import Agent never picks a half-written file.
"""

from __future__ import annotations

import os
from pathlib import Path


def write_atomically(path: Path, content: bytes) -> Path:
    """
    Writes to "<name>.tmp" and then renames it to the final name.

    Args:
        path (Path): Destination file.
        content (bytes): Content to write.

    Returns:
        Path: The file written.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    # El temporal no termina en .xml para que el Import Agent no lo recoja
    temporary = path.with_name(f"{path.name}.tmp")
    try:
        temporary.write_bytes(content)
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)
    return path
