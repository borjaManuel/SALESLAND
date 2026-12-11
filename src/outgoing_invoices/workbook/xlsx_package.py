"""
Low-level access to the parts of an .xlsx file (an Open Packaging Conventions zip).

Parts are kept as raw bytes: whatever is not explicitly changed is written back
exactly as it was read (styles, images, drawings, printer settings...).
"""

from __future__ import annotations

import os
import posixpath
import zipfile
from dataclasses import dataclass
from pathlib import Path
from xml.etree import ElementTree

RELATIONSHIPS_NAMESPACE = "{http://schemas.openxmlformats.org/package/2006/relationships}"
ROOT_RELATIONSHIPS = "_rels/.rels"
CONTENT_TYPES = "[Content_Types].xml"


@dataclass(frozen=True)
class Relationship:
    """A link from one part to another part (or to an external resource)."""

    id: str
    type: str
    target: str
    external: bool


class XlsxPackage:
    """The parts of an .xlsx file, in their original order and compression."""

    def __init__(self, entries: list[zipfile.ZipInfo], parts: dict[str, bytes]) -> None:
        """
        Args:
            entries (list[zipfile.ZipInfo]): Zip entries, in their original order.
            parts (dict[str, bytes]): Content of every part, by part name.
        """
        self._entries = entries
        self._parts = parts

    @classmethod
    def open(cls, path: Path) -> XlsxPackage:
        """
        Args:
            path (Path): .xlsx file to read.

        Returns:
            XlsxPackage: All its parts, loaded in memory.
        """
        with zipfile.ZipFile(path) as archive:
            entries = archive.infolist()
            parts = {entry.filename: archive.read(entry) for entry in entries}
        return cls(entries, parts)

    @property
    def part_names(self) -> list[str]:
        """
        Returns:
            list[str]: Names of the parts, in their original order.
        """
        return [entry.filename for entry in self._entries]

    def has(self, name: str) -> bool:
        """
        Returns:
            bool: True when the package contains the part.
        """
        return name in self._parts

    def read(self, name: str) -> bytes:
        """
        Returns:
            bytes: Raw content of the part.
        """
        return self._parts[name]

    def read_text(self, name: str) -> str:
        """
        Returns:
            str: Content of an XML part, decoded as UTF-8.
        """
        return self._parts[name].decode("utf-8")

    def write_text(self, name: str, text: str) -> None:
        """
        Replaces the content of an existing XML part.

        Args:
            name (str): Part name.
            text (str): New content.
        """
        if name not in self._parts:
            raise KeyError(name)
        self._parts[name] = text.encode("utf-8")

    @staticmethod
    def relationships_part(part: str) -> str:
        """
        Args:
            part (str): Part name ("" for the package itself).

        Returns:
            str: Name of the part holding its relationships ("xl/_rels/workbook.xml.rels").
        """
        folder, name = posixpath.split(part)
        return posixpath.join(folder, "_rels", f"{name}.rels")

    def relationships(self, part: str) -> list[Relationship]:
        """
        Args:
            part (str): Part name ("" for the package itself).

        Returns:
            list[Relationship]: Its relationships, with targets resolved to part names.
        """
        relationships_part = self.relationships_part(part)
        if relationships_part not in self._parts:
            return []

        relationships = []
        root = ElementTree.fromstring(self._parts[relationships_part])
        for element in root.iter(f"{RELATIONSHIPS_NAMESPACE}Relationship"):
            target = element.get("Target", "")
            external = element.get("TargetMode") == "External"
            if not external:
                # Los destinos son relativos a la carpeta de la parte (o absolutos con "/")
                target = (
                    target.lstrip("/")
                    if target.startswith("/")
                    else posixpath.normpath(posixpath.join(posixpath.dirname(part), target))
                )
            relationships.append(
                Relationship(element.get("Id", ""), element.get("Type", ""), target, external)
            )
        return relationships

    def reachable_parts(self) -> set[str]:
        """
        Returns:
            set[str]: Parts that can be reached from the package relationships, plus
            the relationship and content-type parts themselves.
        """
        reachable = {CONTENT_TYPES}
        pending = [""]

        while pending:
            part = pending.pop()
            relationships_part = self.relationships_part(part)
            if relationships_part in self._parts:
                reachable.add(relationships_part)

            for relationship in self.relationships(part):
                target = relationship.target
                if relationship.external or target in reachable or target not in self._parts:
                    continue
                reachable.add(target)
                pending.append(target)

        return reachable

    def keep_only(self, names: set[str]) -> None:
        """
        Removes every part that is not in names.

        Args:
            names (set[str]): Parts to keep.
        """
        self._entries = [entry for entry in self._entries if entry.filename in names]
        self._parts = {name: content for name, content in self._parts.items() if name in names}

    def save(self, path: Path) -> None:
        """
        Writes the package atomically: first to a temporary file, then renamed.

        Args:
            path (Path): Destination .xlsx file.
        """
        # El temporal no termina en .xlsx para que nadie lo recoja a medio escribir
        temporary = path.with_name(f"{path.name}.tmp")
        try:
            with zipfile.ZipFile(temporary, "w") as archive:
                for entry in self._entries:
                    archive.writestr(entry, self._parts[entry.filename], compress_type=entry.compress_type)
            os.replace(temporary, path)
        finally:
            temporary.unlink(missing_ok=True)
