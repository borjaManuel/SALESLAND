"""
Regenerates the reference results in tests/golden/ from the CURRENT code.

Run it only when a change of behaviour is intended and has been reviewed:
    uv run python tests/generate_golden.py
Then review the differences with git diff before committing them.
"""

import json
import logging
import sys
import warnings
from pathlib import Path

TESTS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(TESTS_DIR.parent / "src" / "database_loader"))
sys.path.insert(0, str(TESTS_DIR))

from logger.logger import Logger  # noqa: E402

# Igual que en conftest.py: sin escribir en logs/database_loader.log
Logger._logger = logging.getLogger("salesland_tests")
Logger._logger.addHandler(logging.NullHandler())
Logger._logger.propagate = False

# Avisos esperados: los escenarios incluyen fechas en formatos mezclados
warnings.filterwarnings("ignore", message="Parsing dates in", category=UserWarning)
warnings.filterwarnings("ignore", message="Could not infer format", category=UserWarning)

import golden  # noqa: E402
import scenarios  # noqa: E402


def main():
    """Writes every golden file."""
    outputs = {
        golden.DDL_FILE: golden.current_ddl(),
        golden.UPSERT_FILE: golden.current_upserts(),
        golden.CONFIG_FILE: golden.current_config(),
        golden.LOAD_FILE: {
            case_id: scenarios.run_load(loader_class, dataframe, *args, fail=fail)
            for case_id, loader_class, dataframe, args, fail in scenarios.all_cases()
        },
    }
    for path, content in outputs.items():
        path.write_text(json.dumps(content, ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8")
        print(f"{path.name}: {len(content)} entries")


if __name__ == "__main__":
    main()
