"""Tests of the removal of formulas pointing to deleted worksheets."""

from workbook.formula_detacher import FormulaDetacher

SHEET = (
    '<sheetData><row r="1">'
    '<c r="A1"><f>GOOGLE!I21*2</f><v>12518</v></c>'
    "<c r=\"B1\"><f>'CEPSA CTR VR'!M25-I51</f><v>0</v></c>"
    '<c r="C1"><f>SUM(I14:I49)</f><v>6259</v></c>'
    '<c r="D1"><f>NOGOOGLE!A1</f><v>1</v></c>'
    '<c r="E1"><f t="shared" ref="E1:E3" si="0">GOOGLE!A1</f><v>5</v></c>'
    '<c r="E2"><f t="shared" si="0"/><v>6</v></c>'
    '<c r="F1"><f t="shared" ref="F1:F2" si="1">A1+1</f><v>7</v></c>'
    '<c r="F2"><f t="shared" si="1"/><v>8</v></c>'
    "</row></sheetData>"
)


def test_formulas_to_removed_sheets_keep_only_their_value():
    xml, removed = FormulaDetacher().detach(SHEET, ["GOOGLE", "CEPSA CTR VR"])

    assert removed == 4
    assert '<c r="A1"><v>12518</v></c>' in xml
    assert '<c r="B1"><v>0</v></c>' in xml
    # El grupo compartido que dependía de GOOGLE pierde todas sus fórmulas
    assert '<c r="E2"><v>6</v></c>' in xml


def test_other_formulas_are_untouched():
    xml, _ = FormulaDetacher().detach(SHEET, ["GOOGLE", "CEPSA CTR VR"])

    assert "<f>SUM(I14:I49)</f>" in xml
    # "NOGOOGLE!" es otra hoja aunque termine igual
    assert "<f>NOGOOGLE!A1</f>" in xml
    assert '<f t="shared" si="1"/>' in xml


def test_nothing_to_remove_returns_the_same_xml():
    assert FormulaDetacher().detach(SHEET, []) == (SHEET, 0)
    assert FormulaDetacher().detach(SHEET, ["OTRA"]) == (SHEET, 0)


def test_names_with_xml_special_characters():
    xml = "<c r=\"A1\"><f>'I+D &amp; Co'!A1</f><v>3</v></c>"

    result, removed = FormulaDetacher().detach(xml, ["I+D & Co"])

    assert removed == 1
    assert result == '<c r="A1"><v>3</v></c>'
