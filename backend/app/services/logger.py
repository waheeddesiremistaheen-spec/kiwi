"""Structured (JSON lines) rotating file logging.

Loggers created here write both to the console and to ``logs/<name>.log``:
application, downloader, scraper, errors.
"""
from __future__ import annotations

import json
import logging
import logging.handlers
from pathlib import Path

from app.config import settings

_LOGGERS: dict[str, logging.Logger] = {}
_RESERVED = ("application", "downloader", "scraper", "errors")


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload: dict = {
            "ts": self.formatTime(record, "%Y-%m-%dT%H:%M:%S"),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        if record.exc_info and record.exc_info[0] is not None:
            payload["exception"] = self.formatException(record.exc_info)
        extra = getattr(record, "ctx", None)
        if isinstance(extra, dict):
            payload.update(extra)
        return json.dumps(payload, ensure_ascii=False)


def setup_logging() -> None:
    log_dir = Path(settings.log_dir)
    log_dir.mkdir(parents=True, exist_ok=True)

    console = logging.StreamHandler()
    console.setFormatter(logging.Formatter("%(asctime)s %(levelname)-7s %(name)s | %(message)s"))

    def file_handler(name: str, level: int = logging.INFO) -> logging.Handler:
        h = logging.handlers.RotatingFileHandler(
            log_dir / f"{name}.log", maxBytes=5 * 1024 * 1024, backupCount=3, encoding="utf-8"
        )
        h.setFormatter(JsonFormatter())
        h.setLevel(level)
        return h

    root = logging.getLogger("app")
    root.setLevel(logging.INFO)
    if not root.handlers:
        root.addHandler(console)
        root.addHandler(file_handler("application"))

    for name in ("app.downloader", "app.scraper"):
        lg = logging.getLogger(name)
        lg.setLevel(logging.INFO)
        short = name.split(".", 1)[1]
        if not any(isinstance(h, logging.handlers.RotatingFileHandler) for h in lg.handlers):
            lg.addHandler(file_handler(short))

    err_root = logging.getLogger("app.errors")
    err_root.setLevel(logging.WARNING)
    err_root.addHandler(file_handler("errors", level=logging.WARNING))


def get_logger(name: str) -> logging.Logger:
    """Return a logger under the ``app`` hierarchy (file logging configured)."""
    if name in _RESERVED:
        name = {"application": "", "downloader": "downloader", "scraper": "scraper", "errors": "errors"}[name]
    return logging.getLogger(f"app.{name}" if name else "app")
