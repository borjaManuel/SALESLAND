"""
Project folders used by the invoice sender.
"""

from pathlib import Path

# Raíz del repositorio (src/invoice_sender/sender/paths.py -> 3 niveles arriba)
ROOT_DIR = Path(__file__).resolve().parents[3]

# Carpeta del servicio (donde están main.py y su .env)
SERVICE_DIR = ROOT_DIR / "src" / "invoice_sender"

# Carpeta de logs del proyecto
LOG_DIR = ROOT_DIR / "logs"

# Plantilla de la factura emitida incluida en el repositorio
DEFAULT_TEMPLATE = SERVICE_DIR / "templates" / "PLANTILLA_FACTURA_EMITIDA.xlsx"
