import logging
from pathlib import Path

from whowipedus.logging_config import configure_logging


def test_root_logger_writes_to_the_log_file(tmp_path: Path) -> None:
    root = logging.getLogger()
    saved_handlers, saved_level = root.handlers[:], root.level
    log_file = tmp_path / "logs" / "bot.log"
    try:
        configure_logging(log_file, "INFO")
        logging.getLogger("whowipedus.test").info("hello")
        logging.getLogger("whowipedus.test").debug("too detailed")
    finally:
        for handler in root.handlers:
            handler.close()
        root.handlers[:] = saved_handlers
        root.setLevel(saved_level)

    text = log_file.read_text()
    assert "INFO whowipedus.test: hello" in text
    assert "too detailed" not in text
