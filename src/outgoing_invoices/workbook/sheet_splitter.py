"""
Builds a copy of a workbook that keeps only one of its worksheets.

The kept worksheet and everything it uses (styles, images, drawings, printer
settings, external links) are copied byte for byte, so the new file looks
exactly like the original sheet.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from xml.sax.saxutils import unescape

from workbook.formula_detacher import FormulaDetacher
from workbook.xlsx_package import CONTENT_TYPES, XlsxPackage

_SHEET = re.compile(r"<sheet\b[^>]*?/>")
_DEFINED_NAME = re.compile(r"<definedName\b[^>]*?(?:/>|>.*?</definedName>)", re.DOTALL)
_EMPTY_DEFINED_NAMES = re.compile(r"<definedNames\s*/>|<definedNames>\s*</definedNames>")
_SHEET_TAB_POSITION = re.compile(r'\s(?:activeTab|firstSheet)="\d+"')
_WORKBOOK_VIEW = re.compile(r"<workbookView\b[^>]*?/?>")
_RELATIONSHIP = re.compile(r"<Relationship\b[^>]*?/>")
_OVERRIDE = re.compile(r'<Override\b[^>]*?PartName="/([^"]+)"[^>]*?/>')
_CALC_CHAIN_TYPE = "/calcChain"


def _attribute(element: str, name: str) -> str | None:
    """
    Returns:
        str | None: Unescaped value of an XML attribute of the element, or None.
    """
    match = re.search(rf'\b{name}="([^"]*)"', element)
    return unescape(match.group(1), {"&quot;": '"', "&apos;": "'"}) if match else None


@dataclass(frozen=True)
class SheetEntry:
    """A worksheet as declared in workbook.xml."""

    position: int
    name: str
    relationship_id: str
    visible: bool
    element: str


class SheetSplitter:
    """Writes single-sheet copies of a workbook."""

    WORKBOOK = "xl/workbook.xml"

    def __init__(self, formula_detacher: FormulaDetacher | None = None) -> None:
        """
        Args:
            formula_detacher (FormulaDetacher | None): Fixes formulas that point to
                the worksheets being removed.
        """
        self._formula_detacher = formula_detacher or FormulaDetacher()

    def sheets(self, source: Path) -> list[SheetEntry]:
        """
        Args:
            source (Path): .xlsx file.

        Returns:
            list[SheetEntry]: Its worksheets, in workbook order.
        """
        return self._sheets(XlsxPackage.open(source))

    def split(self, source: Path, position: int, destination: Path) -> SheetEntry:
        """
        Writes a copy of the workbook that only keeps the worksheet at position.

        Args:
            source (Path): Original .xlsx file.
            position (int): 0-based position of the worksheet to keep.
            destination (Path): New .xlsx file.

        Returns:
            SheetEntry: The worksheet kept.

        Raises:
            IndexError: When there is no worksheet at that position.
            ValueError: When the worksheet is hidden.
        """
        package = XlsxPackage.open(source)
        sheets = self._sheets(package)

        if not 0 <= position < len(sheets):
            raise IndexError(f"Worksheet position {position} out of range in {source.name}")

        kept = sheets[position]
        if not kept.visible:
            raise ValueError(f"Worksheet '{kept.name}' is hidden and cannot be the only sheet")

        removed = [sheet for sheet in sheets if sheet.position != position]

        self._rewrite_workbook(package, kept, removed)
        self._rewrite_workbook_relationships(package, removed)
        self._detach_formulas(package, kept, removed)

        # Solo sobreviven las partes que siguen siendo alcanzables
        reachable = package.reachable_parts()
        package.keep_only(reachable)
        self._rewrite_content_types(package, reachable)

        package.save(destination)
        return kept

    def _sheets(self, package: XlsxPackage) -> list[SheetEntry]:
        """
        Returns:
            list[SheetEntry]: Worksheets declared in workbook.xml, in order.
        """
        workbook = package.read_text(self.WORKBOOK)
        return [
            SheetEntry(
                position=position,
                name=_attribute(element, "name") or "",
                relationship_id=_attribute(element, "r:id") or "",
                visible=(_attribute(element, "state") or "visible") == "visible",
                element=element,
            )
            for position, element in enumerate(_SHEET.findall(workbook))
        ]

    def _rewrite_workbook(self, package: XlsxPackage, kept: SheetEntry, removed: list[SheetEntry]) -> None:
        """
        Removes the other sheets from workbook.xml and fixes the names and the view.
        """
        workbook = package.read_text(self.WORKBOOK)

        for sheet in removed:
            workbook = workbook.replace(sheet.element, "", 1)

        removed_names = [sheet.name for sheet in removed]

        def fix_defined_name(match: re.Match[str]) -> str:
            element = match.group(0)
            local_sheet = _attribute(element, "localSheetId")
            if local_sheet is not None:
                # Nombres locales: solo se conservan los de la hoja que se queda, ahora la 0
                if int(local_sheet) != kept.position:
                    return ""
                return re.sub(r'localSheetId="\d+"', 'localSheetId="0"', element)
            # Nombres globales que apuntan a una hoja eliminada dejarían de funcionar
            formula = unescape(element, {"&quot;": '"', "&apos;": "'"})
            if any(f"'{name.replace(chr(39), chr(39) * 2)}'!" in formula or f"{name}!" in formula for name in removed_names):
                return ""
            return element

        workbook = _DEFINED_NAME.sub(fix_defined_name, workbook)
        workbook = _EMPTY_DEFINED_NAMES.sub("", workbook)
        # La única pestaña pasa a ser la primera y la activa
        workbook = _WORKBOOK_VIEW.sub(lambda match: _SHEET_TAB_POSITION.sub("", match.group(0)), workbook)

        package.write_text(self.WORKBOOK, workbook)

    def _rewrite_workbook_relationships(self, package: XlsxPackage, removed: list[SheetEntry]) -> None:
        """
        Removes the links to the other sheets and to the calculation chain, which
        lists cells of every sheet (Excel rebuilds it when needed).
        """
        relationships_part = package.relationships_part(self.WORKBOOK)
        removed_ids = {sheet.relationship_id for sheet in removed}

        def keep(match: re.Match[str]) -> str:
            element = match.group(0)
            if _attribute(element, "Id") in removed_ids or _CALC_CHAIN_TYPE in (_attribute(element, "Type") or ""):
                return ""
            return element

        package.write_text(relationships_part, _RELATIONSHIP.sub(keep, package.read_text(relationships_part)))

    def _detach_formulas(self, package: XlsxPackage, kept: SheetEntry, removed: list[SheetEntry]) -> None:
        """
        Replaces formulas of the kept sheet that point to removed sheets by their value.
        """
        sheet_part = next(
            relationship.target
            for relationship in package.relationships(self.WORKBOOK)
            if relationship.id == kept.relationship_id
        )
        sheet_xml, detached = self._formula_detacher.detach(
            package.read_text(sheet_part), [sheet.name for sheet in removed]
        )
        # Solo se reescribe la hoja si de verdad había fórmulas que apuntaban a otras
        if detached:
            package.write_text(sheet_part, sheet_xml)

    @staticmethod
    def _rewrite_content_types(package: XlsxPackage, reachable: set[str]) -> None:
        """
        Removes the content-type declarations of the parts that were removed.
        """
        content_types = package.read_text(CONTENT_TYPES)
        content_types = _OVERRIDE.sub(
            lambda match: match.group(0) if match.group(1) in reachable else "",
            content_types,
        )
        package.write_text(CONTENT_TYPES, content_types)
