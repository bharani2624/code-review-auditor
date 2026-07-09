import json
import logging
import os
import sys
import time

from auditor.settings import settings

_RUN_TIMESTAMP = time.strftime("%Y%m%d_%H%M%S")
_JSONL_PATH = os.path.join(settings.log_dir, f"run_{_RUN_TIMESTAMP}.jsonl")


_TIME_FORMATTER = logging.Formatter(datefmt="%Y-%m-%d %H:%M:%S")


class _JsonlHandler(logging.Handler):
    def __init__(self, path: str):
        super().__init__()
        os.makedirs(os.path.dirname(path), exist_ok=True)
        self.path = path

    def emit(self, record: logging.LogRecord) -> None:
        entry = {
            "timestamp": _TIME_FORMATTER.formatTime(record, "%Y-%m-%d %H:%M:%S"),
            "logger": record.name,
            "level": record.levelname,
            "message": record.getMessage(),
        }
        with open(self.path, "a") as f:
            f.write(json.dumps(entry) + "\n")


def get_logger(name: str) -> logging.Logger:
    logger = logging.getLogger(name)
    logger.setLevel(getattr(logging, settings.log_level.upper(), logging.INFO))
    if not logger.handlers:
        stream_handler = logging.StreamHandler(sys.stdout)
        stream_handler.setFormatter(
            logging.Formatter(
                "%(asctime)s - %(name)s - %(levelname)s - %(message)s",
                datefmt="%Y-%m-%d %H:%M:%S",
            )
        )
        logger.addHandler(stream_handler)
        logger.addHandler(_JsonlHandler(_JSONL_PATH))
    logger.propagate = False
    return logger


def get_run_log_path() -> str:
    return _JSONL_PATH
