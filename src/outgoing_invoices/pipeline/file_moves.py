"""
Moves processed files without ever overwriting an existing one.
"""

from __future__ import annotations

import shutil
from datetime import datetime
from pathlib import Path


def unique_destination(folder: Path, name: str) -> Path:
    """
    Args:
        folder (Path): Destination folder.
        name (str): Desired file name.

    Returns:
        Path: folder/name, or folder/<stem>_<timestamp>[_n]<suffix> when that
        name is already taken.
    """
    destination = folder / name
    if not destination.exists():
        return destination

    stem, suffix = Path(name).stem, Path(name).suffix
    timestamp = f"{datetime.now():%Y%m%d_%H%M%S}"
    counter = 1
    # Se añade la fecha (y un contador si hace falta) para no pisar el fichero anterior
    destination = folder / f"{stem}_{timestamp}{suffix}"
    while destination.exists():
        counter += 1
        destination = folder / f"{stem}_{timestamp}_{counter}{suffix}"
    return destination


def move_to_folder(path: Path, folder: Path) -> Path:
    """
    Moves a file into a folder, renaming it when a file with its name already exists.

    Args:
        path (Path): File to move.
        folder (Path): Destination folder (created if missing).

    Returns:
        Path: The new location of the file.
    """
    folder.mkdir(parents=True, exist_ok=True)
    destination = unique_destination(folder, path.name)
    shutil.move(str(path), str(destination))
    return destination
