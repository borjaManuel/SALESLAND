"""
File types accepted in the input folder.
"""

# Extensiones de Excel que se procesan (los ficheros de bloqueo "~$" se descartan aparte)
EXCEL_SUFFIXES = frozenset({".xlsx", ".xlsm"})

# Extensión del adjunto que acompaña al Excel en una subcarpeta
PDF_SUFFIX = ".pdf"
