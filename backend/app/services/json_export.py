"""JSON export layer.

Keeps ``data/games.json``, ``data/downloads.json`` and ``data/sources.json``
in sync with the SQLite database (SQLite remains the primary store).
"""
from __future__ import annotations

import json
import threading
from pathlib import Path
from typing import Any

from app.config import settings
from app.services.logger import get_logger

log = get_logger("application")
_LOCK = threading.Lock()


def _atomic_write(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)


def export_games(games: list[dict]) -> None:
    with _LOCK:
        _atomic_write(
            Path(settings.games_json_path),
            {"games": games},
        )


def export_downloads(downloads: list[dict]) -> None:
    with _LOCK:
        _atomic_write(
            Path(settings.downloads_json_path),
            {"downloads": downloads},
        )


def export_sources(sources: list[dict]) -> None:
    with _LOCK:
        _atomic_write(
            Path(settings.sources_json_path),
            {"sources": sources},
        )
