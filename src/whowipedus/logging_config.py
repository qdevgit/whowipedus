"""Logging setup, called once by each entry point (the `__main__` modules).

The root logger writes to the log file and to stderr, so records from every module and library
(discord.py, httpx, anthropic) end up in both. Modules never configure logging themselves: they
only create `log = logging.getLogger(__name__)`.
"""

import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path

FORMAT = "%(asctime)s %(levelname)s %(name)s: %(message)s"
MAX_BYTES = 10 * 1024 * 1024
BACKUP_COUNT = 5


def configure_logging(log_file: Path, level: str) -> None:
    """Send the root logger to `log_file` (rotated at 10 MiB, 5 backups kept) and to stderr."""
    log_file.parent.mkdir(parents=True, exist_ok=True)
    file_handler = RotatingFileHandler(
        log_file, maxBytes=MAX_BYTES, backupCount=BACKUP_COUNT, encoding="utf-8"
    )
    logging.basicConfig(
        level=level,
        format=FORMAT,
        handlers=[file_handler, logging.StreamHandler()],
        force=True,
    )
