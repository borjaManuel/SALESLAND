"""
Shared test configuration.

- The application modules are imported as in production (cwd = src/database_loader):
  pytest adds that folder to sys.path through [tool.pytest.ini_options] pythonpath.
- The application logger is replaced by one without handlers, so the tests do not
  write into logs/database_loader.log.
"""

import logging

from logger.logger import Logger

# Logger sin fichero ni consola: debe fijarse antes de importar cualquier loader
_TEST_LOGGER = logging.getLogger("salesland_tests")
_TEST_LOGGER.addHandler(logging.NullHandler())
_TEST_LOGGER.propagate = False
Logger._logger = _TEST_LOGGER
