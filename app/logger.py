"""Structured logging configuration with request and incident correlation."""

import logging
from pathlib import Path
from flask import g, has_request_context


class RequestContextFilter(logging.Filter):
    """Inject request_id into every log record when inside a Flask request."""

    def filter(self, record: logging.LogRecord) -> bool:
        if has_request_context():
            record.request_id = getattr(g, "request_id", "no-request-id")
        else:
            record.request_id = "system"
        return True


def configure_logging(log_level: str, log_file: str) -> logging.Logger:
    """Configure application logger writing structured lines to file and stdout."""
    log_path = Path(log_file)
    log_path.parent.mkdir(parents=True, exist_ok=True)

    logger = logging.getLogger("orderflow")
    logger.setLevel(getattr(logging, log_level.upper(), logging.INFO))
    logger.handlers.clear()
    logger.propagate = False

    formatter = logging.Formatter(
        fmt="%(asctime)s | %(levelname)-8s | request_id=%(request_id)s | %(name)s | %(message)s",
        datefmt="%Y-%m-%dT%H:%M:%S",
    )
    context_filter = RequestContextFilter()

    file_handler = logging.FileHandler(log_path, encoding="utf-8")
    file_handler.setFormatter(formatter)
    file_handler.addFilter(context_filter)

    stream_handler = logging.StreamHandler()
    stream_handler.setFormatter(formatter)
    stream_handler.addFilter(context_filter)

    logger.addHandler(file_handler)
    logger.addHandler(stream_handler)
    return logger
