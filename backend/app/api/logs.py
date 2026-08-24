"""Log viewer API (tail the structured logs written under logs/)."""
from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query

from app.api.deps import require_admin
from app.config import settings
from app.services.logger import JsonFormatter

router = APIRouter(prefix="/api/logs", tags=["logs"])

_FILES = ("application.log", "downloader.log", "scraper.log", "errors.log")


@router.get("")
def list_log_files():
    out = []
    for name in _FILES:
        p = Path(settings.log_dir) / name
        out.append({
            "name": name,
            "exists": p.exists(),
            "size_bytes": p.stat().st_size if p.exists() else 0,
        })
    return {"files": out, "dir": str(Path(settings.log_dir))}


@router.get("/{name}")
def tail_log(
    name: str,
    lines: int = Query(200, ge=1, le=2000),
    raw: bool = Query(False),
    _: None = Depends(require_admin),
):
    if name not in _FILES:
        raise HTTPException(404, f"Unknown log file. Choose one of: {', '.join(_FILES)}")
    path = Path(settings.log_dir) / name
    if not path.exists():
        return {"name": name, "lines": []}
    text_lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    tail = text_lines[-lines:]
    if raw:
        return {"name": name, "lines": tail}
    parsed = []
    for line in tail:
        parsed.append(_parse(line))
    return {"name": name, "lines": parsed}


def _parse(line: str):
    import json

    try:
        value = json.loads(line)
        return value if isinstance(value, dict) else {"message": line}
    except json.JSONDecodeError:
        return {"message": line}


_ = JsonFormatter  # imported for reference
