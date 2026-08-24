"""Disk usage helpers and free-space checks."""
from __future__ import annotations

import shutil
from dataclasses import dataclass
from pathlib import Path

GB = 1024**3


class StorageError(RuntimeError):
    pass


@dataclass
class DiskUsage:
    path: str
    used_bytes: int
    free_bytes: int
    total_bytes: int

    def as_dict(self) -> dict:
        return {
            "path": self.path,
            "used_bytes": self.used_bytes,
            "free_bytes": self.free_bytes,
            "total_bytes": self.total_bytes,
            "used_human": _human(self.used_bytes),
            "free_human": _human(self.free_bytes),
            "total_human": _human(self.total_bytes),
        }


def _human(n: float) -> str:
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024 or unit == "TB":
            return f"{n:.1f} {unit}" if unit != "B" else f"{int(n)} B"
        n /= 1024
    return f"{n:.1f} TB"


def disk_usage(path: str) -> DiskUsage:
    p = Path(path)
    p.mkdir(parents=True, exist_ok=True)
    total, used, free = shutil.disk_usage(str(p.resolve()))
    return DiskUsage(
        path=str(p.resolve()), used_bytes=int(used), free_bytes=int(free), total_bytes=int(total)
    )


def ensure_free_space(download_dir: str, required_bytes: int) -> None:
    """Raise StorageError when *required_bytes* (+ safety margin) don't fit."""
    if required_bytes <= 0:
        return
    usage = disk_usage(download_dir)
    # keep a 512 MB safety margin so the drive is never filled to the brim
    margin = 512 * 1024 * 1024
    if usage.free_bytes - margin < required_bytes:
        raise StorageError(
            f"Not enough storage. Required: {_human(required_bytes)}, "
            f"available: {_human(max(0, usage.free_bytes - margin))} "
            f"(drive {_human(usage.free_bytes)} free at {usage.path})."
        )
