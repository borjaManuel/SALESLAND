VISA_MAPPING = {
    "FACTURA": "factura",
    "CUENTA CONTABLE": "cuenta_contable",
    "PEP": "pep",
    "TEXTO": "texto",
}

# Columnas del Excel que pueden faltar: se cargan vacías (los Excel antiguos no traen TEXTO)
VISA_OPTIONAL_COLUMNS = ("TEXTO",)
