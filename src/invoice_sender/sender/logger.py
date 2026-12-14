"""
Logger of the invoice sender (console + rotating file logs/invoice_sender.log).
"""

import logging
from logging.handlers import RotatingFileHandler

from sender.paths import LOG_DIR


class Logger:
    """
    Centralized logger of the service.

    - Automatic log rotation (5 MB, 5 backups).
    - Simultaneous output to console and log file.
    """

    _logger: logging.Logger | None = None

    @classmethod
    def get_logger(cls, name: str = "invoice_sender") -> logging.Logger:
        """
        Args:
            name (str): Child logger name (usually __name__).

        Returns:
            logging.Logger: Child of the service logger.
        """
        if cls._logger is not None:
            return cls._logger.getChild(name)

        LOG_DIR.mkdir(parents=True, exist_ok=True)
        logger = logging.getLogger("invoice_sender")
        logger.setLevel(logging.INFO)
        logger.propagate = False

        if not logger.handlers:
            formatter = logging.Formatter(
                fmt="%(asctime)s | %(levelname)-8s | %(name)s | %(filename)s:%(lineno)d | %(message)s",
                datefmt="%Y-%m-%d %H:%M:%S",
            )
            file_handler = RotatingFileHandler(
                filename=LOG_DIR / "invoice_sender.log",
                maxBytes=5 * 1024 * 1024,
                backupCount=5,
                encoding="utf-8",
            )
            file_handler.setFormatter(formatter)
            console_handler = logging.StreamHandler()
            console_handler.setFormatter(formatter)
            logger.addHandler(file_handler)
            logger.addHandler(console_handler)

        cls._logger = logger
        return logger.getChild(name)
