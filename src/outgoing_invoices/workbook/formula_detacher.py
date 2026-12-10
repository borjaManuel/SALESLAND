"""
Replaces formulas that point to removed worksheets by their last calculated value.
"""

from __future__ import annotations

import re
from typing import Iterable
from xml.sax.saxutils import escape

# La forma corta (<f .../>) va primero: si no, la larga podría saltar hasta el siguiente </f>
_FORMULA = re.compile(r"<f\b([^>]*?)/>|<f\b([^>]*?)(?<!/)>(.*?)</f>", re.DOTALL)
_ATTRIBUTE = re.compile(r'(\w+)="([^"]*)"')


class FormulaDetacher:
    """Removes the formulas of a worksheet XML that reference other worksheets."""

    def detach(self, sheet_xml: str, sheet_names: Iterable[str]) -> tuple[str, int]:
        """
        Removes the <f> element of every cell whose formula refers to one of the
        sheets; the cell keeps its cached <v> value, so it still shows the same.

        Args:
            sheet_xml (str): Worksheet XML.
            sheet_names (Iterable[str]): Names of the worksheets that no longer exist.

        Returns:
            tuple[str, int]: The new XML and the number of formulas removed.
        """
        patterns = [self._reference_pattern(name) for name in sheet_names]
        if not patterns:
            return sheet_xml, 0

        # Primera pasada: fórmulas que nombran una hoja eliminada (y los grupos
        # de fórmulas compartidas que encabezan)
        broken_shared_groups: set[str] = set()

        def is_broken(match: re.Match[str]) -> bool:
            body = match.group(3)
            return body is not None and any(pattern.search(body) for pattern in patterns)

        for match in _FORMULA.finditer(sheet_xml):
            if is_broken(match):
                attributes = dict(_ATTRIBUTE.findall(match.group(2)))
                if attributes.get("t") == "shared" and "si" in attributes:
                    broken_shared_groups.add(attributes["si"])

        removed = 0

        def replace(match: re.Match[str]) -> str:
            nonlocal removed
            attributes = dict(_ATTRIBUTE.findall(match.group(1) or match.group(2) or ""))
            in_broken_group = attributes.get("t") == "shared" and attributes.get("si") in broken_shared_groups
            if is_broken(match) or in_broken_group:
                removed += 1
                return ""
            return match.group(0)

        return _FORMULA.sub(replace, sheet_xml), removed

    @staticmethod
    def _reference_pattern(sheet_name: str) -> re.Pattern[str]:
        """
        Returns:
            re.Pattern[str]: Matches a reference to the sheet, quoted ('My sheet'!A1)
            or not (Sheet1!A1), as written inside the XML.
        """
        quoted = escape("'" + sheet_name.replace("'", "''") + "'!", {"'": "&apos;"})
        quoted_plain = escape("'" + sheet_name.replace("'", "''") + "'!")
        unquoted = escape(sheet_name + "!")
        alternatives = sorted({re.escape(quoted), re.escape(quoted_plain)})
        # Sin comillas, el nombre no puede ir precedido de otro carácter del nombre
        alternatives.append(r"(?<![\w.'\]])" + re.escape(unquoted))
        return re.compile("|".join(alternatives))
